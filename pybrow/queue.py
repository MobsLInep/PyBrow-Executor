import json
from dataclasses import asdict

import nats

from pybrow.config import Settings
from pybrow.sandbox.base import ExecutionLimits, ExecutionRequest, ExecutionResult


class ExecutionQueue:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._nc = None

    async def connect(self) -> None:
        if self._nc is None:
            self._nc = await nats.connect(self.settings.nats_url)

    async def close(self) -> None:
        if self._nc is not None:
            await self._nc.close()
            self._nc = None

    async def publish_execution(self, request: ExecutionRequest) -> None:
        await self.connect()
        assert self._nc is not None
        await self._nc.publish(
            self.settings.execution_subject,
            json.dumps(
                {
                    "execution_id": request.execution_id,
                    "tenant_id": request.tenant_id,
                    "user_id": request.user_id,
                    "code": request.code,
                    "files": request.files,
                    "limits": asdict(request.limits),
                }
            ).encode(),
        )

    async def publish_result(self, result: ExecutionResult) -> None:
        await self.connect()
        assert self._nc is not None
        await self._nc.publish(
            self.settings.results_subject,
            json.dumps(
                {
                    "execution_id": result.execution_id,
                    "status": result.status,
                    "exit_code": result.exit_code,
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                    "killed_reason": result.killed_reason,
                    "truncated": result.truncated,
                    "metrics": asdict(result.metrics),
                }
            ).encode(),
        )


def decode_execution_request(payload: bytes) -> ExecutionRequest:
    data = json.loads(payload.decode())
    return ExecutionRequest(
        execution_id=data["execution_id"],
        tenant_id=data["tenant_id"],
        user_id=data["user_id"],
        code=data["code"],
        files=data.get("files", {}),
        limits=ExecutionLimits(**data["limits"]),
    )

