"""Refresh publication-document hashes while preserving frozen experiment artifacts."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {".git", "__pycache__", ".venv", "runs", ".DS_Store"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    package_path = ROOT / "package-manifest.json"
    package = json.loads(package_path.read_text())
    for name, expected in package["files"].items():
        if name != "README.md" and digest(ROOT / name) != expected:
            raise ValueError("Frozen artifact changed: " + name)
    package["files"]["README.md"] = digest(ROOT / "README.md")
    package_path.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n")
    deployment_path = ROOT / "deployment-manifest.json"
    deployment = json.loads(deployment_path.read_text())
    deployment["publication"] = {"repository": "zehaoli0324-cloud/lineops-agent-platform",
        "date": "2026-12-01", "changes": "Public README, data attribution and publication tools; frozen experiment unchanged"}
    deployment["files"] = {path.relative_to(ROOT).as_posix(): digest(path) for path in sorted(ROOT.rglob("*"))
        if not any(part in EXCLUDED for part in path.relative_to(ROOT).parts)
        and path.is_file() and path != deployment_path and path.suffix != ".pyc"}
    deployment_path.write_text(json.dumps(deployment, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"distribution_files": len(deployment["files"]), "frozen_files_verified": len(package["files"]) - 1}))


if __name__ == "__main__":
    main()
