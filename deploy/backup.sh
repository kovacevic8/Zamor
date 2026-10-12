#!/usr/bin/env bash
# Nightly logical backup of the Zamor database (docs/DEPLOYMENT.md "Backups"). Run as root from
# cron on the host, e.g.:
#
#   15 2 * * * /srv/zamor/deploy/backup.sh >>/var/log/zamor-backup.log 2>&1
#
# - Every file is private (umask 077) in BACKUP_DIR (create it once with mode 700).
# - The dump is written to a temporary name and renamed only when pg_dump succeeded, so a failed
#   run never leaves a truncated file that looks like a backup.
# - AGE_RECIPIENT set (an age public key, age1...): an encrypted copy (.age) is made. With
#   RCLONE_REMOTE also set (e.g. offsite:zamor-backups), the encrypted copy is sent off the host
#   and the local .age is removed. An unencrypted dump never leaves the host: RCLONE_REMOTE
#   without AGE_RECIPIENT is an error.
# - Then every zamor-* file (dumps, saved restore ledgers) older than 12 whole days is deleted, so
#   no host copy lives past 14 days. Give the off-host store a 13-day expiry rule.
#
# It never reads the env file's contents itself; docker compose does. Output carries file names
# and status only.
set -euo pipefail
umask 077

ZAMOR_DIR="${ZAMOR_DIR:-/srv/zamor}"
BACKUP_DIR="${BACKUP_DIR:-/srv/backups}"
ENV_FILE="${ENV_FILE:-.env.production}"
AGE_RECIPIENT="${AGE_RECIPIENT:-}"
RCLONE_REMOTE="${RCLONE_REMOTE:-}"

if [[ -n "$RCLONE_REMOTE" && -z "$AGE_RECIPIENT" ]]; then
  echo "backup: RCLONE_REMOTE needs AGE_RECIPIENT (never copy an unencrypted dump off the host)" >&2
  exit 2
fi
if [[ ! -d "$BACKUP_DIR" ]]; then
  echo "backup: $BACKUP_DIR does not exist (install -d -m 700 $BACKUP_DIR)" >&2
  exit 2
fi

dump="$BACKUP_DIR/zamor-$(date +%F).dump"
partial="$dump.partial"
trap 'rm -f "$partial"' EXIT

cd "$ZAMOR_DIR"
# Single quotes on purpose: the variables expand inside the db container, not here.
# shellcheck disable=SC2016
docker compose --env-file "$ENV_FILE" -f docker-compose.prod.yml exec -T db \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' >"$partial"
mv "$partial" "$dump"
echo "backup: wrote $(basename "$dump")"

if [[ -n "$AGE_RECIPIENT" ]]; then
  age -r "$AGE_RECIPIENT" -o "$dump.age" "$dump"
  echo "backup: encrypted $(basename "$dump").age"
  if [[ -n "$RCLONE_REMOTE" ]]; then
    rclone copy "$dump.age" "$RCLONE_REMOTE"
    rm -f "$dump.age"
    echo "backup: copied $(basename "$dump").age off the host"
  fi
fi

find "$BACKUP_DIR" -maxdepth 1 -name 'zamor-*' -mtime +12 -delete
echo "backup: done"
