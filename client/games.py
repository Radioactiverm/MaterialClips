"""Turn a window / process into a readable game name."""
import os
import re
from pathlib import Path

from common import HOME, log

TOOLS = re.compile(r"^(Proton|Steam Linux Runtime|Steamworks Common)", re.I)


def environ(pid):
    try:
        raw = Path(f"/proc/{pid}/environ").read_bytes()
    except OSError:
        return {}
    keep = ("SteamAppId", "SteamGameId", "HEROIC_APP_NAME", "LUTRIS_GAME_UUID", "GAMEID", "INST_NAME")
    return {k: v for k, _, v in (e.partition("=") for e in raw.decode("utf-8", "replace").split("\0")) if k in keep}


def comm(pid):
    try:
        return Path(f"/proc/{pid}/comm").read_text().strip()
    except OSError:
        return ""


def cmdline(pid):
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().decode("utf-8", "replace").replace("\0", " ")
    except OSError:
        return ""


def steam_dirs():
    out = []
    for root in (HOME / ".local/share/Steam", HOME / ".steam/steam", HOME / ".var/app/com.valvesoftware.Steam/.local/share/Steam"):
        vdf = root / "steamapps/libraryfolders.vdf"
        try:
            out += [Path(p) / "steamapps" for p in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text())]
        except OSError:
            pass
    return list(dict.fromkeys(out))


def steam_name(appid):
    if not str(appid).isdigit():
        return None
    for d in steam_dirs():
        try:
            m = re.search(r'"name"\s+"([^"]+)"', (d / f"appmanifest_{appid}.acf").read_text())
        except OSError:
            continue
        if m and not TOOLS.match(m[1]):
            return m[1].strip()
    return None


def alias(cfg, *texts):
    for rx, name in cfg["game_aliases"]:
        for t in filter(None, texts):
            try:
                if m := re.search(rx, t, re.I):
                    return m.expand(name)
            except re.error as e:
                log(f"Bad game alias {rx!r}: {e}")
                break
    return None


def tidy(title):
    t = re.sub(r"[™®©]", "", title)
    t = re.sub(r"\s*[-–|(]\s*(Vulkan|DirectX|DX1[12]|OpenGL|64-bit|32-bit|FPS|v?\d+\.\d).*$", "", t, flags=re.I)
    t = re.sub(r"\.exe$", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip()


def identify(cfg, pid, title="", cls=""):
    """-> game name, or None when this window is not a game."""
    name = comm(pid) if pid else ""
    if name.lower() in cfg["not_games"] or cls.lower() in cfg["not_games"]:
        return None
    env = environ(pid) if pid else {}
    appid = env.get("SteamAppId") or env.get("SteamGameId") or ""
    if m := re.match(r"steam_app_(\d+)$", cls):
        appid = m[1]
    if appid not in ("", "0") and (n := steam_name(appid)):
        return n
    in_browser = name.lower() in cfg["browser"] or cls.lower() in cfg["browser"]
    if in_browser:      # cloud gaming only; a video titled "Minecraft" is not a game
        return alias(cfg, title) if re.search(r"GeForce NOW|Xbox Cloud|Boosteroid|Amazon Luna", title + cls, re.I) else None
    if name.lower() in cfg["discord"]:
        return None
    cmd = cmdline(pid) if pid else ""
    java = name.startswith("java") or "/java " in cmd[:300]
    if java and re.search(r"net\.minecraft|minecraft|fabricmc|neoforge|org\.prismlauncher", cmd, re.I):
        return "Minecraft"
    if n := alias(cfg, title if (java or appid or name.lower().endswith(".exe") or cls.lower().endswith(".exe") or cls.lower().startswith("minecraft")) else "", name):
        return n
    wine = name.lower().endswith(".exe") or cls.lower().endswith(".exe") or "wine" in name.lower()
    if appid not in ("", "0") or wine or env.get("HEROIC_APP_NAME") or env.get("LUTRIS_GAME_UUID") or "/steamapps/common/" in cmd:
        if m := re.search(r"/steamapps/common/([^/]+)/", cmd):
            return tidy(title) or m[1]
        return tidy(title) or None
    return None


def host_pid(pid, binary):
    """Flatpak apps report the process id from inside their sandbox; find the real one."""
    if not pid or not binary or comm(pid)[:15].lower() == binary[:15].lower():
        return pid
    for d in Path("/proc").iterdir():
        if d.name.isdigit() and comm(d.name)[:15] == binary[:15]:
            try:
                ns = re.search(r"^NSpid:\s+(.+)$", (d / "status").read_text(), re.M)
            except OSError:
                continue
            if ns and len(ids := ns[1].split()) > 1 and int(ids[-1]) == pid:
                return int(d.name)
    return pid


def ancestors(pid, depth=6):
    for _ in range(depth):
        yield pid
        try:
            pid = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return
        if pid <= 1:
            return


def category(cfg, pid, binary, app, game_pids):
    """Which track an audio stream belongs to."""
    names = {n.lower().removesuffix(".bin") for n in (binary, app, comm(pid) if pid else "") if n}
    if names & set(cfg["discord"]):
        return "discord"
    if names & set(cfg["browser"]):
        return "browser"
    if names & set(cfg["not_games"]):
        return "other"
    if pid and (set(ancestors(pid)) & game_pids or identify(cfg, pid, app or "")):
        return "game"
    return "other"
