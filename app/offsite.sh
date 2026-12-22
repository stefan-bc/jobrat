#!/bin/sh
# Runs in the offsite container: one encrypted copy a day, 7 days kept, so a deleted account is gone from here too.
[ -n "$RESTIC_REPOSITORY" ] && [ -n "$RESTIC_PASSWORD" ] || { echo "Set RESTIC_REPOSITORY and RESTIC_PASSWORD in .env"; sleep 3600; exit 1; }
run() {
  # exit code 10: no repository there yet. Anything else, such as a wrong key, must not start a new one.
  restic cat config >/dev/null 2>&1; [ $? -eq 10 ] && { restic init || return 1; }
  today=$(ls -d "${BACKUPS:-/backups}"/20??-??-?? 2>/dev/null | tail -1)
  [ -n "$today" ] || { echo "No daily copy in data/backups yet"; return 1; }
  restic backup --quiet --host jobrat --tag daily "$today" && restic forget --quiet --host jobrat --tag daily --group-by host --keep-within 7d --prune && restic check --quiet
}
while :; do
  if run; then touch "${OK:-/tmp/ok}"; echo "$(date -u +%FT%TZ) off-site copy done"; wait=86400; else echo "$(date -u +%FT%TZ) off-site copy FAILED, trying again in an hour"; wait=3600; fi
  [ -n "$ONCE" ] && break
  sleep $wait
done
