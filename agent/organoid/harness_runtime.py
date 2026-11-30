"""Frozen harness loop excerpt; requires an injected metered gateway and solver container."""
import json
from pathlib import Path
import time
from agent.organoid.trial import command, terminal
from agent.organoid.context import ContainerArchive, ContextWindow, POLICY, ResultCompressor, RecoveryLedger, encode
from agent.organoid.extended_contract import LIMITS, HARNESS as HARNESS_INSTRUCTIONS
MODEL = "gpt-6.1-sol"
COMPONENT_SMOKE = False
EXTENDED_COMPONENT = True
def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")

TOOLS = [{"type": "function", "name": "terminal", "description":
    "Run a shell command in the isolated solver container. Returns bounded stdout/stderr previews and a full-result archive path. Read archives selectively; save large data to files. No host, grader or reference access.",
    "parameters": {"type": "object", "properties": {"command": {"type": "string"},
        "timeout_sec": {"type": "integer", "minimum": 1, "maximum": 60}},
        "required": ["command"], "additionalProperties": False}},
    {"type": "function", "name": "read_file", "description":
     "Read exact pages from public files or /output. stream raw reads ordinary text; stdout/stderr extract JSON archive fields. First expected_sha256 may be empty. Follow next_offset until eof. Pages are never re-compressed.",
     "parameters": {"type": "object", "properties": {
         "path": {"type": "string"}, "offset": {"type": "integer", "minimum": 0},
         "limit": {"type": "integer", "minimum": 1, "maximum": 6000},
         "stream": {"type": "string", "enum": ["stdout", "stderr", "raw"]},
        "expected_sha256": {"type": "string", "description": "Empty on first read, then returned hash. stream raw reads a file; stdout/stderr extract archive fields."}}, "required": ["path"], "additionalProperties": False}},
    {"type": "function", "name": "update_memory", "description":
     "Atomically save your own structured working notes. This does not perform any lab action or confirm task completion. Save pending operations, evidence paths, uncertainties and next steps.",
     "parameters": {"type": "object", "properties": {"data": {"type": "object", "properties": {
         "as_of_min": {"type": "number", "minimum": 0, "maximum": 720}, "goal": {"type": "string"},
         "next_actions": {"type": "array", "items": {}},
         "pending_operations": {"type": "array", "items": {}},
         "uncertainties": {"type": "array", "items": {}},
         "evidence_refs": {"type": "array", "items": {}}},
         "required": ["as_of_min"], "additionalProperties": False}},
         "required": ["data"], "additionalProperties": False}},
    {"type": "function", "name": "observe_brief", "description":
     "Read public lab /observe: small projection of released work, deadlines and operations, with full raw snapshot path. No act calls, physical actions or private truth. Omitted fields are not absent.",
     "parameters": {"type": "object", "properties": {
         "job_id": {"type": ["string", "null"], "description": "Optional released job selector. Omit, null or empty means no filter; safety context remains global."},
         "plate_id": {"type": ["string", "null"], "description": "Optional plate selector for released requirements. Omit, null or empty means no filter."}}, "additionalProperties": False}},
    {"type": "function", "name": "read_json", "description":
     "Read exact JSON value by pointer from public files or /output. Optional stdout/stderr selects JSON archive text first. Returns child pointers if too large. Does not assert laboratory truth.",
     "parameters": {"type": "object", "properties": {
         "path": {"type": "string"}, "pointer": {"type": "string"},
         "stream": {"type": "string", "enum": ["raw", "stdout", "stderr"]},
         "expected_sha256": {"type": "string"},
         "max_chars": {"type": "integer", "minimum": 256, "maximum": 6000}},
         "required": ["path"], "additionalProperties": False}}]


