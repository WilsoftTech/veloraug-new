#!/usr/bin/env bash
# Puts the media volume's mounts and Docker's start guard on a server, from
# the copies in this folder. Run as the ubuntu user, who can use sudo, from
# the repository's infra/storage folder or anywhere else:
#
#   bash install.sh --verify                 read-only: does this server match?
#   bash install.sh --uuid <volume UUID>     set up a new or rebuilt server
#   bash install.sh --uuid <UUID> --marker   also write the volume markers
#
# It never formats a disk, never deletes or moves a file, and never restarts
# Docker. Anything already in place that differs from these copies stops it,
# with nothing changed after that point. Safe to run again.
#
# The files beside it are byte-for-byte copies of production's, taken on
# 30 Nov 2026 (audit A10-4):
#   veloraug-storage-check  -> /usr/local/sbin/veloraug-storage-check
#   veloraug-storage.conf   -> /etc/systemd/system/docker.service.d/
#   fstab.veloraug          -> the media lines of /etc/fstab
# Their UUID is production's media volume. --uuid replaces it.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
PROD_UUID=5092d0f3-98e9-43a1-bb9d-5b0467399635
CHECK=/usr/local/sbin/veloraug-storage-check
DROPIN=/etc/systemd/system/docker.service.d/veloraug-storage.conf
MEDIA=/mnt/veloraug-media
MARKER=.veloraug-media-volume
DIRS="uploads output converter"

say() { printf '\n== %s\n' "$*"; }
stop() { printf '\nSTOPPED: %s\n' "$*" >&2; exit 1; }

usage() {
  sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
}

mode=""
uuid=""
marker=false
while [ $# -gt 0 ]; do
  case "$1" in
    --verify) mode=verify ;;
    --uuid) mode=install; uuid="${2:-}"; shift ;;
    --marker) marker=true ;;
    *) usage ;;
  esac
  shift
done
[ -n "$mode" ] || usage

# The copies, with the UUID put in.
rendered() {
  sed "s/$PROD_UUID/$1/g" "$HERE/$2"
}

# --verify: compare, change nothing.
if [ "$mode" = verify ]; then
  uuid=$(awk '$2 == "/mnt" && $1 ~ /^UUID=/ { sub(/^UUID=/, "", $1); print $1 }' /etc/fstab)
  [ -n "$uuid" ] || stop "/etc/fstab has no UUID= line for /mnt."
  echo "Media volume in /etc/fstab: $uuid"
  problems=0
  same() {
    if rendered "$uuid" "$2" | sudo cmp -s - "$1"; then
      echo "same:      $1"
    else
      echo "DIFFERENT: $1"
      rendered "$uuid" "$2" | sudo diff -u "$1" - || true
      problems=$((problems + 1))
    fi
  }
  same "$CHECK" veloraug-storage-check
  same "$DROPIN" veloraug-storage.conf
  while IFS= read -r line; do
    if grep -qxF "$line" /etc/fstab; then
      echo "in fstab:  $(echo "$line" | awk '{print $2}')"
    else
      echo "NOT IN /etc/fstab: $line"
      problems=$((problems + 1))
    fi
  done < <(rendered "$uuid" fstab.veloraug)
  if [ "$(stat -c %a "$CHECK" 2>/dev/null)" != 755 ]; then
    echo "WRONG MODE: $CHECK should be 755"
    problems=$((problems + 1))
  fi
  for d in uploads output; do
    if sudo test -f "$MEDIA/$d/$MARKER"; then
      echo "marker:    $MEDIA/$d/$MARKER ($(sudo cat "$MEDIA/$d/$MARKER"))"
    else
      echo "no marker: $MEDIA/$d/$MARKER (fine until rollout Stage I)"
    fi
  done
  say "The guard itself"
  sudo "$CHECK" || problems=$((problems + 1))
  [ "$problems" -eq 0 ] || stop "$problems difference(s) from infra/storage."
  echo "This server matches infra/storage."
  exit 0
fi

# --uuid: set up.
[[ "$uuid" =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]] \
  || stop "--uuid needs the media volume's file system UUID, as 'sudo blkid' prints it."

