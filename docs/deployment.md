# Deployment

UniShield 360 ships as two container images, published to the GitHub Container Registry for every release, plus a Compose file that runs the complete stack:

| Image | Contents |
| --- | --- |
| `ghcr.io/muhammadtaimoorajmal/unishield-360-backend` | FastAPI API, pinned and hash-checked dependencies, and the checksum-verified models (YOLOX person detector, SigLIP recogniser for CPUs, and the optional custom detector). Runs as an unprivileged user; data in `/data` |
| `ghcr.io/muhammadtaimoorajmal/unishield-360-frontend` | Next.js web app (standalone server). Runs as an unprivileged user |

Tags: `latest` and `X.Y.Z` / `X.Y` for releases, `edge` for the newest `main` build, and `sha-<commit>` for every build. Every image is multi-architecture (`linux/amd64` and `linux/arm64`, each built natively) and carries an SBOM and signed build provenance.

```mermaid
flowchart LR
    U[Browser] -->|HTTP / HTTPS| P["proxy<br/>Caddy"]
    P -->|"/api · /ws · /health · /docs"| B["backend<br/>FastAPI + video pipeline"]
    P -->|everything else| F["frontend<br/>Next.js"]
    B --> D[("db<br/>PostgreSQL 17")]
    B --> M[["media volume<br/>evidence images and clips"]]
    C["IP cameras<br/>RTSP / HTTP"] --> B
```

The proxy serves the web app and the API on **one origin**. Session cookies, CSRF protection and the live-alerts WebSocket therefore need no cross-origin configuration. Only the proxy publishes ports; the backend and the database are reachable only inside the Compose network.

## Quick start

Requirements: Docker with Compose v2 (Docker Desktop on Windows and macOS).

```bash
git clone https://github.com/muhammadtaimoorajmal/unishield-360.git
cd unishield-360
cp .env.example .env
```

Edit `.env` and set the two secrets:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"   # UNISHIELD_SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(24))"   # POSTGRES_PASSWORD
```

Then start the stack and create the platform owner, who grants administrator access to the institution's staff from the web app:

```bash
docker compose up -d
docker compose exec backend python -m app.db create-owner --email you@example.com --name "Your Name"
```

Open **<http://localhost:8080>** and sign in. The database schema is created on the first start.

For a demonstration with fictional data, run `docker compose exec backend python -m app.db seed` instead of `create-owner`. It creates the demo accounts listed in [authentication.md](authentication.md#demo-accounts). Never seed a production installation.

To build the images from source instead of pulling them, run `docker compose up -d --build`.

## Production

1. **Domain and HTTPS.** Point a DNS name at the server and set in `.env`:

   ```dotenv
   UNISHIELD_SITE_ADDRESS=unishield.university.edu
   UNISHIELD_PUBLIC_URL=https://unishield.university.edu
   UNISHIELD_HTTP_PORT=80
   UNISHIELD_HTTPS_PORT=443
   ```

   Caddy obtains and renews a certificate automatically when ports 80 and 443 are reachable from the internet. For campus-internal names, mount the institution's certificate into the proxy and adapt `deploy/Caddyfile` (`tls /path/cert.pem /path/key.pem`).

2. **Secrets.** Keep `.env` readable only by the service account. Changing `UNISHIELD_SECRET_KEY` signs everybody out; changing `POSTGRES_PASSWORD` after the first start requires changing it inside PostgreSQL too.

3. **Pin a version.** Set `UNISHIELD_VERSION=0.5.0` (or later) instead of `latest`, and upgrade deliberately: `docker compose pull && docker compose up -d`. Migrations run automatically when the backend starts.

4. **Backups.** Back up the database and the evidence (images and clips) regularly:

   ```bash
   docker compose exec -T db pg_dump -U unishield -Fc unishield > unishield-$(date +%F).dump
   docker run --rm -v unishield_media:/media -v "$PWD":/backup alpine \
     tar czf /backup/media-$(date +%F).tar.gz -C /media .
   ```

   Restore a dump with `docker compose exec -T db pg_restore -U unishield -d unishield --clean < file.dump`.

   The stack keeps its data in four named volumes: `unishield_pgdata` (database), `unishield_media` (evidence images and clips), `unishield_backend-data` (the backend's working directory; only holds a database if you point `UNISHIELD_DATABASE_URL` at SQLite) and `unishield_caddy-data` (HTTPS certificates). `docker compose down` keeps them; `docker compose down -v` deletes them.

5. **PostgreSQL major upgrades.** The stack pins PostgreSQL 17. A newer major version cannot open an existing data volume, so upgrade deliberately: take a `pg_dump` (step 4), stop the stack, change the `db` image, remove the `unishield_pgdata` volume, start the stack and restore the dump.

6. **Logs.** All services log to standard output (the backend and the proxy as JSON): `docker compose logs -f backend`.

## Cameras

Every camera runs in the backend container, each with its own pipeline. Switch video processing on in `.env`, restart, then add the cameras on the **Live monitoring** page (administrators and the owner see **Add camera**):

```dotenv
UNISHIELD_CAMERA_ENABLED=true
```

A camera is a **network stream** (the RTSP or HTTP address from the camera's manual, such as `rtsp://user:password@192.168.1.50:554/stream1`), a **webcam** (its number) or a **video file** on the server. Containers cannot open a laptop's USB webcam on Windows or macOS, so in Docker use IP cameras. On Linux hosts a USB camera can be passed through by adding `devices: ["/dev/video0:/dev/video0"]` to the backend service and adding webcam `0`.