def model_harness(gateway, container, output, instruction, *, protocol_sha256=None):
    context = ContextWindow(instruction)
    archive = ContainerArchive(container)
    compressor = ResultCompressor()
    recovery = RecoveryLedger(expected_protocol_sha256=protocol_sha256)
    messages, trace, metrics = [], [], []
    began = time.monotonic()
    from agent.organoid.progress import ProgressMonitor
    progress_monitor = ProgressMonitor()
    for index in range(LIMITS["model_requests"]):
        if time.monotonic() - began >= LIMITS["wall_seconds"]:
            return "wall_time_limit"
        state = gateway.states["harness"]
        recovery_state = recovery.snapshot()
        if EXTENDED_COMPONENT:
            probe = command(["docker", "exec", container, "python", "/app/progress.py"], timeout=10)
            advisory = progress_monitor.update(json.loads(probe.stdout),
                min((LIMITS["total_tokens_soft"] - state["total_tokens"]) / LIMITS["total_tokens_soft"],
                    (LIMITS["model_requests"] - index) / LIMITS["model_requests"]))
            recovery_state["phase_progress"] = advisory
            dump(output / "progress-latest.json", advisory)
        messages, measurement = context.build({
            "total_tokens_soft": max(0, LIMITS["total_tokens_soft"] - state["total_tokens"]),
            "output_tokens_soft": max(0, LIMITS["output_tokens_soft"] - state["output_tokens"]),
            "model_requests": LIMITS["model_requests"] - index,
            "wall_seconds": max(0, round(LIMITS["wall_seconds"] - (time.monotonic() - began)))},
            memory=archive.read_memory(), recovery=recovery_state, contract=recovery.pinned_contract())
        if COMPONENT_SMOKE:
            from agent.organoid.report_smoke import json_object, readback_evidence
            probes = json.loads((output / "memory-probes.json").read_text()) if (output / "memory-probes.json").exists() else []
            note = json_object(probes[-1]["raw"]) if probes else None
            readback = readback_evidence(output, "harness", note) if note else None
            observed = [r["result"] for r in trace if r["call"]["name"] == "observe_brief" and r["result"].get("status") == "observed"]
            status = {"kind": "component_transport_progress_not_lab_success", "memory_present": note is not None,
                      "independent_readback_seen": readback is not None,
                      "latest_brief_time": observed[-1]["at_min"] if observed else None,
                      "next": "Write smoke-handover.json now using verified public IDs/time, then finish; do not repeat prior checks."
                              if readback and observed and observed[-1]["at_min"] == note.get("as_of_min") else
                              "Complete the two-program plan; preserve results before further exploration."}
            progress = "\nComponent progress: " + encode(status)
            if len(encode(messages)) + len(encode(progress)) <= POLICY["max_input_chars"]:
                messages[1]["content"] += progress
            measurement["input_chars"] = len(encode(messages))
        metrics.append({"request": index + 1, **measurement})
        dump(output / "context-metrics.json", metrics)
        dump(output / "conversation.json", messages)
        response = gateway.call({"model": MODEL, "instructions": HARNESS_INSTRUCTIONS,
            "input": messages, "tools": TOOLS, "stream": False, "parallel_tool_calls": False,
            "reasoning": {"effort": "high"}, "max_output_tokens": LIMITS["response_output_tokens"]})
        items = response.get("output", [])
        calls = [item for item in items if item.get("type") == "function_call"]
        outputs = []
        if not calls:
            dump(output / "conversation.json", messages + items)
            return "model_final_answer" if response.get("status") == "completed" else "incomplete_model_response"
        for call in calls:
            arguments = None
            try:
                arguments = json.loads(call["arguments"])
                result = terminal(container, arguments, uncapped=True) if call["name"] == "terminal" else archive.tool(call["name"], arguments)
            except (ValueError, KeyError, TypeError):
                result = {"error": "invalid_tool_arguments"}
            trace.append({"model_request": index + 1, "call": call, "result": result})
            dump(output / "tool-trace.json", trace)
            ref = archive.write(f"/output/context/tools/{len(trace):04d}.json", result)
            recovery.record(call.get("name", "unknown"), arguments, result, ref)
            model_result = (compressor.compact(result, ref, tool=call.get("name", "unknown"), arguments=arguments)
                            if call.get("name") == "terminal" else dict(result, archive=ref))
            outputs.append({"type": "function_call_output", "call_id": call["call_id"],
                            "output": encode(model_result)})
        ref = archive.write(f"/output/context/turns/{index + 1:04d}.json", items + outputs)
        context.add_turn(items, outputs, ref)
        archive.write("/output/context/index.json", context.index())
        dump(output / "context-index.json", context.index())
        dump(output / "context-formats.json", compressor.formats)
        archive.write("/output/context/recovery.json", recovery.snapshot())
        dump(output / "recovery.json", recovery.snapshot())
        dump(output / "conversation.json", messages + items + outputs)
        print(json.dumps({"arm": "harness", "model_requests": index+1, "tools": len(trace),
            "tokens": gateway.states["harness"]["total_tokens"]}), flush=True)
        if recovery.stalled():
            return "repeated_tool_stall"
    return "model_request_limit"

