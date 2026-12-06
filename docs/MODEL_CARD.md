# Model card

## Audited frozen EfficientNet-B0

`audited-frozen-b0` is the local reference checkpoint produced from the audited China-Fundus-CIMT dataset. The experiment trains the right-eye classifier head for one epoch on ImageNet-pretrained EfficientNet-B0 features. The run used CPU, seed 42, 224 × 224 RGB inputs, batch size 32, AdamW at 0.0001, weight decay 0.0001, and weighted cross entropy. The dataset manifest contains 2,319 eligible training patients, 290 validation patients, and 291 test patients. It records the duplicate-related training exclusions and preserves the historical split allocation.

Temperature scaling and F1 threshold selection used validation patients. The checkpoint persists the selected threshold of 0.34516369, calibration temperature, input normalization, eye protocol, split information, and SHA-256 provenance. The holdout ledger reserved the frozen checkpoint and recorded one aggregate evaluation.

| Metric | Validation | Held-out test |
| --- | ---: | ---: |
| Patient count | 290 | 291 |
| Accuracy | 71.72% | 71.82% |
| Balanced accuracy | 52.45% | 52.11% |
| ROC-AUC | 0.6455 | 0.7048 |
| Average precision | 0.7902 | 0.8397 |
| Sensitivity | 99.02% | 99.51% |
| Specificity | 5.88% | 4.71% |
| Precision | 71.73% | 71.68% |
| F1 | 0.8320 | 0.8333 |
| Macro F1 | 0.4703 | 0.4611 |
| Brier score | 0.1961 | 0.1846 |
| Expected calibration error | 0.0659 | 0.0605 |

The test confusion matrix contains 4 true negatives, 81 false positives, 1 false negative, and 205 true positives. At the selected threshold the model classified 286 of 291 test patients as Abnormal. Positive prevalence was 206 of 291. The ROC-AUC stratified-bootstrap 95% confidence interval was 0.6335–0.7738. The reported performance supports experimentation with the data and pipeline. Specificity and balanced accuracy limit the usefulness of individual classifications. The training threshold, calibration, and validation selection all use the same validation partition. The test result reflects the frozen workflow.

The structured Random Forest and vascular Extra Trees results are validation-only controls. The structured model uses age and gender metadata. Its input availability and confounding need separate investigation. The vascular model uses image-derived threshold and skeleton features. External validity and formal OOD detection remain untested. Grad-CAM indicates contributions to a model class score.

## Full-backbone experiment

The training API completed a separate one-epoch right-eye EfficientNet-B0 experiment on Apple Silicon MPS. On 290 validation patients, it recorded 0.8398 ROC-AUC, 82.07% accuracy, 78.02% balanced accuracy, and 68.24% specificity. Its checkpoint and training history are stored under experiment `f3464a34-77b9-46e2-a509-461748223bc6`. These are validation results. The held-out ledger belongs to the frozen-backbone experiment.

## Verification

The original data audit was reproduced byte for byte. The baseline trained against the real data and produced a real Grad-CAM result and printable report through the local API. All 25 Python tests and four frontend unit tests passed. The production frontend built successfully. Chromium verified all 10 routes, mobile navigation, upload error handling, checkpoint inference, Grad-CAM, saved history, and report retrieval. Synthetic integration exercises full-backbone bilateral training, image–vascular–structured fusion, and classical held-out evaluation. Docker Compose configuration validation passed. Container startup remains unverified because the local Docker daemon was stopped. The checkpoint and raw images live under Git-ignored paths. Historical notebook results and checkpoint files are research records with separate provenance.
