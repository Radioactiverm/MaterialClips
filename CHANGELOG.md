# Changelog

## Unreleased

- Your own logo, or none, next to the site's name and on the browser tab
- Any colour as the accent, with matching shades for the dark and the light theme
- Every colour can be changed on its own, with a preview on the page and a warning when text gets hard to read
- Games and tags can use the site's colours instead of their own

## 1.0.0 (2026-12-25)

First version under the name Material Clips.

- Admin account made in the browser on the first start, and a setup page that closes for good afterwards
- Settings: account, name, tagline, colour, default visibility, size limits and the recorder's token
- New interface: clips grouped by date, previews on hover, navigation for phones, green, violet, teal and amber accents
- New player: speed, repeat, picture in picture, frame steps and keyboard shortcuts
- `install.sh`, a small multi-stage image that runs without root rights, and a health check
- Passwords stored with Argon2id, limited login attempts, and a command that resets a forgotten password
- The recorder's token can only add clips
- `ADMIN_USERNAME` and `ADMIN_PASSWORD` in `.env` are no longer used
