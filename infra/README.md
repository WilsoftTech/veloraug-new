# Infrastructure

Docker configuration for running the services. [`compose.local.yaml`](compose.local.yaml) is for development on this PC: the API, and, behind the `uploads` profile, tusd, the upload hooks and the media worker. [`compose.prod.yaml`](compose.prod.yaml) is for the Oracle server, Milestone 11: see [Production](#production) and the [pilot deployment plan](../docs/step-11a-pilot-deployment-plan.md).

## Run the API in Docker

Docker Desktop must be running. Run every command from the repository root, in PowerShell:

```powershell
cd C:\Users\Wilsoft\veloraug
```

| Task | Command |
| --- | --- |
| Check the Compose file | `docker compose -f infra/compose.local.yaml config` |
| Build the image | `docker compose -f infra/compose.local.yaml build` |
| Start the API in the background | `docker compose -f infra/compose.local.yaml up -d` |
| Rebuild and start, after changing code or pins | `docker compose -f infra/compose.local.yaml up --build -d` |
| See status and health | `docker compose -f infra/compose.local.yaml ps` |
| Read the logs | `docker compose -f infra/compose.local.yaml logs api` |
| Follow the logs live (`Ctrl+C` stops following, not the API) | `docker compose -f infra/compose.local.yaml logs -f api` |
| Stop and remove this project's container | `docker compose -f infra/compose.local.yaml down` |

After starting, wait until `ps` shows `(healthy)`. It takes about 10 seconds. Then open:

- <http://127.0.0.1:8000/health>
- <http://127.0.0.1:8000/api/v1>
- <http://127.0.0.1:8000/docs>
- <http://127.0.0.1:8000/openapi.json>

Good to know:

- The log line `Uvicorn running on http://0.0.0.0:8000` describes the inside of the container. From Windows, use `127.0.0.1:8000`.
- Port 8000 can only serve one program. Stop the API running from `.venv` before starting the container, and the other way round.
- `down` keeps the image, so the next start is quick. To remove it as well, run `docker image rm veloraug-api:local`.
- Code changes need a rebuild. There is no live reload, because the code is copied into the image.

### Settings

The Compose file passes the settings in `services/api/.env` to the container, if that file exists. That is how the API gets its sign-in settings. Without the file, the app's defaults apply: `development`, with `http://localhost:8765` as the allowed origin and no sign-in, so `/api/v1/me` answers `503`. If `VELORAUG_DATABASE_URL` in that file uses any role other than `veloraug_app`, the container refuses to start: run the [role script](../services/api/README.md#2-create-the-apis-role) to replace it. Variables set in your terminal do **not** reach the container. The app itself never reads `.env`, and the image never contains it. The settings are listed in the [API README](../services/api/README.md#settings).

## The concepts, using this service as the example

**Image.** A packaged, read-only snapshot containing everything needed to run the API: Linux files, Python, the pinned packages and the code in `app/`. `veloraug-api:local` is ours. Think of it as an installer that never changes.

**Container.** A running copy of an image, isolated from the rest of your computer. It has its own files and processes, so it does not use your `.venv` or your installed Python. Removing a container does not remove the image it came from.

**Dockerfile.** The recipe for building an image. [`services/api/Dockerfile`](../services/api/Dockerfile) starts from Python 3.13, installs `requirements.txt`, copies `app/`, switches to a user without administrator rights, and states the command that starts Uvicorn.

**`.dockerignore`.** Decides which files Docker may see at all while building. [Ours](../services/api/.dockerignore) excludes everything except `requirements.txt` and the Python files in `app/`, so `.venv`, secrets and media can't end up in the image by accident.

**Compose.** A file describing how to run containers, so you don't have to remember long commands. [`compose.local.yaml`](compose.local.yaml) says which image to build, which port to publish and how to check health. It has only one service today, and more can be added later.

**Port mapping.** A container has its own private network, so Windows can't reach it until a port is published. The line `127.0.0.1:8000:8000` has three parts:

```text
127.0.0.1 : 8000 : 8000
    |        |      |
    |        |      port inside the container, where Uvicorn listens
    |        port on Windows
    only this computer may connect
```

This is why Uvicorn binds to `0.0.0.0` inside the container: traffic arrives from outside the container's own network, so binding to `127.0.0.1` in there would refuse it. The `127.0.0.1` in the Compose file is what keeps the API private to this computer.

**Health check.** Every 10 seconds, Docker runs a short Python command inside the container that requests `/health`. An HTTP error or no response counts as a failure, and `ps` shows `(unhealthy)` after 3 failures in a row. As with `/health` itself, `healthy` only means the process is answering.

## Production

One Oracle server, ARM64, Ubuntu 24.04, in Frankfurt, runs [`compose.prod.yaml`](compose.prod.yaml): the API, the upload hooks, tusd, the media worker and a Cloudflare Tunnel. **No port is published.** The tunnel connects outwards to Cloudflare, which sends `api.veloraug.com` to `http://api:8000` and `upload.veloraug.com` to `http://tusd:8080`. Only SSH answers on the server's own address. Images are built on the server, so they are ARM64 without cross-building.

**Never use `compose.local.yaml` on the server, or `compose.prod.yaml` on this PC.**

### On the server

| Path | What |
| --- | --- |
| `/opt/veloraug/repo` | The Git checkout of `main`, cloned with a read-only deploy key |
| `/opt/veloraug/env/*.env` | The settings, mode 600, readable by `ubuntu` only. Never in Git. Keep a copy in your password manager |
| `/opt/veloraug/uploads` | tusd's files, owned by 1000:1000, the IDs tusd and the media worker run as |
| `/opt/veloraug/output` | Converting |
| `/opt/veloraug/deployed-commit` | The commit last deployed, written by `deploy.sh` |

[`server-setup.sh`](server-setup.sh) makes all of these once. It's safe to run again: it never overwrites a settings file.

### The media volume

`uploads`, `output` and `converter` aren't on the boot disk. They are bind mounts of `/mnt/veloraug-media/{uploads,output,converter}`, on a 500 GB block volume mounted at `/mnt`. Docker won't start unless they are in place: a systemd drop-in runs `veloraug-storage-check` first, which checks the volume's UUID and each bind mount. Without that, tusd would write uploads to the boot disk, and the worker would see an empty queue folder.

| On the server | Copy in the repo |
| --- | --- |
| `/usr/local/sbin/veloraug-storage-check` | [`storage/veloraug-storage-check`](storage/veloraug-storage-check) |
| `/etc/systemd/system/docker.service.d/veloraug-storage.conf` | [`storage/veloraug-storage.conf`](storage/veloraug-storage.conf) |
| The media lines of `/etc/fstab` | [`storage/fstab.veloraug`](storage/fstab.veloraug) |

The copies are byte-for-byte production's, as of 30 November 2026, with production's volume UUID. [`storage/install.sh`](storage/install.sh) uses them:

```bash
bash infra/storage/install.sh --verify                  # read-only: does this server match the repo?
bash infra/storage/install.sh --uuid <volume UUID>      # set up a new or rebuilt server
bash infra/storage/install.sh --uuid <UUID> --marker    # also write the worker's volume markers
```

When setting up, it:
- finds the file system by UUID, and stops unless it is ext4. **It never formats:** a new, empty volume is formatted by hand;
- adds the fstab lines that are missing, after copying `/etc/fstab`. It stops if a mount point is already there with other settings;
- creates the folders as 1000:1000, mode 750, and mounts them. It stops if an unmounted folder already has files in it, since mounting over them would hide them;
- installs the guard and the drop-in, and stops if a different version is already there;
- runs the guard. It never restarts Docker: the guard applies from Docker's next start.

Change the server's files only through the repo: edit the copy, merge, then compare with `--verify`. The script was tested end to end in a privileged container, against a loop-mounted ext4 image. It hasn't been run on production.

### The settings files

Each container gets only the files it needs. Every value is production's own: never copy development's keys, which are separate on purpose.

| File | Read by | What goes in it |
| --- | --- | --- |
| `api.env` | `api` | As [`services/api/.env.example`](../services/api/.env.example), with production values: `VELORAUG_ALLOWED_ORIGINS=["https://app.veloraug.com"]`, the default branch's Neon Auth URL and client IDs, `veloraug_app`'s and `veloraug_editor`'s pooled connections to the default branch, the production signing key, `VELORAUG_MEDIA_GATEWAY_URL=https://media.veloraug.com`, `VELORAUG_PUBLIC_API_URL=https://api.veloraug.com`, for gift vouchers' emails `VELORAUG_RESEND_API_KEY` (secret, sending access only), `VELORAUG_EMAIL_FROM=VeloraUG <noreply@veloraug.com>` (veloraug.com is verified in Resend) and `VELORAUG_PUBLIC_APP_URL=https://app.veloraug.com`, and `VELORAUG_PASSES_REQUIRED`: `true` for the paid service, `false` only for an approved free pilot. Production refuses to start without it. `VELORAUG_ENVIRONMENT=production` is set by the Compose file |
| `media.env` | `media-hooks`, `media-worker`, `media-watchdog` | `VELORAUG_MEDIA_DATABASE_URL`: `veloraug_media`'s pooled connection to the default branch. Also the optional `VELORAUG_MEDIA_*` worker, admission and cleanup settings in [the runbook](../docs/operations/MEDIA_STORAGE_RUNBOOK.md) |
| `alerts.env` (optional) | `media-worker`, `media-watchdog` | `VELORAUG_ALERT_SMTP_HOST`, `_SMTP_PORT`, `_SMTP_USERNAME`, `_SMTP_PASSWORD`, `_EMAIL_FROM` and `_EMAIL_TO`, for storage alerts by email. Without it, alerts are only logged |
| `r2.env` | `media-worker` | `VELORAUG_R2_ENDPOINT`, `VELORAUG_R2_BUCKET=veloraug`, and a key pair that can write that bucket only |
| `tunnel.env` | `cloudflared` | `TUNNEL_TOKEN=`, from the tunnel's page in the Cloudflare dashboard |

To edit one: `nano /opt/veloraug/env/api.env`, then deploy again. Paste values in the editor on the server, never in a chat or a message.

### Upload and payment safeguards

The tunnel still sends uploads to `tusd:8080`. This service checks a short-lived resume credential before relaying requests to private storage. The current admin web app can reauthorize a saved unfinished upload. For older Python uploader state, an admin can request a fresh credential for the original via the admin API's `POST /api/v1/admin/uploads/{original_id}/resume` route. Append that credential as a URL fragment to the saved `url` field on the uploader's machine. The CLI sends it in the `Upload-Resume` header. Keep it out of tickets and logs.

Generate two independent random values of at least 32 characters. Put `VELORAUG_MEDIA_HOOK_SECRET` in `hook.env` and `VELORAUG_UPLOAD_RESUME_KEY` in `upload.env`. Give both files mode 600. For development, use the ignored `services/api/.env.hook` and `services/api/.env.upload` files. On an existing host, create `/opt/veloraug/converter` with owner UID and GID 1000 and mode 750. The converter uses a private Unix socket, a read-only input mount and an isolated network namespace. Keep its output on capacity-monitored storage with reserved host space.

Release the updated admin web app before switching upload ingress. Check creation, pause, resume and reauthorization on development using a short synthetic film. Rotate the resume key to invalidate outstanding credentials and reauthorize unfinished uploads. Preserve the upload data directory through changes. Keep authenticated ingress in place during rollback or pause uploads.

The production API stores pending Pesapal notifications in the `payment-queue` Docker volume. Keep that volume across restarts and rollbacks. The API acknowledges a durable enqueue. Its worker verifies provider status before updating billing state. Reconcile delayed payments before removing any queue state.

Set the edge request budget for the catalogue search, payment callback and upload routes in Cloudflare. Apply the two earlier security changes before deploying this phase and verify checkout recovery and media grants together in development.

### Verify a paid release

On the deployment host, run `bash /opt/veloraug/repo/infra/deploy.sh --check-paid-runtime`. This checks the configuration inherited by the running API container and prints the image ID and last successful deploy record. The commit record is an operator record, separate from the image identity. The check runs locally on the host and exits before the deployment steps. A nonzero result needs investigation. If it reports that checkout is unconfigured, verify whether sales are scheduled to be open.

For a paid release, correct any mismatch in the deployment settings under change control, recreate the affected service and rerun the check. A container restart alone keeps the old environment. Record the UTC time, image ID, recorded commit and check outcomes in the private release record.

| Owner check | Evidence to record privately |
| --- | --- |
| Cloudflare | Compare the active media Worker version, route, API origin and R2 binding with the production section of [wrangler.jsonc](../services/media_gateway/wrangler.jsonc). Verify the private bucket's public development URL and public custom-domain settings, tunnel hostnames, cache rules for private media, admin Access, upload/API WAF rules and access-log permissions. Record policy IDs and outcomes. |
| Neon | Verify the intended branch, runtime roles and grants, IP restrictions, backup/restore window, and OAuth client/redirect registrations. Record branch and policy identifiers. |
| Pesapal | Verify the merchant environment, registered notification endpoint and any outstanding settlement anomalies in the merchant dashboard. |
| Google Play | Compare the app-signing certificate fingerprint against the production App Links file and confirm the upload key's status separately. |
| Deployment owner | Before a new bootstrap, compare the GitHub SSH host fingerprint with [GitHub's published fingerprints](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints) through an independent trusted channel. Review security events in a restricted log sink. Use synthetic events on development to check redaction and record whether the event actually arrived. |

If actual misuse is observed, preserve redacted evidence and restrict the affected operation under incident change control. For download abuse, a temporary edge rule can suspend new download-grant requests while allowing ordinary playback. Existing grants retain their original expiry unless separately invalidated. For a verified credential disclosure, replace the credential at its issuer and in each consumer, revoke the exposed credential and verify the replacement. Keep raw URLs, provider errors, credentials and customer identifiers out of release records. For rollback, use a known-good paid configuration and the current valid credentials, then repeat the runtime and provider checks.

### Deploy

Over SSH, from this PC:

```powershell
ssh -i $HOME\.ssh\veloraug_server.key ubuntu@130.61.208.54
bash /opt/veloraug/repo/infra/deploy.sh
```

[`deploy.sh`](deploy.sh) checks the settings files, pulls `main` over SSH that trusts only GitHub's pinned host key, builds, checks the new API accepts its settings, restarts what changed, waits for the API to be healthy and checks `https://api.veloraug.com/health` through the tunnel. It never runs migrations. If the pull brings a new migration, it stops before restarting anything: run the migration on production from your own terminal, as for development, then run `deploy.sh --migrated`. `--no-pull` rebuilds what is already checked out.

| Task | Command, on the server, in `/opt/veloraug/repo` |
| --- | --- |
| Status and health | `docker compose -f infra/compose.prod.yaml ps` |
| An API's logs | `docker compose -f infra/compose.prod.yaml logs --tail 100 api` |
| Follow the worker | `docker compose -f infra/compose.prod.yaml logs -f media-worker` |
| Restart one service | `docker compose -f infra/compose.prod.yaml restart api` |
| Disk space | `df -h /` |

Logs are rotated by Docker: five files of 20 MB per service. Every service restarts by itself, after a crash or a reboot.

### Audit export and alerting

Revision 0021 follows the checkout and access migration 0020. Apply the additive security audit migration before deploying the API and enabling the exporter. Role changes, payment transitions, pass grants, and plan changes are recorded in the database transaction that commits the change. Runtime application roles have no direct access to the audit tables. Keep the audit tables and delivery records during rollback.

The migration creates `veloraug_audit_reader` without a login. Provision its dedicated login and secret in Neon. This role can read events and insert delivery receipts. Use it only for the exporter. Record the audit retention period in the release record and restrict database-owner and external audit-store access.

Put `VELORAUG_AUDIT_DATABASE_URL`, `VELORAUG_AUDIT_SINK_URL`, and `VELORAUG_AUDIT_SINK_TOKEN` in `/opt/veloraug/env/audit.env` with mode 600. Start the exporter with `docker compose -f infra/compose.prod.yaml --profile security-audit up -d audit-exporter`. The independent HTTPS receiver must authenticate the bearer token, accept one JSON event per POST, deduplicate by `Idempotency-Key` and acknowledge with a 2xx response after durable storage. Non-2xx responses leave the event pending. A lost acknowledgement can cause a retry with the same ID. Stopping or replacing the exporter preserves the database delivery checkpoint.

Send the API, hook, converter worker, and exporter JSON security events and the independent receiver's committed events to the restricted Loki stream labelled `app=veloraug`. Forward only the JSON event objects. Import [the alert rules](monitoring/security-alerts.yaml) into the Loki ruler and connect an approved Alertmanager receiver. Review exporter downtime and delivery lag together and verify an admin role change, payment discrepancy and grant burst using a disposable fixture. CI runs the same synthetic checks against a local Loki instance.

Configure an external alert from the [media response bytes query](monitoring/media-response-bytes.sql) against Workers Analytics Engine, with a starting threshold of 10 GiB in five minutes. Use a restricted analytics-read credential in the monitoring system. The Worker reports response lengths and a constant metric name. Compare these estimates with Cloudflare billing and actual transfer metrics before tuning the threshold. Keep raw Worker request URLs out of log exports.

### Security checks in pull requests

Install pre-commit and run `pre-commit install` to scan staged changes with the pinned Gitleaks hook. The Security workflow runs full API, JavaScript and Flutter suites, redacted history scanning, dependency advisory checks, container package scans and synthetic alert checks. Set the Security workflow jobs as required checks in the main branch ruleset before production rollout. Keep checks that execute fork code read-only and free of production credentials. Review alerts and advisory findings with synthetic or redacted evidence.

#### Container package audit

Trivy scans the API and worker images for HIGH and CRITICAL vulnerabilities and fails on any that has a fixed version, so a fix released upstream turns the check red until the images take it. It doesn't fail on those with no fixed version yet (`ignore-unfixed`): rebuilding can't remove them.

Both images are built on [Wolfi](https://github.com/wolfi-dev), a minimal Linux for containers whose packages are patched within days, instead of Debian. They carry Python 3.13 and, in the worker's, FFmpeg, and none of the system tools the services never use (util-linux, mount, login, systemd libraries, perl). The base image is pinned by digest, for amd64 and arm64, and each build drops the exact versions `wolfi-base` pins in `/etc/apk/world`, then runs `apk upgrade`, so fixes reach production at the next `deploy.sh`. Without that first step the upgrade did nothing: until 21 December 2026 every image kept the base's own packages, which is how glibc 2.44-r31 (CVE-2026-136270, fixed in r34) stayed in production. Packages are installed with pip in a first build stage, so pip isn't in the final images. The `veloraug` user keeps UID and GID 999, as the payment queue's volume expects.

Moved on 2 December 2026, when the Debian images had 53 findings (API) and 392 (worker, 10 critical, mostly FFmpeg 7.1.5), none of them fixed by Debian yet. The Wolfi images had none at any severity. The worker runs FFmpeg on uploaded files inside the media converter, which has no network, a read-only filesystem and no capabilities, which limits what a malicious file could reach. To list every finding, including those with no fix, run Trivy without `--ignore-unfixed` on a built image. To move the base forward, replace the digest in both Dockerfiles with the current one of `cgr.dev/chainguard/wolfi-base:latest` (`docker buildx imagetools inspect cgr.dev/chainguard/wolfi-base:latest`).

### Production security sign-off

Record the outcomes in the private release record. The running deployment and provider settings need direct owner verification.

| Check | Evidence to record |
| --- | --- |
| Oracle host and Cloudflare Tunnel | Confirm SSH accepts public keys, root and password login are disabled, and the listening ports, host firewall and Oracle ingress rules match the intended topology. Verify the GitHub deploy key is read-only, the pinned GitHub host key, tunnel origins, admin Access rules, and protection of log access. |
| Neon | Verify the production branch, TLS, connection pools, and ingress allowlist. Check that the API, editor and media roles are neither owners nor superusers and lack `BYPASSRLS`. Check retained backups and PITR. Rehearse recovery on a disposable development database and record the restore point, application schema version and sampled record counts. |
| R2 | Confirm the private media bucket has public development URLs and public custom domains disabled. Verify the publisher credential's bucket scope and that the gateway has the intended binding. |
| Android release | Compare the installed Play release package and signing certificate to the App Links statement. When Play App Signing is enabled, use the app-signing certificate in Play Console. Check the merged release manifest, verified app link, Keystore-backed sign-in persistence, and sign-out on a release build. Permanent downloads remain available in the Downloads folder. |
| Checkout and browsers | Exercise Pesapal's sandbox mobile-money flow and each supported card authentication flow on a development build. Try both in-app checkout and the external browser. On Android, a top-level navigation to a bank handoff uses the existing browser checkout button. On the web, check that the framed API return posts back to the app and the external browser option still works. The API remains the source of payment status. |
| Headers and logs | Inspect development responses for no-store, no-referrer and nosniff. Confirm only the configured app can frame the checkout return. Check web CSP violations in the browser console during sign-in, playback, downloads, uploads and checkout before considering enforcement. At the edge, check that callback queries and provider error details are excluded from shared logs. |

The API container starts with Uvicorn access logging disabled. Keep that setting if rolling back the image, and restrict access to older log archives. Preserve the external-browser checkout flow if a supported bank challenge needs a handoff. Enable HSTS only after validating HTTPS for every hostname the policy would cover.

### Deploy the web app and sign-in pages

Both are static files served by Cloudflare Workers, `veloraug-app` on `app.veloraug.com` and `veloraug-auth` on `auth.veloraug.com`, with no code and no `workers.dev` address. They are built and deployed from this PC. Their production settings are public and tracked: [`apps/client/dart_defines.prod.json`](../apps/client/dart_defines.prod.json) and [`apps/auth_pages/.env.prod`](../apps/auth_pages/.env.prod).

```powershell
cd C:\Users\Wilsoft\veloraug\apps\auth_pages
npm ci; npm test; npm run build:prod          # into dist-prod
cd ..\client
Remove-Item -Recurse -Force build\web -ErrorAction SilentlyContinue
flutter build web --release --no-web-resources-cdn --dart-define-from-file=dart_defines.prod.json
cd ..\..
npx --yes wrangler@4.157.0 deploy --config infra/cloudflare/auth/wrangler.jsonc
npx --yes wrangler@4.157.0 deploy --config infra/cloudflare/app/wrangler.jsonc
```

Clear `build\web` first: an incremental build can leave out `auth.html`. The app's Worker serves `/auth.html` as itself, because it is the registered sign-in redirect. Production's `assetlinks.json` comes from [`apps/auth_pages/assetlinks.prod.json`](../apps/auth_pages/assetlinks.prod.json), which stays `[]` until Step 11G adds `com.veloraug.app` and the release certificate. Run Wrangler from the repository root with `--config`, never from `services/media_gateway`, whose own configuration would deploy the gateway's code under these names.

### Copy films to production

[`copy_to_production.py`](../services/api/scripts/copy_to_production.py), Step 11F, copies each published, non-test edition from development to production: its rows with the same IDs, and its files inside R2 from `veloraug-dev` to `veloraug`, without downloading them. It is run on this PC, from `services/api`, with both **owner** connections (direct, not pooled) set in the terminal only:

```powershell
$env:VELORAUG_COPY_FROM_DATABASE_URL = Read-Host "Development owner connection"
$env:VELORAUG_COPY_TO_DATABASE_URL = Read-Host "Production owner connection"
.\.venv\Scripts\python.exe scripts\copy_to_production.py           # lists only
.\.venv\Scripts\python.exe scripts\copy_to_production.py --apply   # copies
```

The R2 keys in `services/api/.env.r2` must be able to read `veloraug-dev` and write `veloraug` for the copy. It refuses the same database twice, and databases at different migrations. Each film's files are checked by size before its rows are added, and a film already on production is skipped, so it can be run again safely.

### What can leave the development bucket

`veloraug-dev` is billed every month like production. A film not yet copied may exist nowhere else, since originals aren't kept. [`dev_bucket_check.py`](../services/api/scripts/dev_bucket_check.py) says which of its files are safe to remove. It uses the same two connections, opens both databases read-only, only lists R2, and changes nothing:

```powershell
.\.venv\Scripts\python.exe scripts\dev_bucket_check.py --out safe.txt
```

A file is **safe** only if production has it with the same size and production's database has its film ready. One missing file keeps the whole film. Old originals in Infrequent Access whose film is ready are listed apart as **original**. Films not yet copied are **keep**, test editions **test**, and files no row names **unknown**. `--out` writes the safe keys, one a line. Removing them stops those films playing in development only.

## Oracle images must support ARM64

The server is ARM64; this PC's Docker builds `linux/amd64`. The Dockerfiles and Compose files name no processor type, so each machine builds for itself. Don't add `platform: linux/amd64` to shared configuration. tusd `v2.10.1` and cloudflared `2026.11.1` have ARM64 images, checked on the server on 20 November 2026. Whether our own images build and pass the tests there is gate P2.
