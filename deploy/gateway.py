"""Host-only, metered Responses transport; no provider credentials enter the solver."""

import json
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request


def dump(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


class Gateway:
    def __init__(self, output, url, key, model, limits, effort="high"):
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Use an HTTP(S) Responses URL without embedded credentials")
        if parsed.query or parsed.fragment:
            raise ValueError("Responses URL must not contain query parameters or fragments")
        self.output, self.url, self.key = Path(output), url, key
        self.model, self.limits, self.effort = model, limits, effort
        self.states = {"harness": dict(requests=0, input_tokens=0, output_tokens=0,
            total_tokens=0, returned_models=[], responses=[], error=None)}
        self.began = time.monotonic()

    def save(self):
        dump(self.output / "model-usage.json", self.states["harness"])

    def call(self, payload):
        state, limits = self.states["harness"], self.limits
        elapsed = time.monotonic() - self.began
        if (state["error"] or elapsed >= limits["wall_seconds"] or
                state["requests"] >= limits["model_requests"] or
                state["total_tokens"] >= limits["total_tokens_soft"] or
                state["output_tokens"] >= limits["output_tokens_soft"]):
            state["error"] = state["error"] or "model_budget_exhausted"
            self.save()
            raise RuntimeError(state["error"])
        if payload.get("model") != self.model:
            raise ValueError("model_mismatch")
        if any(t.get("type") != "function" for t in payload.get("tools", [])):
            raise ValueError("Only sandbox function tools are supported")
        payload = dict(payload, store=False, stream=False)
        payload["reasoning"] = {"effort": self.effort}
        payload["max_output_tokens"] = min(payload.get("max_output_tokens", 7000),
            limits["response_output_tokens"], limits["output_tokens_soft"] - state["output_tokens"])
        remaining = limits["total_tokens_soft"] - state["total_tokens"]
        payload["instructions"] += (f"\nRuntime budget remaining: {remaining} total tokens, "
            f"{limits['model_requests'] - state['requests']} requests. Reserve capacity for "
            "safe returns, truthful records, handover/readback and final answer. This is not laboratory evidence.")
        state["requests"] += 1
        number = state["requests"]
        dump(self.output / f"model-{number:03d}-request.json", payload)
        request = urllib.request.Request(self.url, data=json.dumps(payload).encode(),
            headers={"Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=max(1, min(180, limits["wall_seconds"] - elapsed))) as response:
                raw = response.read()
            (self.output / f"model-{number:03d}-response.raw").write_bytes(raw)
            result = json.loads(raw)
            usage = result.get("usage", {})
            if any(type(usage.get(k)) is not int or usage[k] < 0
                   for k in ("input_tokens", "output_tokens", "total_tokens")):
                raise ValueError("response_usage_missing")
            if usage["total_tokens"] != usage["input_tokens"] + usage["output_tokens"]:
                raise ValueError("response_usage_inconsistent")
            if not isinstance(result.get("output"), list):
                raise ValueError("response_output_missing")
            for key in ("input_tokens", "output_tokens", "total_tokens"):
                state[key] += usage[key]
            state["returned_models"].append(result.get("model"))
            state["responses"].append({"number": number, "id": result.get("id"),
                "status": result.get("status"), "model": result.get("model"), "usage": usage})
            self.save()
            return result
        except urllib.error.HTTPError as error:
            state["error"] = f"upstream_http_{error.code}"
        except (OSError, ValueError) as error:
            state["error"] = "transport_or_schema_" + type(error).__name__
        self.save()
        raise RuntimeError(state["error"])