- Stream passwords never leave the server: the page and the API show them as `***`, and the audit log records every change with the password masked.
- A camera that cannot be reached is shown as offline with the reason and retried every few seconds; the other cameras keep running.
- For unattended set-ups, a first camera can also be registered from `.env` when none exists yet (`UNISHIELD_CAMERA_ID` and `UNISHIELD_CAMERA_SOURCE`).
- Each camera needs processing power. Plan on one camera per two CPU cores in the container, or several per Intel GPU when running natively (see [Detection speed](#detection-speed)).

For a development machine with a webcam, run the backend natively (see the [README](../README.md#get-started)): the built-in webcam is registered on first start.

### Calibrating each camera

Every camera has its own rules and calibration, set by an administrator on the **Live monitoring** page. Changes take effect at once, without restarting the camera:

1. **Field of view.** In the camera's settings, enter the horizontal angle from the lens data sheet (typical values: 60–80° for fixed CCTV lenses, 90–110° for wide-angle ones). It sets the scale of every distance.
2. **Check a known distance.** Ask two people to stand a measured distance apart (2 m is convenient) in the middle of the scene. When the system decides who is who, the video shows the estimated gap between a man and a woman ("Mixing 2.5 m"). Set **Distance correction** to measured ÷ shown (2 ÷ 2.5 = 0.8). Leave it at 1 if the estimate is close.
3. **Rules.** Switch gender mixing or uniform off for this camera if it does not apply there, and set its **mixing distance** (5 m by default, from `UNISHIELD_MIXING_DISTANCE_M`). A rule switched off on the **Detection rules** page stays off on every camera.
4. **Zones.** Choose **Zones** on the camera and draw on its current picture:
   - **watch** zones: when a camera has any, only people standing inside one are checked (for example the footpath in front of the gate, not the public road behind it);
   - **ignore** zones: people standing there are never checked (a reception desk where visitors meet, a poster or screen showing people).

   People count where their feet are, so draw zones on the ground. The video outlines watch zones in teal and ignore zones in grey, and marks people outside them as "Not watched".

### Detection rules

The rules every camera applies are set by an administrator on the **Detection rules** page (`/policy`): gender mixing and uniform switched on or off for the whole site, how long a man and a woman must stay close before an event, the men's uniform in plain words, and how strictly it is judged. **Try it on a camera** shows, before saving, how the wording judges the people a running camera sees. Saved changes reach every running camera within a second and are recorded in the access log. The `UNISHIELD_MIXING_*` and `UNISHIELD_UNIFORM_*` settings in [`backend/.env.example`](../backend/.env.example) only fill in the rules on first start; see [models.md](models.md#changing-the-uniform).

### Evidence and retention

Each event keeps a snapshot, a close-up of every person and a clip of about seven seconds (three before the event, four after), played in the review queue. An event about the same people within a few minutes is counted on the earlier event (shown as **Seen 3×**) instead of filling the queue. On the **Evidence** card of the Detection rules page, an administrator switches clips on or off, sets the merge window and decides how many days evidence is kept: 90 by default, and 7 after an event is dismissed. A clean-up deletes expired evidence every hour and at once when the retention is shortened; the events themselves stay, so statistics and the review history remain complete. Set retention to what your institution's privacy policy allows.

**Disk space.** A clip is about 0.5 MB and a snapshot with its close-ups about 60 KB, so 100 events a day with clips take roughly 55 MB a day, or 5 GB for 90 days. The card shows the space evidence takes and the space left. When less than `UNISHIELD_EVIDENCE_MIN_FREE_MB` (1 GB) is free, clips pause and the card says so; snapshots go on.

Before relying on the system, record a few minutes from each camera position and check it with the [scenario runner](scenario-testing.md).

### Detection speed

The backend image runs on the CPU with ONNX Runtime: person detection with YOLOX-tiny and recognition with the INT8 SigLIP encoder. On a recent laptop processor a container reaches about 19 frames per second with about 80 ms from camera to screen. The start-up log and `/health/ready` name the engines. For more speed:

- **Intel graphics or NPU** (most Intel laptops and mini PCs): run the backend natively with `pip install -e ".[openvino]"` and the `gpu` model bundle (`python scripts/download_models.py`). On an Iris Xe laptop the full pipeline runs at about 27 frames per second with 55 ms from camera to screen.
- **NVIDIA GPU:** run the backend natively with `onnxruntime-gpu` installed in place of `onnxruntime`.
- **A smaller detector:** `UNISHIELD_PERSON_MODEL=yolox-nano` is about 40% faster than the default but misses more distant people.
- **Several CPU cores per camera:** set `UNISHIELD_INFERENCE_THREADS` to divide the cores between processes.

Speed figures for every model are in [models.md](models.md#speed).

## Configuration reference

The Compose settings are documented in [`.env.example`](../.env.example). Every backend setting (`UNISHIELD_*`) is listed in [`backend/.env.example`](../backend/.env.example) and can be added to the backend service's `environment` in `compose.yaml`.

| Setting | Default | Purpose |
| --- | --- | --- |
| `UNISHIELD_SECRET_KEY` | — (required) | Token-signing key |
| `POSTGRES_PASSWORD` | — (required) | Database password |
| `UNISHIELD_PUBLIC_URL` | `http://localhost:8080` | Address users open; checked on WebSocket connections |
| `UNISHIELD_SITE_ADDRESS` | `:80` | Proxy address: `:80`, or a domain for automatic HTTPS |
| `UNISHIELD_HTTP_PORT` / `UNISHIELD_HTTPS_PORT` | `8080` / `8443` | Host ports of the proxy |
| `UNISHIELD_COOKIE_SECURE` | `true` | HTTPS-only cookies (browsers accept them on `http://localhost`) |
| `UNISHIELD_CAMERA_ENABLED` | `false` | Open the cameras added on the monitoring page |
| `UNISHIELD_CAMERA_SOURCE` / `_ID` | empty / `camera-1` | Optional first camera, registered when none exists |
| `UNISHIELD_INFERENCE_ENGINE` / `_THREADS` | `auto` / `0` | Inference engine and CPU threads |
| `UNISHIELD_DETECTOR` / `UNISHIELD_PERSON_MODEL` | `general` / `yolox-tiny` | Perception stack and person detector size |
| `UNISHIELD_CAMERA_HFOV_DEG` | `70` | Lens field of view of that first camera |
| `UNISHIELD_MIXING_ENABLED` / `_DISTANCE_M` / `_MIN_SECONDS` | `true` / `5` / `1` | Gender-mixing policy on first start (then edited on the Detection rules page); the distance is the default for new cameras |
| `UNISHIELD_UNIFORM_ENABLED` / `_TOP` / `_BOTTOMS` | `true` / `white shirt` / `black trousers,grey trousers,dark grey trousers` | Uniform policy (men only) on first start, then edited on the Detection rules page. The image includes the text encoder, so any wording works |
| `UNISHIELD_EVIDENCE_CLIPS` / `UNISHIELD_EVENT_MERGE_MINUTES` | `true` / `5` | Event clips and the merge window for repeats, on first start (then edited on the Detection rules page) |
| `UNISHIELD_EVIDENCE_RETENTION_DAYS` / `UNISHIELD_DISMISSED_RETENTION_DAYS` | `90` / `7` | Days evidence is kept, and after a dismissal, on first start (then edited on the Detection rules page) |
| `UNISHIELD_EVIDENCE_MIN_FREE_MB` | `1024` | Clips pause while less disk space than this is free |
| `UNISHIELD_IMAGE_REGISTRY` / `UNISHIELD_VERSION` | `ghcr.io/muhammadtaimoorajmal` / `latest` | Which images to run |

## Building images yourself

```bash
docker build -f backend/Dockerfile -t unishield-backend .        # from the repository root
docker build -t unishield-frontend frontend
```

The web app calls the API on its own origin by default. To serve the API from a different address, build the frontend with `--build-arg NEXT_PUBLIC_API_URL=https://api.example.edu`, and set the backend's `UNISHIELD_CORS_ORIGINS` to the web app's origin. Both sites should share a registrable domain so the session cookies are first-party.
