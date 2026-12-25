#!/usr/bin/env python3
"""Records Game / Mic / Discord / Browser / Other as separate tracks next to FTHR Clips.

One 9-channel PipeWire capture stream holds every track, so they share a single clock and stay in sync.
Apps are *additionally* linked to it: their normal output, volume and Discord screen sharing are untouched.
The last seconds live in RAM. When FTHR saves a clip, they are lined up with the clip's own sound and stored
as <tracks>/<clip name>.mka plus a .json holding the detected game.
"""
import json
import os
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

import dbus
import dbus.service
import numpy as np
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib, GLibUnix

import games
from align import decode, find_offset
from common import CLIPS, EXTS, RATE, SKIP_DIRS, STEMS, TRACKS, config, log, write_json

NODE = "clips-companion"
CH = 9                                   # mic is mono (AUX0), the four others are stereo
PORTS = {"mic": (0, 0), "game": (1, 2), "discord": (3, 4), "browser": (5, 6), "other": (7, 8)}


def _seconds():
    try:
        return int(json.loads((Path.home() / ".fthr/settings.json").read_text())["clip_length"]) + 45
    except (OSError, ValueError, KeyError, TypeError):
        return 75


SECONDS = min(400, _seconds())           # RAM: about 0.9 MB per second
FRAME = CH * 2


class Ring:
    def __init__(self):
        self.buf = np.zeros((SECONDS * RATE, CH), np.int16)
        self.n = 0
        self.lock = threading.Lock()
        self.last = 0.0

    def add(self, a):
        with self.lock:
            i, size = self.n % len(self.buf), len(self.buf)
            first = min(len(a), size - i)
            self.buf[i:i + first] = a[:first]
            self.buf[:len(a) - first] = a[first:]
            self.n += len(a)
            self.last = time.time()

    def tail(self, seconds):
        with self.lock:
            k = min(int(seconds * RATE), self.n, len(self.buf))
            idx = self.n % len(self.buf)
            return np.concatenate((self.buf[idx - k:] if k > idx else self.buf[:0], self.buf[max(0, idx - k):idx])).copy()


class Focus(dbus.service.Object):
    """KWin tells us about the active window; we remember which game was in front and when."""
    def __init__(self, bus, rec):
        self.name = dbus.service.BusName("net.radioactiverm.ClipsCompanion", bus)
        super().__init__(self.name, "/focus")
        self.rec = rec

    @dbus.service.method("net.radioactiverm.ClipsCompanion", in_signature="iss")
    def Active(self, pid, title, cls):
        self.rec.focus_changed(int(pid), str(title), str(cls))


KWIN_JS = """
function tell(w) { if (!w) return; callDBus("net.radioactiverm.ClipsCompanion", "/focus", "net.radioactiverm.ClipsCompanion", "Active",
  w.pid | 0, String(w.caption || ""), String(w.resourceClass || "")); }
let seen = null;
function onCaption() { if (seen && workspace.activeWindow === seen) tell(seen); }
function active(w) { if (seen) { try { seen.captionChanged.disconnect(onCaption); } catch (e) {} } seen = w; if (w) w.captionChanged.connect(onCaption); tell(w); }
workspace.windowActivated.connect(active);
active(workspace.activeWindow);
"""


