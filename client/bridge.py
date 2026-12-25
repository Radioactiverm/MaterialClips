#!/usr/bin/env python3
"""Uploads finished FTHR exports to the clip server, with separate audio tracks and the game name.

Config: ~/.config/clips-companion/config.json (optional) and .../token
State:  ~/.local/state/clips-companion/handled.json
"""
import hashlib
import http.client
import json
import re
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import numpy as np

import games
from align import decode, find_offset, verify
from common import CLIPS, CONFIG, EXPORT_DIRS, EXTS, RATE, STATE, STEMS, TRACKS, config, log, recorded_at, write_json

SETTLE_S, POLL_S = 6, 3
HANDLED = STATE / "handled.json"
OLD_STATE = Path.home() / ".local/state/fthr-fireshare/handled.json"
FTHR_META = Path.home() / ".fthr/clip_metadata.json"


class Permanent(Exception):
    """Retrying cannot help."""


# ---------- desktop ----------
def notify(title, body):
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "-a", "FTHR Clips", "-i", "fthr-clips", title, body], check=False)


def session_env():
    env = dict(os.environ)
    if not env.get("WAYLAND_DISPLAY"):       # the service can start before the desktop does
        run = Path(env.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
        socks = [p.name for p in sorted(run.glob("wayland-*")) if p.is_socket()]
        if socks:
            env["WAYLAND_DISPLAY"] = socks[0]
    return env


def copy_link(link):
    try:      # wl-copy stays running to serve the clipboard, so its pipes must not be captured
        return subprocess.run(["wl-copy", link], env=session_env(), timeout=10, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


# ---------- tracks ----------
def source_of(export):
    """Name of the clip an export was made from: '<clip>_export_01-22-27' etc."""
    names = {p.stem for p in STEMS.glob("*.json")} | \
        {p.stem for d in CLIPS.iterdir() if d.is_dir() and d.name not in EXPORT_DIRS for p in d.iterdir() if p.suffix.lower() in EXTS}
    hits = [n for n in names if export.stem == n or export.stem.startswith(n + "_")]
    return max(hits, key=len, default=None)


def kept_parts(src_name, total):
    """Cuts made in FTHR's editor, in seconds. Only a hint: the result is checked against the export's sound."""
    try:
        data = json.loads(FTHR_META.read_text())
        st = next(v["editor_draft"]["state"] for k, v in data.items() if Path(k).stem == src_name and "editor_draft" in v)
        if abs(float(st.get("speed_rate", 1)) - 1) > .001:
            return []
        a, b = float(st["trim_start"]), float(st["trim_end"])
        parts = [(max(a, s) * total, min(b, e) * total) for s, e, removed in st["segments"] if not removed]
        return [(s, e) for s, e in parts if e - s > .02]
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        return []


def tracks_for(export, src_name):
    """-> samples x 10 channels matching the export's timeline, or None."""
    mka = STEMS / f"{src_name}.mka"
    if not mka.is_file():
        return None
    ref = decode(export)
    st = np.concatenate([decode(mka, f"0:a:{i}", 2) for i in range(len(TRACKS))], axis=1)
    n, pad = len(ref), RATE // 2
    st = np.pad(st, ((pad, max(pad, n - len(st) + pad)), (0, 0)))
    off, score = find_offset(ref, st.sum(axis=1))
    if score >= .25 and verify(ref, st[off:off + n].sum(axis=1)) >= .8:
        return st[off:off + n]
    parts = kept_parts(src_name, (len(st) - 2 * pad) / RATE)
    if len(parts) > 1:
        # Cuts are rounded to video frames, so each kept part is lined up on its own.
        mono, slack, pos, out = st.sum(axis=1), int(.3 * RATE), 0, []
        for k, (a, b) in enumerate(parts):
            size = n - pos if k == len(parts) - 1 else min(n - pos, int((b - a) * RATE))
            if size <= 0:
                break
            lo = max(0, pad + int(a * RATE) - slack)
            hay = np.pad(mono[lo:lo + size + 2 * slack], (0, max(0, size - len(mono) + lo)))
            o, s = find_offset(ref[pos:pos + size], hay)
            if s < .2:
                o = min(slack, pad + int(a * RATE) - lo)       # too quiet to match: trust the editor's times
            piece = st[lo + o:lo + o + size]
            out.append(np.pad(piece, ((0, size - len(piece)), (0, 0))))
            pos += size
        cut = np.concatenate(out)
        if len(cut) == n and verify(ref, cut.sum(axis=1)) >= .8:
            return cut
    log(f"{export.name}: edited in a way the tracks can't follow (match {score:.2f}); uploading its normal sound")
    return None


def build(export, src_name, tmp):
    """-> (file to upload, track list)."""
    try:
        st = tracks_for(export, src_name) if src_name else None
    except (subprocess.SubprocessError, ValueError, OSError) as e:
        log(f"{export.name}: separate tracks unavailable: {e!r}")
        st = None
    if st is None:
        return export, []
    out = Path(tmp) / "multi.mp4"
    f = "".join(f"[1:a]pan=stereo|c0=c{2*i}|c1=c{2*i+1}[t{i}];" for i in range(len(TRACKS))).rstrip(";")
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(export), "-f", "f32le", "-ar", str(RATE), "-ch_layout", f"{st.shape[1]}C", "-i", "-",
           "-filter_complex", f, "-map", "0:v:0", "-map", "0:a:0"]
    for i in range(len(TRACKS)):
        cmd += ["-map", f"[t{i}]"]
    cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-c:a:0", "copy", "-metadata:s:a:0", "handler_name=Mix", "-disposition:a:0", "default"]
    for i, (_, label) in enumerate(TRACKS, 1):
        cmd += [f"-metadata:s:a:{i}", f"handler_name={label}", f"-disposition:a:{i}", "0"]
    subprocess.run([*cmd, "-movflags", "+faststart", str(out)], input=st.astype(np.float32).tobytes(), check=True, timeout=600)
    return out, [{"index": 0, "label": "Mix", "mix": True}] + [{"index": i, "label": l} for i, (_, l) in enumerate(TRACKS, 1)]


def game_of(cfg, src_name):
    try:
        return json.loads((STEMS / f"{src_name}.json").read_text())["game"]
    except (OSError, ValueError, KeyError):
        pass
    for d in CLIPS.iterdir():
        if src_name and d.is_dir() and d.name not in EXPORT_DIRS and any((d / (src_name + e)).exists() for e in EXTS):
            if d.name.lower() in ("desktop", "unknown", "fthrclips"):
                break
            return games.alias(cfg, d.name) or games.tidy(d.name)
    # No recorder data and no matching folder: FTHR puts the window name in front of the file name.
    m = re.match(r"(.+?)_clip_from_", src_name or "")
    if m and m[1].lower() not in ("desktop", "unknown", "fthrclips"):
        return games.alias(cfg, m[1]) or games.tidy(m[1])
    return "Desktop"


# ---------- upload ----------
class Server:
    def __init__(self, base, token):
        self.u, self.token, self.conn = urlparse(base), token, None

    def call(self, method, path, body=None, headers=None, tries=6):
        """One request; network trouble and 5xx/429 are retried with growing pauses."""
        h = {"Authorization": f"Bearer {self.token}", "User-Agent": "clips-companion/1.0", **(headers or {})}
        if isinstance(body, dict):
            body, h["Content-Type"] = json.dumps(body).encode(), "application/json"
        for n in range(tries):
            try:
                if not self.conn:
                    self.conn = http.client.HTTPSConnection(self.u.netloc, timeout=120, context=ssl.create_default_context()) \
                        if self.u.scheme == "https" else http.client.HTTPConnection(self.u.netloc, timeout=120)
                self.conn.request(method, path, body=body, headers=h)
                r = self.conn.getresponse()
                data = r.read()
                if r.status < 400 or r.status == 409:
                    return json.loads(data)
                try:
                    msg = json.loads(data).get("detail")
                except (ValueError, AttributeError):
                    msg = data[:120].decode("utf-8", "replace")
                err = f"HTTP {r.status}: {msg}"
                if r.status in (401, 403):
                    raise PermissionError(err)
                if r.status not in (400, 408, 429) and r.status < 500 or r.status == 507:
                    raise Permanent(err)
            except (OSError, http.client.HTTPException) as e:
                if isinstance(e, PermissionError):
                    raise
                err = repr(e)
                if self.conn:
                    self.conn.close()
                self.conn = None
            if n < tries - 1:
                time.sleep(min(30, 2 ** n))
        raise RuntimeError(err)

    def upload(self, path, filename, meta, chunk):
        h = hashlib.sha256()
        with path.open("rb") as f:
            while b := f.read(1 << 20):
                h.update(b)
        size = path.stat().st_size
        r = self.call("POST", "/api/uploads", {"filename": filename, "size": size, "chunk_size": chunk, "sha256": h.hexdigest(), "metadata": meta})
        if r.get("done"):
            return r
        count, have = -(-size // chunk), set(r["received"])
        if have:
            log(f"Resuming: {len(have)} of {count} chunks are already there")
        with path.open("rb") as f:
            for _ in range(3):
                for n in range(count):
                    if n in have:
                        continue
                    f.seek(n * chunk)
                    b = f.read(chunk)
                    self.call("PUT", f"/api/uploads/{r['id']}/{n}", b, {"Content-Type": "application/octet-stream", "X-Chunk-SHA256": hashlib.sha256(b).hexdigest()})
                    have.add(n)
                res = self.call("POST", f"/api/uploads/{r['id']}/complete", b"")
                if "missing" not in res:
                    return res
                have -= set(res["missing"])
        raise RuntimeError("Server keeps reporting missing chunks")


def send(cfg, server, export):
    src = source_of(export)
    ts = recorded_at(src or export.stem, export.stat().st_mtime)
    game = game_of(cfg, src)
    stamp = time.strftime("%Y-%m-%d_%H-%M-%S", time.localtime(ts))
    # /var/tmp is on disk; /tmp may be RAM. A stable folder is not needed: chunks resume by checksum.
    with tempfile.TemporaryDirectory(prefix="clips-", dir=os.environ.get("CLIPS_TMP", "/var/tmp")) as tmp:
        path, tracks = build(export, src, tmp)
        meta = {"game": game, "title": f"{game} · {time.strftime('%Y-%m-%d %H:%M', time.localtime(ts))}", "recorded_at": ts, "local_stamp": stamp, "tracks": tracks}
        log(f"Uploading {export.name} as {game}, {stamp}, {max(1, len(tracks) - 1)} track(s), {path.stat().st_size / 1e6:.1f} MB")
        return server.upload(path, export.name, meta, int(cfg["chunk_mb"]) * 1024 * 1024) | {"game": game, "split": bool(tracks)}


def exports():
    for d in EXPORT_DIRS:
        if (CLIPS / d).is_dir():
            yield from (p for p in (CLIPS / d).iterdir() if p.is_file() and p.suffix.lower() in EXTS and not p.name.startswith("."))


def load_handled():
    try:
        return json.loads(HANDLED.read_text())
    except (OSError, ValueError):
        pass
    try:        # first start: whatever the old Fireshare uploader handled stays handled
        done = json.loads(OLD_STATE.read_text())
    except (OSError, ValueError):
        done = {str(p): "existing" for p in exports()}
    write_json(HANDLED, done)
    return done


def main():
    if len(sys.argv) > 1:       # manual: bridge.py file.mp4 ...
        cfg = config()
        server = Server(cfg["server"], (CONFIG / "token").read_text().strip())
        for a in sys.argv[1:]:
            print(json.dumps(send(cfg, server, Path(a).resolve()), ensure_ascii=False))
        return
    done, wait, tries = load_handled(), {}, {}
    log(f"Watching exports ({len(done)} already handled)")
    while True:
        time.sleep(POLL_S)
        for p in list(exports()):
            key, now = str(p), time.time()
            try:
                if key in done or wait.get(key, 0) > now or now - p.stat().st_mtime < SETTLE_S:
                    continue
                cfg = config()
                r = send(cfg, Server(cfg["server"], (CONFIG / "token").read_text().strip()), p)
            except Exception as e:
                n = tries[key] = tries.get(key, 0) + 1
                wait[key] = time.time() + min(3600, 30 * 2 ** n)
                log(f"Upload of {p.name} failed: {e}")
                if isinstance(e, (Permanent, subprocess.CalledProcessError)) and n >= 3:
                    done[key] = f"failed: {e}"
                    write_json(HANDLED, done)
                if n in (1, 3):
                    notify("Clip upload failed", f"{p.name}\n{e}")
                continue
            done[key] = r["url"]
            write_json(HANDLED, done)
            copied = copy_link(r["url"])
            log(f"Uploaded {p.name} -> {r['url']}")
            notify(f"Clip uploaded: {r['game']}", r["url"] + ("\nLink copied" if copied else ""))


if __name__ == "__main__":
    main()
