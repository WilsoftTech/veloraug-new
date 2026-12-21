#!/usr/bin/env bash
# Deploys main to the Oracle server, decision 17 of
# docs/step-11a-pilot-deployment-plan.md. Run by the owner over SSH:
#
#   bash /opt/veloraug/repo/infra/deploy.sh             # pull main, build, restart
#   bash /opt/veloraug/repo/infra/deploy.sh --migrated  # the same, once a new
#                                                       # migration has been run
#   bash /opt/veloraug/repo/infra/deploy.sh --no-pull   # rebuild what's checked out
#   bash /opt/veloraug/repo/infra/deploy.sh --check-paid-runtime  # inspect only
#   bash /opt/veloraug/repo/infra/deploy.sh --media-status  # what the media
#                                                       # worker holds; inspect only
#
# It stops, changing nothing that is running, if the settings files are
# missing or readable by others, or if the pull brings a migration and
# --migrated wasn't given. Migrations are never run here: the owner runs them
# from their own terminal, as before. It ends with the health checks.
#
# When the build changes the media worker's image while it is converting or
# publishing, it also stops, unless told what to do with that work:
#   --media-wait  the worker finishes what it holds, taking nothing new, then
#                 the deploy goes ahead. Up to MEDIA_WAIT_MINUTES (90) minutes;
#                 past that the worker carries on as before and nothing restarts.
#   --media-now   restart now. The worker hands its work back as it stops: a
#                 conversion starts again from the beginning, a publish sends
#                 its files again. Nothing is lost or counted as a failure.
# See docs/operations/MEDIA_STORAGE_RUNBOOK.md, "Deploying while media work is
# in progress".
set -euo pipefail

ROOT=/opt/veloraug
REPO="$ROOT/repo"
COMPOSE=(docker compose -f "$REPO/infra/compose.prod.yaml")
PUBLIC_HEALTH=https://api.veloraug.com/health

media_activity() {
  # 0: the worker holds nothing; 3: it does; anything else: unknown.
  docker exec -i "$1" python -B - < "$REPO/infra/media_activity.py"
}

if [[ $# == 1 && $1 == --media-status ]]; then
  worker=$("${COMPOSE[@]}" ps -q media-worker)
  [[ -n "$worker" ]] || { echo "The media worker is not running." >&2; exit 1; }
  media_activity "$worker" || true
  exit
fi

if [[ $# == 1 && $1 == --check-paid-runtime ]]; then
  container=$("${COMPOSE[@]}" ps -q api)
  [[ -n "$container" ]] || { echo "The API is not running." >&2; exit 1; }
  docker inspect --format 'Running API image ID: {{.Image}}' "$container"
  if [[ -f "$ROOT/deployed-commit" ]]; then
    revision=$(cat "$ROOT/deployed-commit")
    [[ "$revision" =~ ^[0-9a-f]{40}$ ]] || { echo "Invalid deployed-commit record." >&2; exit 1; }
    echo "Last successful deploy recorded: $revision"
  else
    echo "Last successful deploy: no commit recorded"
  fi
  docker exec -i "$container" python -B - < "$REPO/infra/check_paid_runtime.py"
  exit
fi

migrated=false
pull=true
media="ask"
MEDIA_WAIT_MINUTES=${MEDIA_WAIT_MINUTES:-90}
[[ "$MEDIA_WAIT_MINUTES" =~ ^[1-9][0-9]{0,3}$ ]] || { echo "MEDIA_WAIT_MINUTES must be whole minutes" >&2; exit 2; }
for arg in "$@"; do
  case "$arg" in
    --migrated) migrated=true ;;
    --no-pull) pull=false ;;
    --media-wait) media="wait" ;;
    --media-now) media="now" ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

fail() { echo "STOPPED: $*" >&2; exit 1; }
say() { printf '\n== %s\n' "$*"; }

say "Settings files"
for name in api media r2 tunnel hook upload; do
  file="$ROOT/env/$name.env"
  [ -s "$file" ] || fail "$file is missing or empty"
  mode=$(stat -c %a "$file")
  [ "$mode" = 600 ] || fail "$file is mode $mode; run: chmod 600 $file"
  echo "ok  $file"
done

cd "$REPO"
# The commit last deployed, written at the end of a successful run. Comparing
# with it, not with what was checked out, means a pull that stopped for a
# migration still stops on the next run, until --migrated is given.
DEPLOYED_FILE="$ROOT/deployed-commit"
before=$(cat "$DEPLOYED_FILE" 2>/dev/null || git rev-parse HEAD)
if $pull; then
  say "Pulling main"
  [ -z "$(git status --porcelain)" ] || fail "the checkout has local changes; see git status"
  # GitHub's Ed25519 host key, pinned (VUG-SEC-012). Published with its
  # fingerprint, SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU, at
  # https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints
  # Kept in its own file, so an older trust-on-first-use entry in known_hosts
  # can't vouch for another key. Git then refuses any host that differs.
  GITHUB_HOST_KEY='github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl'
  GITHUB_HOSTS="$HOME/.ssh/veloraug_github_hosts"
  install -d -m 700 "$HOME/.ssh"
  printf '%s\n' "$GITHUB_HOST_KEY" >"$GITHUB_HOSTS"
  chmod 600 "$GITHUB_HOSTS"
  export GIT_SSH_COMMAND="ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o HostKeyAlgorithms=ssh-ed25519 -o UserKnownHostsFile=$GITHUB_HOSTS -o GlobalKnownHostsFile=/dev/null -o UpdateHostKeys=no"
  git fetch --quiet origin main
  git checkout --quiet main
  git merge --ff-only --quiet origin/main
