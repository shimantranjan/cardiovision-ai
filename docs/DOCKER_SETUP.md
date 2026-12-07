# Run CardioVision with Docker

Install Docker Desktop on macOS or Windows, or Docker Engine with the Compose v2 plugin on Linux. Keep the checkout in a folder Docker can access. Docker supplies the application's Python, PyTorch, Node.js, and Nginx runtimes.

## Start and stop

Use `START_CARDIOVISION.command` on macOS, `START_CARDIOVISION.bat` on Windows, or `./scripts/start.sh` on Linux. The launcher checks Docker, builds or reuses the images, verifies the services and SQLite, and opens [CardioVision AI](http://localhost:8080). A localhost port override is available through `CARDIOVISION_PORT`.

Use the corresponding `STOP_CARDIOVISION` launcher or `./scripts/stop.sh`. To restart, run the start launcher again. Stopping preserves the Docker volume and the attached project folders.

The default Compose project runs in Application-Only mode with an empty checkout. Attach the compatible model and its experiment record to enable Quick Demo mode. The launcher verifies that the active checkpoint loads before advertising inference. See the [model asset manifest](ASSET_MANIFEST.md) for exact file locations and checksums.

## Full Research mode

In `.env`, set `CARDIOVISION_RESEARCH=1` and, if needed, point `CARDIOVISION_DATASET_HOST` at the local directory containing the existing CIMT dataset. The default is `data/raw/china_fundus_cimt/Fundus_CIMT_2903 Dataset`. The launcher attaches the dataset read-only, preserves the host audit outputs, and uses the research image. Full Research requires a validated audit and manifest.

For a manual Full Research launch on macOS or Linux, run the following from the repository root. Create the host processed directory at its configured location before Compose validates the bind mount.

```sh
mkdir -p data/processed
export CARDIOVISION_UID="$(id -u)" CARDIOVISION_GID="$(id -g)"
docker compose -f docker-compose.yml -f docker-compose.research.yml config --quiet
docker compose -f docker-compose.yml -f docker-compose.research.yml build
docker compose -f docker-compose.yml -f docker-compose.research.yml run --rm --no-deps api python -m scripts.asset_check --prepare
docker compose -f docker-compose.yml -f docker-compose.research.yml up -d --wait
docker compose exec -T api python -m scripts.verify_services
```

For Application-Only or Quick Demo mode, the same manual commands use only `docker-compose.yml` and need no processed directory. Windows users can leave the image UID and GID defaults unless their Docker setup requires explicit values. `.env.example` lists the supported settings. Store the optional bundle URL and its SHA-256 in your local `.env` only when a team-approved artifact is available.

## Diagnose startup

| Symptom | Check |
| --- | --- |
| Docker cannot connect | Finish Docker Desktop setup or start Docker Engine, then run `docker info`. |
| Docker reports a read-only filesystem | Check Docker Desktop storage and host disk space. A Desktop restart interrupts running containers. After recovery, rerun the launcher and verify that SQLite is writable. |
| The port is already allocated | Set `CARDIOVISION_PORT=8081` in `.env` and start again. |
| A bind mount cannot be created | Confirm the host folder exists and Docker can share it. The model and experiment folders default to `models/` and `experiments/`. |
| API cannot write a mounted artifact | Make sure the Docker image UID and GID match your user on POSIX hosts and that the mount is writable. Keep the IDs consistent across starts for the SQLite volume. |
| A service does not become healthy | Run `docker compose ps` and `docker compose logs --no-color --tail 80 api frontend`. |
| Model unavailable | Check `/api/v1/model/status` or confirm both checkpoint and experiment metadata from the asset manifest. |
| Dataset unavailable | Check the research mode flag, dataset host path, and `/api/v1/dataset/audit`. |

After startup, check [the browser-facing health endpoint](http://localhost:8080/api/v1/health) for API and database readiness and [the system status endpoint](http://localhost:8080/api/v1/system/status?verify_model=true) for checkpoint loading and mode. Open [interactive API documentation](http://localhost:8080/docs) through the same port as the dashboard.
