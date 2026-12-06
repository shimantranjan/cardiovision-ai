# Portable assets

[configs/model_assets.json](../configs/model_assets.json) is the machine-readable manifest for the approved `audited-frozen-b0` demo. The repository contains this small manifest and application code. Obtain the actual files from the team's authorized private storage or a teammate who has permission to share them.

| File relative to the checkout | Bytes | SHA-256 |
| --- | ---: | --- |
| `models/current.json` | 43 | `b343cc87b06dce87b4757f5970c8b1a27bec15b63af101fa2c53c068372c89dd` |
| `experiments/audited-frozen-b0/experiment.json` | 140,677 | `297830aaff3e5eaf66e2aad26103c42c4362002133aff2d9f1d46cc9662867c7` |
| `experiments/audited-frozen-b0/checkpoint.pt` | 16,320,377 | `ed98fbf7770f72683b06eb5b2cef700e708c3cc56f1149bb54b8b3c6a38b5544` |

The model is a right-eye EfficientNet-B0. It uses RGB at 224 × 224, ImageNet mean `[0.485, 0.456, 0.406]`, standard deviation `[0.229, 0.224, 0.225]`, `0 = Normal`, `1 = Abnormal`, and a checkpoint-bound cutoff of `0.345163691864999`. The experiment JSON supplies calibration and recorded evaluation provenance. See the [model audit](MODEL_AUDIT.md).

## Install manually

Place the three files at the exact relative paths in the table. The audit and raw dataset are optional for uploaded-image predictions. On macOS and Linux, `shasum -a 256 <file>` or `sha256sum <file>` can confirm the digest. On Windows, use `Get-FileHash -Algorithm SHA256 <file>`.

## Authorized bundle download

An authorized teammate can create a ZIP from the repository root with exactly the three files, their original relative paths, and no extra entries. For example, where the `zip` utility is installed:

```bash
zip -X CardioVision-audited-frozen-b0.zip \
  experiments/audited-frozen-b0/checkpoint.pt \
  experiments/audited-frozen-b0/experiment.json \
  models/current.json
shasum -a 256 CardioVision-audited-frozen-b0.zip
```

Upload the bundle to approved private storage and share the HTTPS link and archive digest through the team's authorized channel. Set `CARDIOVISION_MODEL_BUNDLE_URL` and `CARDIOVISION_MODEL_BUNDLE_SHA256` in the local `.env`. Both are required for automatic installation. The launcher checks HTTPS, the archive SHA-256, exact entry names, sizes, and individual file hashes. It installs the model-selection file last and preserves an existing file if its contents conflict. No default download URL is configured.

## Research dataset

The mounted directory must contain `data_info.json` and the bilateral PNGs in the original China-Fundus-CIMT structure. Set the research host path as described in [Docker setup](DOCKER_SETUP.md). Request access from the authorized dataset custodian. The launcher audits the local files and writes derived metadata to processed storage. Raw files, patient manifests, uploaded images, and local databases belong in private storage.
