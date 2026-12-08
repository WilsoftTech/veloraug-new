# VeloraUG

A streaming and download app for Luganda VJ-translated movies and series, organised by VJ. One Flutter app serves web and Android, backed by a Python API, a media worker and a Cloudflare Worker that delivers video.

**Status: live pilot.** The app is in production on web and Android (version 0.4.1). Viewers can sign in, browse by VJ, category and edition, stream, and download titles as `.mp4` files they keep. They pay for passes through Pesapal (mobile money or card), or use free watch days and vouchers. Admins upload, convert and publish titles, manage VJs, accounts, payments and settings, and can revoke access. See [docs/roadmap.md](docs/roadmap.md) for milestones and what is still unverified.

## How the repository is organised

| Folder | What lives there |
| --- | --- |
| `apps/client/` | The Flutter app for viewers and admins, on web and Android |
| `apps/auth_pages/` | The sign-in pages (Vite and React, on Cloudflare Pages). Neon Auth sends people here to sign in, sign up and reset a password |
| `services/api/` | The FastAPI backend. It handles accounts, the catalogue, passes and payments, playback grants and admin tools. It also holds the upload hooks and the media worker (`app/media_worker.py`), which share its code and image |
| `services/media_gateway/` | The Cloudflare Worker. It checks each playback grant, then serves video and artwork from private R2 storage |
| `services/worker/` | Notes on the media pipeline, and the local folders for uploads and FFmpeg output (ignored by Git) |
| `infra/` | Docker Compose for local and production, plus deploy and server-setup scripts |
| `tools/` | The command-line uploader |
| `docs/` | Architecture, roadmap, design system, setup, plans, step reports and audits |

## How it fits together

1. **Sign-in.** Neon Auth handles accounts. The sign-in pages run the flow, and the API checks every signed-in request.
2. **Data.** Neon Postgres holds the catalogue, accounts, passes, payments and the media queue. Migrations live in `services/api/migrations/`.
3. **Uploads.** An admin creates a draft and gets a one-use upload key. tusd receives the file and resumes it if the connection drops.
4. **Conversion.** The media worker probes the file with FFprobe, converts it with FFmpeg to HLS plus downloadable `.mp4` files, and publishes them to private Cloudflare R2. The original is deleted once the title is published.
5. **Playback.** The API checks the viewer's access and signs a short-lived grant. The media gateway checks that grant before it serves each file.
6. **Payments.** Pesapal's page shows inside the app. Only the API's check with Pesapal decides whether a payment went through.

Production runs on an Oracle Cloud ARM server behind a Cloudflare Tunnel. See [infra/README.md](infra/README.md#production).

## Read next

- [docs/architecture.md](docs/architecture.md): the parts, and where configuration and secrets go
- [docs/architecture/MEDIA_LIFECYCLE.md](docs/architecture/MEDIA_LIFECYCLE.md): how uploads move through conversion, publishing and clean-up
- [docs/roadmap.md](docs/roadmap.md): milestones, and what is still unverified
- [docs/design-system.md](docs/design-system.md): colours, type, spacing, components and accessibility rules
- [docs/setup-windows.md](docs/setup-windows.md): preparing a Windows development machine
- [infra/README.md](infra/README.md): running the services in Docker, and deploying
- [services/api/README.md](services/api/README.md): the API's settings, migrations, uploads and conversion
- [apps/client/README.md](apps/client/README.md): building and running the app

## Run it locally

Docker Desktop must be running. From the repository root:

```powershell
docker compose -f infra/compose.local.yaml up --build -d
```

That starts the API on <http://127.0.0.1:8000>. Add `--profile uploads` to also start tusd, the upload hooks and the media worker. The API reads its settings from `services/api/.env`; see the [API README](services/api/README.md#settings). To run the app, see the [client README](apps/client/README.md).

## Secrets

Never commit real keys or passwords. Server settings live in ignored `.env` files locally and in owner-only files on the server. Everything in the app and the sign-in pages is public, so no server secret may go into a build setting. See [where configuration lives](docs/architecture.md#where-configuration-and-secrets-will-live).
