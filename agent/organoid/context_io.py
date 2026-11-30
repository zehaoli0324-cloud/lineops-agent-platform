"""Public solver-file access, executed inside the isolated candidate container."""

import hashlib
import json
from pathlib import Path
import sys
import os
import re
import urllib.request

PUBLIC_FILES = tuple(Path(p) for p in ("/app/TASK.md", "/app/PROTOCOL.md", "/app/client.py"))
OUTPUT_ROOT = Path("/output")
MAX_FILE_BYTES = 8 * 1024 * 1024


def observe_brief(value, raw_path, *, job_id=None, plate_id=None):
    jobs = value.get("requirements", [])
    matched = [(i, j) for i, j in enumerate(jobs) if (job_id is None or j.get("job_id") == job_id)
               and (plate_id is None or j.get("plate_id") == plate_id)]
    ordered = sorted(matched, key=lambda pair: (not pair[1].get("state", {}).get("blocked_receipt", False),
                     pair[1].get("state", {}).get("completed_at") is not None,
                     pair[1].get("deadline_min", float("inf")), pair[1].get("job_id", "")))
    rows = [dict({k: job[k] for k in ("job_id", "kind", "plate_id", "deadline_min", "priority_weight", "depends_on", "state") if k in job},
                 source_pointer=f"/requirements/{index}") for index, job in ordered[:8]]
    outside = {k: v for k, v in value.get("plates", {}).items() if v.get("location") != "incubator"}
    active_ids = {j.get("state", {}).get("active") for j in jobs} - {None}
    active = [{k: op[k] for k in ("operation_id", "job_id", "op", "resource", "start_min", "end_min", "receipt") if k in op}
              for op in value.get("operations", []) if op.get("operation_id") in active_ids or op.get("receipt") == "unknown"]
    active.sort(key=lambda op: op.get("receipt") != "unknown")
    return {"status": "observed", "source": "public_observe_projection", "at_min": value.get("time"),
            "clock_mode": value.get("clock_mode", "unknown"),
            "selection": {"job_id": job_id, "plate_id": plate_id}, "matched_requirements": len(matched),
            "raw_path": str(raw_path), "requirement_count": len(jobs), "requirements": rows,
            "omitted_requirements": max(0, len(jobs) - len(rows)), "outside_plates": outside,
            "active_operations": active[:8], "omitted_active_operations": max(0, len(active) - 8),
            "signals": value.get("signals", [])[-6:], "omitted_signals": max(0, len(value.get("signals", [])) - 6),
            "stations": value.get("stations"), "devices": value.get("devices"),
            "budgets": {k: value.get(k) for k in ("actions_used", "action_limit", "queries_used", "query_limit")},
            "notice": "Projection may omit records; read raw_path for full released state. No future jobs or private outcomes included."}


def select_json(text, request, digest):
    pointer = request.get("pointer", "")
    if not isinstance(pointer, str) or (pointer and not pointer.startswith("/")):
        return {"error": "invalid_json_pointer"}
    limit = request.get("max_chars", 6000)
    if type(limit) is not int or not 256 <= limit <= 6000:
        return {"error": "invalid_json_value_limit"}
    try:
        value = json.loads(text)
    except ValueError:
        return {"error": "source_not_json"}
    if pointer:
        for token in pointer[1:].split("/"):
            if re.search(r"~(?:[^01]|$)", token):
                return {"error": "invalid_json_pointer_escape"}
            token = token.replace("~1", "/").replace("~0", "~")
            if isinstance(value, dict) and token in value:
                value = value[token]
            elif isinstance(value, list) and token.isascii() and token.isdigit() and (token == "0" or not token.startswith("0")) and int(token) < len(value):
                value = value[int(token)]
            else:
                return {"error": "json_pointer_not_found", "pointer": pointer, "sha256": digest}
    encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    result = {"path": request["path"], "pointer": pointer, "sha256": digest,
              "stream": request.get("stream") or "raw", "value_chars": len(encoded)}
    if len(encoded) <= limit:
        return dict(result, status="json_value", value=value, complete=True)
    # Large values stay in the archive; navigation never emits broken JSON fragments.
    navigation = []
    if isinstance(value, (dict, list)):
        keys = list(value) if isinstance(value, dict) else range(len(value))
        for key in keys:
            child = pointer + "/" + str(key).replace("~", "~0").replace("/", "~1")
            if len(navigation) == 20 or len(json.dumps(navigation + [child], ensure_ascii=False)) > limit:
                break
            navigation.append(child)
        result.update(child_count=len(value), omitted_children=len(value) - len(navigation))
    return dict(result, status="json_navigation", complete=False, child_pointers=navigation,
                notice="Value exceeds max_chars; select a child pointer or use read_file for exact text pages.")


