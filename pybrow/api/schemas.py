from pydantic import BaseModel, Field


class FileInput(BaseModel):
    name: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")
    content: str = Field(default="", max_length=1_000_000)


class LimitInput(BaseModel):
    cpu_millis: int = Field(default=500, ge=1)
    memory_mb: int = Field(default=256, ge=16)
    timeout_seconds: int = Field(default=10, ge=1)
    output_limit_bytes: int = Field(default=1_000_000, ge=1024)
    network_mode: str = "disabled"


class ExecuteRequest(BaseModel):
    code: str = Field(min_length=1, max_length=200_000)
    files: list[FileInput] = Field(default_factory=list, max_length=20)
    limits: LimitInput = Field(default_factory=LimitInput)


class ExecuteAccepted(BaseModel):
    execution_id: str
    status: str


class ExecutionStatusResponse(BaseModel):
    execution_id: str
    status: str
    exit_code: int | None
    duration_ms: int | None = None
    cpu_ms: int | None = None
    memory_peak_mb: int | None = None


class LogsResponse(BaseModel):
    stdout: str
    stderr: str
    truncated: bool = False

