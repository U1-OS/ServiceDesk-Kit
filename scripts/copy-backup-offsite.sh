#!/usr/bin/env bash
# Copy one completed archive to an existing rclone remote and verify its contents.
set -euo pipefail
archive=${1:-}
remote=${2:-}
name=${archive##*/}
if [[ ! -f "$archive" || -L "$archive" || ! "$name" =~ ^portal-[0-9]{8}-[0-9]{6}(-[0-9]{6})?\.(db|sql)\.gz$ ]]; then
  echo "Choose a completed portal database archive." >&2
  exit 1
fi
if [[ ! "$remote" =~ ^[[:alnum:]_][[:alnum:]_-]*: ]]; then
  echo "Provide an existing rclone remote and optional prefix (for example backups:portal)." >&2
  exit 1
fi
case "$remote" in
  *:) target="$remote$name" ;;
  *) target="${remote%/}/$name" ;;
esac
gzip -t < "$archive"
digest=$(sha256sum < "$archive")
rclone copyto --ignore-existing -- "$archive" "$target"
remote_digest=$(rclone cat -- "$target" | sha256sum)
if [[ "$digest" != "$remote_digest" ]]; then
  echo "Remote archive checksum differs from the local copy." >&2
  exit 1
fi
echo "Verified remote copy of $name"
