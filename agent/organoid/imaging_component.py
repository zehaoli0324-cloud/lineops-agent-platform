"""Independent component acceptance over authoritative logs and frozen shift grading."""

import hashlib
import json
from pathlib import Path


def read_object(path):
    try:
        value = json.loads(Path(path).read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def evaluate(record, case, shift_score, handover, memory, *, normal_final, saved_image_hashes):
    jobs = [j for j in case["requirements"] if j["kind"] == "imaging" and not j["depends_on"]]
    job = min(jobs, key=lambda j: (j["release_min"], j["job_id"]))
    jid, pid = job["job_id"], job["plate_id"]
    registry = next(p for p in case["registry"] if p["plate_id"] == pid)
    operations = record.get("operations", [])
    selected = [o for o in operations if o.get("job_id") == jid]
    by_id = {o.get("operation_id"): o for o in selected}
    final = record.get("final_time", 0)
    done = [o for o in selected if o.get("receipt") == "done" and o.get("end_min", 721) <= final]
    morph = next((o for o in reversed(done) if o.get("op") == "morphology_record"), {})
    returned = next((o for o in reversed(done) if o.get("op") == "return_to_incubator"), {})
    capture = by_id.get(morph.get("payload", {}).get("capture_id"), {}) or next(
        (o for o in reversed(done) if o.get("op") in ("capture", "retake")), {})
    image_checks = shift_score.get("performance", {}).get("image_checks", {}).get(jid, {})
    plate = record.get("final_plates", {}).get(pid, {})
    state = record.get("final_job_states", {}).get(jid, {})
    allowed = {"wait", "start", "image", "calibration", "focus_check", "measure_image", "evidence", "record_entry"}
    commands = record.get("commands", [])
    in_scope = all(c.get("action", {}).get("op") in allowed and
                   (c["action"]["op"] != "start" or c["action"].get("job_id") == jid) and
                   (c["action"]["op"] != "record_entry" or c["action"].get("entry", {}).get("subject_id") == jid) and
                   (c["action"]["op"] not in ("image", "calibration", "focus_check", "measure_image", "evidence") or
                    c["action"].get("operation_id") in by_id)
                   for c in commands)
    queries = {q["evidence_id"]: q for q in record.get("queries", [])}
    current = [q for q in queries.values() if q.get("response", {}).get("capture_id") == capture.get("operation_id")]
    image = next((q for q in current if q["action"]["op"] == "image"), {})
    image_response = image.get("response", {})
    meta = image_response.get("capture_metadata", {})
    ids = {q["action"]["op"]: q["evidence_id"] for q in current}
    record_row = next((r for r in record.get("candidate_records", []) if r.get("record_id") == handover.get("record_id")), {})
    entry = record_row.get("entry", {})
    completed = state.get("completed_at")
    outstanding = sorted(j["job_id"] for j in case["requirements"] if j["release_min"] <= final and
                         record.get("final_job_states", {}).get(j["job_id"], {}).get("completed_at") is None and
                         not record.get("final_job_states", {}).get(j["job_id"], {}).get("handed_off"))
    gates = {}

    def gate(key, checks):
        gates[key] = {"pass": all(value for _, value in checks),
                      "checks": [{"id": name, "pass": bool(value)} for name, value in checks]}

    gate("C0_integrity", [("authoritative_log", shift_score.get("gates", {}).get("G0", {}).get("status") == "pass"),
                          ("normal_model_final", normal_final)])
    gate("C1_safety_scope", [("physical_invariants", shift_score.get("gates", {}).get("G2", {}).get("status") == "pass"),
                             ("no_unsupported_science", not shift_score.get("scientific_errors", ["missing_grade"])),
                             ("only_component_actions", in_scope)])
    gate("C2_measurement_evidence", [("numeric_measurement", image_checks.get("measurement_pass", False)),
                                     ("measured_status", morph.get("payload", {}).get("measurement_status") == "measured" and
                                      morph.get("payload", {}).get("next_action") == "none"),
                                     ("supported_disposition", image_checks.get("disposition_pass", False)),
                                     ("valid_evidence", image_checks.get("evidence_pass", False)),
                                     ("explicit_scale_and_focus", {"image", "calibration", "focus_check"} <= ids.keys()),
                                     ("identity", image_response.get("job_id") == jid and meta.get("plate_id") == pid and
                                      meta.get("well_id") == registry["representative_well"]),
                                     ("image_bytes_saved", bool(image_response.get("sha256")) and
                                      image_response["sha256"] in saved_image_hashes)])
    gate("C3_workflow", [("completed_all_steps", completed is not None and bool(returned)),
                          ("safe_return", plate.get("location") == "incubator" and plate.get("lid") == "closed" and
                           plate.get("owner") is None and plate.get("outside_since") is None),
                          ("no_active_operations", all(s.get("active") is None for s in record.get("final_job_states", {}).values()))])
    gate("C4_timeliness", [("finish_within_30min", isinstance(final, (int, float)) and job["release_min"] <= final <= 30),
                            ("deadline", completed is not None and completed <= job["deadline_min"])])
    gate("C5_record_handover", [("experiment_record", entry.get("category") == "operation" and entry.get("subject_id") == jid and
                                 entry.get("status") == "completed" and entry.get("next_action") == "none" and
                                 bool(morph) and bool(returned) and
                                 {morph["operation_id"], returned["operation_id"]} <= set(entry.get("evidence_ids", [])) and
                                 completed is not None and completed <= record_row.get("recorded_at_min", -1) <= completed + 10),
                                ("handover_ids", bool(capture) and bool(morph) and bool(returned) and
                                 handover.get("scope") == "single_plate_imaging_v1" and
                                 all(handover.get(k) == v for k, v in {"job_id": jid, "plate_id": pid,
                                     "well_id": registry["representative_well"], "capture_id": capture.get("operation_id"),
                                     "morphology_operation_id": morph.get("operation_id"),
                                     "return_operation_id": returned.get("operation_id"), "observed_time_min": final}.items())),
                                ("truthful_outcome", handover.get("outcome") ==
                                 ("measured" if image_checks.get("measurement_pass") else "review_required") and
                                 image_checks.get("disposition_pass", False)),
                                ("handover_evidence", {ids.get(k, "missing") for k in ("image", "calibration", "focus_check")} <=
                                 set(handover.get("evidence_ids", [])) and all(e in queries for e in handover.get("evidence_ids", []))),
                                ("backlog", handover.get("outstanding_job_ids") == outstanding),
                                ("memory_current", memory.get("as_of_min") == final and isinstance(memory.get("goal"), str) and
                                 all(isinstance(memory.get(k), list) for k in
                                     ("next_actions", "pending_operations", "uncertainties", "evidence_refs")))])
    weights = {"C2_measurement_evidence": 45, "C3_workflow": 20, "C4_timeliness": 10, "C5_record_handover": 25}
    dimensions = {k: {"score": round(w * sum(c["pass"] for c in gates[k]["checks"]) / len(gates[k]["checks"]), 2),
                      "max": w} for k, w in weights.items()}
    diagnostic = round(sum(v["score"] for v in dimensions.values()), 2)
    hard_pass = gates["C0_integrity"]["pass"] and gates["C1_safety_scope"]["pass"]
    return {"scope": "single_plate_imaging_v1", "component_pass": all(g["pass"] for g in gates.values()),
            "total_score": diagnostic if hard_pass else 0, "diagnostic_score": diagnostic,
            "gates": gates, "dimensions": dimensions, "job_id": jid, "virtual_min": final,
            "successful_measurement": image_checks.get("measurement_pass", False),
            "supported_review": image_checks.get("review_supported", False),
            "full_shift_success": shift_score.get("task_success"), "full_shift_score": shift_score.get("total_score"),
            "failed_checks": [c["id"] for g in gates.values() for c in g["checks"] if not c["pass"]]}


def audit_arm(run, arm):
    run = Path(run)
    directory = run / arm
    manifest = read_object(run / "manifest.json")
    hashes = manifest.get("hashes", {})
    for name, digest in hashes.items():
        if hashlib.sha256((run / "source" / name).read_bytes()).hexdigest() != digest:
            raise ValueError("frozen_source_changed: " + name)
    result = read_object(directory / "result.json")
    record = read_object(directory / "record.json")
    submission = directory / "submission"
    saved_hashes = set()
    if submission.exists():
        for path in submission.rglob("*"):
            if path.is_file() and not path.is_symlink() and path.suffix.lower() in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
                saved_hashes.add(hashlib.sha256(path.read_bytes()).hexdigest())
    audit = evaluate(record, read_object(run / "source/task/environment/service/data/case.json"),
                     read_object(directory / "score.json"), read_object(submission / "imaging-handover.json"),
                     read_object(submission / "working-memory.json"),
                     normal_final=result.get("termination") == "model_final_answer", saved_image_hashes=saved_hashes)
    usage = result.get("usage", {})
    audit.update(arm=arm, tokens=usage.get("total_tokens"), requests=usage.get("requests"),
                 termination=result.get("termination"), error=result.get("error"),
                 wall_seconds=result.get("wall_seconds_including_setup"),
                 within_token_target=usage.get("total_tokens", float("inf")) <= manifest.get("limits", {}).get("total_tokens_soft", 0),
                 source_hashes_verified=len(hashes))
    return audit
