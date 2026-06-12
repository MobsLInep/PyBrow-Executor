from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class ExecutionLimits:
    cpu_millis: int
    memory_mb: int
    timeout_seconds: int
    output_limit_bytes: int
    network_mode: str = "disabled"


@dataclass(frozen=True)
class ExecutionRequest:
    execution_id: str
    code: str
    files: dict[str, str]
    limits: ExecutionLimits
    tenant_id: str = "unknown"
    user_id: str = "unknown"


@dataclass(frozen=True)
class ExecutionMetrics:
    duration_ms: int
    cpu_ms: int = 0
    memory_peak_mb: int = 0
    output_bytes: int = 0


@dataclass(frozen=True)
class ExecutionResult:
    execution_id: str
    status: str
    exit_code: int | None
    stdout: str
    stderr: str
    metrics: ExecutionMetrics
    killed_reason: str | None = None
    truncated: bool = False
    metadata: dict[str, str] = field(default_factory=dict)


class SandboxRunner(Protocol):
    async def run(self, request: ExecutionRequest) -> ExecutionResult:
        raise NotImplementedError

