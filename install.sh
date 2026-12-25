#!/bin/sh
# Installs or updates Radioactiverm's clips with Docker. Run ./install.sh --help for the options.
set -eu
umask 077

say() { printf '%s\n' "$*"; }
fail() { printf 'Error: %s\n' "$*" >&2; exit 1; }
help() {
  cat <<'EOF'
Usage: ./install.sh [options]

Asks for a port and a folder, writes .env with random secrets, builds the image and starts the site.
Run it again at any time to update or to change the port: secrets and clips are kept.

  -p, --port PORT         port on this machine (default 8080)
  -d, --data PATH         folder for videos, database and settings (default ./storage)
  -b, --bind ADDRESS      address to listen on (default 0.0.0.0; 127.0.0.1 for a proxy on this machine)
  -u, --public-url URL    address visitors use, e.g. https://clips.example.com
  -y, --yes               don't ask anything, use the options and defaults
      --no-start          only write .env and create the folders
  -h, --help              show this help
EOF
}

port='' path='' bind='' url='' ask=1 start=1
need() { [ "$1" -ge 2 ] || fail "$2 needs a value. See ./install.sh --help"; }
while [ $# -gt 0 ]; do
  case $1 in
    -p|--port) need $# "$1"; port=$2; shift 2 ;;
    -d|--data) need $# "$1"; path=$2; shift 2 ;;
    -b|--bind) need $# "$1"; bind=$2; shift 2 ;;
    -u|--public-url) need $# "$1"; url=$2; shift 2 ;;
    --port=*) port=${1#*=}; shift ;;
    --data=*) path=${1#*=}; shift ;;
    --bind=*) bind=${1#*=}; shift ;;
    --public-url=*) url=${1#*=}; shift ;;
    -y|--yes|--non-interactive) ask=0; shift ;;
    --no-start) start=0; shift ;;
    -h|--help) help; exit 0 ;;
    *) fail "Unknown option: $1. See ./install.sh --help" ;;
  esac
done
[ -t 0 ] || ask=0
from=$(pwd)
cd "$(dirname "$0")"

# Docker
command -v docker >/dev/null 2>&1 || fail "Docker is not installed. Get it at https://docs.docker.com/engine/install/ and run this again."
docker compose version >/dev/null 2>&1 || fail "The Docker Compose plugin is missing. Get it at https://docs.docker.com/compose/install/linux/ and run this again."
info=$(docker info --format '{{.SecurityOptions}}' 2>/dev/null) || fail "Docker doesn't answer. Start it (sudo systemctl start docker), or add yourself to the docker group, and run this again."

# .env: read a value, write a value (quoted, so spaces and \$ are safe)
get() { [ -f .env ] || return 0; sed -n "s/^$1=//p" .env | tail -n 1 | sed "s/^'\(.*\)'\$/\1/; s/^\"\(.*\)\"\$/\1/"; }
put() {
  case $2 in *"'"*|*"
"*) fail "$1 can't contain a quote or a line break." ;; esac
  touch .env
  K=$1 V=$2 awk 'BEGIN { k = ENVIRON["K"]; line = k "=\047" ENVIRON["V"] "\047" }
    index($0, k "=") == 1 { if (!done) print line; done = 1; next } { print }
    END { if (!done) print line }' .env > .env.new
  chmod 600 .env.new
  mv .env.new .env
}
secret() { od -An -N "$1" -tx1 /dev/urandom | tr -d ' \n'; }

# Questions. An option wins, then what .env already says, then the default.
question() {
  [ "$ask" = 1 ] || { answer=$2; return 0; }
  printf '%s [%s]: ' "$1" "$2" >&2
  read -r answer || answer=''
  [ -n "$answer" ] || answer=$2
}
good_port() { case $1 in ''|*[!0-9]*|??????*) return 1 ;; esac; [ "$1" -ge 1 ] && [ "$1" -le 65535 ]; }
used() {
  if command -v ss >/dev/null 2>&1; then ss -ltn
  elif command -v netstat >/dev/null 2>&1; then netstat -an | grep LISTEN
  else return 1; fi 2>/dev/null | awk '{ print $4 }' | grep -q "[:.]$1\$"
}
old=$(get PORT)
running=$(docker compose ps -q clips 2>/dev/null || true)
free() { ! used "$1" || { [ -n "$running" ] && [ "$1" = "$old" ]; }; }

