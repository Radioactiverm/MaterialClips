"""Shared paths and helpers for the clip recorder and upload bridge."""
import json
import os
import re
import time
import unicodedata
from pathlib import Path

HOME = Path.home()
CLIPS = Path(os.environ.get("FTHR_CLIPS_DIR", HOME / "FTHR_Clips"))
CONFIG = Path(os.environ.get("CLIPS_CONFIG", HOME / ".config/clips-companion"))
STATE = Path(os.environ.get("CLIPS_STATE", HOME / ".local/state/clips-companion"))
STEMS = Path(os.environ.get("CLIPS_STEMS", HOME / ".local/share/clips-companion/tracks"))
EXPORT_DIRS = ("Exported", "Shared")
SKIP_DIRS = {*EXPORT_DIRS, "Recordings", "Screenshots"}
EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}
RATE = 48000
TRACKS = [("game", "Game"), ("mic", "Microphone"), ("discord", "Discord"), ("browser", "Browser"), ("other", "Other / System")]

DEFAULTS = {
    "server": "https://clips.radioactiverm.net",
    "chunk_mb": 20,
    # Window title / process pattern -> clean game name. First match wins. Edit freely.
    "game_aliases": [
        [r"^Minecraft\*? ?[\d.]*|Minecraft\*? \d", "Minecraft"],
        [r"\bFortnite\b", "Fortnite"],
        [r"^(.+?) on GeForce NOW", r"\1"],
        [r"^cs2(\.exe)?$", "Counter-Strike 2"],
    ],
    # Process names (lower case) that decide the audio track.
    "discord": ["discord", "discordcanary", "discordptb", "vesktop", "legcord", "webcord", "equibop", "dorion"],
    "browser": ["chromium", "chrome", "google-chrome", "firefox", "brave", "vivaldi-bin", "opera", "librewolf", "zen", "zen-bin", "msedge", "helium", "floorp"],
    # Never treated as games, even if a window looks like one.
    "not_games": ["fthrclips", "steam", "steamwebhelper", "obs", "plasmashell", "kwin_wayland", "lutris", "heroic", "prismlauncher"],
}


def config():
    """Defaults, overridden by ~/.config/clips-companion/config.json. An unreadable file never stops capture."""
    try:
        return DEFAULTS | json.loads((CONFIG / "config.json").read_text())
    except FileNotFoundError:
        return dict(DEFAULTS)
    except (OSError, ValueError) as e:
        log(f"config.json ignored: {e}")
        return dict(DEFAULTS)


def log(m):
    print(m, flush=True)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False))
    tmp.replace(path)


MONTHS = {m: i for i, ms in enumerate(("led jan", "úno uno feb", "bře bre mar", "dub apr", "kvě kve may", "čvn cvn cer čer jun", "čvc cvc jul",
                                       "srp aug", "zář zar sep", "říj rij oct", "lis nov", "pro dec"), 1) for m in ms.split()}


def recorded_at(name, fallback):
    """Recording time from fthr's name ('..._clip_from_24pro2026_01-21-16...'); month names are localised."""
    name = unicodedata.normalize("NFC", name)
    m = re.search(r"_from_(\d{1,2})([^\W\d_]{3})(\d{4})_(\d\d)-(\d\d)-(\d\d)", name)
    if m and m[2].lower() in MONTHS:
        parts: tuple[int, ...] = int(m[3]), MONTHS[m[2].lower()], int(m[1]), int(m[4]), int(m[5]), int(m[6])
    elif m := re.search(r"(\d{4})-(\d\d)-(\d\d)[ _-](\d\d)-(\d\d)-(\d\d)", name):
        parts = tuple(map(int, m.groups()))
    else:
        return int(fallback)
    try:
        return int(time.mktime((*parts, 0, 0, -1)))      # type: ignore[arg-type]
    except (ValueError, OverflowError):
        return int(fallback)
