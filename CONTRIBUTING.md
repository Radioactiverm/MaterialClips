# Contributing

Bug reports, ideas and pull requests are welcome. For anything bigger than a fix, open an issue first so we can agree on the approach.

## Running it

You need Node 24, Python 3.13 and `ffmpeg`. Build the interface once, then start the server:

```bash
cd web && npm ci && npm run build
```

```bash
cd server && pip install -r requirements.txt -r requirements-dev.txt
DATA_DIR=/tmp/clips/data VIDEOS_DIR=/tmp/clips/videos uvicorn app.main:app --port 8099
```

`npm run dev` in `web/` serves the interface with live reload and passes API calls on to port 8099.

## Before you open a pull request

```bash
cd web && npm run lint && npm run check && npm test
```

```bash
cd server && ruff check . && mypy app && pytest -n auto
```

After changing `install.sh`, run `shellcheck install.sh`. The same checks run for every pull request.

## Finding your way

[docs/overview.md](docs/overview.md) explains how the parts fit together. Three rules matter most:

- **One place decides who sees what.** Every list, count, thumbnail and video goes through `server/app/shares.py`. Don't check `public` anywhere else.
- **Never change an original.** Files in `videos/` are only read or moved to `.deleted/`. Everything else can be made from them again.
- **Colours come from `web/theme.mjs`.** Use its variables, never fixed values, so that light, dark and the colours people choose keep working. Run `bun theme.mjs` after a change. A new colour also needs a name in `web/src/look.js` and a place in `ROLES` in `server/app/settings.py`; a test fails until all three match.

## Making a release

Raise the version in `web/package.json` and `server/app/main.py`, add it to `CHANGELOG.md`, commit, and create the release on GitHub.

## Licence

By contributing you agree that your work is released under the GPL, version 3 or later, like the rest of Material Clips.
