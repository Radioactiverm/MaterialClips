---
title: "Radioactiverm's clips: overview"
date: 2026-12-25
updated: 2026-12-25
status: active
type: overview
tags:
  - project
  - web
  - code
  - project/clips
---

# Radioactiverm's clips: overview

↑ [[clips.radioactiverm.net/clips.radioactiverm.net - Index|Project index]] · Related: [[Shared/Cloudflare|Cloudflare]], [[Shared/Homelab (Proxmox)|Homelab]], [[Shared/Material Design 3|Material Design 3]]

## Parts

| Folder | What it is |
| :--- | :--- |
| `server/app/` | FastAPI app: API, pages with link previews, media, ffmpeg jobs |
| `web/` | Svelte 5 interface, built into the image |
| `client/` | Recorder and upload bridge for the gaming PC |

## Server modules

- `main.py`: routes, security headers, the rule that every page leads to `/setup` until there is an admin
- `account.py`: setup, signing in, the Settings API
- `auth.py`: password hashing, sessions, rate limits, the upload token
- `settings.py`: settings in the database; the environment only gives starting values
- `shares.py`: **the one place that decides who sees what**. Every list, count and thumbnail goes through it
- `media.py`: thumbnails, hover previews, audio tracks and the shared version, in background threads

## Accounts and sessions

- One admin. The table allows a single row, so two setups at the same moment can't both win.
- Passwords are stored as Argon2id. A session is a random token in an `HttpOnly`, `SameSite=Lax` cookie, `Secure` over HTTPS; the database only holds its keyed hash.
- The key is `SESSION_SECRET`, or `data/session.key`, made on the first start.
- Eight wrong passwords from one address in 15 minutes block it for a while; there is a limit across all addresses too.
- Changing the password signs out every other device.
- Requests that change something must come from the site itself (`Sec-Fetch-Site`, `Origin`).

## Who sees what

- Public clips: everyone. Private clips: only the admin, plus anyone with the clip's own link.
- Sharing a game, tag or album makes a link (`/s/…`). Whoever opens it sees every clip in it, including ones added later, until "Stop sharing".
- The full recording, the separate tracks and the trim times only go to the admin.

## Editing

- Nothing is cut for good. `videos/` keeps the original, and `data/media/<code>/video.mp4` with `track_N.m4a` holds the full recording, so a trim can be widened later.
- `share.mp4` is what everyone sees. `cut_*` is the trimmed picture, `small_*` and `video_share.mp4` a smaller copy when the file would be over the limit in Settings.
- `preview.mp4` is the silent few seconds behind the hover. It is always taken from inside the trim.

## Look

Colours come from `web/theme.mjs`, which turns an accent into light and dark Material tones. The default is the site's own radioactive green, `#61e054`; Settings offers violet, teal and amber as well. The near-black surfaces, round controls and pill chips follow kdejebus.cz. Every game and tag gets its own hue.
