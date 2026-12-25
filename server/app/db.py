import sqlite3
from contextlib import contextmanager

from .config import DATA

SCHEMA = """
CREATE TABLE IF NOT EXISTS clip(
  id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, legacy_id TEXT UNIQUE,
  title TEXT NOT NULL, game TEXT NOT NULL DEFAULT 'Uncategorized',
  path TEXT NOT NULL, sha256 TEXT, size INTEGER DEFAULT 0,
  recorded_at INTEGER NOT NULL, created_at INTEGER NOT NULL,
  duration REAL DEFAULT 0, width INTEGER DEFAULT 0, height INTEGER DEFAULT 0, fps REAL DEFAULT 0,
  public INTEGER NOT NULL DEFAULT 0, views INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'queued', error TEXT,
  trim_start REAL, trim_end REAL,
  version INTEGER NOT NULL DEFAULT 1,
  mix TEXT, share_status TEXT NOT NULL DEFAULT 'pending', share_w INTEGER, share_h INTEGER);
CREATE INDEX IF NOT EXISTS clip_recorded ON clip(recorded_at);
CREATE INDEX IF NOT EXISTS clip_sha ON clip(sha256);
CREATE TABLE IF NOT EXISTS track(
  clip_id INTEGER NOT NULL REFERENCES clip(id) ON DELETE CASCADE,
  idx INTEGER NOT NULL, stream INTEGER NOT NULL, label TEXT NOT NULL, kind TEXT NOT NULL,
  is_mix INTEGER NOT NULL DEFAULT 0, silent INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(clip_id, idx));
CREATE TABLE IF NOT EXISTS tag(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS clip_tag(
  clip_id INTEGER NOT NULL REFERENCES clip(id) ON DELETE CASCADE,
  tag_id INTEGER NOT NULL REFERENCES tag(id) ON DELETE CASCADE, PRIMARY KEY(clip_id, tag_id));
CREATE TABLE IF NOT EXISTS album(
  id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT UNIQUE NOT NULL COLLATE NOCASE, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS album_clip(
  album_id INTEGER NOT NULL REFERENCES album(id) ON DELETE CASCADE,
  clip_id INTEGER NOT NULL REFERENCES clip(id) ON DELETE CASCADE, PRIMARY KEY(album_id, clip_id));
-- A share opens one category to whoever has its link. key: game or tag name, or album code.
CREATE TABLE IF NOT EXISTS share(
  token TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('game','tag','album')), key TEXT NOT NULL,
  created_at INTEGER NOT NULL, UNIQUE(kind, key));
CREATE TABLE IF NOT EXISTS upload(
  id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, size INTEGER NOT NULL, chunk_size INTEGER NOT NULL,
  meta TEXT NOT NULL, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS session(token TEXT PRIMARY KEY, expires INTEGER NOT NULL);
-- There is one admin. The CHECK makes a second one impossible, whatever the code above it does.
CREATE TABLE IF NOT EXISTS admin(
  id INTEGER PRIMARY KEY CHECK(id = 1), username TEXT NOT NULL, password_hash TEXT NOT NULL,
  created_at INTEGER NOT NULL, changed_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS setting(key TEXT PRIMARY KEY, value TEXT NOT NULL);
-- Hash of the token the PC recorder uploads with. It opens the upload endpoints and nothing else.
CREATE TABLE IF NOT EXISTS upload_token(id INTEGER PRIMARY KEY CHECK(id = 1), hash TEXT NOT NULL, created_at INTEGER NOT NULL);
"""


def connect():
    c = sqlite3.connect(DATA / "clips.db", timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA synchronous=NORMAL")
    return c


@contextmanager
def tx():
    c = connect()
    try:
        with c:
            yield c
    finally:
        c.close()


with tx() as _c:
    _c.execute("PRAGMA journal_mode=WAL")
    _c.executescript(SCHEMA)
    _have = {r[1] for r in _c.execute("PRAGMA table_info(clip)")}
    if "full_dur" not in _have:
        # full_dur: length of the whole recording (duration is what is left after trimming).
        # Empty for older trimmed clips until media.widen() has rebuilt their full-length files.
        _c.execute("ALTER TABLE clip ADD COLUMN full_dur REAL")
        _c.execute("UPDATE clip SET full_dur=duration WHERE status='ready' AND trim_start IS NULL AND trim_end IS NULL")
    if "thumb_at" not in _have:
        _c.execute("ALTER TABLE clip ADD COLUMN thumb_at REAL")