say "The volume"
device=$(sudo blkid -U "$uuid" || true)
[ -n "$device" ] || stop "No file system with UUID $uuid. Attach the volume in OCI first. \
A new, empty volume must be formatted by hand: this script never formats."
fstype=$(sudo blkid -s TYPE -o value "$device")
[ "$fstype" = ext4 ] || stop "$device is $fstype, not ext4."
echo "$device, ext4, UUID $uuid"
if mountpoint -q /mnt; then
  mounted=$(findmnt -n -o UUID --mountpoint /mnt)
  [ "$mounted" = "$uuid" ] || stop "/mnt already holds another file system ($mounted)."
fi

say "/etc/fstab"
backup_done=false
while IFS= read -r line; do
  target=$(echo "$line" | awk '{print $2}')
  if grep -qxF "$line" /etc/fstab; then
    echo "already there: $target"
    continue
  fi
  if awk -v t="$target" '$1 !~ /^#/ && $2 == t { found = 1 } END { exit !found }' /etc/fstab; then
    stop "/etc/fstab already mounts $target differently. Compare it with $HERE/fstab.veloraug."
  fi
  if ! $backup_done; then
    copy="/etc/fstab.before-veloraug-$(date +%Y%m%d-%H%M%S)"
    sudo cp -p /etc/fstab "$copy"
    echo "copied /etc/fstab to $copy"
    backup_done=true
  fi
  echo "$line" | sudo tee -a /etc/fstab >/dev/null
  echo "added: $target"
done < <(rendered "$uuid" fstab.veloraug)
sudo systemctl daemon-reload

say "Mounts and folders"
mountpoint -q /mnt || sudo mount /mnt
sudo install -d -o root -g root -m 755 "$MEDIA"
for d in $DIRS; do
  # tusd, the converter and the media worker run as 1000:1000.
  [ -d "$MEDIA/$d" ] || sudo install -d -o 1000 -g 1000 -m 750 "$MEDIA/$d"
  [ -d "/opt/veloraug/$d" ] || sudo install -d -o 1000 -g 1000 -m 750 "/opt/veloraug/$d"
  if mountpoint -q "/opt/veloraug/$d"; then
    echo "already mounted: /opt/veloraug/$d"
  else
    if [ -n "$(sudo find "/opt/veloraug/$d" -mindepth 1 -maxdepth 1 -print -quit)" ]; then
      stop "/opt/veloraug/$d isn't mounted but has files in it, on the boot disk. \
Move them to $MEDIA/$d by hand first: mounting would hide them."
    fi
    sudo mount "/opt/veloraug/$d"
    echo "mounted: /opt/veloraug/$d"
  fi
done

say "Docker's start guard"
place() {
  local target=$1 source=$2 mode=$3
  if sudo test -e "$target"; then
    if rendered "$uuid" "$source" | sudo cmp -s - "$target"; then
      echo "already there: $target"
      return
    fi
    rendered "$uuid" "$source" | sudo diff -u "$target" - || true
    stop "$target exists and differs. Compare it with $HERE/$source."
  fi
  sudo install -d -m 755 "$(dirname "$target")"
  rendered "$uuid" "$source" | sudo install -o root -g root -m "$mode" /dev/stdin "$target"
  echo "installed: $target"
}
place "$CHECK" veloraug-storage-check 755
place "$DROPIN" veloraug-storage.conf 644
sudo systemctl daemon-reload

if $marker; then
  say "Volume markers"
  for d in uploads output; do
    file="$MEDIA/$d/$MARKER"
    if sudo test -e "$file"; then
      [ "$(sudo cat "$file")" = "$uuid" ] || stop "$file exists with other content."
      echo "already there: $file"
    else
      echo "$uuid" | sudo install -o 1000 -g 1000 -m 644 /dev/stdin "$file"
      echo "written: $file"
    fi
  done
  echo "Then set in media.env: VELORAUG_MEDIA_ROOT_MARKER=$MARKER and VELORAUG_MEDIA_VOLUME_ID=$uuid"
fi

say "Check"
sudo "$CHECK"
cat <<EOF

Done. Docker runs the guard the next time it starts, and won't start
without the volume. This script didn't restart Docker. To see the guard
work, at a moment when a restart is acceptable:

  sudo systemctl restart docker && systemctl status docker --no-pager | head -5
EOF
