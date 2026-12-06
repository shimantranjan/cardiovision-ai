# Model audit

The active local model is `audited-frozen-b0`, an EfficientNet-B0 research classifier for the CIMT-related dataset labels. Its recorded held-out ROC-AUC is 0.7048 and its specificity at the selected threshold is 4.71%. The full-backbone model's ROC-AUC of 0.8398 comes from validation. The [model card](MODEL_CARD.md) explains the operating point and study limitations.

## Local model inventory

All byte sizes and SHA-256 values below come from the files in this workspace. Every audited experiment has an aggregate `experiment.json` alongside its weights or classifier. The table lists the model files themselves.

| Model and architecture | Local file | Bytes | SHA-256 | Load and inference status |
| --- | --- | ---: | --- | --- |
| `audited-frozen-b0`, EfficientNet-B0 frozen backbone | `experiments/audited-frozen-b0/checkpoint.pt` | 16,320,377 | `ed98fbf7770f72683b06eb5b2cef700e708c3cc56f1149bb54b8b3c6a38b5544` | Active. Strict architecture load, CPU and native Apple MPS inference, and Grad-CAM verified. |
| `f3464a34-77b9-46e2-a509-461748223bc6`, full EfficientNet-B0 | `experiments/f3464a34-77b9-46e2-a509-461748223bc6/checkpoint.pt` | 16,320,377 | `29d486197a9dca1cb7b394f6aa9b6844f8a6311808efe6619ccc33eb719aeeda` | Strict architecture load verified. Eligible for local single-eye promotion. |
| `audited-structured-rf`, structured Random Forest | `experiments/audited-structured-rf/classifier.joblib` | 3,481,684 | `edfba35f40fd4f0adcc82a085c7205e3f89b13bf621600c39ea690293ec45923` | Trusted local classifier and calibrator loaded. Research workflow only. |
| `audited-vascular-et`, vascular Extra Trees | `experiments/audited-vascular-et/classifier.joblib` | 11,731,575 | `042d4ed53c34fb88f70a6d3fbb8f8666b00d46efed7a919ac5b21d0319c4c93f` | Trusted local classifier and calibrator loaded. Research workflow only. |
| Historical baseline, EfficientNet-B0 | `models/efficientnet_b0_best.pt` | 48,600,698 | `682b2f4d7f29ac72c5d4bdca92293cfec275c492fce8df327c345b385ac08343` | The weight dictionary fits the current architecture. The artifact has legacy training metadata and is outside the registry. |
| Historical improvement, EfficientNet-B0 with sequential classifier | `models/efficientnet_b0_improved_best.pt` | 16,342,243 | `ea59ded926a9c52ca172d66c599e6235c41bf1d817fe2914758af40f01ea45f8` | The weight dictionary fits the notebook's classifier. The current serving classifier expects a different head layout. |

PyTorch checkpoints were read with `weights_only=True` and `map_location="cpu"`. The audited EfficientNet checkpoints each have 360 state entries and a two-class head with weight shape `[2, 1280]`. Both serialized metadata dictionaries match their experiment records exactly. The generated local classical artifacts matched their report hashes and feature schemas, and each produced a finite calibrated output for a synthetic feature vector. Joblib deserialization requires trusted provenance and the compatible scikit-learn version. The prediction API only serves registered EfficientNet weights.

## Input, training, and threshold

Both audited image models were trained on right-eye RGB images, with 2,319 eligible training patients and 290 validation patients. They share seed 42, ImageNet initialization, one epoch, batch size 32, class-weighted cross-entropy, and AdamW with learning rate and weight decay each 0.0001. Training augments images with random reflection, rotation, and color jitter. The frozen experiment trained the classifier on CPU. The full-backbone run updated the entire model on Apple MPS. Recorded best epoch is 1 for both.

