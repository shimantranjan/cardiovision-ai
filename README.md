# CardioVision AI

CardioVision AI is a local research workspace for studying whether retinal fundus photographs carry signals associated with a carotid intima-media thickness (CIMT) classification label. It combines EfficientNet-B0, exploratory vessel measurements, patient-level evaluation, and an interactive analysis dashboard. Its model outputs are intended for research use.

The research question is whether retinal image signals predict a CIMT-derived class on an independent patient split. The workspace lets a reviewer trace each prediction to the active checkpoint, inspect Grad-CAM and exploratory vascular features, and distinguish validation metrics from held-out evaluation.

## Get the source

Clone the repository. Follow the native installation below for a Docker-free setup.

```bash
git clone https://github.com/shimantranjan/cardiovision-ai.git
cd cardiovision-ai
```

A fresh checkout can run in Application-Only mode. Install the approved model bundle for Quick Demo inference. Full Research also requires access to the authorized dataset and a successful local audit. [Team setup](docs/TEAM_SETUP.md) · [Model assets](docs/ASSET_MANIFEST.md)

| Service | Docker URL | Native development URL |
| --- | --- | --- |
| Research dashboard | [localhost:8080](http://localhost:8080) | [127.0.0.1:5173](http://127.0.0.1:5173) |
| Backend health | [localhost:8080/api/v1/health](http://localhost:8080/api/v1/health) | [127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health) |
| Interactive API docs | [localhost:8080/docs](http://localhost:8080/docs) | [127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) |

## Install and run without Docker

Use Python 3.11 or later and Node.js 22 or later. From the repository root, create an environment and install the API and frontend dependencies. On Windows, use `py -3.11 -m venv .venv` and activate it with `.\.venv\Scripts\Activate.ps1` in PowerShell.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm --prefix frontend ci
```

### Start the backend

Run the following command from the repository root with the Python environment active.

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Check that the backend and database are ready, or try the API from your browser. [Backend health](http://127.0.0.1:8000/api/v1/health) · [Interactive API documentation](http://127.0.0.1:8000/docs)

### Start the frontend

Run this command in a second terminal from the repository root.

```bash
npm --prefix frontend run dev -- --host 127.0.0.1
```

Vite serves the dashboard on port 5173 and proxies API requests to the backend on port 8000. Use `requirements-training.txt` for training and plotting, `requirements-notebooks.txt` for notebooks, and `requirements-dev.txt` for backend tests. Run `python -m src.data` separately when the authorized research dataset is available. [Dashboard](http://127.0.0.1:5173)

### Environment configuration

Defaults work without a local `.env` file. For native startup, set any overrides in the terminal before starting the relevant process. Compose and the launchers read an optional `.env` copied from the template. [Environment template](.env.example)

| Variable | Purpose |
| --- | --- |
| `CARDIOVISION_DATASET_ROOT` | Native path to the existing authorized dataset |
| `CARDIOVISION_CONFIG` | Native path to a YAML configuration file |
| `CARDIOVISION_RUNTIME_DIR` | Native path for private SQLite and retained media |
| `CARDIOVISION_PROXY_TARGET` | Vite API target when using a nondefault backend URL |
| `CARDIOVISION_ORIGINS` | API allowlist for browser requests, including the frontend URL if it uses a nondefault port |
| `CARDIOVISION_MEDIA_RETENTION_HOURS` | Saved image and Grad-CAM retention in hours, with a default of zero |
| `CARDIOVISION_PORT` | Docker dashboard and API port, with a default of 8080 |
| `CARDIOVISION_RESEARCH` and `CARDIOVISION_DATASET_HOST` | Enable the Docker research launcher and point it to the authorized host dataset |

### Model requirements

The approved demo uses a right-eye EfficientNet-B0 checkpoint, its matching experiment record, and the active model pointer. Obtain all three files through authorized team storage and check their hashes before installing them at the documented paths. The bundle enables uploaded-image inference without the training dataset. [Asset manifest and checksums](docs/ASSET_MANIFEST.md)

After startup, verify that the checkpoint loads. [System Settings](http://127.0.0.1:5173/settings) · [Model readiness endpoint](http://127.0.0.1:8000/api/v1/system/status?verify_model=true)

## Dataset and reproducibility

The default dataset path is `data/raw/china_fundus_cimt/Fundus_CIMT_2903 Dataset/`. The audit discovers `data_info.json` recursively under the configured root and uses its parent directory for the eye files. The metadata is an object keyed by numeric patient ID. Each record carries `gender`, `thickness`, `label`, `group`, `True_age`, `age`, `left_eye`, and `right_eye`. Numeric labels map to `0 = Normal` and `1 = Abnormal`. The audit verifies the codes and records the observed thickness range for each class. The manifest includes eye filenames, labels, patient IDs, split assignments, eligibility, and file fingerprints.

| Audit result | Observed value |
| --- | ---: |
| Valid patient records | 2,903 |
| Normal / Abnormal | 849 / 2,054 |
| Fully decoded RGB PNG images, 512 × 512 | 5,806 |
| Missing / corrupt / unreferenced images | 0 / 0 / 0 |
| Exact duplicate-image groups | 4 |
| Patients excluded from modeling | 3 |

The four identical-image groups form two bilateral patient pairs, both within the historical training partition. The audit excludes both patients in the conflicting-label pair and one patient in the same-label pair. It preserves the original seeded stratification and records every exclusion. Neither a patient nor identical decoded image content crosses a split. The real manifest was regenerated byte for byte.

| Split | Assigned patients | Eligible patients |
| --- | ---: | ---: |
| Training | 2,322 | 2,319 |
| Validation | 290 | 290 |
| Test | 291 | 291 |

Audit and manifest artifacts are under `data/processed/china_fundus_cimt/`. Both are private and Git-ignored. The application exposes aggregate audit findings. Training checks that the metadata and manifest still match the audit, validates each image's fingerprint as it is opened, and streams image tensors in configurable batches. Raw files are read in place. Set `CARDIOVISION_DATASET_ROOT` to point at another local root or `CARDIOVISION_CONFIG` to use another YAML configuration. Relative paths in YAML resolve from the repository root.

## Architecture

```mermaid
flowchart LR
    RAW[Local fundus PNGs and metadata] --> AUDIT[Read-only audit and patient manifest]
    AUDIT --> LOADER[Hash-checked batched loader]
    LOADER --> TRAIN[EfficientNet and classical experiments]
    TRAIN --> VAL[Validation calibration and threshold selection]
    VAL --> REG[Versioned checkpoint registry]
    VAL --> EVAL[One-time patient holdout]
    REG --> API[FastAPI inference and Grad-CAM]
    EVAL --> API
    AUDIT --> API
    API <--> DB[(SQLite)]
    API <--> UI[React research dashboard]
```

### Application components

| Layer | Implementation |
| --- | --- |
| Frontend | React and TypeScript run in Vite during development. React Router connects the dashboard, analysis, experiments, and presentation flow. The typed API client and TanStack Query load records, and Recharts presents experiment metrics. Nginx serves the production bundle and proxies API requests on the same origin. |
| Backend | FastAPI and Pydantic expose versioned endpoints in `app/main.py`. `app/services.py` validates uploads and reuses the selected inference model. `app/database.py` persists records with SQLAlchemy and SQLite, and `app/training.py` supervises background jobs. |
| Research | PyTorch and TorchVision provide EfficientNet-B0 and Grad-CAM. OpenCV supports image quality and vascular processing. Scikit-learn supports classical experiments. `src/data` verifies image metadata and patient splits, and `src/evaluation` records validation and held-out results. |

### API endpoints

| Workflow | Endpoint under `/api/v1` |
| --- | --- |
| Verify readiness | `GET /health`, `GET /system/status?verify_model=true` |
| Review the audited dataset | `GET /dataset/audit` |
| Analyze an image | `POST /predictions`, `POST /vascular/analyze` |
| Open analysis records | `GET /predictions/history`, `GET /predictions/{id}/report` |
| Run experiments and view metrics | `POST /training/jobs`, `GET /experiments`, `GET /evaluation/metrics` |

For upload fields, response schemas, and dataset, model, and logging routes, see the [API reference](docs/API.md).

### Train and evaluate

The default configuration uses the right eye, 224 × 224 ImageNet normalization, training augmentation, class-weighted cross entropy, AdamW, validation ROC-AUC checkpoint selection and learning-rate scheduling, and early stopping. The right-eye baseline, left-eye protocol, and bilateral patient aggregation use the same audited splits. For bilateral evaluation, per-eye logits are averaged by patient before calibration and metrics. The single-eye upload workflow accepts compatible single-eye checkpoints.

```bash
python -m src.training.train --experiment-id right-eye-baseline
python -m src.models.registry --experiment-id right-eye-baseline
```

Use `--device auto`, `--device mps`, `--device cuda`, or `--device cpu`. ImageNet initialization uses cached weights when available. Pass `--no-pretrained` for a deliberate training-from-scratch experiment or `--freeze-backbone` to train only the classifier head. The Training Center submits real background jobs and can activate a completed single-eye checkpoint. The command line also supports validation threshold objectives `f1` and `sensitivity`.

When the analysis protocol and checkpoint are frozen, evaluate the final selected model once. This workspace already recorded the holdout for `audited-frozen-b0`; the ledger returns the existing result if the command is repeated for that checkpoint and prevents selection of another checkpoint on this exact manifest. Develop competing models on training and validation. Use an independent cohort to compare final models on unseen patients.

```bash
python -m src.evaluation.evaluate --experiment-id audited-frozen-b0
```

Artifacts include checkpoint weights, dataset and split fingerprints, training history, calibration, the classification threshold, aggregate metrics, confidence intervals, and plots. Evaluation includes accuracy, balanced accuracy, sensitivity, specificity, precision, F1, macro F1, ROC-AUC, average precision, the confusion matrix, Brier score, expected calibration error, and supported subgroups.

### Vascular and fusion experiments

Green-channel enhancement, adaptive thresholding, connected-component filtering, and thinning estimate seven exploratory vessel features. The workspace can display a candidate mask, skeleton-derived measurements, and training cohort comparisons. The extracted features are sensitive to image quality and processing parameters.

Classical experiments support Random Forest, Extra Trees, histogram gradient boosting, and RBF-SVM. The feature modes include vascular measurements, EfficientNet embeddings, `True_age` and `gender` as a separately documented structured-only research control, and image–vascular fusion with optional structured inputs. Preprocessing and estimators fit on training patients. Calibration and threshold selection use validation. SHAP is available for supported tree-based structured features. CIMT thickness, group, and raw record identifiers are excluded from predictors.

```bash
python -m src.training.classical --features vascular --algorithm extra_trees
python -m src.training.classical --features fusion --algorithm svm \
  --encoder-experiment-id audited-frozen-b0
```

### Inference, explainability, and history

Upload a JPG or PNG in Retinal Analysis. The API checks actual file content and dimensions, preprocesses with the active checkpoint's configuration, and returns both class probabilities, the checkpoint threshold, quality warnings, and uncertainty indicators. Grad-CAM can display or export image areas contributing to the model class score. The workspace includes prediction history, a printable report, and an optional vessel analysis independent of inference.

```bash
curl --fail http://127.0.0.1:8000/api/v1/model/status
curl --fail -X POST http://127.0.0.1:8000/api/v1/predictions \
  -F 'file=@/path/to/local-fundus.png' -F eye=right -F explain=true -F vascular=true
```

The API persists analysis metadata locally. The default media retention is zero hours. Set `CARDIOVISION_MEDIA_RETENTION_HOURS` before starting the API to retain preview and Grad-CAM media for saved reports, and delete saved analyses through the API when needed. Review [.env.example](.env.example) and [API documentation](docs/API.md) for the available settings.

## Performance record

| Experiment | Partition | Patients | ROC-AUC | Accuracy |
| --- | --- | ---: | ---: | ---: |
| EfficientNet-B0, one frozen-backbone epoch | Validation | 290 | 0.6455 | 71.72% |
| EfficientNet-B0, one frozen-backbone epoch | Held-out test | 291 | 0.7048 | 71.82% |
| EfficientNet-B0, one full-backbone epoch via the training API | Validation | 290 | 0.8398 | 82.07% |
| Extra Trees, vascular features | Validation | 290 | 0.7127 | 74.48% |
| Random Forest, age and gender metadata | Validation | 290 | 0.8677 | 82.07% |

The frozen EfficientNet test result had 52.11% balanced accuracy, 99.51% sensitivity, and 4.71% specificity at a threshold of 0.34516. Its ROC-AUC 95% bootstrap interval was 0.6335–0.7738. The F1-selected threshold classified 286 of 291 patients as Abnormal. The separate full-backbone checkpoint achieved 78.02% balanced accuracy and 68.24% specificity on validation. The local active checkpoint remains the frozen experiment with recorded test results. See the [model card](docs/MODEL_CARD.md) for interpretation.

The original model-improvement notebook reports 85.38% ROC-AUC and 77.66% accuracy at its default operating point. It reports 82.13% accuracy in a separate threshold experiment. Those historical notebook results have not been independently reproduced. The original exploratory vascular notebook used test-derived data for model development. Its results are retained as historical research records.

## Screenshots

![Light research overview with real dataset and model results](docs/screenshots/overview.png)

![Dark research overview](docs/screenshots/overview-dark.png)

### Academic presentation

Choose **Present** in the header to begin the guided sequence. Advance through the overview, dataset audit, retinal upload, prediction, Grad-CAM, vascular measurements, model evaluation, and report. For the live analysis, use an eligible fundus photograph and select **Generate Grad-CAM** and **Extract vascular measurements**. The current analysis travels with the presentation within the browser tab. Saved media across browser reloads follows the backend retention setting.

See the [final presentation checklist](docs/FINAL_PRESENTATION_CHECKLIST.md) for verified workflows, limitations, and startup commands.

The header also offers **Light**, **Dark**, and **System** appearances. The overview artwork was generated with the built-in image tool from the prompt below and is stored at [`frontend/public/retina-hero.webp`](frontend/public/retina-hero.webp). It is a decorative research illustration.

<details>
<summary>Overview artwork prompt</summary>

> Stylized-concept, a wide editorial hero background for CardioVision AI, an academic retinal intelligence research dashboard. Generate a single abstract retinal fundus sphere viewed straight on, translucent midnight blue glass with extremely fine organic branching teal and cyan retinal vessels, restrained ice-blue highlights. Art directed like a sophisticated medical journal illustration, tactile and tiered depth, quiet precision, minor optical rings and wafer-thin instrument markings outside the sphere, grounded in near-black midnight navy (#0b2027). Keep the sphere and all interesting detail in the right half, sphere centered at 74 percent width and 50 percent height, left half flat deep midnight with extensive clean negative space for UI typography overlay. View as an editorial scientific visualization, explicitly abstract and nonphotographic, no labels, no text, no numbers, no logos, no patient image, no warm tones, no saturated neon, no graphical user interface, no projector grid covering the left half. Landscape crop that can be masked to right 50 percent of hero.

</details>

## Project layout

| Path | Purpose |
| --- | --- |
| `app/` | FastAPI, job execution, and SQLite persistence |
| `frontend/` | React and TypeScript dashboard |
| `src/data/` | Audit, reproducible manifest, image preprocessing, and loading |
| `src/models/`, `src/training/`, `src/evaluation/` | Model registry, image and classical training, Grad-CAM, and evaluation |
| `configs/` | Shared dataset and baseline configuration |
| `experiments/`, `models/` | Local research artifacts and active model registry |
| `notebooks/` | Original research records |
| `docs/` | API, model card, and research notes |

## Docker setup

> **Verification status as of 9 December 2026.** The base and research Compose configurations validated. Final image builds failed because Docker Desktop's internal containerd `meta.db` was on a read-only filesystem. The host had about 1.4 GiB free at the last attempt. Final container startup, health, and persistence remain unverified. The native installation above is the verified path for this source release. [Release audit](docs/RELEASE_AUDIT.md)

Install Docker Desktop on macOS or Windows, or Docker Engine with the Compose v2 plugin on Linux. The default configuration works without a local `.env`. From the repository root, start the base deployment with Docker already running.

```bash
docker compose up --build --wait
```

The launchers prepare assets, wait for service readiness, and open the dashboard. Double-click `START_CARDIOVISION.command` on macOS or `START_CARDIOVISION.bat` on Windows, or use the shell launcher on macOS or Linux.

```bash
./scripts/start.sh
# To use a configured local dataset:
./scripts/start.sh --research
# Preserve history and artifacts when stopping:
./scripts/stop.sh
```

The production frontend proxies `/api` to the internal API service. Docker uses CPU PyTorch and a persistent SQLite volume. The research override mounts the configured host dataset read-only. When using manual Compose commands with private host mounts on macOS or Linux, first run `export CARDIOVISION_UID="$(id -u)" CARDIOVISION_GID="$(id -g)"`. The launchers set these IDs automatically. [Docker setup](docs/DOCKER_SETUP.md) · [Deployment architecture](docs/DEPLOYMENT_ARCHITECTURE.md)

If startup fails, run `docker info`, `docker compose ps --all`, and `docker compose logs --no-color --tail 80 api frontend`. Set `CARDIOVISION_PORT=8081` in `.env` if another service already uses port 8080. Use System Settings or the readiness endpoints above to check SQLite, the active checkpoint, and the dataset. [Team troubleshooting](docs/TEAM_SETUP.md#troubleshooting)

## Tests

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
npm --prefix frontend test
npm --prefix frontend run lint
npm --prefix frontend run build
```

With both local servers running against the verified dataset, use `npm --prefix frontend run test:browser`. Install Chromium for the browser driver or set `CHROME_PATH` to an installed Chrome binary. Set `CARDIOVISION_TEST_FUNDUS` to an eligible training image to exercise real inference, Grad-CAM, reports, and the complete presentation. The browser checks all routes, theme persistence and system preference, keyboard controls, responsive layouts, API connectivity, file validation, and offline states.

## Team contributions and privacy

1. Work on a branch based on the team's current `main`. Keep changes scoped to the feature or fix and preserve other contributors' local work.
2. Run the relevant tests above and record the environment and results in the change description. Use synthetic fixtures for public tests.
3. Review `git diff` before staging, stage specific files, then inspect `git diff --cached` and the staged file list before sharing the change. Notebook contributions should contain source and approved aggregate results. Clear patient-linked cell outputs from the proposed Git version and keep the original research copy in authorized storage.

Keep raw images, patient-linked manifests and outputs, private reports, local databases, checkpoints, and `.env` values in authorized local or team storage. Use the checked-in `.env.example` for shared configuration examples. Upload images only within the trusted local workspace. The default media retention is zero hours, and Docker publishes the dashboard on the host loopback interface.

## Research limitations and roadmap

The dataset has a class imbalance and represents one source cohort. Duplicate-image checks cover exact bytes and decoded pixels. Prospective quality validation, near-duplicate similarity review, protocol comparisons on independent cohorts, robust OOD validation, and clinical generalizability remain research work. A CIMT classification probability describes this model and dataset, and has no established interpretation as an ASCVD or 10-year risk estimate. See the [research roadmap](docs/ROADMAP.md).

**Shimant Ranjan** · Computer Science & Engineering
