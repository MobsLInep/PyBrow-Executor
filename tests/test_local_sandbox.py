import pytest

from pybrow.sandbox.base import ExecutionLimits, ExecutionRequest
from pybrow.sandbox.local import LocalSandboxRunner


@pytest.mark.asyncio
async def test_local_sandbox_captures_stdout_and_metrics():
    runner = LocalSandboxRunner()

    result = await runner.run(
        ExecutionRequest(
            execution_id="exec-test",
            code="print('hello')",
            files={},
            limits=ExecutionLimits(
                cpu_millis=500,
                memory_mb=128,
                timeout_seconds=5,
                output_limit_bytes=1024,
                network_mode="disabled",
            ),
        )
    )

    assert result.status == "succeeded"
    assert result.stdout == "hello\n"
    assert result.stderr == ""
    assert result.metrics.duration_ms >= 0


@pytest.mark.asyncio
async def test_local_sandbox_times_out_infinite_loop():
    runner = LocalSandboxRunner()

    result = await runner.run(
        ExecutionRequest(
            execution_id="exec-timeout",
            code="while True:\n    pass\n",
            files={},
            limits=ExecutionLimits(
                cpu_millis=500,
                memory_mb=128,
                timeout_seconds=1,
                output_limit_bytes=1024,
                network_mode="disabled",
            ),
        )
    )

    assert result.status == "timeout"
    assert result.killed_reason == "timeout"

