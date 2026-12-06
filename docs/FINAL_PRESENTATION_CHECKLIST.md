# Final presentation readiness checklist

Audit date **7 December 2026**. The audit used the local dataset, installed Chrome, and the production frontend build against the FastAPI service. Inference and history checks used an isolated database and an eligible training image. Checkpoint and held-out ledger fingerprints matched the recorded artifacts.

## Start locally

Run these commands from the repository root. Use Python 3.11 and Node.js 22 or later. The Python install step is required if the environment is missing the API or training dependencies.

```bash
if [ ! -x .venv/bin/python ]; then python3.11 -m venv .venv; fi
source .venv/bin/activate
python -m pip install -r requirements-training.txt
npm --prefix frontend ci
```

Startup uses the existing audit, patient manifest, and active checkpoint. The dataset root is `data/raw/china_fundus_cimt/Fundus_CIMT_2903 Dataset/`. If the audit files are missing or stale, regenerate them locally with `python -m src.data` before the presentation.

**Terminal 1**

```bash
source .venv/bin/activate
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2**

```bash
npm --prefix frontend run build
npm --prefix frontend run preview -- --host 127.0.0.1 --port 5173 --strictPort
```

**Confirm both services are ready**

```bash
curl --fail --silent --show-error http://127.0.0.1:8000/api/v1/health
curl --fail --silent --show-error http://127.0.0.1:5173/api/v1/model/status
```

The model status should return `available: true` and experiment `audited-frozen-b0`. Open the [dashboard](http://127.0.0.1:5173) and [API documentation](http://127.0.0.1:8000/docs).

## Presentation sequence

1. Open **Present** and confirm the Overview shows API connectivity, an available checkpoint, and the specificity warning.
2. Show the verified **Dataset Intelligence** audit and the distinct assigned and eligible counts.
3. Upload a consented image suitable for the active right-eye model. Select **Generate Grad-CAM** and **Extract vascular measurements**, then analyze it in the same browser tab.
4. On **Prediction Results**, explain the model output scores, the checkpoint's cutoff, and the uncertainty values. OOD status is **Not assessed**.
5. Compare the original image and heatmap in **Grad-CAM Explainability**. The highlighted regions indicate contributions to the model score.
6. Show **Vascular Analysis** and identify the mask and seven derived measurements as exploratory.
7. In **Model Performance**, select `audited-frozen-b0` and **Held-out test**. Point out 4.7% specificity and 52.1% balanced accuracy along with ROC-AUC. The separate full-backbone experiment has a validation ROC-AUC of 0.840.
8. Open the **Research Report**, then use **Print or save PDF**. Print before reloading if the report should include images and retention is zero hours.

## Verified workflows

| Check | Result |
| --- | --- |
| Routes and layout | Chrome loaded all ten pages with live API data. All ten fit 1440 px and 390 px in both themes and 320 px in dark mode. The browser suite also checked key routes at 1180 px and 850 px and operated the mobile navigation drawer. |
| Appearance | Light, dark, and system preferences were exercised. Dark mode persisted after reload, and system mode followed operating-system theme changes. |
| Presentation | All eight stages navigated in order. A real inference run started during the Retinal Analysis stage and flowed through Results, Grad-CAM, Vascular Analysis, Performance, and the report. |
| Analysis and uncertainty | A valid PNG produced both scores, the stored decision cutoff and the expected class. The displayed entropy and distance to cutoff matched the values calculated from the response. OOD displayed **Not assessed**. An unsupported file type was rejected. |
| Grad-CAM | The assigned class matched the target used for attribution. Original and heatmap aspect ratios matched, and the overlay layers shared the same bounds across desktop, tablet, and mobile widths. Opacity, zoom, reset, the expanded view, and Escape were exercised. |
| Vascular analysis | Both prediction and standalone extraction returned seven values. The standalone view rendered the candidate mask and overlay, and the training-cohort correlations loaded. |
| Evaluation | The API and UI distinguished validation from held-out test artifacts. Selecting held-out test for the full-backbone model displayed an empty state. Overview and held-out Performance both displayed the 4.7% specificity warning. |
| History and PDF | A real result persisted in History and was successfully deleted through its confirmation dialog. Browser printing produced a two-page A4 PDF with three figures and the decision threshold, uncertainty, and vascular measurements. The light and dark print variants were visually reviewed with a synthetic image. |
| Browser console and requests | Chrome reported zero console errors and zero failed HTTP responses in the successful audited flows. The browser suite separately exercised intentional API unavailability. |
| Build and tests | The production build, TypeScript check, 6 frontend unit tests, and 26 Python tests passed. |

The audit corrected input-check reporting for checkpoints without recorded source dimensions, contained the Training Center's narrow-screen overflow, and kept PDF paper backgrounds white in dark mode. The active threshold, checkpoint and recorded evaluation remained the same.

## Checkpoint evidence and limitations

| Experiment | Partition | Patients | ROC-AUC | Accuracy | Specificity |
| --- | --- | ---: | ---: | ---: | ---: |
| `audited-frozen-b0`, active frozen backbone | Validation | 290 | 0.645 | 71.7% | 5.9% |
| `audited-frozen-b0`, active frozen backbone | Held-out test | 291 | 0.705 | 71.8% | **4.7%** |
| `f3464a34-77b9-46e2-a509-461748223bc6`, full backbone | Validation | 290 | 0.840 | 82.1% | 68.2% |

- At the active cutoff of `0.345163691864999`, the model correctly classified **4 of 85 Normal cases**. It assigned the Abnormal class to the other 81. Held-out sensitivity was 99.5%, balanced accuracy was 52.1%, and the ROC-AUC 95% bootstrap interval was 0.633–0.774. The 0.840 result has no held-out evaluation.
- The output describes a CIMT-derived research classification. Formal OOD assessment and external clinical validation remain unavailable. The active checkpoint supports technical image quality checks. Its metadata lacks source dimensions for an additional comparison.
- The audit recorded 2,903 patients and 5,806 valid images. Three duplicate-linked training records are excluded from modeling. The eligible train, validation, and test counts are 2,319, 290, and 291.
- Saved report metadata persists locally. With zero-hour media retention, the session can show its current images and Grad-CAM. Reopening the saved record later provides metadata. If retention is appropriate for the demonstration, set `CARDIOVISION_MEDIA_RETENTION_HOURS=1` before starting the API.

## Docker presentation

This checklist records the native presentation audit. The team deployment uses the Docker launcher and publishes the workspace at [http://localhost:8080](http://localhost:8080) by default. For current container verification, asset setup, and startup commands, see the [release audit](RELEASE_AUDIT.md) and [Docker setup](DOCKER_SETUP.md).
