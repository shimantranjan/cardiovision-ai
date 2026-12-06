# Docker deployment architecture

```mermaid
flowchart LR
    Browser[Local browser] -->|127.0.0.1:8080| Frontend[Non-root Nginx]
    Frontend -->|UI| React[Production React bundle]
    Frontend -->|/api, /docs| API[Non-root FastAPI on api:8000]
    API --> Runtime[(Named runtime volume)]
    API --> Artifacts[Model and experiment bind mounts]
    API -->|Full Research| Audit[Host audit and manifest]
    API -->|Read-only in Full Research| Dataset[Existing host CIMT images]
```

Nginx serves the prebuilt Vite app with SPA fallback and proxies relative `/api/v1` requests to the Compose service `api`. The browser uses one origin. The API listens on the internal network and Compose publishes only the frontend port. The services have read-only container roots with temporary files under `/tmp`.

The backend uses Linux CPU PyTorch and TorchVision. `requirements-docker.txt` constrains the Docker dependency versions. The standard target installs application dependencies. The `research` target adds plotting and structured explanation dependencies for offline experiments. Native macOS development can continue to use MPS. Container CUDA requires a separate GPU-enabled build and host runtime.

Docker starts Nginx after the backend health check confirms that the initialized SQLite database can answer a query. The frontend check then verifies its static page and proxied API route. The launcher checks both services from inside the Compose network, confirms database status, and asks the API to load the selected checkpoint in its inference cache when available.

| State | Selected when | Available features |
| --- | --- | --- |
| Application-Only | Core services are ready and no compatible checkpoint is loaded | Dashboard, available experiment records, upload-based exploratory vascular analysis |
| Quick Demo | A compatible checkpoint loads and Full Research is inactive | Single and batch inference, Grad-CAM, prediction history, reports, recorded metrics |
| Full Research | The research container has a valid audit and manifest | Dataset intelligence, training jobs, experiments, and recorded evaluations. Inference additionally depends on an active compatible checkpoint. |

| Storage | Mount | Contents |
| --- | --- | --- |
| Named `runtime` volume | `/var/lib/cardiovision` | SQLite, prediction history, configured media, training logs, Torch cache |
| Host model folder | `/workspace/models` | Active checkpoint selection and authorized imported assets |
| Host experiment folder | `/workspace/experiments` | Checkpoint weights, experiment and evaluation reports |
| Host processed folder in Full Research | `/workspace/data/processed` | Audit and manifest |
| Host dataset folder in Full Research | Configured dataset root | Read-only medical images and metadata |

The production images contain application source, configuration, dependencies, and compiled frontend assets. The dataset, trained weights, private audit outputs, local databases, and `.env` values stay in host storage or the runtime volume. Reports are generated from retained records on demand. The API uses no external database service. Host uploads and checkpoint operations remain within the trusted local workspace.

See [Docker setup](DOCKER_SETUP.md) for startup commands and [the asset manifest](ASSET_MANIFEST.md) for compatible checkpoint files.
