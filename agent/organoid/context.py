"""Deterministic, recoverable context compression; never infers laboratory state."""

from collections import Counter, OrderedDict, deque
from copy import deepcopy
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

from agent.organoid.attention import memory_order, route_attention

POLICY = {"version": "evidence-context-v4.1", "max_input_chars": 36000,
          "recent_turns": 2, "stdout_chars": 4800, "stderr_chars": 1800,
          "catalog_entries": 6, "working_memory_chars": 2400,
          "deduplicate": False, "json_delta": False, "repeated_call_stop": 6,
          "pinned_protocol_chars": 18000}

MEMORY_FIELDS = ("as_of_min", "goal", "next_actions", "pending_operations", "uncertainties", "evidence_refs")


def working_memory(raw):
    """Expose only explicitly authored notes, retaining their time and trust boundary."""
    info = {"kind": "agent_authored_unverified", "path": "/output/working-memory.json"}
    if len(raw.encode()) > 65536:
        return dict(info, error="working_memory_too_large")
    try:
        value = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite")))
    except ValueError:
        return dict(info, error="invalid_working_memory_json")
    if not isinstance(value, dict) or set(value) - set(MEMORY_FIELDS):
        return dict(info, error="unsupported_working_memory_fields", allowed_fields=list(MEMORY_FIELDS))
    if ("as_of_min" not in value or type(value["as_of_min"]) not in (int, float) or
            not 0 <= value["as_of_min"] <= 720 or
            ("goal" in value and not isinstance(value["goal"], str)) or
            any(k in value and not isinstance(value[k], list) for k in MEMORY_FIELDS[2:])):
        return dict(info, error="invalid_working_memory_schema")
    selected = {"as_of_min": value["as_of_min"]}
    if "goal" in value:
        selected["goal"] = clip(value["goal"], 300)
    info.update(sha256=hashlib.sha256(raw.encode()).hexdigest(), data=selected, omitted={})
    for key in ("pending_operations", "next_actions", "uncertainties", "evidence_refs"):
        if key not in value:
            continue
        selected[key] = []
        selected_indices = []
        info.setdefault("selected_source_indices", {})[key] = selected_indices
        for source_index, item in memory_order(key, value[key], value["as_of_min"]):
            selected[key].append(item)
            selected_indices.append(source_index)
            if len(encode(info)) > POLICY["working_memory_chars"] - 500:
                selected[key].pop()
                selected_indices.pop()
                continue
        if len(selected[key]) != len(value[key]):
            info["omitted"][key] = len(value[key]) - len(selected[key])
    if len(encode(info)) > POLICY["working_memory_chars"]:
        return {"kind": info["kind"], "path": info["path"], "sha256": info["sha256"],
                "error": "working_memory_preview_too_large"}
    return info


