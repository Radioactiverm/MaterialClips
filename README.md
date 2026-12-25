---
title: "Radioactiverm's clips"
date: 2026-12-24
updated: 2026-12-25
status: active
type: readme
tags:
  - project
  - web
  - code
  - project/clips
---

# Radioactiverm's clips

A self-hosted site for game clips: browse, watch, trim, and share with one link. FastAPI, SQLite and ffmpeg on the server, Svelte 5 in the browser, and an optional recorder for the gaming PC that keeps game, microphone and Discord sound on separate tracks.

## Install

You need Docker with the Compose plugin.

```bash
./install.sh
```

It asks for a port and a folder, writes `.env` with random secrets, builds the image, starts the site and prints the address where you create your admin account. Without questions:

```bash
./install.sh --yes --port 8080 --data /srv/clips --public-url https://clips.example.com
```

| Option | Meaning | Default |
| :--- | :--- | :--- |
| `-p`, `--port` | Port on this machine | `8080` |
| `-d`, `--data` | Folder for videos, database and settings | `./storage` |
| `-b`, `--bind` | Address to listen on. `127.0.0.1` when a reverse proxy runs on the same machine | `0.0.0.0` |
| `-u`, `--public-url` | Address visitors use | the one you open during setup |
| `-y`, `--yes` | Ask nothing | |
| `--no-start` | Only write `.env` and create the folders | |

Run it again after every update. It keeps your secrets, clips and settings. Every option in `.env` is explained in [`.env.example`](.env.example).

## First run

1. Open the address the installer printed. It ends in `/setup#` and your setup code. Until there is an admin account, every page leads to `/setup`.
2. Choose a username and a password of at least 12 characters.
3. That's it. The setup page is closed for good: it leads to the clips, and the server refuses a second account.

The setup code keeps strangers from claiming a site that is already reachable from the internet. It is `SETUP_CODE` in `.env`, and has no use afterwards.

In **Settings** you change the username and password (both need the current password), the site name, tagline, colour and address, whether new clips are public, the size limits, and the PC recorder's token. It is all in the database, so it survives restarts and rebuilds.

Forgot the password? This sets a new one and signs out every device:

```bash
docker compose exec clips python -m app.reset_password
```

## Behind a reverse proxy

Use HTTPS on the internet. The login cookie is only marked `Secure` when the proxy says the visitor came over HTTPS, so pass these headers on:

```nginx
server {
  server_name clips.example.com;
  client_max_body_size 32m;            # uploads arrive in 25 MB pieces at most
  location / {
    proxy_pass http://127.0.0.1:8080;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_request_buffering off;
  }
}
```

- **Caddy:** `reverse_proxy 127.0.0.1:8080` is enough.
- **Cloudflare Tunnel:** point it at `http://<server>:8080`. The headers are already there.
- **Same machine:** install with `--bind 127.0.0.1`, so nobody can go around the proxy.
- `X-Forwarded-*` is believed only from private networks. Anything on your LAN that reaches the port directly could therefore fake its address; set `FORWARDED_ALLOW_IPS` in `.env` to your proxy's address to rule that out.

## Coming from the older version

The folder that held `compose.yaml`, `data/` and `videos/` keeps working as it is. Nothing has to be moved, and clip links, albums and shares stay the same.

1. In the old folder: `docker compose down`, then back up `data/`.
2. Copy `UPLOAD_TOKEN` and `SGDBAPIKEY` from the old `.env` to a new `.env` next to `install.sh`.
3. `./install.sh --data /path/to/the/old/folder`
4. Open the setup link and create the account. `ADMIN_USERNAME` and `ADMIN_PASSWORD` from the old `.env` are no longer read.

## Data

- `videos/<Game>/`: the originals, never modified. Deleted clips move to `videos/.deleted/`; empty it by hand.
- `data/`: database, settings, session key, thumbnails and the versions people watch. Back up `data/` and `videos/` together.
- `data/art/<game>/`: `hero.webp`, `logo.webp`, `icon.webp`. Replace a file to use your own picture. Missing ones come from SteamGridDB when `SGDBAPIKEY` is set.

## PC recorder

`client/` runs on the gaming PC: `recorder.py` records the sound tracks, `bridge.py` uploads finished exports. Make a token in Settings and save it as `~/.config/clips-companion/token`. The token can only add clips, not see, change or delete them. Upload a file by hand with `bridge.py file.mp4`.

## Development

```bash
cd web && npm ci && npm run build
```

```bash
cd server && pip install -r requirements.txt -r requirements-dev.txt && DATA_DIR=/tmp/clips/data VIDEOS_DIR=/tmp/clips/videos uvicorn app.main:app --port 8099
```

`npm run dev` in `web/` then serves the interface with live reload. Checks: `npm run lint`, `npm run check` and `npm test` in `web/`; `ruff check .`, `mypy app` and `pytest -n 4` in `server/` (the tests need ffmpeg). After changing colours in `web/theme.mjs`, run `bun theme.mjs`.

How it works inside: [docs/overview.md](docs/overview.md)
