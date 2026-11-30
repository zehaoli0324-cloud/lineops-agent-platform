"""Advisory progress from candidate-visible archives; never execute lab actions."""

import hashlib
import json
from pathlib import Path


def snapshot(root):
    root = Path(root)
    observation, source = {}, None
    paths = sorted((root / "context/public").glob("*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    for path in paths:
        try:
            value = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(value, dict) and "requirements" in value and "time" in value:
            observation, source = value, str(path)
            break
    def read(name):
        try:
            value = json.loads((root / name).read_text())
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}
    memory, ledger = read("working-memory.json"), read("job-ledger.json")
    jobs = observation.get("requirements", [])
    phases = [[j["job_id"], j.get("state", {})] for j in jobs]
    fingerprint = hashlib.sha256(json.dumps([observation.get("time"), phases,
        observation.get("plates", {})], sort_keys=True).encode()).hexdigest()
    return {"kind": "public_progress_advisory_not_verification", "observed_time_min": observation.get("time"),
            "source": source, "fingerprint": fingerprint,
            "released": len(jobs), "completed": sum(j.get("state", {}).get("completed_at") is not None for j in jobs),
            "active_job_ids": [j["job_id"] for j in jobs if j.get("state", {}).get("active")],
            "outside_plate_ids": [k for k, p in observation.get("plates", {}).items() if p.get("location") != "incubator"],
            "memory_as_of_min": memory.get("as_of_min"), "agent_ledger_entries": len(ledger),
            "memory_stale": bool(observation) and memory.get("as_of_min") != observation.get("time"),
            "handover_present": bool(read("extended-handover.json")),
            "notice": "Last archived observation may be stale. Ledger and memory are unverified agent claims."}


class ProgressMonitor:
    def __init__(self):
        self.previous, self.unchanged = None, 0

    def update(self, value, remaining_fraction):
        fingerprint = value.get("fingerprint")
        self.unchanged = self.unchanged + 1 if fingerprint == self.previous else 0
        self.previous = fingerprint
        result = dict(value, unchanged_model_turns=self.unchanged)
        warnings = []
        if self.unchanged >= 3:
            warnings.append("No public phase/time progress for 3+ turns. Reuse saved evidence/code; bound further exploration and choose a contract-supported disposition. Do not repeat unchanged source/state reads.")
        if value.get("memory_stale"):
            warnings.append("Checkpoint memory after the next phase; preserve unresolved operations, evidence references and review obligations.")
        if remaining_fraction <= .25:
            warnings.append("Finalization reserve: avoid optional exploration. Finish safe operations and records, write truthful handover, independently read it back, then return a brief final answer. Incomplete work must remain explicit.")
        result["warnings"] = warnings
        return result


if __name__ == "__main__":
    print(json.dumps(snapshot("/output"), separators=(",", ":")))