class Recorder:
    def __init__(self):
        self.cfg = config()
        self.ring = Ring()
        self.proc = None
        self.history = deque(maxlen=400)       # (time, game or None)
        self.game_pids = {}                    # pid -> game
        self.jobs = deque()
        self.wake = threading.Event()
        self.dirty = threading.Event()
        self.known = {}
        self.pids = {}

    # ----- capture -----
    def capture(self):
        while True:
            cmd = ["pw-cat", "--record", "--raw", "--rate", str(RATE), "--channels", str(CH), "--format", "s16",
                   "--channel-map", ",".join(f"AUX{i}" for i in range(CH)), "--target", "0", "--latency", "2048",
                   "-P", json.dumps({"node.name": NODE, "node.description": "Clip track recorder", "node.autoconnect": False,
                                     "node.always-process": True, "node.dont-reconnect": True, "state.restore-props": False}), "-"]
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
            log("Capture started")
            self.dirty.set()
            rest = b""
            while data := os.read(self.proc.stdout.fileno(), 1 << 16):
                data = rest + data
                cut = len(data) - len(data) % FRAME
                rest = data[cut:]
                self.ring.add(np.frombuffer(data[:cut], np.int16).reshape(-1, CH))
            log(f"Capture stopped ({self.proc.wait()}); restarting")
            time.sleep(2)

    # ----- routing -----
    def monitor(self):
        while True:
            p = subprocess.Popen(["pw-dump", "-m", "-N"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            tail = b""
            while data := os.read(p.stdout.fileno(), 1 << 16):
                data = tail + data
                # Ignore clients coming and going: our own pw-dump/pw-link calls are clients too.
                if any(k in data for k in (b"Interface:Node", b"Interface:Port", b"Interface:Metadata")):
                    self.dirty.set()
                    data = b""
                tail = data[-40:]
            p.wait()
            time.sleep(2)

    def route_loop(self):
        while True:
            self.dirty.wait(30)
            time.sleep(.4)                      # let bursts of graph changes settle
            self.dirty.clear()
            try:
                self.route()
            except Exception as e:
                log(f"Routing failed: {e!r}")

    def route(self):
        dump = json.loads(subprocess.run(["pw-dump", "-N"], capture_output=True, timeout=10).stdout)
        nodes, clients, ports, links, default = {}, {}, {}, set(), None
        for o in dump:
            info, t = o.get("info") or {}, o.get("type", "")
            p = info.get("props") or {}
            if t.endswith(":Node"):
                nodes[o["id"]] = p
            elif t.endswith(":Client"):
                clients[o["id"]] = p
            elif t.endswith(":Port"):
                ports.setdefault(p.get("node.id"), []).append((o["id"], info.get("direction"), p))
            elif t.endswith(":Link"):
                links.add((info.get("output-port-id"), info.get("input-port-id")))
            elif t.endswith(":Metadata"):
                for m in o.get("metadata") or []:
                    if m.get("key") == "default.audio.source":
                        default = (m.get("value") or {}).get("name")
        me = next((i for i, p in nodes.items() if p.get("node.name") == NODE), None)
        if me is None:
            return
        mine = sorted((x for x in ports.get(me, []) if x[1] == "input"), key=lambda x: int(x[2].get("port.id", 0)))
        if len(mine) < CH:
            return self.dirty.set()
        want, seen = set(), {}
        for i, p in nodes.items():
            cls, name = p.get("media.class", ""), p.get("node.name", "")
            if cls == "Audio/Source" and name == default:
                cat = "mic"
            elif cls == "Stream/Output/Audio":
                # Loopbacks (Vesktop screen share etc.) only repeat sound that is already captured.
                if name == NODE or "loopback" in name.lower() or p.get("node.link-group"):
                    continue
                q = clients.get(p.get("client.id"), {}) | {k: v for k, v in p.items() if v}
                binary = str(q.get("application.process.binary") or "")
                app = str(q.get("application.name") or name)
                if (i, name) not in self.pids:
                    self.pids[i, name] = games.host_pid(int(q.get("application.process.id") or 0), binary)
                pid = self.pids[i, name]
                live = {x for x in self.game_pids if Path(f"/proc/{x}").exists()}
                self.game_pids = {x: self.game_pids[x] for x in live}
                cat = games.category(self.cfg, pid, binary, app, live)
            else:
                continue
            outs = sorted((x for x in ports.get(i, []) if x[1] == "output" and not x[2].get("port.monitor")), key=lambda x: int(x[2].get("port.id", 0)))
            if not outs:
                continue
            seen[i] = (name, cat)
            for n, side in enumerate(PORTS[cat] if cat != "mic" else (0,)):
                want.add((outs[min(n, len(outs) - 1)][0], mine[side][0]))
        mine_ids = {x[0] for x in mine}
        for out, inp in {l for l in links if l[1] in mine_ids} - want:
            subprocess.run(["pw-link", "-d", str(out), str(inp)], capture_output=True, timeout=5)
        for out, inp in want - links:
            subprocess.run(["pw-link", str(out), str(inp)], capture_output=True, timeout=5)
        for i, x in seen.items():
            if self.known.get(i) != x:
                log(f"Audio: {x[0]} -> {x[1]}")
        self.known = seen
        self.pids = {k: v for k, v in self.pids.items() if k[0] in seen}

    # ----- game detection -----
    def focus_changed(self, pid, title, cls):
        game = games.identify(self.cfg, pid, title, cls)
        if game and self.game_pids.get(pid) != game:
            log(f"Game: {game}")
            self.game_pids[pid] = game
            self.dirty.set()
        if not self.history or self.history[-1][1] != game:
            self.history.append((time.time(), game))

    def game_at(self, end, length, folder):
        """The game that was in front the longest during the clip."""
        start, spent = end - length, {}
        h = list(self.history)
        for i, (t, g) in enumerate(h):
            a, b = max(t, start), min(h[i + 1][0] if i + 1 < len(h) else end, end)
            if g and b > a:
                spent[g] = spent.get(g, 0) + b - a
        if spent and max(spent.values()) >= 2:
            return max(spent, key=spent.get), "window"
        if folder.lower() not in ("desktop", "unknown", "fthrclips", ""):
            return games.alias(self.cfg, folder) or games.tidy(folder), "fthr"
        return "Desktop", "none"

    # ----- saving -----
    def watch(self):
        def scan():
            for d in CLIPS.iterdir() if CLIPS.is_dir() else ():
                if d.is_dir() and d.name not in SKIP_DIRS and not d.name.startswith("."):
                    for f in d.iterdir():
                        if f.suffix.lower() in EXTS and not f.name.startswith("."):
                            yield f
        done = set(scan())
        while True:
            time.sleep(1)
            try:
                now = set(scan())
                for f in now - done:
                    if time.time() - f.stat().st_mtime < 60:
                        snap = self.ring.tail(SECONDS if self.ring.n else 0)
                        log(f"New clip: {f.name}")
                        self.jobs.append((f, snap, time.time(), time.time() - self.ring.last < 5))
                        self.wake.set()
                for f in done - now:             # clip deleted in FTHR -> drop its tracks as well
                    for ext in (".mka", ".json"):
                        (STEMS / (f.stem + ext)).unlink(missing_ok=True)
                done = now
            except OSError as e:
                log(f"Watching clips failed: {e}")

    def save_loop(self):
        while True:
            self.wake.wait()
            self.wake.clear()
            while self.jobs:
                job = self.jobs.popleft()
                try:
                    self.save(*job)
                except Exception as e:
                    log(f"Separate tracks for {job[0].name} not saved: {e!r}")

    def save(self, clip, snap, seen_at, live):
        last, t0 = None, time.time()              # FTHR still mixes the mic into the file after creating it
        while time.time() - t0 < 60:
            cur = (clip.stat().st_size, clip.stat().st_mtime_ns)
            if cur == last and time.time() - clip.stat().st_mtime > 3:
                break
            last = cur
            time.sleep(1)
        ref = decode(clip)
        game, how = self.game_at(seen_at, len(ref) / RATE + 2, clip.parent.name)
        meta = {"game": game, "game_source": how, "clip": clip.name, "duration": len(ref) / RATE, "tracks": []}
        STEMS.mkdir(parents=True, exist_ok=True)
        out = STEMS / (clip.stem + ".mka")
        if live and len(snap) > RATE:
            # Zeros in front cover a clip that began before the recorder did (e.g. right after login).
            snap = np.concatenate((np.zeros((len(ref), CH), np.int16), snap))
            off, score = find_offset(ref, snap.astype(np.float32).sum(axis=1) / 32768)
            meta |= {"score": round(score, 3)}
            if score >= .3:
                part = snap[off:off + len(ref)]
                part = np.pad(part, ((0, len(ref) - len(part)), (0, 0)))
                write_tracks(out, part)
                meta["tracks"] = [label for _, label in TRACKS]
            else:
                log(f"Could not line up the tracks (match {score:.2f}); the clip keeps its normal sound")
        write_json(STEMS / (clip.stem + ".json"), meta)
        log(f"Saved {clip.name}: {game} ({how}), match {meta.get('score')}, {len(meta['tracks'])} tracks")


def write_tracks(out, part):
    names = [k for k, _ in TRACKS]
    split = "".join(f"[0:a]pan=stereo|c0=c{PORTS[k][0]}|c1=c{PORTS[k][1]}[{k}];" for k in names).rstrip(";")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(RATE), "-ch_layout", f"{CH}C", "-i", "-", "-filter_complex", split]
    for n, (k, label) in enumerate(TRACKS):
        cmd += ["-map", f"[{k}]", f"-metadata:s:a:{n}", f"title={label}"]
    tmp = out.with_suffix(".tmp.mka")
    subprocess.run([*cmd, "-c:a", "flac", str(tmp)], input=part.tobytes(), check=True, timeout=120)
    tmp.replace(out)


def main():
    rec = Recorder()
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    rec.focus = Focus(bus, rec)
    js = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "clips-companion-kwin.js"
    js.write_text(KWIN_JS)

    def load_script(*_):
        try:
            # introspect=False: loadScript is overloaded and dbus-python would pick the wrong variant
            s = dbus.Interface(bus.get_object("org.kde.KWin", "/Scripting", introspect=False), "org.kde.kwin.Scripting")
            s.unloadScript("clips-companion")
            s.loadScript(str(js), "clips-companion", signature="ss")
            s.start()
            log("Watching the active window")
        except dbus.DBusException as e:
            log(f"KWin not available: {e.get_dbus_message()}")

    def owner(name, old, new):
        if new:
            GLib.timeout_add_seconds(3, lambda: load_script() and False)
    load_script()
    bus.add_signal_receiver(owner, "NameOwnerChanged", "org.freedesktop.DBus", arg0="org.kde.KWin")
    for f in (rec.capture, rec.monitor, rec.route_loop, rec.watch, rec.save_loop):
        threading.Thread(target=f, daemon=True).start()
    loop = GLib.MainLoop()

    def stop(*_):
        try:
            dbus.Interface(bus.get_object("org.kde.KWin", "/Scripting"), "org.kde.kwin.Scripting").unloadScript("clips-companion")
        except dbus.DBusException:
            pass
        if rec.proc:
            rec.proc.terminate()
        loop.quit()
    for s in (signal.SIGTERM, signal.SIGINT):
        GLibUnix.signal_add(GLib.PRIORITY_HIGH, s, stop)
    loop.run()
    sys.exit(0)


if __name__ == "__main__":
    main()
