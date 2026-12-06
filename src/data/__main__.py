import argparse
import json

from src.config import load_config
from src.data.audit import audit_dataset, write_audit_artifacts


def main():
    parser = argparse.ArgumentParser(description="Audit the local China-Fundus-CIMT dataset")
    parser.add_argument("--config", help="YAML configuration path")
    args = parser.parse_args()
    config = load_config(args.config)
    report, manifest = audit_dataset(
        config.dataset_root,
        expected_patients=config.expected_patients,
        expected_image_size=config.source_image_size,
        seed=config.split_seed,
        split_sizes=config.split_sizes,
    )
    write_audit_artifacts(
        report,
        manifest,
        report_path=config.audit_report,
        manifest_path=config.manifest_path,
        dataset_root=config.dataset_root,
    )
    print(json.dumps({
        "passed": report["passed"],
        "audit_report": str(config.audit_report),
        "manifest": str(config.manifest_path) if manifest is not None else None,
    }, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
