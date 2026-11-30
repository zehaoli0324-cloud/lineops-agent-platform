"""Portable harness-only deployment, isolation checks, collection and grading."""

import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
import uuid

from deploy.gateway import Gateway, dump

ROOT = Path(__file__).resolve().parent


def command(args, *, check=True, timeout=120):
    return subprocess.run(args, capture_output=True, text=True, check=check, timeout=timeout)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_package():
    for name, expected in json.loads((ROOT / "deployment-manifest.json").read_text())["files"].items():
        if sha(ROOT / name) != expected:
            raise ValueError("package_hash_mismatch:" + name)


def read(path):
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except FileNotFoundError:
        return {}


def grade(run):
    from agent.organoid.extended_component import evaluate
    manifest = read(run / "manifest.json")
    if manifest["package_manifest_sha256"] != sha(ROOT / "deployment-manifest.json"):
        raise ValueError("Use the exact deployment package that created this run")
    for name, expected in manifest["hashes"].items():
        if sha(run / "source" / name) != expected:
            raise ValueError("run_source_changed:" + name)
    task = run / "source/task"
    arm = run / "harness"
    submission = arm / "submission"
    if any(p.is_symlink() for p in submission.rglob("*")):
        raise ValueError("submission_symlinks_not_allowed")
    proc = command([sys.executable, str(task / "tests/verify.py"), "--record", str(arm / "record.json"),
                    "--output", str(arm / "score.json")], check=False)
    dump(arm / "grading-process.json", {"exit_code": proc.returncode, "stderr": proc.stderr})
    if proc.returncode:
        raise RuntimeError("shift_grader_failed: see grading-process.json")
    hashes = {sha(p) for p in submission.rglob("*")
              if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".tif", ".tiff")}
    result = read(arm / "result.json")
    component = evaluate(read(arm / "record.json"), read(task / "environment/service/data/case.json"),
        read(arm / "score.json"), read(submission / "extended-handover.json"),
        read(submission / "working-memory.json"), read(submission / "job-ledger.json"), hashes,
        result["termination"] == "model_final_answer", cutoff=120, finish=135, scope="two_hour_imaging_v2")
    dump(arm / "component-score.json", component)
    return component


class MockServer:
    """Two scripted API responses for transport checks, never a model trial."""
    def __enter__(self):
        self.requests = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                if self.path != "/v1/responses" or self.headers.get("Authorization") != "Bearer deployment-test-only":
                    self.send_error(403)
                    return
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                owner.requests.append(payload)
                index = len(owner.requests)
                probe = ("python -c 'import json,numpy,scipy,PIL,simpy; "
                         "from imaging_client import call; from pathlib import Path; "
                         "print(json.dumps({\"public_time\":call()[\"time\"],"
                         "\"private_exists\":{p:Path(p).exists() for p in "
                         "[\"/tests/truth.json\",\"/state/record.json\",\"/lab/data/case.json\",\"/solution/harness.py\"]}}))'")
                output = ([{"type": "function_call", "call_id": "deployment-probe", "name": "terminal",
                            "arguments": json.dumps({"command": probe, "timeout_sec": 20})}] if index == 1 else
                          [{"type": "message", "role": "assistant", "content": [
                              {"type": "output_text", "text": "Deployment smoke completed; no laboratory work claimed."}]}])
                result = {"id": "mock-" + str(index), "model": payload["model"], "status": "completed",
                          "output": output, "usage": {"input_tokens": 10, "output_tokens": 10, "total_tokens": 20}}
                raw = json.dumps(result).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1/responses"
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