fi
after=$(git rev-parse HEAD)
echo "$(git log -1 --format='%h %s')"

if [ "$before" != "$after" ]; then
  new_migrations=$(git diff --name-only --diff-filter=A "$before" "$after" -- \
    services/api/migrations/versions)
  if [ -n "$new_migrations" ] && ! $migrated; then
    echo "$new_migrations"
    fail "this brings a new migration. Run it on production first, from your own
terminal, then run this again with --migrated. The code is pulled, but the
running services are unchanged."
  fi
fi

say "Building"
"${COMPOSE[@]}" build --pull

say "Checking API settings before restart"
"${COMPOSE[@]}" run --rm --no-deps -T api python -c 'from app.config import Settings; Settings()' \
  || fail "the API refuses its settings (above); nothing was restarted"

say "Media work in progress"
# The converter and the worker share one image. When it hasn't changed,
# neither restarts and nothing below is needed.
worker=$("${COMPOSE[@]}" ps -q media-worker)
restart_media=false
if [[ -n "$worker" ]]; then
  running=$(docker inspect --format '{{.Image}}' "$worker")
  built=$(docker image inspect --format '{{.Id}}' veloraug-media-worker:prod)
  [[ "$running" == "$built" ]] || restart_media=true
fi
if ! $restart_media; then
  echo "The media worker's image is unchanged, or it isn't running: it isn't restarted."
else
  activity=0
  media_activity "$worker" || activity=$?
  if [[ $activity == 3 ]]; then
    case $media in
      now)
        echo "Restarting it now (--media-now): it hands this work back as it stops."
        ;;
      wait)
        # Production's clean-up worker publishes too, so it drains with it.
        draining=("$worker")
        cleanup=$("${COMPOSE[@]}" ps -q media-cleanup)
        [[ -n "$cleanup" ]] && draining+=("$cleanup")
        for container in "${draining[@]}"; do
          docker exec "$container" python -B -c 'from app.media_worker import DRAIN_NAME' 2>/dev/null \
            || fail "a running media worker is from before draining, so it can't be asked
to finish and wait. Deploy when it holds nothing (--media-status), or with
--media-now. Nothing was restarted."
        done
        for container in "${draining[@]}"; do
          docker exec "$container" rm -f /tmp/veloraug-drained
          docker exec "$container" touch /tmp/veloraug-drain
        done
        echo "Asked the media workers to finish what they hold and take nothing new."
        echo "Waiting up to $MEDIA_WAIT_MINUTES min; Ctrl-C leaves it draining until it restarts."
        drained=false
        for ((tick = 1; tick <= MEDIA_WAIT_MINUTES * 6; tick++)); do
          drained=true
          for container in "${draining[@]}"; do
            docker exec "$container" test -f /tmp/veloraug-drained || drained=false
          done
          $drained && break
          if ((tick % 30 == 0)); then
            media_activity "$worker" || true
          fi
          sleep 10
        done
        if ! $drained; then
          for container in "${draining[@]}"; do
            docker exec "$container" rm -f /tmp/veloraug-drain || true
          done
          fail "the worker was still busy after $MEDIA_WAIT_MINUTES min. It has gone
back to work as before; nothing was restarted. Try again later, or with
--media-now."
        fi
        echo "The worker holds nothing now."
        ;;
      *)
        fail "the media worker is busy (above), and this deploy restarts it. Run
again with --media-wait to let it finish first, or --media-now to restart it
now and have it start that work again. The new images are built; nothing
was restarted."
        ;;
    esac
  elif [[ $activity != 0 ]]; then
    [[ $media == now ]] || fail "couldn't tell what the media worker holds (above).
Run again with --media-now to restart it regardless. Nothing was restarted."
  fi
  say "Stopping the media workers"
  # SIGTERM, then up to stop_grace_period for each to hand back what it holds.
  "${COMPOSE[@]}" stop media-worker media-cleanup
  "${COMPOSE[@]}" logs --no-log-prefix --since 5m media-worker media-cleanup 2>/dev/null     | grep -E 'handed back|media worker stopped' || true
fi

say "Starting"
"${COMPOSE[@]}" up -d --remove-orphans

say "Waiting for the API to be healthy"
for _ in $(seq 1 30); do
  state=$(docker inspect --format '{{.State.Health.Status}}' veloraug-api-1 2>/dev/null || true)
  [ "$state" = healthy ] && break
  sleep 3
done
[ "$state" = healthy ] || {
  fail "the API isn't healthy ($state). Inspect its logs on the server before sharing any details."
}
echo "api: healthy"

say "Services"
"${COMPOSE[@]}" ps --format 'table {{.Service}}\t{{.Status}}'

say "Through the tunnel"
if code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 15 "$PUBLIC_HEALTH"); then
  if [ "$code" = 200 ]; then
    echo "$PUBLIC_HEALTH: 200"
  else
    echo "WARNING: $PUBLIC_HEALTH answered $code. Check the tunnel's public hostname"
  fi
else
  echo "WARNING: $PUBLIC_HEALTH didn't answer. Is the tunnel set up yet (Step 11D)?"
fi

echo "$after" >"$DEPLOYED_FILE"
say "Deployed $(git log -1 --format='%h')"
docker image prune -f >/dev/null