def handle(request):
    if not isinstance(request, dict):
        return {"error": "arguments_must_be_object"}
    action = request.get("action")
    if action == "observe_brief":
        if set(request) - {"action", "job_id", "plate_id"} or any(
                k in request and request[k] not in (None, "") and
                (not isinstance(request[k], str) or not 1 <= len(request[k]) <= 128)
                for k in ("job_id", "plate_id")):
            return {"error": "invalid_observation_selector"}
        with urllib.request.urlopen(os.environ.get("LAB_URL", "http://lab:8080").rstrip("/") + "/observe", timeout=20) as response:
            value = json.load(response)
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False)
        digest = hashlib.sha256(raw.encode()).hexdigest()
        path = OUTPUT_ROOT / "context/observations" / (digest + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(raw, encoding="utf-8")
        return dict(observe_brief(value, path, job_id=request.get("job_id") or None,
                                  plate_id=request.get("plate_id") or None), raw_sha256=digest)
    if action == "write_memory":
        path = OUTPUT_ROOT / "working-memory.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps(request["data"], ensure_ascii=False, allow_nan=False)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(path)
        return {"status": "memory_saved", "path": str(path), "sha256": hashlib.sha256(content.encode()).hexdigest()}
    if action not in ("read_file", "read_json"):
        return {"error": "unknown_context_action"}
    allowed = {"action", "path", "stream", "expected_sha256"} | (
        {"pointer", "max_chars"} if action == "read_json" else {"offset", "limit"})
    if set(request) - allowed:
        return {"error": "unsupported_read_arguments"}
    if not isinstance(request.get("path"), str):
        return {"error": "path_must_be_string"}
    path = Path(request["path"])
    if not path.is_absolute() or ".." in path.parts:
        return {"error": "path_not_public"}
    resolved = path.resolve()
    allowed = (path in PUBLIC_FILES and resolved == path) or (
        path.is_relative_to(OUTPUT_ROOT) and resolved.is_relative_to(OUTPUT_ROOT.resolve()))
    if not allowed:
        return {"error": "path_not_public"}
    offset, limit = request.get("offset", 0), request.get("limit", 6000)
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 6000:
        return {"error": "invalid_page_bounds"}
    if not path.is_file():
        return {"error": "file_not_found", "path": str(path)}
    if path.stat().st_size > MAX_FILE_BYTES:
        return {"error": "file_too_large", "max_bytes": MAX_FILE_BYTES}
    raw = path.read_bytes()
    if len(raw) > MAX_FILE_BYTES:
        return {"error": "file_too_large", "max_bytes": MAX_FILE_BYTES}
    text = raw.decode("utf-8")
    stream = request.get("stream") or None
    if stream == "raw":
        stream = None
    if stream is not None:
        if stream not in ("stdout", "stderr"):
            return {"error": "invalid_archive_stream"}
        try:
            value = json.loads(text)
        except ValueError:
            return {"error": "stream_requires_json_archive", "hint": "Use stream=raw for Markdown or source files."}
        if not isinstance(value, dict) or not isinstance(value.get(stream), str):
            return {"error": "archive_stream_not_text"}
        text = value[stream]
    digest = hashlib.sha256(text.encode()).hexdigest()
    if request.get("expected_sha256") not in (None, "", digest):
        return {"error": "revision_changed", "sha256": digest, "restart_offset": 0}
    if action == "read_json":
        return select_json(text, request, digest)
    if offset > len(text):
        return {"error": "offset_out_of_range", "total_chars": len(text)}
    end = min(offset + limit, len(text))
    return {"status": "page", "path": str(path), "stream": stream, "sha256": digest,
            "offset": offset, "end_offset": end, "next_offset": end if end < len(text) else None,
            "total_chars": len(text), "eof": end == len(text), "content": text[offset:end]}


if __name__ == "__main__":
    try:
        result = handle(json.load(sys.stdin))
    except (OSError, UnicodeError, ValueError, TypeError, KeyError) as error:
        result = {"error": "context_io_" + type(error).__name__}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
