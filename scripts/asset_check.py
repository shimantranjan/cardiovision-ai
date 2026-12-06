"""Prepare the optional, checksum-pinned demo bundle and audited research data."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
from zipfile import BadZipFile, ZipFile

from app.settings import Settings
from src.config import Config, PROJECT_ROOT, load_config
from src.data.audit import audit_dataset, discover_metadata, write_audit_artifacts
from src.data.dataset import DatasetNotReady, load_audited_manifest
from src.models.registry import model_status, sha256_file

MANIFEST = PROJECT_ROOT / "configs/model_assets.json"
BUNDLE_URL = "CARDIOVISION_MODEL_BUNDLE_URL"
BUNDLE_SHA256 = "CARDIOVISION_MODEL_BUNDLE_SHA256"
MAX_BUNDLE_BYTES = 40 * 1024 * 1024


def secure_https(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None:
        raise ValueError("The model bundle requires an HTTPS URL without embedded credentials.")


class SecureRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        secure_https(newurl)
        return super().redirect_request(request, fp, code, message, headers, newurl)


def download_bundle(url: str, expected: str, target: Path) -> None:
    secure_https(url)
    if not re.fullmatch(r"[0-9a-fA-F]{64}", expected):
        raise ValueError("The model bundle requires a 64-digit SHA-256 checksum.")
    digest = sha256()
    written = 0
    try:
        with build_opener(SecureRedirect()).open(url, timeout=25) as response, target.open("xb") as output:
            while block := response.read(1024 * 1024):
                written += len(block)
                if written > MAX_BUNDLE_BYTES:
                    raise ValueError("The model bundle exceeds 40 MiB.")
                digest.update(block)
                output.write(block)
    except HTTPError as error:
        raise ValueError(f"The model bundle server returned HTTP {error.code}.") from None
    except OSError:
        raise ValueError("The model bundle could not be downloaded. Check its access and HTTPS connectivity.") from None
    if digest.hexdigest() != expected.lower():
        raise ValueError("The downloaded model bundle failed SHA-256 verification.")


def dest_path(config: Config, name: str) -> Path:
    root, *relative = PurePosixPath(name).parts
    return {"models": config.model_dir, "experiments": config.experiments_dir}[root].joinpath(*relative)


def matches_asset(target: Path, asset: dict) -> bool:
    return (
        not target.is_symlink() and target.is_file()
        and target.stat().st_size == asset["bytes"] and sha256_file(target) == asset["sha256"]
    )


def install_bundle(path: Path, config: Config, manifest: dict) -> None:
    files = manifest["files"]
    selection = manifest["selection"]
    order = [name for name in files if name != selection] + [selection]
    missing = []
    for name in order:
        target = dest_path(config, name)
        if target.exists() or target.is_symlink():
            if not matches_asset(target, files[name]):
                raise ValueError(f"An existing file conflicts with the approved bundle: {name}.")
        else:
            missing.append(name)

    assets = {}
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != sorted(files):
            raise ValueError("The ZIP does not contain exactly the three files listed in the model manifest.")
        for name, spec in files.items():
            if archive.getinfo(name).file_size != spec["bytes"]:
                raise ValueError(f"The expected model asset size differs: {name}.")
            payload = archive.read(name)
            if sha256(payload).hexdigest() != spec["sha256"]:
                raise ValueError(f"Model asset digest verification failed: {name}.")
            assets[name] = payload

    installed = []
    try:
        for name in missing:
            target = dest_path(config, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with target.open("xb") as output:
                    installed.append(target)
                    output.write(assets[name])
            except FileExistsError:
                if not matches_asset(target, files[name]):
                    raise ValueError(f"A file appeared while installing the model bundle: {name}.") from None
    except (OSError, ValueError):
        for target in reversed(installed):
            target.unlink(missing_ok=True)
        raise


def prepare_dataset(config: Config, prepare: bool) -> None:
    if not Settings.from_env(config).research_enabled:
        print("Research dataset: disabled for this deployment.")
        return
    try:
        load_audited_manifest(config)
    except DatasetNotReady:
        try:
            discover_metadata(config.dataset_root)
        except (OSError, ValueError):
            print("Research dataset: no unique local metadata file. Research training is unavailable.")
            return
        if not prepare:
            print("Research dataset: audit missing or stale. Run with --prepare to audit it.")
            return
        print("Auditing the mounted dataset and writing a patient manifest to processed storage.", flush=True)
        report, manifest = audit_dataset(
            config.dataset_root,
            expected_patients=config.expected_patients,
            expected_image_size=config.source_image_size,
            seed=config.split_seed,
            split_sizes=config.split_sizes,
        )
        write_audit_artifacts(
            report, manifest, report_path=config.audit_report,
            manifest_path=config.manifest_path, dataset_root=config.dataset_root,
        )
        if not report["passed"]:
            print("Research dataset: audit failed. See the local audit report for details.")
            return
    print("Research dataset: verified patient manifest available.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true", help="Install an authorized bundle or prepare a local audit when needed.")
    args = parser.parse_args()
    try:
        config = load_config()
        status = model_status(config)
        url = os.getenv(BUNDLE_URL, "").strip()
        expected = os.getenv(BUNDLE_SHA256, "").strip()
        if args.prepare and not status["available"] and (url or expected):
            if not url or not expected:
                raise ValueError(f"Set both {BUNDLE_URL} and {BUNDLE_SHA256} to install a model bundle.")
            manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
            with TemporaryDirectory(prefix="cardiovision-bundle-") as temporary:
                path = Path(temporary) / "bundle.zip"
                download_bundle(url, expected, path)
                install_bundle(path, config, manifest)
            status = model_status(config)
            if not status["available"]:
                raise ValueError("The installed model files did not pass the registry check.")
        if status["available"]:
            print(f"Model artifacts: {status['experiment_id']} passed the registry file check.")
        else:
            print("Model artifacts: no compatible checkpoint selected. The workspace can start with inference unavailable.")
        prepare_dataset(config, args.prepare)
    except (BadZipFile, OSError, RuntimeError, ValueError) as error:
        print(f"Asset preparation failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
