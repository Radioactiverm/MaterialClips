"""ffmpeg pipeline: probe, split tracks, build the shareable mix. One background worker."""
import json
import logging
import os
import queue
import re
import shutil
import subprocess
import threading

from . import settings
from .config import FFMPEG_THREADS, MEDIA, VIDEOS
from .db import tx

log = logging.getLogger("clips.media")
_fast: queue.PriorityQueue[tuple] = queue.PriorityQueue()
_slow: queue.PriorityQueue[tuple] = queue.PriorityQueue()   # long re-encodes and previews for older clips
_mux = threading.Lock()
_seq = iter(range(10**12))
AAC = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]


def share_max():
    return settings.get("share_max_mb")


def run(args, timeout=7200):
    p = subprocess.run(["nice", "-n", "10", "ffmpeg", "-hide_banner", "-nostdin", "-y", *map(str, args)],
                       capture_output=True, text=True, errors="replace", timeout=timeout)
    if p.returncode:
        raise RuntimeError("ffmpeg: " + " / ".join(p.stderr.strip().splitlines()[-3:])[-500:])
    return p.stderr


def probe(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                       capture_output=True, text=True, timeout=120)
    if p.returncode:
        raise RuntimeError("Not a readable video: " + p.stderr.strip()[-200:])
    return json.loads(p.stdout)


KINDS = [("mix", r"^(full |default )?mix$|combined"), ("mic", r"mic"), ("game", r"^game"), ("discord", r"discord|voice"),
         ("browser", r"browser|chrom|firefox"), ("other", r"other|system|desktop")]


def kind_of(label):
    return next((k for k, rx in KINDS if re.search(rx, label, re.I)), "other")


def describe_tracks(info, meta_tracks):
    """Labels come from upload metadata first, then from the file's own stream titles."""
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    out = []
    for i, _ in enumerate(audio):
        tags = audio[i].get("tags", {})
        m: dict = next((t for t in meta_tracks or [] if t.get("index") == i), {})
        label = m.get("label") or tags.get("title") or ""
        if not label:
            h = tags.get("handler_name", "")
            label = h if h and h not in ("SoundHandler", "Combined Audio") else ("Audio" if len(audio) == 1 else f"Track {i+1}")
        kind = "mix" if m.get("mix") else kind_of(label)
        out.append(dict(idx=i, stream=i, label=label[:40], kind=kind, is_mix=int(kind == "mix" and len(audio) > 1)))
    return out


def replace(tmp, dst):
    tmp.replace(dst)


def span(clip):
    """-> (start, length, trimmed) of the shared part, in seconds of the full recording."""
    total = clip["full_dur"]
    a, b = max(0.0, clip["trim_start"] or 0.0), min(total, clip["trim_end"] or total)
    if b - a < 0.1 or (a <= 0.05 and b >= total - 0.05):
        return 0.0, total, False
    return a, b - a, True


def share_sources(clip):
    """-> (video, smaller video) that share.mp4 is made from. Trimmed files carry their trim in the name,
    so a file left over from another trim can never be used by mistake."""
    out = MEDIA / clip["code"]
    a, dur, trimmed = span(clip)
    if not trimmed:
        return out / "video.mp4", out / "video_share.mp4"
    key = f"{round(a * 1000)}_{round(dur * 1000)}"
    return out / f"cut_{key}.mp4", out / f"small_{key}.mp4"


