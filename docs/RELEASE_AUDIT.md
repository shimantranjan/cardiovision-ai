# CardioVision AI release audit

Release base `be4952fcee9b6f02537565b7e1c106eb22e4e6e8` on `main` at the configured GitHub origin. This audit distinguishes code checks, observed runtime results, and platform limitations.

## Release inventory

| Area | Included files and changes |
| --- | --- |
| Frontend | Existing React pages, routing, viewer, presentation, charts, and reports. OLED palette and dark browser chrome reuse the theme tokens. The retinal artwork and hero styling are retained. System Settings shows mode, database status, and verified checkpoint loading. React Router is pinned to its patched version. |
| FastAPI | `app/` includes startup, request validation, storage, upload processing, model cache, reports, training jobs, and system readiness. Health now confirms database initialization and the optional readiness probe warms the active checkpoint. |
| ML and data | `src/` and `configs/` include the audit, bilateral patient loader, preprocessing, registered EfficientNet, explainability, vascular features, evaluation, and experiments. The portable manifest describes the approved demo assets. |
| Delivery | Both Dockerfiles, Nginx reverse proxy, base and research Compose files, CPU dependency constraints, ignore rules, cross-platform start/stop launchers, and optional artifact verification. |
| Tests | Python API, dataset, checkpoint, and deployment-asset tests. TypeScript, frontend unit tests, and browser coverage including OLED colors and the unchanged retinal image SHA-256. |
| Documentation | Team setup, Docker setup, architecture, onboarding, model and artifact audits, presentation readiness, and this report. Notebook source cells are preserved in the release snapshot. |

## Verification

| Gate | Observed result |
| --- | --- |
| Visual and native browser | Production Chrome verified all 10 routes, pure-black canvas, original light canvas, theme persistence, retinal artwork digest and styling, responsive layouts, real upload, Grad-CAM, history, PDF, and the eight-stage presentation. |
| Native build and tests | TypeScript and the production build passed. Six frontend and 32 Python tests passed. The final npm and pinned Python advisory scans reported zero known advisories after upgrading React Router, PostCSS, Vitest, Pillow, filelock, and setuptools. Native CPU API checks also exercised single and batch prediction, retained Grad-CAM, report and history access, deletion, vascular extraction, evaluation, and rejected training requests. |
| ML | All six local artifacts were inventoried. The selected frozen checkpoint passed strict state-dictionary, preprocessing, threshold, calibration, and evaluation provenance checks. Real native CPU and Apple MPS inference passed. CUDA was unavailable. [Model audit](MODEL_AUDIT.md) |
| Compose configuration | Base and research Compose configurations validated. Docker Desktop Engine 29.9.3 was available during the initial base test. |
| Base Docker startup | The initially built Linux ARM64 CPU API and Nginx images became healthy on an isolated alternate port. Empty model and dataset mounts correctly reported Application-Only mode. After attaching the verified three-file model bundle, the container loaded the checkpoint on CPU in Quick Demo mode. A direct check inside the container ran actual CPU inference and Grad-CAM without a dataset mount. |
| Research image and persistence | The research dependencies installed, but Docker failed to commit the layer because its internal build storage was read-only. A retry after unpausing returned the same error. Container prediction reached the CPU service, but persistence failed. A direct write probe confirmed the test container's Docker volume was read-only. The final readiness check now detects unwritable persistence and reports HTTP 503. |
| Clean clone | The committed source-only clone passed dependency installation, frontend build and tests, and native Application-Only startup with externally supplied diagnostic tooling. Its Docker one-click run stopped at the read-only Docker metadata store. A final clean-clone Docker run and end-to-end persistent prediction remain release gates. |
| Launcher compatibility | The macOS launcher ran up to the blocked Docker build. Independent shell simulations covered Darwin startup ordering, Linux handling, mode selection, readiness failure, browser handoff, and stop without removing volumes. Bash syntax passed. The Windows scripts were inspected statically. Windows and native Linux runtime tests remain outstanding. |
| Security and data | New release files were checked for credentials, patient identifiers, raw images, checkpoint binaries, and databases. The raw dataset and written manifests are excluded from the Git and Docker build source sets. The release snapshot clears execution outputs from the tracked notebook baseline. The working notebook files keep their original bytes. Historical Git ancestors retain their existing outputs. |

The frozen model's held-out ROC-AUC remains **0.705** and specificity remains **4.7%**. The separate full-backbone result of **0.840 ROC-AUC** is validation only. The checkpoint, cutoff, and evaluation results are unchanged.

## GitHub status

The configured `origin/main` matched the release base. The publication gate requires a successful final container build and runtime verification. See the current release commit status below.

- Local release implementation commit: `30130be8d9a05cd6f8a98e87dd52afcba84e5522`. The dependency and verification follow-up is in the same local branch.
- GitHub push: blocked pending the final Docker runtime and persistence gates.
