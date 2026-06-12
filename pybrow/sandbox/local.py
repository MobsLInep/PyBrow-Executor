import asyncio
import os
import resource
import shutil
import tempfile
import time
from pathlib import Path

from pybrow.runtime_guard import RuntimePolicyViolation, validate_python_source
from pybrow.sandbox.base import ExecutionMetrics, ExecutionRequest, ExecutionResult


class LocalSandboxRunner:
    """Development runner using a subprocess plus POSIX rlimits.

    This is intentionally not the production isolation boundary. Production uses
    the Docker/gVisor runner. Keeping this runner small makes local tests fast.
    """

    async def run(self, request: ExecutionRequest) -> ExecutionResult:
        started = time.monotonic()
        try:
            validate_python_source(request.code)
        except RuntimePolicyViolation as exc:
            return self._result(request, started, "policy_denied", 126, "", str(exc), "policy")

        workspace = Path(tempfile.mkdtemp(prefix=f"pybrow-{request.execution_id}-"))
        try:
            script = workspace / "main.py"
            script.write_text(request.code, encoding="utf-8")
            for name, content in request.files.items():
                target = workspace / Path(name).name
                target.write_text(content, encoding="utf-8")

            proc = await asyncio.create_subprocess_exec(
                "python3",
                "-I",
                str(script),
                cwd=str(workspace),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={"PYTHONUNBUFFERED": "1", "PATH": os.environ.get("PATH", "")},
                preexec_fn=lambda: _apply_rlimits(request),
            )
            try:
                stdout_b, stderr_b = await asyncio.wait_for(
                    proc.communicate(), timeout=request.limits.timeout_seconds
                )
            except asyncio.TimeoutError:
                proc.kill()
                stdout_b, stderr_b = await proc.communicate()
                return self._result(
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
            return self._result(request, started, status, proc.returncode, stdout, stderr, None)
        finally:
            shutil.rmtree(workspace, ignore_errors=True)

    def _result(
        self,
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


def _apply_rlimits(request: ExecutionRequest) -> None:
    memory_bytes = request.limits.memory_mb * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
    cpu_backstop_seconds = max(2, request.limits.timeout_seconds + 2)
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_backstop_seconds, cpu_backstop_seconds))
    resource.setrlimit(resource.RLIMIT_FSIZE, (request.limits.output_limit_bytes,) * 2)
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    try:
        resource.setrlimit(resource.RLIMIT_NPROC, (16, 16))
    except (ValueError, OSError):
        pass


def _decode(value: bytes, limit: int) -> str:
    return value[:limit].decode("utf-8", errors="replace")