if [ -z "$port" ]; then
  while :; do
    question "Port for the site" "${old:-8080}"; port=$answer
    if ! good_port "$port"; then why="$port is not a port. Use a number from 1 to 65535."
    elif ! free "$port"; then why="Port $port is already in use."
    else break; fi
    [ "$ask" = 1 ] || fail "$why Choose another one with --port."
    say "$why"
  done
fi
good_port "$port" || fail "$port is not a port. Use a number from 1 to 65535."
free "$port" || fail "Port $port is already in use. Choose another one with --port."

if [ -z "$path" ]; then
  now=$(get STORAGE_PATH)
  question "Folder for videos, database and settings" "${now:-$(pwd)/storage}"; path=$answer
  from=$(pwd)
fi
# shellcheck disable=SC2088  # a "~" typed at the question is not expanded by the shell
case $path in "~") path=$HOME ;; "~/"*) path=$HOME/${path#"~/"} ;; esac
case $path in /*) ;; *) path=$from/${path#./} ;; esac
case $path in *:*) fail "The folder can't contain a colon, Docker doesn't allow it: $path" ;; esac
case $url in ''|http://*|https://*) ;; *) fail "--public-url has to start with https:// or http://" ;; esac

# Who owns the files. In rootless Docker, user 0 inside is you outside.
case $info in
  *rootless*) uid=0 gid=0 ;;
  *) uid=$(id -u) gid=$(id -g); [ "$uid" != 0 ] || { uid=$(get PUID); uid=${uid:-1000}; gid=$(get PGID); gid=${gid:-1000}; } ;;
esac
mkdir -p "$path/videos" "$path/data" || fail "Can't create $path. Choose another folder with --data."
[ -w "$path/videos" ] && [ -w "$path/data" ] || fail "You can't write to $path. Choose another folder with --data."
if [ "$(id -u)" = 0 ] && [ "$uid" != 0 ]; then chown "$uid:$gid" "$path/videos" "$path/data"; fi

put PORT "$port"
put STORAGE_PATH "$path"
put PUID "$uid"
put PGID "$gid"
[ -z "$bind" ] || put BIND_ADDRESS "$bind"
[ -z "$url" ] || put PUBLIC_URL "${url%/}"
case $(get SESSION_SECRET) in ''|replace-with*) put SESSION_SECRET "$(secret 32)" ;; esac
case $(get SETUP_CODE) in ''|replace-with*) put SETUP_CODE "$(secret 8)" ;; esac
if [ -n "$(get ADMIN_PASSWORD)$(get ADMIN_USERNAME)" ]; then
  say "Note: ADMIN_USERNAME and ADMIN_PASSWORD in .env are no longer used. Delete those lines."
fi
[ "$start" = 1 ] || { say "Wrote .env. Start the site with: docker compose up -d --build"; exit 0; }

say "Building and starting. The first time takes a few minutes."
docker compose up -d --build --wait --wait-timeout 180 || {
  docker compose logs --tail 30 clips >&2 || true
  fail "The site didn't start. The last log lines are above."
}

# Where to go now
bind=$(get BIND_ADDRESS)
host=localhost
case $bind in
  ''|0.0.0.0|::) if command -v ip >/dev/null 2>&1; then
      ip=$(ip -4 route get 192.0.2.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -n 1); host=${ip:-localhost}
    fi ;;
  127.*|::1) ;;
  *) host=$bind ;;
esac
site=http://$host:$port
public=$(get PUBLIC_URL)
say ""
if docker compose exec -T clips wget -qO- http://127.0.0.1:8080/api/me | grep -q '"setup": *true'; then
  say "The site is running. Create your admin account here (this link works once):"
  say ""
  say "  $site/setup#$(get SETUP_CODE)"
  [ -z "$public" ] || say "  or, once your reverse proxy is ready: $public/setup#$(get SETUP_CODE)"
else
  say "The site is running and your admin account already exists: ${public:-$site}"
fi
say ""
