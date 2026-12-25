"""Readable, filesystem-safe names."""
import re
import time
import unicodedata

_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]+')


def clean_text(s, limit=120):
    s = unicodedata.normalize("NFC", str(s or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) not in ("Cc", "Cf", "Cs", "Co"))
    return re.sub(r"\s+", " ", s).strip()[:limit].strip()


def file_part(s, fallback="Uncategorized"):
    s = _BAD.sub(" ", clean_text(s, 80)).strip(" .")
    return re.sub(r"\s+", "_", s) or fallback


def folder_name(game):
    return _BAD.sub(" ", clean_text(game, 80)).strip(" .") or "Uncategorized"


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60]


def clip_filename(game, local_stamp, ext=".mp4"):
    return f"{file_part(game)}_{local_stamp}{ext}"


def stamp(ts):
    return time.strftime("%Y-%m-%d_%H-%M-%S", time.localtime(ts))
