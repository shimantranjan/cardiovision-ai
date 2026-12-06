# Team onboarding checklist

Each teammate can use this checklist for their own clone. Record any failed or untested checks so a teammate can reproduce them.

## First launch

- [ ] Clone the team's repository and open its root directory.
- [ ] Confirm `docker info` reports a local Engine and `docker compose version` returns a version.
- [ ] Start from the launcher in [Team setup](TEAM_SETUP.md). Keep the console open until it prints a browser URL.
- [ ] Open the reported local URL and confirm **System Settings** shows the API and database are ready.
- [ ] Open `/api/v1/health` on the same host and port and confirm `database_initialized` is `true`.
- [ ] Confirm **Application Only** availability when running from a clone without team model or dataset artifacts.

## Quick Demo

- [ ] Install the authorized model bundle and confirm its checksum using the [asset manifest](ASSET_MANIFEST.md).
- [ ] Start again, then confirm **Quick Demo** and that the checkpoint loads in System Settings.
- [ ] Upload an authorized fundus image and confirm a prediction from the selected checkpoint.
- [ ] Request Grad-CAM and vascular measurements. Confirm that the result, prediction history, and research report agree.
- [ ] Stop and restart. Confirm that the saved prediction metadata is still present. Media availability follows the configured retention policy.

## Full Research

- [ ] Obtain the CIMT dataset from authorized team storage and configure its existing host path.
- [ ] Set `CARDIOVISION_RESEARCH=1` in `.env` or choose the research startup option documented in [Team setup](TEAM_SETUP.md).
- [ ] Confirm **Full Research** after the dataset audit passes. Review patient-level splits and eligibility in Dataset Intelligence.
- [ ] Confirm Training Center is enabled. Start or evaluate an experiment only when authorized for the research plan.
- [ ] Shut down with the stop launcher and confirm the dataset, checkpoints, experiment records, and database are still available.

## Handoff notes

Record the OS and architecture, Docker and Compose versions, operating mode, and any startup issue. Share diagnostic output only after removing private filesystem paths, identifiers, or credentials. Keep raw images, manifests, checkpoints, database files, and `.env` out of Git.