def open_source(clip):
    src = VIDEOS / clip["path"]
    info = probe(src)
    v = next((s for s in info["streams"] if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    if not v:
        raise RuntimeError("The file has no video track")
    return src, info, v, float(info["format"].get("duration") or v.get("duration") or 0)


def split(src, info, v, total, meta_tracks, out):
    """The full-length files the editor works with: silent video plus one file per audio track."""
    # Copy the video when browsers can already play it.
    webok = v["codec_name"] == "h264" and v.get("pix_fmt") in ("yuv420p", "yuvj420p")
    tmp = out / "video.tmp.mp4"
    enc = ["-c:v", "copy"] if webok else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                                         "-threads", FFMPEG_THREADS]
    run(["-i", src, "-map", f"0:{v['index']}", "-an", "-sn", "-dn", "-map_metadata", "-1", *enc, "-movflags", "+faststart", tmp])
    replace(tmp, out / "video.mp4")
    tracks = describe_tracks(info, meta_tracks)
    for t in tracks:
        tmp = out / "track.tmp.m4a"
        # apad+atrim gives every track the exact clip length, so the mixer never drifts apart
        err = run(["-i", src, "-map", f"0:a:{t['stream']}", "-vn", "-map_metadata", "-1",
                   "-af", f"aresample=48000:async=1:first_pts=0,volumedetect,apad,atrim=0:{total:.3f}", *AAC,
                   "-movflags", "+faststart", tmp])
        m = re.search(r"max_volume: (-?[\d.]+|-inf) dB", err)
        t["silent"] = int(not m or m[1] == "-inf" or float(m[1]) < -65)
        replace(tmp, out / f"track_{t['idx']}.m4a")
    return tracks


def process(clip_id):
    with tx() as c:
        clip = dict(c.execute("SELECT * FROM clip WHERE id=?", (clip_id,)).fetchone())
        c.execute("UPDATE clip SET status='processing', error=NULL WHERE id=?", (clip_id,))
        # Labels sent with the upload are stored as track rows up front, so a restart keeps them.
        meta_tracks = [dict(index=t["stream"], label=t["label"], mix=t["is_mix"])
                       for t in c.execute("SELECT * FROM track WHERE clip_id=?", (clip_id,))]
    out = MEDIA / clip["code"]
    out.mkdir(parents=True, exist_ok=True)
    src, info, v, total = open_source(clip)
    tracks = split(src, info, v, total, meta_tracks, out)
    n, d = (v.get("avg_frame_rate") or "0/1").split("/")
    with tx() as c:
        c.execute("DELETE FROM track WHERE clip_id=?", (clip_id,))
        c.executemany("INSERT INTO track VALUES(:clip_id,:idx,:stream,:label,:kind,:is_mix,:silent)",
                      [dict(t, clip_id=clip_id) for t in tracks])
        c.execute("UPDATE clip SET full_dur=?,width=?,height=?,fps=?,size=? WHERE id=?",
                  (total, v["width"], v["height"], round(float(n) / float(d or 1), 2) if float(d or 0) else 0, src.stat().st_size, clip_id))
    build_share(clip_id, quick=True)
    with tx() as c:
        c.execute("UPDATE clip SET status='ready' WHERE id=?", (clip_id,))


def widen(clip_id):
    """Clips trimmed before the editor existed only have trimmed files. Keep those for sharing and
    add the full-length ones, so the trim can be changed. The shared video stays online meanwhile."""
    with tx() as c:
        clip = dict(c.execute("SELECT * FROM clip WHERE id=?", (clip_id,)).fetchone())
        meta_tracks = [dict(index=t["stream"], label=t["label"], mix=t["is_mix"])
                       for t in c.execute("SELECT * FROM track WHERE clip_id=?", (clip_id,))]
    if clip["full_dur"] is not None:
        return
    out = MEDIA / clip["code"]
    src, info, v, clip["full_dur"] = open_source(clip)
    if span(clip)[2]:
        cut, small = share_sources(clip)
        if not cut.exists():
            os.link(out / "video.mp4", cut)
            if (out / "video_share.mp4").exists():
                (out / "video_share.mp4").rename(small)
        split(src, info, v, clip["full_dur"], meta_tracks, out)
    with tx() as c:
        c.execute("UPDATE clip SET full_dur=?, version=version+1 WHERE id=?", (clip["full_dur"], clip_id))


def mix_args(tracks, mix):
    """-> (inputs, filter, map). mix: {idx: gain 0..2}; None = default."""
    if not tracks:
        return [], [], ["-an"]
    if mix is None:
        base = [t for t in tracks if t["is_mix"]] or tracks
        gains = {t["idx"]: 1.0 for t in base}
    else:
        gains = {int(k): float(g) for k, g in mix.items() if float(g) > 0.001}
    use = [t for t in tracks if t["idx"] in gains]
    if not use:
        return ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"], [], ["-map", "1:a", *AAC, "-shortest"]
    inputs, f = [], []
    for n, t in enumerate(use, 1):
        inputs += ["-i", f"track_{t['idx']}.m4a"]
        f.append(f"[{n}:a]volume={gains[t['idx']]:.3f}[a{n}]")
    f.append("".join(f"[a{n}]" for n in range(1, len(use) + 1)) +
             f"amix=inputs={len(use)}:duration=longest:normalize=0,alimiter=limit=0.97:level=disabled[a]")
    return inputs, ["-filter_complex", ";".join(f)], ["-map", "[a]", *AAC]


def load(clip_id):
    with tx() as c:
        return (dict(c.execute("SELECT * FROM clip WHERE id=?", (clip_id,)).fetchone()),
                [dict(t) for t in c.execute("SELECT * FROM track WHERE clip_id=? ORDER BY idx", (clip_id,))])


def build_share(clip_id, quick):
    """quick: only encode the audio, and the video if it was newly trimmed. Otherwise also fit it under the size limit from Settings."""
    clip, _ = load(clip_id)
    if clip["full_dur"] is None:
        if not quick:
            return
        widen(clip_id)
        clip, _ = load(clip_id)
    out = MEDIA / clip["code"]
    video, small = share_sources(clip)
    a, dur, trimmed = span(clip)
    if quick and trimmed and not video.exists():
        # Copying can only cut at keyframes, which may be seconds away, so a trim is always encoded.
        tmp = out / "cut.tmp.mp4"
        run(["-ss", f"{a:.3f}", "-t", f"{dur:.3f}", "-i", out / "video.mp4", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
             "-pix_fmt", "yuv420p", "-threads", FFMPEG_THREADS, "-movflags", "+faststart", tmp])
        replace(tmp, video)
    if not quick and not small.exists():
        if not video.exists():
            return
        kbps = int(min(8000, share_max() * 8000 / dur * .93 - 200))
        kbps = max(kbps, 400)
        height = 1080 if kbps >= 5000 else 720 if kbps >= 1800 else 480
        vf = f"scale=-2:'min({height},ih)':out_range=tv,format=yuv420p" + (",fps=30" if kbps < 1800 and clip["fps"] > 31 else "")
        tmp = out / "shrink.tmp.mp4"
        run(["-i", video, "-an", "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high",
             "-b:v", f"{kbps}k", "-maxrate", f"{int(kbps*1.2)}k", "-bufsize", f"{kbps*2}k", "-g", "120",
             "-threads", FFMPEG_THREADS, "-movflags", "+faststart", tmp])
        replace(tmp, small)
    with _mux:
        clip, tracks = load(clip_id)               # trim or mix may have changed while encoding
        video, small = share_sources(clip)
        if not video.exists():
            return                                 # the job for the newer trim is already in line
        _write_thumb(clip, out)
        _write_share(clip, tracks, small if small.exists() else video, out)
        for f in [*out.glob("cut_*.mp4"), *out.glob("small_*.mp4"), out / "video_share.mp4"]:
            if f not in (video, small):
                f.unlink(missing_ok=True)
        if not small.exists() and (out / "share.mp4").stat().st_size > share_max() * 1e6:
            enqueue("shrink", clip_id, prio=9)


def _write_thumb(clip, out):
    a, dur, _ = span(clip)
    at = clip["thumb_at"]
    if at is None or not a <= at < a + dur:
        at = a + min(dur * .3, 5)
    run(["-ss", f"{at:.3f}", "-i", out / "video.mp4", "-frames:v", "1", "-vf", "scale='min(1280,iw)':-2",
         "-q:v", "4", "-update", "1", out / "thumb.tmp.jpg"])
    if (out / "thumb.tmp.jpg").exists():           # nothing is written past the last frame
        replace(out / "thumb.tmp.jpg", out / "thumb.jpg")
    _write_preview(clip, out, at)


PREVIEW_S = 6


def _write_preview(clip, out, at):
    """A few silent seconds from the thumbnail on, played when the pointer rests on a clip in the gallery.
    Always inside the shared part. An old one may show what was just trimmed away, so it goes first."""
    (out / "preview.mp4").unlink(missing_ok=True)
    a, dur, _ = span(clip)
    n = min(PREVIEW_S, dur)
    at = max(a, min(at, a + dur - n))
    try:
        tmp = out / "preview.tmp.mp4"
        run(["-ss", f"{at:.3f}", "-t", f"{n:.3f}", "-i", out / "video.mp4", "-an", "-vf", "fps=24,scale='min(480,iw)':-2,format=yuv420p",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "29", "-threads", FFMPEG_THREADS, "-map_metadata", "-1", "-movflags", "+faststart", tmp])
        replace(tmp, out / "preview.mp4")
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        log.warning("No preview for clip %s: %s", clip["id"], e)       # the clip works without it


def add_preview(clip_id):
    """For clips made before previews existed."""
    with _mux:
        clip, _ = load(clip_id)
        out = MEDIA / clip["code"]
        if clip["full_dur"] is not None and (out / "video.mp4").exists() and not (out / "preview.mp4").exists():
            a, dur, _ = span(clip)
            _write_preview(clip, out, clip["thumb_at"] if clip["thumb_at"] is not None else a + min(dur * .3, 5))


def _write_share(clip, tracks, video, out):
    s = next(s for s in probe(video)["streams"] if s["codec_type"] == "video")
    a, dur, trimmed = span(clip)
    inputs, filt, maps = mix_args(tracks, json.loads(clip["mix"]) if clip["mix"] else None)
    cut = ["-ss", f"{a:.3f}", "-t", f"{dur:.3f}"] if trimmed else []
    full: list[str] = []
    for x in inputs:
        if x.startswith("track_"):
            full[-1:] = [*cut, "-i", str(out / x)]
        else:
            full.append(x)
    tmp = out / "share.tmp.mp4"
    run(["-i", video, *full, *filt, "-map", "0:v", "-c:v", "copy", *maps, "-t", f"{dur:.3f}",
         "-map_metadata", "-1", "-movflags", "+faststart", tmp])
    replace(tmp, out / "share.mp4")
    with tx() as c:
        # new version -> new media URLs, so no cache can serve the old video
        c.execute("UPDATE clip SET version=version+1, share_status='ready', share_w=?, share_h=?, duration=? WHERE id=?",
                  (s["width"], s["height"], dur, clip["id"]))


def enqueue(job, clip_id, prio=5):
    (_slow if job in ("shrink", "preview") else _fast).put((prio, next(_seq), job, clip_id))


def _worker(q):
    while True:
        _, _, job, clip_id = q.get()
        with tx() as c:
            if not c.execute("SELECT 1 FROM clip WHERE id=?", (clip_id,)).fetchone():
                continue                          # deleted while it was waiting
        try:
            if job == "process":
                process(clip_id)
            elif job == "shrink":
                build_share(clip_id, quick=False)
            elif job == "mix":
                build_share(clip_id, quick=True)
            elif job == "widen":
                widen(clip_id)
            elif job == "preview":
                add_preview(clip_id)
        except Exception as e:
            log.exception("%s failed for clip %s", job, clip_id)
            try:
                with tx() as c:
                    if job == "process":
                        c.execute("UPDATE clip SET status='error', error=? WHERE id=?", (str(e)[:500], clip_id))
                    elif job == "mix":
                        c.execute("UPDATE clip SET share_status='error' WHERE id=?", (clip_id,))
            except Exception:
                log.exception("could not record failure")


def start():
    with tx() as c:
        for r in c.execute("SELECT id,status,share_status,code,full_dur FROM clip").fetchall():
            share = MEDIA / r["code"] / "share.mp4"
            if r["status"] == "ready" and not (share.parent / "preview.mp4").exists():
                enqueue("preview", r["id"], 10)
            if r["status"] in ("queued", "processing"):
                enqueue("process", r["id"])
            elif r["share_status"] == "pending":
                enqueue("mix", r["id"], 1)
            elif r["status"] != "ready":
                continue
            elif r["full_dur"] is None:
                enqueue("widen", r["id"], 8)
            elif share.exists() and share.stat().st_size > share_max() * 1.1e6 \
                    and not (share.parent / "video_share.mp4").exists() and not any(share.parent.glob("small_*.mp4")):
                enqueue("shrink", r["id"], 9)
    for q in (_fast, _slow):
        threading.Thread(target=_worker, args=(q,), daemon=True).start()


def remove(code):
    shutil.rmtree(MEDIA / code, ignore_errors=True)
