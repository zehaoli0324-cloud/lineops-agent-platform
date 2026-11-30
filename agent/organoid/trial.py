"""Frozen terminal functions excerpt."""
import subprocess

def command(args, *, check=True, timeout=60):
    return subprocess.run(args, capture_output=True, text=True, check=check, timeout=timeout)


def terminal(container, arguments, *, uncapped=False):
    if not isinstance(arguments, dict) or set(arguments) - {"command", "timeout_sec"} or not isinstance(arguments.get("command"), str):
        return {"error": "terminal_requires_command_string"}
    limit = arguments.get("timeout_sec", 60)
    if type(limit) is not int or not 1 <= limit <= 60:
        return {"error": "timeout_must_be_1_to_60_seconds"}
    try:
        # The timeout executes inside the container, so timed-out code cannot keep running invisibly.
        result = command(["docker", "exec", container, "timeout", "--kill-after=2", str(limit),
                          "bash", "-lc", arguments["command"]], check=False, timeout=limit + 5)
        if uncapped:
            return {"exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr,
                    "stdout_truncated": False, "stderr_truncated": False}
        return {"exit_code": result.returncode, "stdout": result.stdout[:24000], "stderr": result.stderr[:8000],
            "stdout_truncated": len(result.stdout) > 24000, "stderr_truncated": len(result.stderr) > 8000}
    except subprocess.TimeoutExpired:
        return {"error": "docker_transport_timeout"}

