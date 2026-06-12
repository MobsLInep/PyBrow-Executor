import asyncio
import logging
from datetime import UTC, datetime

import nats
from sqlalchemy.ext.asyncio import AsyncSession

from pybrow.api.app import persist_result
from pybrow.config import Settings, get_settings
from pybrow.db import SessionLocal, init_db
from pybrow.logging import configure_logging
from pybrow.models import Execution, ExecutionStatus
from pybrow.queue import ExecutionQueue, decode_execution_request
from pybrow.sandbox.base import SandboxRunner
from pybrow.sandbox.docker import DockerGVisorRunner
from pybrow.sandbox.local import LocalSandboxRunner

logger = logging.getLogger(__name__)


class SandboxPool:
    def __init__(self, runner: SandboxRunner, concurrency: int):
        self.runner = runner
        self._semaphore = asyncio.Semaphore(concurrency)

    async def run(self, request):
        async with self._semaphore:
            return await self.runner.run(request)


def build_runner(settings: Settings) -> SandboxRunner:
    if settings.sandbox_backend == "docker":
        return DockerGVisorRunner(settings)
    return LocalSandboxRunner()


async def mark_running(session: AsyncSession, execution_id: str) -> None:
    execution = await session.get(Execution, execution_id)
    if execution is not None:
        execution.status = ExecutionStatus.running
        execution.started_at = datetime.now(UTC)
        await session.commit()


async def run_worker(settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    configure_logging()
    await init_db()
    queue = ExecutionQueue(settings)
    pool = SandboxPool(build_runner(settings), settings.worker_concurrency)
    nc = await nats.connect(settings.nats_url)

    async def handle_message(msg):
        request = decode_execution_request(msg.data)
        logger.info("execution received", extra={"execution_id": request.execution_id})
        async with SessionLocal() as session:
            await mark_running(session, request.execution_id)
        result = await pool.run(request)
        async with SessionLocal() as session:
            await persist_result(session, result)
        await queue.publish_result(result)
        logger.info(
            "execution completed",
            extra={"execution_id": result.execution_id, "status": result.status},
        )

    await nc.subscribe(settings.execution_subject, queue="pybrow-workers", cb=handle_message)
    logger.info("worker started", extra={"subject": settings.execution_subject})
    while True:
        await asyncio.sleep(3600)


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()

