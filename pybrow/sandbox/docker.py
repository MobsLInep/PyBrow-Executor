import asyncio
import json
import shutil
import tempfile
import time
from pathlib import Path

from pybrow.config import Settings
from pybrow.runtime_guard import RuntimePolicyViolation, validate_python_source
from pybrow.sandbox.base import ExecutionMetrics, ExecutionRequest, ExecutionResult


class DockerGVisorRunner:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def run(self, request: ExecutionRequest) -> ExecutionResult:
        started = time.monotonic()
        try:
            validate_python_source(request.code)
        except RuntimePolicyViolation as exc:
            return _result(request, started, "policy_denied", 126, "", str(exc), "policy")

        workspace = Path(tempfile.mkdtemp(prefix=f"pybrow-docker-{request.execution_id}-"))
        try:
            (workspace / "main.py").write_text(request.code, encoding="utf-8")
            for name, content in request.files.items():
                (workspace / Path(name).name).write_text(content, encoding="utf-8")

            network_args = ["--network=none"]
            if request.limits.network_mode != "disabled":
                network_args = ["--network=pybrow-egress"]

            cmd = [
                "docker",
                "run",
                "--rm",
                f"--runtime={self.settings.sandbox_runtime}",
                *network_args,
                "--read-only",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--pids-limit=64",
                "--ulimit=nofile=64:64",
                f"--cpus={request.limits.cpu_millis / 1000:.3f}",
                f"--memory={request.limits.memory_mb}m",
                "--tmpfs=/tmp:rw,noexec,nosuid,size=64m",
                f"--volume={workspace}:/workspace:ro",
                "--workdir=/workspace",
                self.settings.sandbox_image,
                "python3",
                "-I",
                "/workspace/main.py",
            ]
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout_b, stderr_b = await asyncio.wait_for(
                    proc.communicate(), timeout=request.limits.timeout_seconds
                )
            except asyncio.TimeoutError:
                proc.kill()
                stdout_b, stderr_b = await proc.communicate()
                return _result(
                    request,
                    started,
                    "timeout",
                    proc.returncode,
                    _decode(stdout_b, request.limits.output_limit_bytes),
                    _decode(stderr_b, request.limits.output_limit_bytes),
                    "timeout",
                )

            stdout = _decode(stdout_b, request.limits.output_limit_bytes)
            stderr = _decode(stderr_b, request.limits.output_limit_bytes)
            status = "succeeded" if proc.returncode == 0 else "failed"
            return _result(request, started, status, proc.returncode, stdout, stderr, None)
        finally:
            shutil.rmtree(workspace, ignore_errors=True)


def result_to_json(result: ExecutionResult) -> str:
    return json.dumps(
        {
            "execution_id": result.execution_id,
            "status": result.status,
            "exit_code": result.exit_code,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "killed_reason": result.killed_reason,
            "truncated": result.truncated,
            "metrics": result.metrics.__dict__,
        }
    )


def _result(
    request: ExecutionRequest,
    started: float,
    status: str,
    exit_code: int | None,
    stdout: str,
    stderr: str,
    killed_reason: str | None,
) -> ExecutionResult:
    output_bytes = len(stdout.encode()) + len(stderr.encode())
    return ExecutionResult(
        execution_id=request.execution_id,
        status=status,
        exit_code=exit_code,
        stdout=stdout,
        stderr=stderr,
        killed_reason=killed_reason,
        truncated=output_bytes >= request.limits.output_limit_bytes,
        metrics=ExecutionMetrics(
            duration_ms=max(0, int((time.monotonic() - started) * 1000)),
            output_bytes=output_bytes,
        ),
    )


def _decode(value: bytes, limit: int) -> str:
    return value[:limit].decode("utf-8", errors="replace")