class ContextArchiveError(RuntimeError):
    pass


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def clip(text, limit):
    if len(text) <= limit:
        return text
    marker = "\n[omitted; read full archive]\n"
    if limit <= len(marker):
        return text[:limit]
    space = max(0, limit - len(marker))
    return text[:space * 2 // 3] + marker + text[-(space - space * 2 // 3):]


def structural_preview(value, depth=0, key=""):
    if isinstance(value, str):
        binary_key = any(part in key.lower() for part in ("base64", "b64", "image_bytes"))
        binary_value = value.startswith("data:image/") or (
            len(value) > 512 and re.fullmatch(r"[A-Za-z0-9+/=]+", value) is not None)
        if binary_key or binary_value:
            return {"omitted_binary_chars": len(value),
                    "sha256": hashlib.sha256(value.encode()).hexdigest()}
        return clip(value, 700)
    if isinstance(value, dict):
        if depth >= 5:
            return {"omitted_object_keys": list(value)[:12], "key_count": len(value)}
        # Errors and receipts appear before bulky histories in a size-limited preview.
        important = ("error", "status", "time", "current_time", "evidence_id", "capture_id", "operation_id")
        keys = sorted(value, key=lambda k: k not in important)
        result = {k: structural_preview(value[k], depth + 1, k) for k in keys[:24]}
        if len(keys) > 24:
            result["_omitted_key_count"] = len(keys) - 24
        return result
    if isinstance(value, list):
        if depth >= 5:
            return {"omitted_list_items": len(value)}
        indices = list(range(len(value))) if len(value) <= 4 else [0, 1, len(value) - 2, len(value) - 1]
        # Surface explicit failures in the middle as well as head/tail samples.
        failures = [i for i, row in enumerate(value) if isinstance(row, dict) and
                    (row.get("error") or row.get("status") in ("failed", "blocked", "unknown", "review_required"))]
        indices = sorted(set(indices + failures[:4]))
        projected = [structural_preview(value[i], depth + 1) for i in indices]
        ordinary = projected if len(indices) == len(value) else {
            "item_count": len(value), "indices": indices, "items": projected}
        if projected and all(isinstance(row, dict) for row in projected):
            columns = list(dict.fromkeys(k for row in projected for k in row))
            common = {k: projected[0][k] for k in columns if all(k in row for row in projected)
                      and all(encode(row[k]) == encode(projected[0][k]) for row in projected)}
            columns = [k for k in columns if k not in common]
            table = {"format": "record_table", "item_count": len(value), "indices": indices,
                     "columns": columns, "rows": [[row.get(k) for k in columns] for row in projected]}
            if common:
                table["common_for_selected"] = common
            missing = [[i, [j for j, k in enumerate(columns) if k not in row]]
                       for i, row in enumerate(projected) if any(k not in row for k in columns)]
            if missing:
                table["missing_cells"] = missing
            if len(encode(table)) < len(encode(ordinary)):
                return table
        return ordinary
    return value


def preview(text, limit):
    try:
        value = json.loads(text)
    except ValueError:
        decoder, documents, offset = json.JSONDecoder(), [], 0
        try:
            while offset < len(text):
                while offset < len(text) and text[offset].isspace():
                    offset += 1
                if offset == len(text):
                    break
                document, offset = decoder.raw_decode(text, offset)
                documents.append(document)
                if len(documents) > 128:
                    raise ValueError("too_many_documents")
        except ValueError:
            documents = []
        if len(documents) > 1:
            sequence = {"format": "json_sequence_projection", "document_count": len(documents),
                        "value": structural_preview(documents), "complete": False}
            if len(encode(sequence)) <= limit:
                return sequence
        return {"format": "text_excerpt", "text": clip(text, limit), "complete": len(text) <= limit}
    if len(encode(value)) <= limit and not contains_binary(value):
        return {"format": "json_projection", "value": value, "complete": True}
    projected = encode(structural_preview(value))
    if len(projected) <= limit:
        return {"format": "json_projection", "value": json.loads(projected),
                "complete": projected == encode(value)}
    # A JSON envelope stays valid even if the inner projection needs an excerpt.
    return {"format": "json_excerpt", "text": clip(projected, limit), "complete": False}


class ContainerArchive:
    """Write public artifacts inside the solver, with no host mount or shell expansion."""

    def __init__(self, container):
        self.container = container

    def write(self, path, value):
        path = PurePosixPath(path)
        if not path.is_relative_to("/output/context") or ".." in path.parts:
            raise ValueError("archive_path_outside_context")
        data = encode(value)
        script = ("import sys; from pathlib import Path; p=Path(sys.argv[1]); "
                  "p.parent.mkdir(parents=True,exist_ok=True); "
                  "p.write_text(sys.stdin.read(),encoding='utf-8')")
        result = subprocess.run(["docker", "exec", "-i", self.container, "python", "-c", script, str(path)],
                                input=data, text=True, capture_output=True, timeout=15)
        if result.returncode:
            raise ContextArchiveError("context_archive_write_failed: " + clip(result.stderr, 400))
        return {"path": str(path), "sha256": hashlib.sha256(data.encode()).hexdigest(),
                "bytes": len(data.encode())}

    def read_memory(self):
        script = ("from pathlib import Path; import sys; p=Path('/output/working-memory.json'); "
                  "sys.stdout.write(p.open(encoding='utf-8').read(65537) if p.is_file() else '')")
        result = subprocess.run(["docker", "exec", self.container, "python", "-c", script],
                                text=True, capture_output=True, timeout=15)
        if result.returncode:
            raise ContextArchiveError("working_memory_read_failed: " + clip(result.stderr, 400))
        if not result.stdout:
            return None
        memory = working_memory(result.stdout)
        if len(result.stdout.encode()) <= 65536:
            digest = hashlib.sha256(result.stdout.encode()).hexdigest()
            memory["snapshot_archive"] = self.write(f"/output/context/memory/{digest}.json", {"raw": result.stdout})
        return memory

    def tool(self, name, arguments):
        if not isinstance(arguments, dict):
            return {"error": "arguments_must_be_object", "exit_code": 1}
        if name == "update_memory":
            if set(arguments) != {"data"}:
                return {"error": "update_memory_requires_data", "exit_code": 1}
            note = working_memory(encode(arguments["data"]))
            if "error" in note:
                return {"error": note["error"], "exit_code": 1}
            request = {"action": "write_memory", "data": arguments["data"]}
        elif name == "observe_brief":
            request = dict(arguments, action="observe_brief")
        elif name in ("read_file", "read_json"):
            request = dict(arguments, action=name)
        else:
            return {"error": "unknown_tool", "exit_code": 1}
        source = Path(__file__).with_name("context_io.py").read_text()
        result = subprocess.run(["docker", "exec", "-i", self.container, "python", "-c", source],
                                input=encode(request), text=True, capture_output=True, timeout=15)
        if result.returncode:
            raise ContextArchiveError("context_tool_transport_failed: " + clip(result.stderr, 400))
        value = json.loads(result.stdout)
        return dict(value, exit_code=1 if "error" in value else 0)


def compact_result(result, archive):
    return {"exit_code": result.get("exit_code"), "error": result.get("error"),
            "archive": archive, "stdout": preview(result.get("stdout", ""), POLICY["stdout_chars"]),
            "stderr": preview(result.get("stderr", ""), POLICY["stderr_chars"]),
            "source_truncated": {k: result.get(k, False) for k in ("stdout_truncated", "stderr_truncated")},
            "notice": "Preview only. Archive contains the full available result; omitted content is not evidence of absence."}


def json_changes(before, after, path=(), changes=None):
    """Exact JSON object delta; arrays are replaced atomically, never guessed by ID."""
    changes = [] if changes is None else changes
    if type(before) is type(after) and encode(before) == encode(after):
        return changes
    if isinstance(before, dict) and isinstance(after, dict):
        for key in before:
            if key not in after:
                changes.append({"op": "remove", "path": [*path, key]})
        for key in after:
            if key not in before:
                changes.append({"op": "set", "path": [*path, key], "value": after[key]})
            else:
                json_changes(before[key], after[key], (*path, key), changes)
    else:
        changes.append({"op": "set", "path": list(path), "value": after})
    return changes


def contains_binary(value):
    if isinstance(value, str):
        return value.startswith("data:image/") or (len(value) > 512 and
            re.fullmatch(r"[A-Za-z0-9+/=]+", value) is not None)
    if isinstance(value, dict):
        return any((isinstance(v, str) and re.search(r"base64|b64|image_bytes", k, re.I)) or
                   contains_binary(v) for k, v in value.items())
    return isinstance(value, list) and any(contains_binary(v) for v in value)


class ResultCompressor:
    """Deduplicate exact outputs; delta only against the same public tool command."""

    def __init__(self, *, policy=None):
        self.policy = dict(POLICY, **(policy or {}))
        self.previous = OrderedDict()
        self.formats = {}

    def compact(self, result, archive, *, tool, arguments):
        compact = {"archive": archive, "exit_code": result.get("exit_code")}
        if result.get("error") is not None:
            compact["error"] = result["error"]
        truncated = [k for k in ("stdout_truncated", "stderr_truncated") if result.get(k)]
        if truncated:
            compact["source_truncated"] = truncated
        key = encode([tool, arguments])
        previous = self.previous.get(key)
        for stream, limit in (("stdout", POLICY["stdout_chars"]), ("stderr", POLICY["stderr_chars"])):
            text = result.get(stream, "")
            if not text:
                continue
            current = preview(text, limit)
            if self.policy["deduplicate"] and previous and text == previous["result"].get(stream, ""):
                candidate = {"format": "unchanged", "base_archive": previous["archive"]["path"],
                             "stream": stream, "sha256": hashlib.sha256(text.encode()).hexdigest()}
                if len(encode(candidate)) < len(encode(current)):
                    current = candidate
            elif self.policy["json_delta"] and previous and not truncated and not previous["truncated"]:
                try:
                    old_value = json.loads(previous["result"].get(stream, ""))
                    new_value = json.loads(text)
                except ValueError:
                    pass
                else:
                    changes = json_changes(old_value, new_value)
                    candidate = {"format": "json_delta", "base_archive": previous["archive"]["path"],
                                 "stream": stream, "changes": changes,
                                 "sha256": hashlib.sha256(text.encode()).hexdigest()}
                    # A delta is complete, not a projection. Binary or enormous values stay archived.
                    if len(changes) <= 32 and len(encode(candidate)) <= limit and not contains_binary(changes) and not any(
                            re.search(r"base64|b64|image_bytes", encode(c["path"]), re.I) for c in changes
                    ) and len(encode(candidate)) < len(encode(current)):
                        current = candidate
            compact[stream] = current
            if not current.get("complete", False) and current["format"] not in ("unchanged", "json_delta"):
                compact.setdefault("read_more", {})[stream] = {
                    "tool": "read_file", "path": archive["path"], "stream": stream, "offset": 0,
                    "limit": 6000, "note": "Read successive next_offset pages; the head/tail preview does not cover the middle."}
            self.formats[current["format"]] = self.formats.get(current["format"], 0) + 1
        self.previous[key] = {"result": deepcopy(result), "archive": deepcopy(archive), "truncated": truncated}
        self.previous.move_to_end(key)
        if len(self.previous) > 64:
            self.previous.popitem(last=False)
        return compact


class RecoveryLedger:
    """Transport progress only: delivered pages, saved notes and repeated calls."""

    def __init__(self, *, expected_protocol_sha256=None):
        self.documents = OrderedDict()
        self.last_fingerprint = None
        self.repeated = 0
        self.last_call = None
        self.memory_saved = False
        self.recent_fingerprints = deque(maxlen=16)
        self.protocol_revision = None
        self.protocol_pages = {}
        self.protocol_contract = None
        self.expected_protocol_sha256 = expected_protocol_sha256
        self.contract_error = None
        self.latest_observation = None
        self.terminal_calls_since_observation = 0
        self.observation_refresh_failed = False

    def record(self, tool, arguments, result, archive):
        fingerprint = hashlib.sha256(encode([tool, arguments, result]).encode()).hexdigest()
        self.repeated = self.repeated + 1 if fingerprint == self.last_fingerprint else 1
        self.last_fingerprint = fingerprint
        self.recent_fingerprints.append(fingerprint)
        self.last_call = {"tool": tool, "arguments_excerpt": clip(encode(arguments), 180),
                          "exit_code": result.get("exit_code"), "error": result.get("error"),
                          "archive": archive["path"], "same_request_and_result_in_a_row": self.repeated,
                          "same_request_and_result_in_last16": Counter(self.recent_fingerprints)[fingerprint]}
        if tool == "update_memory" and result.get("status") == "memory_saved":
            self.memory_saved = True
        if tool == "terminal":
            self.terminal_calls_since_observation += 1
        if tool == "observe_brief" and result.get("status") != "observed":
            self.observation_refresh_failed = True
        if tool == "observe_brief" and result.get("status") == "observed":
            self.latest_observation = {k: result[k] for k in (
                "at_min", "raw_path", "requirements", "outside_plates", "active_operations",
                "clock_mode", "selection", "raw_sha256", "omitted_requirements", "omitted_active_operations") if k in result}
            self.terminal_calls_since_observation = 0
            self.observation_refresh_failed = False
        if (tool == "read_file" and isinstance(arguments, dict) and arguments.get("path") == "/app/PROTOCOL.md"
                and result.get("error") == "revision_changed"):
            self.protocol_pages, self.protocol_contract = {}, None
            self.protocol_revision = result.get("sha256")
        if tool == "read_file" and result.get("status") == "page":
            key = encode([result["path"], result.get("stream")])
            document = self.documents.get(key)
            if document is None or document["sha256"] != result["sha256"]:
                document = {"path": result["path"], "stream": result.get("stream"),
                            "sha256": result["sha256"], "total_chars": result["total_chars"], "ranges": []}
                self.documents[key] = document
            intervals = sorted(document["ranges"] + [[result["offset"], result["end_offset"]]])
            merged = []
            for start, end in intervals:
                if merged and start <= merged[-1][1]:
                    merged[-1][1] = max(end, merged[-1][1])
                else:
                    merged.append([start, end])
            document["ranges"] = merged
            covered = merged[0][1] if merged and merged[0][0] == 0 else 0
            document["next_unread_offset"] = covered if covered < document["total_chars"] else None
            document["fully_delivered"] = covered == document["total_chars"]
            if result["path"] == "/app/PROTOCOL.md" and result.get("stream") is None:
                if self.protocol_revision != result["sha256"]:
                    self.protocol_pages, self.protocol_contract = {}, None
                    self.protocol_revision = result["sha256"]
                matches = self.expected_protocol_sha256 in (None, result["sha256"])
                within_limit = result["total_chars"] <= POLICY["pinned_protocol_chars"]
                self.contract_error = ("public_protocol_hash_mismatch" if not matches else
                                       "protocol_too_large_to_pin" if not within_limit else None)
                if matches and within_limit and (len(self.protocol_pages) < 128 or result["offset"] in self.protocol_pages):
                    self.protocol_pages[result["offset"]] = result["content"]
                if matches and within_limit and document["fully_delivered"]:
                    text = ""
                    for start, content in sorted(self.protocol_pages.items()):
                        overlap = min(len(content), max(0, len(text) - start))
                        if start > len(text) or text[start:start + overlap] != content[:overlap]:
                            break
                        text += content[overlap:]
                    if len(text) == document["total_chars"] and hashlib.sha256(text.encode()).hexdigest() == result["sha256"]:
                        self.protocol_contract = {"kind": "public_task_contract_not_device_state",
                                                  "path": result["path"], "sha256": result["sha256"], "content": text}
            self.documents.move_to_end(key)
            if len(self.documents) > 8:
                self.documents.popitem(last=False)

    def snapshot(self):
        documents = []
        for value in list(self.documents.values())[-3:]:
            documents.append({k: v for k, v in value.items() if k != "ranges"})
        result = {"kind": "transport_history_not_laboratory_truth", "documents": documents,
                  "last_call": self.last_call, "memory_saved_via_tool": self.memory_saved}
        if self.contract_error:
            result["contract_error"] = self.contract_error
        if self.latest_observation is not None:
            observation = deepcopy(self.latest_observation)
            observation["freshness"] = {
                "state": "refresh_required" if self.terminal_calls_since_observation or self.observation_refresh_failed else "snapshot_only",
                "terminal_calls_since_observation": self.terminal_calls_since_observation,
                "reason": "last_observation_refresh_failed" if self.observation_refresh_failed else
                          "terminal_may_change_state" if self.terminal_calls_since_observation else
                          "wall_clock_may_advance" if observation.get("clock_mode") == "wall" else "captured_state_only"}
            result["latest_public_observation"] = observation
        if self.last_call and self.last_call["same_request_and_result_in_last16"] >= 3:
            result["warning"] = "Identical request/result repeated. No new information delivered; use read_file pagination or preserve your next step with update_memory."
        return result

    def pinned_contract(self):
        return deepcopy(self.protocol_contract)

    def stalled(self):
        return self.repeated >= POLICY["repeated_call_stop"]


class ContextWindow:
    def __init__(self, instruction, *, policy=None):
        self.policy = dict(POLICY, **(policy or {}))
        self.initial = {"role": "user", "content": instruction}
        self.turns = []
        if len(encode([self.initial])) + 4000 > self.policy["max_input_chars"]:
            raise ValueError("task_exceeds_context_budget")

    def add_turn(self, items, outputs, archive):
        calls = [x for x in items if x.get("type") == "function_call"]
        ids = [x["call_id"] for x in calls]
        if len(ids) != len(set(ids)) or ids != [x.get("call_id") for x in outputs]:
            raise ValueError("incomplete_or_unpaired_tool_turn")
        catalog = []
        for call, output in zip(calls, outputs):
            result = json.loads(output["output"])
            catalog.append({"call_id": call["call_id"], "tool": call["name"],
                            "exit_code": result.get("exit_code"), "error": result.get("error"),
                            "result_archive": result.get("archive")})
        self.turns.append({"items": deepcopy(items + outputs), "archive": archive, "calls": catalog})

    def build(self, budget, memory=None, recovery=None, contract=None):
        keep = min(self.policy["recent_turns"], len(self.turns))
        while True:
            older = self.turns[:len(self.turns) - keep]
            checkpoint = {"policy": self.policy["version"], "completed_model_turns": len(self.turns),
                          "archived_turns": len(older), "budget_remaining": budget,
                          "index_path": "/output/context/index.json",
                          "archive_columns": ["turn", "path", "call_count", "exit_codes_last2", "errors_last2"],
                          "recent_archives": [[i + 1, t["archive"]["path"], len(t["calls"]),
                                               [c["exit_code"] for c in t["calls"][-2:]],
                                               [c["error"] for c in t["calls"][-2:] if c["error"]]]
                              for i, t in list(enumerate(older))[-self.policy["catalog_entries"]:]]}
            if memory is not None:
                checkpoint["working_memory"] = memory
            else:
                checkpoint["working_memory_status"] = "missing; use update_memory to preserve your next step before old turns leave context"
            if recovery is not None:
                checkpoint["attention"] = route_attention(memory, recovery, budget)
                # Observation details already live in the tool archive and focus queue.
                checkpoint["recovery"] = {k: v for k, v in recovery.items() if k != "latest_public_observation"}
            if contract is not None:
                checkpoint["public_contract"] = contract
            messages = [self.initial, {"role": "user", "content": "Runtime context checkpoint:\n" + encode(checkpoint)}]
            for turn in self.turns[len(self.turns) - keep:]:
                messages.extend(turn["items"])
            if len(encode(messages)) <= self.policy["max_input_chars"]:
                return messages, {"input_chars": len(encode(messages)), "retained_turns": keep,
                                  "archived_turns": len(older), "policy": self.policy}
            if not keep:
                raise ValueError("checkpoint_exceeds_context_budget")
            keep -= 1

    def index(self):
        return {"policy": self.policy, "turns": [
            {"turn": i + 1, "archive": t["archive"], "calls": t["calls"]}
            for i, t in enumerate(self.turns)]}
