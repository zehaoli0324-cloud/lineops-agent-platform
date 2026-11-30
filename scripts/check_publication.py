"""Check distribution hashes, credential patterns, artifact sizes and local doc links."""

import ast
import hashlib
import json
from pathlib import Path
import re
import urllib.parse
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = [rb"\b(?:sk-(?:proj-|svcacct-)?|gh[pousr]_)[A-Za-z0-9_-]{24,}",
            rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
            rb"(?i)Bearer [A-Za-z0-9_./+=-]{32,}"]


def main():
    files = json.loads((ROOT / "deployment-manifest.json").read_text())["files"]
    source_count, wheel_count, links = 0, 0, 0
    for name, expected in files.items():
        path = ROOT / name
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("hash_mismatch:" + name)
        if len(raw) >= 100_000_000:
            raise ValueError("github_blob_too_large:" + name)
        if path.suffix == ".whl":
            with zipfile.ZipFile(path) as archive:
                if archive.testzip() is not None:
                    raise ValueError("wheel_corrupt:" + name)
                if not any("license" in n.lower() or "copying" in n.lower() for n in archive.namelist()):
                    raise ValueError("wheel_notices_missing:" + name)
            wheel_count += 1
        elif path.suffix.lower() not in {".png", ".jpg", ".tif", ".tiff", ".jpeg", ".npy"}:
            for pattern in PATTERNS:
                if re.search(pattern, raw):
                    raise ValueError("credential_pattern:" + name)
        if path.suffix == ".py":
            ast.parse(raw, filename=name)
            source_count += 1
    for name in ("README.md", "README.en.md", "DATA.md", "THIRD_PARTY.md", "DEPLOYMENT.md"):
        for target in re.findall(r"\]\(([^)]+)\)", (ROOT / name).read_text()):
            target = target.split("#", 1)[0]
            if target and not urllib.parse.urlsplit(target).scheme:
                if not (ROOT / target).exists():
                    raise ValueError("broken_local_link:" + name + ":" + target)
                links += 1
    print(json.dumps({"files_verified": len(files), "python_files_parsed": source_count,
        "wheel_archives_with_notices": wheel_count, "local_document_links": links,
        "credential_patterns": "none", "github_blob_sizes": "pass"}))


if __name__ == "__main__":
    main()
