from dataclasses import replace
from hashlib import sha256
from zipfile import ZipFile

import pytest

from scripts.asset_check import install_bundle, secure_https
from src.config import Config


def bundle(tmp_path, *, extra=None):
    data = {
        "experiments/demo/checkpoint.pt": b"test checkpoint bytes",
        "experiments/demo/experiment.json": b"test metadata bytes",
        "models/current.json": b"test marker bytes",
    }
    path = tmp_path / "bundle.zip"
    with ZipFile(path, "w") as archive:
        for name, payload in data.items():
            archive.writestr(name, payload)
        if extra:
            archive.writestr(extra, b"unlisted")
    manifest = {
        "selection": "models/current.json",
        "files": {name: {"bytes": len(payload), "sha256": sha256(payload).hexdigest()} for name, payload in data.items()},
    }
    config = replace(Config(), model_dir=tmp_path / "models", experiments_dir=tmp_path / "experiments")
    return path, config, manifest


def test_bundle_installs_once_and_preserves_existing_files(tmp_path):
    path, config, manifest = bundle(tmp_path)
    install_bundle(path, config, manifest)
    marker = config.model_dir / "current.json"
    assert marker.read_bytes() == b"test marker bytes"
    install_bundle(path, config, manifest)
    marker.write_bytes(b"local user file")
    with pytest.raises(ValueError, match="conflicts with the approved bundle"):
        install_bundle(path, config, manifest)
    assert marker.read_bytes() == b"local user file"


def test_rejects_unlisted_zip_paths_before_installing(tmp_path):
    path, config, manifest = bundle(tmp_path, extra="../outside")
    with pytest.raises(ValueError, match="exactly the three files"):
        install_bundle(path, config, manifest)
    assert not config.model_dir.exists()
    assert not config.experiments_dir.exists()


def test_rejects_unmatched_asset_digest_before_installing(tmp_path):
    path, config, manifest = bundle(tmp_path)
    manifest["files"]["experiments/demo/checkpoint.pt"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="digest verification failed"):
        install_bundle(path, config, manifest)
    assert not config.experiments_dir.exists()


@pytest.mark.parametrize("url", ["http://example.org/model.zip", "https://user:pass@example.org/model.zip"])
def test_bundle_url_requires_https_without_user_info(url):
    with pytest.raises(ValueError, match="requires an HTTPS URL"):
        secure_https(url)