For the two image checkpoints, the uploaded image is decoded as RGB and resized to 224 × 224 using antialiased bilinear interpolation. The transform scales pixel values to `[0,1]` and normalizes RGB using mean `[0.485, 0.456, 0.406]` and standard deviation `[0.229, 0.224, 0.225]`. Both checkpoints use index 0 for Normal and index 1 for Abnormal. The output score is the sigmoid of the Abnormal-minus-Normal logit margin divided by the checkpoint's temperature. The predicted class is Abnormal when its calibrated score meets or exceeds the persisted threshold. Validation labels supplied both the temperature fit and the F1 threshold search.

| Model | Predictive input | Decision threshold | Calibration |
| --- | --- | ---: | --- |
| Frozen EfficientNet-B0 | One right eye, RGB 224 × 224 | 0.345163691864999 | Temperature 0.28501452369659486 |
| Full-backbone EfficientNet-B0 | One right eye, RGB 224 × 224 | 0.45280194232107523 | Temperature 0.6354252653722376 |
| Structured Random Forest | Two numeric features in order `True_age`, `gender` | 0.48717333018628517 | Logistic calibration of the validation log-odds |
| Vascular Extra Trees | Seven features from one right eye, RGB resized to 512 × 512 for feature extraction | 0.49839396952733467 | Logistic calibration of the validation log-odds |

The classical estimators used 250 trees, minimum leaf size 3, balanced class weights, seed 42, and 2,319 eligible training patients. Both persist their ordered feature lists, class mapping, calibration estimator, and validation-selected F1 threshold. The structured model consumes age and gender in the audited metadata encoding and carries no image dependency in its scoring path. The vascular method uses green-channel CLAHE, adaptive thresholding, connected-component filtering, and Zhang–Suen thinning. Its feature order is vessel density, vessel pixels, skeleton pixels, endpoints, branch points, skeleton density, and branch-point density. The common 224-pixel parameters stored in classical metadata apply to embedding paths and are unused in these two classifiers. CIMT thickness, group, and patient identifiers are excluded as predictors.

The application keeps the active checkpoint's transform and cutoff together. Its prediction endpoint, history, report, and frontend display the returned cutoff. The chart endpoint always sources threshold comparisons from validation data for the selected experiment. Grad-CAM uses the same transformed tensor and the threshold-assigned class as its attribution target. The current frozen artifact predates the optional audited source-dimension field and reports technical image quality checks. The full backbone stores source dimensions 512 × 512. Out-of-distribution assessment remains unassessed.

## Recorded evaluation

| Experiment and partition | Patients | ROC-AUC | Average precision | Accuracy | Balanced accuracy | Specificity | Sensitivity |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Frozen EfficientNet, validation | 290 | 0.6455 | 0.7902 | 71.72% | 52.45% | 5.88% | 99.02% |
| Frozen EfficientNet, held-out test | 291 | 0.7048 | 0.8397 | 71.82% | 52.11% | 4.71% | 99.51% |
| Full EfficientNet, validation | 290 | 0.8398 | 0.9237 | 82.07% | 78.02% | 68.24% | 87.80% |
| Structured Random Forest, validation | 290 | 0.8677 | 0.9328 | 82.07% | 74.58% | 56.47% | 92.68% |
| Vascular Extra Trees, validation | 290 | 0.7127 | 0.8562 | 74.48% | 59.91% | 24.71% | 95.12% |

All four audited records share dataset SHA-256 `c9dbe04147956ce2a20111edfd300b3e6190ee3d2ad00a2d8b3f563ed7184d18` and manifest SHA-256 `a0b3ecceeaaf0f514746dafe6392bc961917b1902d302c65206ba4e1929c5ea3`. The manifest contains the 2,322/290/291 patient allocation with three training exclusions. The sole completed holdout ledger matches the frozen checkpoint bytes, manifest, and aggregate test result. The 291 held-out patients include 206 Abnormal cases. The frozen model assigned Abnormal to 286 patients, with 4 true negatives, 81 false positives, 1 false negative, and 205 true positives. Its stratified-bootstrap ROC-AUC interval is 0.6335–0.7738 at 95%. Brier score is 0.1846 and expected calibration error is 0.0605 on that cohort. This review read the recorded results and performed inference on generated inputs. The remaining three audited experiments have validation results only.

