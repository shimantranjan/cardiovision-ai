# Run CardioVision AI on your computer

Each team member runs a private copy on their own computer. The launcher builds and starts the services in Docker, checks that they respond, and opens the browser. The application listens at [http://localhost:8080](http://localhost:8080) by default.

## One-time setup

1. Install Docker Desktop with Compose v2 on a compatible macOS or Windows system. On Linux, install Docker Engine with the Compose v2 plugin and make sure your normal account can access it.
2. Clone the team's CardioVision AI repository from GitHub using the commands below. Open the folder containing `START_CARDIOVISION.command` and `START_CARDIOVISION.bat`.
3. For real retinal inference, obtain the authorized model bundle and checksum from the team. Follow the [asset installation instructions](ASSET_MANIFEST.md).
4. For full research, obtain the CIMT dataset through authorized team storage and enable research mode as described below.

```bash
git clone https://github.com/shimantranjan/cardiovision-ai.git
cd cardiovision-ai
```

Docker supplies the application dependencies. On the first launch, building the images uses internet access and Docker disk space. A working `.env` is optional. Copy `.env.example` to `.env` when you need a different port, artifact location, retention setting, or research mode.

## Start, stop, and restart

| System | Start | Stop |
| --- | --- | --- |
| macOS | Double-click `START_CARDIOVISION.command` | Double-click `STOP_CARDIOVISION.command` |
| Windows | Double-click `START_CARDIOVISION.bat` | Double-click `STOP_CARDIOVISION.bat` |
| Linux | Run `./scripts/start.sh` in the repository | Run `./scripts/stop.sh` |

If Docker Desktop is installed but stopped, the macOS and Windows start launchers open it and wait for the Engine. Complete any first-run Docker Desktop prompts. On Linux, start the Engine first if it is stopped.

For a manual base launch with Docker already running, use `docker compose up --build --wait` from the repository root. When manually attaching private host files on macOS or Linux, first run `export CARDIOVISION_UID="$(id -u)" CARDIOVISION_GID="$(id -g)"`. The launcher handles these IDs, asset preparation, and browser startup.

The launcher prints the actual browser URL after it verifies the frontend and API. The default URL applies to the computer where you started the launcher. Each teammate opens that address on their own computer. To restart, run the stop launcher and then the start launcher. Stopping preserves the application database, prediction history, authorized local files, and experiment artifacts. Use `./scripts/start.sh --no-browser` on a headless Linux host, or run `START_CARDIOVISION.bat -NoBrowser` in Command Prompt.

| Browser check | Default URL |
| --- | --- |
| Dashboard | [localhost:8080](http://localhost:8080) |
| Backend health and database readiness | [localhost:8080/api/v1/health](http://localhost:8080/api/v1/health) |
| Interactive API documentation | [localhost:8080/docs](http://localhost:8080/docs) |

## Choose the available workflow

| Mode | What is available |
| --- | --- |
| Application Only | Workspace, API, and available model-independent features. Missing checkpoint and dataset features are identified in the interface. |
| Quick Demo | Real retinal predictions, Grad-CAM, vascular analysis, and saved research outputs with an approved checkpoint that the API can load. |
| Full Research | Quick Demo functions if a compatible checkpoint is installed, plus dataset audit, patient split verification, training, and evaluation when the mounted dataset passes the audit. |

Open **System Settings** to see the mode and actual model and dataset status. An operating mode never implies that a model or dataset is available when its check failed.

### Quick Demo with a team checkpoint

Use the artifact locations in the [asset manifest](ASSET_MANIFEST.md). The active marker, model checkpoint, and corresponding aggregate experiment metadata travel together. For an approved archive, set both `CARDIOVISION_MODEL_BUNDLE_URL` and `CARDIOVISION_MODEL_BUNDLE_SHA256` in `.env`. The launcher verifies the checksum before installation. Use only the URL and SHA-256 provided by the team and keep `.env` private. Local compatible artifacts take precedence.

After successful startup, use **Retinal Analysis** to upload an authorized fundus image. Select **Generate Grad-CAM** to include an explanation. The application saves prediction metadata locally. To retain image and explanation media for reopening saved reports, set `CARDIOVISION_MEDIA_RETENTION_HOURS` as appropriate for the authorized images before starting. You can print supported reports to PDF from the browser.

### Full Research with the local dataset

The default location is `data/raw/china_fundus_cimt/Fundus_CIMT_2903 Dataset/`. The dataset directory contains `data_info.json` and fundus images. If the authorized dataset is already available elsewhere on your computer, set `CARDIOVISION_DATASET_HOST` to its existing folder. Use a Windows path such as `C:/Research/Fundus_CIMT_2903 Dataset` and enclose values containing spaces in double quotes in `.env`. Docker mounts the selected dataset read-only. Startup prepares a current audit when the dataset is present. Keep the dataset and generated manifests out of Git.

Set `CARDIOVISION_RESEARCH=1` in `.env` for daily one-click research startup. To request research mode for a single launch, run `./scripts/start.sh --research` in Terminal on macOS or Linux, or `START_CARDIOVISION.bat -Research` in Windows Command Prompt. When the configured dataset folder is missing, the launcher starts the available application features and reports the missing folder. A failing dataset audit leaves research training gated.

## Troubleshooting

Run the following Docker commands from the repository root. Where indicated, add `-f docker-compose.yml -f docker-compose.research.yml` after `docker compose` to see the full research configuration.

| What happened | What to check |
| --- | --- |
| Docker command was unavailable | Install Docker Desktop or Engine and Compose v2. Run `docker version` and `docker compose version`. |
| Docker Engine did not start | Open Docker Desktop and finish startup prompts. On Linux, try `sudo systemctl start docker` where systemd is installed. Run `docker info`. |
| Docker context points elsewhere | Run `docker context ls` and select your local Desktop or Engine context. |
| Existing app uses port 8080 | Set `CARDIOVISION_PORT=8081` in `.env`, then start again. See the launcher output for the URL. |
| macOS reports permission denied | In Terminal at the repository root, run `chmod +x START_CARDIOVISION.command STOP_CARDIOVISION.command scripts/*.sh`. |
| Checkpoint is missing or fails to load | Confirm the model files and approved checksum in the [asset manifest](ASSET_MANIFEST.md). Open `http://localhost:8080/api/v1/system/status?verify_model=true` using your actual configured port. |
| Dataset is unavailable | Check `CARDIOVISION_RESEARCH=1`, the directory path in `.env`, and Docker Desktop file sharing for the selected path. Read the aggregate audit state in **Dataset Intelligence**. |
| Backend startup or API failure | Run `docker compose ps --all` and `docker compose logs --no-color --tail 100 api frontend`. Check [API health](http://localhost:8080/api/v1/health) using your configured port. |
| Frontend connection error | Run `docker compose port frontend 8080`, then open the reported port in your browser. Check `docker compose logs --tail 100 frontend api`. |
| Image upload or inference failed | Confirm the checkpoint loaded using the status URL above. See the UI's validation message and run `docker compose logs --tail 100 api`. |
| Docker reports insufficient disk space | Run `docker system df`. In Docker Desktop, review the disk image limit and free space on the drive holding Docker and your clone. Preserve the project's data volume. |

See the [deployment details](DOCKER_SETUP.md) for Compose commands, mounts, and persistent storage.
