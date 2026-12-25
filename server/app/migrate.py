"""One-off import from Fireshare. Reads its database read-only and hard-links the videos; changes nothing there.
Safe to run again: clips that were already imported are skipped."""
import hashlib
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from .db import tx
from .fthr_names import recorded_at
from .main import add_clip
from .names import clean_text

AUTO = re.compile(r"_clip_from_|_export_|_share_|_discord_\d|^Replay[ -]\d{4}|^[0-9a-f]{20,}$", re.I)


def sha(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        while b := f.read(4 << 20):
            h.update(b)
    return h.hexdigest()


def utc(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()) if s else 0


def game_for(name, folder):
    s = f"{folder}/{name}"
    for rx, g in ((r"Counter-Strike", "Counter-Strike 2"), (r"PEAK", "PEAK"), (r"Minecraft", "Minecraft"), (r"Fortnite", "Fortnite"), (r"/desktop_clip", "Desktop")):
        if re.search(rx, s, re.I):
            return g
    return "Uncategorized"


def main(root):
    root = Path(root)
    c = sqlite3.connect(f"file:{root}/data/db.sqlite?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    games = {r[0]: r[1] for r in c.execute("SELECT l.video_id,g.name FROM video_game_link l JOIN game_metadata g ON g.id=l.game_id")}
    tags: dict[str, list[str]] = {}
    views = dict(c.execute("SELECT video_id,count(*) FROM video_view GROUP BY 1").fetchall())
    for v, t in c.execute("SELECT l.video_id,t.name FROM video_tag_link l JOIN custom_tag t ON t.id=l.tag_id"):
        tags.setdefault(v, []).append(t)
    with tx() as n:
        have = {r[0] for r in n.execute("SELECT legacy_id FROM clip WHERE legacy_id IS NOT NULL")}
        shas = {r[0] for r in n.execute("SELECT sha256 FROM clip")}
    known, stats = set(), dict(imported=0, already=0, extra=0, duplicate_files=0)
    info = {r["video_id"]: r for r in c.execute("SELECT * FROM video_info ORDER BY id DESC")}
    for r in c.execute("SELECT * FROM video ORDER BY id"):
        # Fireshare ids only cover the first 16 MB, so two different videos can share one.
        # The second one is left to the file scan below, which compares the full content.
        if r["video_id"] in have:
            stats["already"] += 1
            continue
        known.add(r["path"])
        have.add(r["video_id"])
        i = info[r["video_id"]]
        p = root / "videos" / r["path"]
        g = games.get(r["video_id"]) or game_for(p.name, r["path"].split("/")[0])
        g = "Uncategorized" if g == "Unknown" else g
        title = clean_text(i["title"])
        h = sha(p)
        add_clip(p, h, dict(filename=p.name, legacy_id=r["video_id"], game=g, title="" if not title or AUTO.search(title) else title,
                            recorded_at=recorded_at(p.name, utc(r["created_at"])), created_at=utc(r["created_at"]), public=not i["private"],
                            views=views.get(r["video_id"], 0), tags=tags.get(r["video_id"], []), trim_start=i["start_time"], trim_end=i["end_time"]), link=True)
        shas.add(h)
        stats["imported"] += 1
    for p in sorted((root / "videos").rglob("*.mp4")):
        rel = str(p.relative_to(root / "videos"))
        if rel in known or rel.startswith("."):
            continue
        h = sha(p)
        if h in shas:
            stats["duplicate_files"] += 1
            print("same content as an imported clip:", rel)
            continue
        m = int(p.stat().st_mtime)
        add_clip(p, h, dict(filename=p.name, game=game_for(p.name, rel.split("/")[0]), recorded_at=recorded_at(p.name, m), created_at=m), link=True)
        shas.add(h)
        stats["extra"] += 1
        print("was missing from Fireshare's database:", rel)
    print(stats)


main(sys.argv[1])