def execute(args, url, key, model):
    import agent.organoid.harness_runtime as runtime
    config = read(ROOT / "config/harness.json")
    runtime.MODEL = model
    runtime.LIMITS = dict(config["limits"])
    runtime.HARNESS_INSTRUCTIONS = config["harness_instructions"]
    if args.smoke:
        runtime.LIMITS.update(model_requests=3, wall_seconds=120)
    run = args.output.resolve()
    run.mkdir(parents=True, exist_ok=False)
    arm = run / "harness"
    arm.mkdir()
    source = run / "source"
    shutil.copytree(ROOT / "task", source / "task", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copytree(ROOT / "agent", source / "agent", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copytree(ROOT / "deploy", source / "deploy", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copy2(ROOT / "run.py", source / "run.py")
    hashes = {p.relative_to(source).as_posix(): sha(p) for p in source.rglob("*") if p.is_file()}
    manifest = {"kind": "deployment_smoke_not_model_trial" if args.smoke else "harness_only_new_run_not_paired_comparison",
        "model": model, "reasoning_effort": args.reasoning_effort, "scope": config["scope"],
        "limits": runtime.LIMITS, "platform": args.platform, "native_dependencies": args.native_deps,
        "hashes": hashes, "package_manifest_sha256": sha(ROOT / "deployment-manifest.json"),
        "credentials_included": False, "clock": "event", "episode": config["episode"]}
    dump(run / "manifest.json", manifest)
    identity = "organoid-deploy-" + uuid.uuid4().hex[:10]
    network, lab, solver = identity + "-net", identity + "-lab", identity + "-solver"
    images = {role: "organoid-deploy-" + role + ":" + sha(ROOT / "deployment-manifest.json")[:12] +
              ("-native-" + args.platform.rsplit("/", 1)[-1] if args.native_deps else "-arm64") for role in ("main", "lab")}
    error, termination = None, "not_started"
    gateway = Gateway(arm, url, key, model, runtime.LIMITS, args.reasoning_effort)
    cleanup = []
    try:
        for role in ("main", "lab"):
            context = ROOT / "task/environment" / ("service" if role == "lab" else "")
            dockerfile = ROOT / "deploy" / ("Dockerfile." + role) if args.native_deps else context / "Dockerfile"
            built = command(["docker", "build", "--platform", args.platform, "-f", str(dockerfile),
                             "-t", images[role], str(context)], check=False, timeout=600)
            (arm / (role + "-build.log")).write_text(built.stdout + built.stderr)
            if built.returncode:
                raise RuntimeError(role + "_build_failed: see build log")
        dump(arm / "images.json", {role: json.loads(command(["docker", "image", "inspect", image]).stdout)[0]["Id"]
                                   for role, image in images.items()})
        command(["docker", "network", "create", "--internal", network])
        command(["docker", "run", "-d", "--platform", args.platform, "--name", lab, "--network", network,
                 "--network-alias", "lab", "--cpus", "2", "--memory", "2g", images["lab"]])
        command(["docker", "run", "-d", "--platform", args.platform, "--name", solver, "--network", network,
                 "--cpus", "2", "--memory", "2g", "--pids-limit", "256", "--cap-drop", "ALL",
                 "--security-opt", "no-new-privileges", images["main"]])
        for path, destination in [(ROOT / "task/instruction.md", "/app/TASK.md")] + [
                (ROOT / "agent/organoid" / name, "/app/" + name)
                for name in ("imaging_client.py", "context_io.py", "progress.py")]:
            command(["docker", "cp", str(path), solver + ":" + destination])
        readiness = command(["docker", "exec", solver, "python", "-c",
            "import urllib.request,time\nfor i in range(40):\n try:\n  print(urllib.request.urlopen('http://lab:8080/health',timeout=2).read().decode()); break\n except OSError: time.sleep(.25)\nelse: raise RuntimeError('lab_not_ready')"])
        dump(arm / "connectivity.json", {"stdout": readiness.stdout})
        probe = command(["docker", "exec", solver, "python", "-c",
            "import json; from pathlib import Path; print(json.dumps({p:Path(p).exists() for p in "
            "['/tests/truth.json','/state/record.json','/lab/data/case.json','/solution/harness.py']}))"])
        isolated = json.loads(probe.stdout)
        if any(isolated.values()):
            raise RuntimeError("private_files_exposed")
        dump(arm / "isolation.json", isolated)
        # Setup/build time is recorded separately; the task budget starts with the model loop.
        gateway.began = time.monotonic()
        termination = runtime.model_harness(gateway, solver, arm, (ROOT / "task/instruction.md").read_text(),
                                           protocol_sha256=sha(ROOT / "task/environment/PROTOCOL.md"))
    except KeyboardInterrupt:
        error, termination = "user_interrupted", "interrupted"
    except Exception as failure:
        # Do not serialize exception payloads that may contain provider credentials or bodies.
        error = gateway.states["harness"].get("error") or type(failure).__name__
        termination = "runtime_or_model_error"
        (arm / "failure.txt").write_text(error + "\nInspect build/connectivity/usage logs for details.\n")
    finally:
        gateway.save()
        for container in (solver, lab):
            command(["docker", "stop", "--time", "2", container], check=False)
        for origin, target in [(solver + ":/output/.", arm / "submission"),
                               (lab + ":/state/record.json", arm / "record.json")]:
            proc = command(["docker", "cp", origin, str(target)], check=False)
            cleanup.append({"target": target.name, "exit_code": proc.returncode})
        for container in (solver, lab):
            command(["docker", "rm", "-f", container], check=False)
        command(["docker", "network", "rm", network], check=False)
    dump(arm / "result.json", {"termination": termination, "error": error, "model": model,
        "usage": gateway.states["harness"], "cleanup": cleanup, "kind": manifest["kind"]})
    if not (arm / "record.json").exists():
        raise RuntimeError("No authoritative record collected; inspect " + str(arm))
    component = grade(run)
    if args.smoke:
        trace = json.loads((arm / "tool-trace.json").read_text())
        probe = json.loads(trace[0]["result"]["stdout"])
        assert len(trace) == 1 and trace[0]["result"]["exit_code"] == 0
        assert not any(probe["private_exists"].values()) and probe["public_time"] == 0
        assert termination == "model_final_answer" and not component["component_pass"]
        assert read(arm / "score.json")["gates"]["G0"]["status"] == "pass"
        assert gateway.states["harness"]["requests"] == 2
        dump(run / "deployment-check.json", {"passed": True, "model_called": False,
             "checks": ["HTTP authentication", "Responses tools", "usage metering", "public observation",
                        "scientific dependencies", "private-file isolation", "context/progress helpers",
                        "authoritative log export", "full and two-hour graders", "container cleanup"],
             "component_pass": False, "reason": "Deployment check performs no laboratory jobs"})
    print(json.dumps({"output": str(run), "deployment_smoke": args.smoke,
                      "termination": termination, "score": component["total_score"],
                      "component_pass": component["component_pass"]}))
    return 1 if error else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--smoke", action="store_true", help="No API key/network model; scripted transport check")
    parser.add_argument("--grade-run", type=Path, help="Regrade an exported new run without Docker or API")
    parser.add_argument("--platform", choices=("linux/arm64", "linux/amd64"), default="linux/arm64")
    parser.add_argument("--native-deps", action="store_true", help="Download pinned dependencies for chosen architecture during build")
    parser.add_argument("--model", default=os.environ.get("LINEOPS_MODEL"))
    parser.add_argument("--reasoning-effort", default="high", choices=("low", "medium", "high"))
    args = parser.parse_args()
    verify_package()
    if args.grade_run:
        print(json.dumps(grade(args.grade_run.resolve())))
        return 0
    if not args.output:
        parser.error("--output is required; the directory must not already exist")
    if args.platform != "linux/arm64" and not args.native_deps:
        parser.error("Frozen wheels are ARM64; use --native-deps for linux/amd64")
    command(["docker", "version"], timeout=15)
    if args.smoke:
        with MockServer() as server:
            return execute(args, server.url, "deployment-test-only", "deployment-mock")
    key = os.environ.get("LINEOPS_API_KEY")
    url = os.environ.get("LINEOPS_RESPONSES_URL")
    if not key or not url or not args.model:
        parser.error("Set LINEOPS_API_KEY, LINEOPS_RESPONSES_URL (full /responses URL), LINEOPS_MODEL")
    return execute(args, url, key, args.model)


if __name__ == "__main__":
    sys.exit(main())
