"""Offline frozen-grade replay. Does not call a model or run a new trial."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from agent.organoid.extended_component import evaluate

def read(path):
    return json.loads(path.read_text())

def main():
    manifest = read(ROOT / "package-manifest.json")
    for name, sha in manifest["files"].items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == sha, name
    run = ROOT / "run/harness"
    submission = run / "submission"
    with tempfile.TemporaryDirectory() as temporary:
        output = Path(temporary) / "score.json"
        subprocess.run([sys.executable, str(ROOT / "task/tests/verify.py"),
            "--record", str(run / "record.json"), "--output", str(output)], check=True, capture_output=True)
        shift = read(output)
    assert shift == read(run / "score.json"), "shift grade changed"
    hashes = {hashlib.sha256(p.read_bytes()).hexdigest() for p in submission.rglob("*")
        if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".tif", ".tiff")}
    result = evaluate(read(run / "record.json"), read(ROOT / "task/environment/service/data/case.json"),
        shift, read(submission / "extended-handover.json"), read(submission / "working-memory.json"),
        read(submission / "job-ledger.json"), hashes,
        read(run / "result.json")["termination"] == "model_final_answer",
        cutoff=120, finish=135, scope="two_hour_imaging_v2")
    frozen = read(run / "component-score.json")
    for key, value in result.items():
        assert value == frozen[key], key
    print(json.dumps({"file_hashes_verified": len(manifest["files"]), "frozen_grade_reproduced": True,
        "completed": result["completed"], "required": result["required"],
        "score": result["total_score"], "component_pass": result["component_pass"]}, ensure_ascii=False))

if __name__ == "__main__":
    main()
