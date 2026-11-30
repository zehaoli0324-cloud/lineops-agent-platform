"""Harness focus routing over explicit public transport state and authored notes.

This does not change a model's neural attention or dispatch laboratory actions.
"""

import math


UNRESOLVED = {"unknown", "pending", "running", "accepted", "review_required", "blocked"}


def finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def memory_order(field, values, as_of_min):
    def priority(pair):
        index, item = pair
        if not isinstance(item, dict):
            return (2, float("inf"), index)
        unresolved = item.get("status") in UNRESOLVED
        unknown_effect = item.get("status") == "unknown"
        deadline = item.get("deadline_min")
        slack = deadline - as_of_min if finite_number(deadline) and finite_number(as_of_min) else float("inf")
        return (0 if unknown_effect else 1 if unresolved else 2, slack, index)
    return sorted(enumerate(values), key=priority) if field == "pending_operations" else list(enumerate(values))


def route_attention(memory, recovery, budget):
    """Choose a small focus queue without upgrading notes into environment facts."""
    focus = {"kind": "harness_focus_not_neural_attention", "items": [],
             "rules": "Unknown effects require confirmation; notes are unverified; deadlines never authorize actions."}
    items = focus["items"]
    observation = recovery.get("latest_public_observation")
    if observation:
        focus["public_observation_at_min"] = observation["at_min"]
        focus["public_observation_path"] = observation["raw_path"]
        if observation.get("raw_sha256"):
            focus["public_observation_sha256"] = observation["raw_sha256"]
        freshness = observation.get("freshness", {"state": "snapshot_only"})
        focus["observation_freshness"] = freshness
        focus["observation_selection"] = observation.get("selection", {})
        focus["observation_omissions"] = {k: observation[k] for k in (
            "omitted_requirements", "omitted_active_operations") if k in observation}
        needs_refresh = freshness.get("state") == "refresh_required" or observation.get("clock_mode") == "wall"
        if needs_refresh:
            items.append({"lane": "refresh", "source": "runtime_invalidation",
                          "tool": "observe_brief", "reason": freshness.get("reason", "wall_clock_may_advance")})
        for operation in observation.get("active_operations", [])[:2]:
            items.append({"lane": "confirm_effect" if operation.get("receipt") == "unknown" else "operation_receipt",
                          "source": "public_observation_historical",
                          "operation_id": operation.get("operation_id"), "receipt": operation.get("receipt")})
        if observation.get("outside_plates"):
            items.append({"lane": "outside_plate", "source": "public_observation_historical",
                          "plate_ids": list(observation["outside_plates"])[:4]})
        for job in observation.get("requirements", [])[:2]:
            if not needs_refresh and job.get("state", {}).get("completed_at") is None:
                items.append({"lane": "released_requirement", "source": "public_observation_historical",
                              "job_id": job["job_id"], "deadline_min": job.get("deadline_min"),
                              "source_pointer": job.get("source_pointer"),
                              **({"observed_slack_min": job["deadline_min"] - observation["at_min"]}
                                 if finite_number(job.get("deadline_min")) and finite_number(observation["at_min"]) else {})})
    for document in recovery.get("documents", []):
        if document.get("path") == "/app/PROTOCOL.md" and not document.get("fully_delivered"):
            items.append({"lane": "contract", "source": "transport_delivery",
                          "reason": "protocol_not_fully_delivered", "tool": "read_file",
                          "arguments": {"path": document["path"],
                                        "offset": document.get("next_unread_offset", 0),
                                        "expected_sha256": document["sha256"]}})
    if recovery.get("warning"):
        items.append({"lane": "recovery", "source": "transport_repetition",
                      "reason": "repeated_request_did_not_deliver_new_information"})
    if memory is None or "error" in memory:
        items.append({"lane": "memory", "source": "runtime_validation",
                      "reason": "working_memory_missing_or_invalid", "tool": "update_memory"})
    else:
        data = memory.get("data", {})
        focus["notes_as_of_min"] = data.get("as_of_min")
        if observation and finite_number(observation.get("at_min")) and finite_number(data.get("as_of_min")):
            focus["notes_age_at_observation_min"] = observation["at_min"] - data["as_of_min"]
        candidates = []
        for field in ("pending_operations", "next_actions", "uncertainties"):
            for index, item in memory_order(field, data.get(field, []), data.get("as_of_min"))[:2]:
                lane = "confirm_effect" if isinstance(item, dict) and item.get("status") == "unknown" else field
                indices = memory.get("selected_source_indices", {}).get(field)
                source_index = indices[index] if indices is not None else index
                candidate = {"lane": lane, "source": "agent_authored_unverified",
                             "memory_ref": f"/output/working-memory.json#/{field}/{source_index}"}
                if isinstance(item, dict):
                    deadline = item.get("deadline_min")
                    if finite_number(deadline) and finite_number(data.get("as_of_min")):
                        candidate["reported_slack_min"] = deadline - data["as_of_min"]
                candidates.append(candidate)
        items.extend(candidates)
        if memory.get("omitted"):
            focus["omitted_notes"] = memory["omitted"]
    remaining = budget.get("total_tokens_soft")
    if finite_number(remaining) and remaining < 5000:
        items.insert(0, {"lane": "handover", "source": "runtime_budget",
                         "reason": "low_model_budget_save_truthful_state_and_pending_checks"})
    priorities = {"handover": 0, "confirm_effect": 1, "contract": 2, "refresh": 2.5,
                  "outside_plate": 3, "operation_receipt": 4, "recovery": 5,
                  "memory": 6, "released_requirement": 7, "pending_operations": 8,
                  "next_actions": 9, "uncertainties": 10}
    items.sort(key=lambda item: priorities[item["lane"]])
    focus["omitted_focus_items"] = max(0, len(items) - 8)
    focus["items"] = items[:8]
    return focus
