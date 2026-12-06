# CardioVision API

The local FastAPI service listens on `127.0.0.1:8000`. Open [interactive OpenAPI documentation](http://127.0.0.1:8000/docs) for request and response schemas.

| Operation | Endpoints under `/api/v1` |
| --- | --- |
| Runtime and active checkpoint | `GET /health`, `GET /system/status`, `GET /model/status` |
| Aggregate dataset status | `GET /dataset/summary`, `GET /dataset/audit`, `GET /dataset/distribution` |
| Single and batch inference | `POST /predictions`, `POST /predictions/batch` |
| History and reports | `GET /predictions/history`, `GET` or `DELETE /predictions/{id}`, `GET /predictions/{id}/explainability`, `GET /predictions/{id}/report` |
| Vascular research | `POST /vascular/analyze`, `GET /vascular/features` |
| Background experiments | `POST /training/jobs`, `GET /training/jobs/{id}`, `GET /training/jobs/{id}/logs` |
| Experiment registry | `GET /experiments`, `GET /experiments/{id}`, `POST /experiments/{id}/promote` |
| Recorded evaluation | `GET /evaluation/metrics`, `/confusion-matrix`, `/roc-curve`, `/precision-recall`, `/calibration-curve`, `/thresholds` |

Prediction requests use multipart form data with a binary `file` or repeated `files`. The optional `eye` may be `left`, `right`, or `unknown`. Boolean `explain` and `vascular` request Grad-CAM and vessel features. A single-eye model rejects known inputs from the opposite eye. Batch results contain a response or an error for each item. Typical errors include `413` for a request exceeding the upload size limit, `422` for invalid image content or options, and `503` when no compatible checkpoint is active.

History filters support `limit`, `offset`, `label`, and `search`. Authentication and multi-user accounts are outside the local workspace design. Deploy within a trusted environment.

Training requests accept the architecture, eye mode, epochs, batch size, learning rate, device, seed, ImageNet initialization, backbone freezing, and threshold objective. A successful submission returns `202` with a job ID. An unavailable audit or concurrent job returns `409`. Check the job status and log offset as it runs. Activate a completed compatible checkpoint through experiment promotion. Neither a training request nor a promotion runs the held-out evaluation.

Evaluation responses have `available`, `experiment_id`, `split`, and `data`. Query `split=validation` or `split=test` and optionally set `experiment_id`. Curves and plots come only from recorded evaluation artifacts, and threshold comparisons always use validation data.

SQLite and job logs live in the configured private runtime directory. Saved Grad-CAM images are available only while configured retention is active. Print-ready reports include retained images where available. Uploaded filenames and raw dataset patient identifiers are omitted from persistent prediction metadata.

| Environment variable | Default |
| --- | --- |
| `CARDIOVISION_CONFIG` | Repository `configs/baseline.yaml` |
| `CARDIOVISION_DATASET_ROOT` | `data/raw/china_fundus_cimt/Fundus_CIMT_2903 Dataset` |
| `CARDIOVISION_RUNTIME_DIR` | `api/` under the configured audit output directory |
| `CARDIOVISION_MEDIA_RETENTION_HOURS` | 0 |
| `CARDIOVISION_MAX_UPLOAD_BYTES` | 10 MiB |
| `CARDIOVISION_MAX_BATCH` | 8 files |
| `CARDIOVISION_ORIGINS` | Localhost and loopback on port 5173 |
| `CARDIOVISION_TRUSTED_HOSTS` | `localhost,127.0.0.1,[::1]` |