## Historical notebook artifacts

The [dataset notebook](../notebooks/01_dataset_audit.ipynb) describes the left-eye baseline with 224 × 224 RGB, the same ImageNet normalization, a two-class linear head, batch size 32, and an ImageNet-initialized run using AdamW at 0.0001 and weight decay 0.0001. The saved wrapper contains epoch 1, model and optimizer state, and validation ROC-AUC 0.8587087517934002. The notebook reports historical test ROC-AUC 0.8404 and accuracy 76.98% using argmax. The artifact carries no locked threshold, calibrator, class metadata, input transform metadata, or audited split hash.

The [improvement notebook](../notebooks/02_model_improvement.ipynb) describes right-eye RGB at 224 × 224, ImageNet normalization, batch size 32, a dropout-plus-linear head, and training of the classifier and final EfficientNet block. The optimizer uses AdamW at 0.0003 and weight decay 0.001. The local saved tensors include keys `classifier.1.1.weight` and `classifier.1.1.bias`, which strictly load with the notebook layout. This bare state dictionary carries no threshold, calibration, or provenance. The tracked notebook version reports historical ROC-AUC 0.8538 and threshold-experiment accuracy 82.13% at 0.26. The existing local notebook run reports validation ROC-AUC 0.8363 and historical test ROC-AUC 0.8516 with accuracy 80.07% at 0.39. The [historical Grad-CAM notebook](../notebooks/03_gradcam_explainability.ipynb) also references 0.39. These runs remain separate from the audited registry.

## Portability and runtime

Standard uploaded-image inference uses three local assets and the project source plus dependencies.

| Asset | Bytes | SHA-256 |
| --- | ---: | --- |
| `models/current.json` | 43 | `b343cc87b06dce87b4757f5970c8b1a27bec15b63af101fa2c53c068372c89dd` |
| `experiments/audited-frozen-b0/experiment.json` | 140,677 | `297830aaff3e5eaf66e2aad26103c42c4362002133aff2d9f1d46cc9662867c7` |
| `experiments/audited-frozen-b0/checkpoint.pt` | 16,320,377 | `ed98fbf7770f72683b06eb5b2cef700e708c3cc56f1149bb54b8b3c6a38b5544` |

Leave their relative layout under the configured model and experiment directories. The marker identifies the experiment, and the experiment report verifies the checkpoint before load. The default registry resolves both paths without reading the raw dataset, audit, manifest, local prediction history, or ImageNet weight cache. This was verified with all dataset paths set to a nonexistent directory and with a generated RGB image passed through CPU inference and Grad-CAM. The checkpoint loaded with TorchVision initialization downloads disabled. Dataset-audit and training workflows use their separate configured input paths. A missing marker results in the explicit unavailable state.

The checked arm64 stack was Python 3.11.15, PyTorch 2.13.0, TorchVision 0.28.0, scikit-learn 1.9.0, OpenCV 5.0.0, NumPy 2.4.6, SciPy 1.17.1, Pillow 12.3.0, and joblib 1.5.3. Native macOS exposed MPS and completed checkpoint inference and Grad-CAM on a generated image. The sandbox reported MPS unavailable and `auto` selected CPU. CUDA was unavailable on this host. The device selector checks CUDA first, then MPS, then CPU, and reports an explicit error when a requested accelerator is unavailable. These checks establish native model compatibility on this workspace. Container verification belongs to the deployment evidence.

The API caches the predictor per process. It reloads when the active experiment ID, checkpoint hash, marker identity, or checkpoint file identity changes. Two consecutive API service loads reused the same predictor instance during verification. The status endpoint verifies checkpoint bytes without constructing a new predictor. All eight tests in `tests/test_research_model.py` passed. Keep dataset images, patient manifests, model binaries, runtime databases, and prediction history within their authorized distribution paths.
