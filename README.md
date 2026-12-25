<div align="center">

<img src="assets/material-clips.svg" width="112" alt="">

# Material Clips, hosted by you

Your own site for game clips: watch, trim and share them with one link.

[![Built with Svelte 5](https://img.shields.io/badge/built_with-Svelte_5-ff3e00?logo=svelte)](https://svelte.dev)
[![Runs in Docker](https://img.shields.io/badge/runs_in-Docker-2496ed?logo=docker&logoColor=white)](#install)
[![Licence: GPL-3.0-or-later](https://img.shields.io/badge/licence-GPL--3.0--or--later-2f8f2a)](LICENSE)

<img src="docs/screenshots/home.png" alt="The clips, grouped by date, with games and tags on the left">

</div>

Material Clips runs on your own server and keeps the originals untouched. You decide which clips everyone can find and which only open with their link. On a Linux gaming PC, an optional recorder keeps the game, your microphone and Discord on separate tracks, so you can still turn one of them down after the match.

## What it does

- **Browse.** Clips grouped by date, with search, games, tags and albums. Rest the pointer on one and it plays a few silent seconds.
- **Watch.** A fast player with speed, repeat, picture in picture and keyboard shortcuts, on the computer and the phone.
- **Share.** Copy a link in one click, or from any second of the clip. Links show a playable video in Discord and other chat apps. Share a whole game, tag or album with one link, and stop sharing it any time.
- **Edit.** Trim, choose the thumbnail, and set the volume of each sound track. Edits never touch the original, so they can always be undone.
- **Private by default.** New clips are private until you say otherwise. There are no statistics and nothing to sign up for.
- **Make it yours.** Use your own logo or none, pick any accent, and change every single colour for the dark and the light theme. The page shows each change before you save it.

<table>
<tr>
<td><img src="docs/screenshots/editor.png" alt="Trimming a clip and setting the volume of each track"></td>
<td><img src="docs/screenshots/player.png" alt="Watching a clip in light mode"></td>
</tr>
<tr>
<td><img src="docs/screenshots/look.png" alt="Choosing a logo, an accent and single colours in Settings"></td>
<td><img src="docs/screenshots/custom.png" alt="The same site with another name, logo and colours"></td>
</tr>
</table>

## Install

You need a Linux server with [Docker](https://docs.docker.com/engine/install/) and its Compose plugin.

```bash
git clone https://github.com/Radioactiverm/MaterialClips.git
cd MaterialClips
./install.sh
```

It asks for a port and a folder, builds the image, starts the site and prints the address where you create your admin account. To install without questions:

```bash
./install.sh --yes --port 8080 --data /srv/clips --public-url https://clips.example.com
```

| Option | Meaning | Default |
| --- | --- | --- |
| `-p`, `--port` | Port on this machine | `8080` |
| `-d`, `--data` | Folder for videos, database and settings | `./storage` |
| `-b`, `--bind` | Address to listen on. Use `127.0.0.1` when a reverse proxy runs on the same machine | `0.0.0.0` |
| `-u`, `--public-url` | Address visitors use | the one you open during setup |
| `-y`, `--yes` | Ask nothing | |
| `--no-start` | Only write `.env` and create the folders | |

The random secrets go into `.env`, which only you can read. [`.env.example`](.env.example) explains every option.

**To update,** run `git pull` and then `./install.sh` again. It keeps your secrets, clips and settings.

### The first start

1. Open the address the installer printed. It ends in `/setup#` and your setup code, which keeps strangers from claiming a site that is already on the internet.
2. Choose a username and a password of at least 12 characters.

The setup page then closes for good. Everything else is in **Settings**: username and password, name, tagline, logo, colours, default visibility, size limits, and the token for the recorder.

### Behind a reverse proxy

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
- **Proxy on the same machine:** install with `--bind 127.0.0.1`, so nobody can go around it.

> [!NOTE]
> These headers are believed from every private network address, so someone on your own network who opens the port directly could fake theirs. Set `FORWARDED_ALLOW_IPS` in `.env` to your proxy's address to rule that out.

## Using it

Drop a video anywhere on the page to upload it. In the player:

| Keys | |
| --- | --- |
| `Space` or `K` | Play or pause |
| `←` `→`, `J` `L` | Skip 5 or 10 seconds |
| `,` `.` | One frame back or forward |
| `F` `P` `R` `M` | Full screen, picture in picture, repeat, mute |
| `C` | Copy the link |
| `?` | Every shortcut |

`/` jumps to the search.

### Recording on a gaming PC

`client/` is for Linux with PipeWire. `recorder.py` records the sound tracks, and `bridge.py` uploads clips you export in FTHR. Make a token in Settings and save it as `~/.config/clips-companion/token`, and put your site's address into `config.json` beside it: `{"server": "https://clips.example.com"}`. The token can only add clips, not see, change or delete them. To upload one file by hand:

```bash
python3 client/bridge.py clip.mp4
```

## Questions

**The colours I chose make the site unreadable.** Settings warns you about that while you choose. If it still happened, this brings the standard colours back:

```bash
docker compose exec clips python -c "from app import settings; settings.save({'accent': 'green', 'colors': {'dark': {}, 'light': {}}})" && docker compose restart clips
```

**I forgot my password.** This sets a new one and signs out every device:

```bash
docker compose exec clips python -m app.reset_password
```

**Where are my files?** In the folder you chose. `videos/` has the originals, sorted by game. `data/` has the database, settings and everything made from the originals. Back up both together.

**Can I get a deleted clip back?** Its original moves to `videos/.deleted/`. Upload it again, or empty that folder by hand to free the space.

**Who can open a private clip?** You, and anyone who has its link. It is never listed for others, unless you share a game, tag or album it is in.

**Where do the game banners come from?** From [SteamGridDB](https://www.steamgriddb.com), when you put a free key into `.env`. Or put your own `hero.webp`, `logo.webp` and `icon.webp` into `data/art/<game>/`.

**Does it send anything anywhere?** Only names of games to SteamGridDB, and only with that key.

**I have a version from before 1.0.** Its folder with `data/` and `videos/` keeps working. Run `docker compose down` there, back up `data/`, copy `UPLOAD_TOKEN` and `SGDBAPIKEY` into a new `.env` here, and run `./install.sh --data` with the path of the old folder. Links, albums and shares stay the same.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), and [docs/overview.md](docs/overview.md) for how it works inside.

## Licence

[GPL-3.0-or-later](LICENSE). The icons are [Material Design Icons](https://pictogrammers.com/library/mdi/) (Apache-2.0) and the typeface is [Roboto Flex](https://github.com/googlefonts/roboto-flex) (OFL-1.1).
