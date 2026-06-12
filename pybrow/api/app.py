import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import PlainTextResponse
from fastapi.responses import StreamingResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from pybrow.api.auth import Principal, authenticate
from pybrow.api.schemas import (
    ExecuteAccepted,
    ExecuteRequest,
    ExecutionStatusResponse,
    LogsResponse,
)
from pybrow.config import get_settings
from pybrow.db import get_session, init_db
from pybrow.models import AuditEvent, Execution, ExecutionMetric, ExecutionStatus
from pybrow.policy import ExecutionPolicy, PolicyError
from pybrow.queue import ExecutionQueue
from pybrow.sandbox.base import ExecutionLimits, ExecutionRequest as SandboxExecutionRequest

EXECUTIONS_CREATED = Counter("pybrow_executions_created_total", "Executions created", ["tenant"])
EXECUTION_REQUEST_LATENCY = Histogram("pybrow_execute_request_seconds", "Execute request latency")


def create_app(*, testing: bool = False) -> FastAPI:
    settings = get_settings()
    queue = None if testing else ExecutionQueue(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not testing:
            await init_db()
            if queue is not None:
                await queue.connect()
        yield
        if queue is not None:
            await queue.close()

    app = FastAPI(title="PyBrow Execution API", version="0.1.0", lifespan=lifespan)
    app.state.testing = testing
    app.state.memory_store = {}

    @app.get("/healthz")
    async def healthz():
        return {"status": "ok"}

    @app.get("/metrics")
    async def metrics():
        return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.post("/execute", response_model=ExecuteAccepted, status_code=status.HTTP_202_ACCEPTED)
    async def execute(
        body: ExecuteRequest,
        request: Request,
        principal: Principal = Depends(authenticate),
        session: AsyncSession = Depends(get_session),
    ):
        with EXECUTION_REQUEST_LATENCY.time():
            policy = ExecutionPolicy(
                max_cpu_millis=settings.max_cpu_millis,
                max_memory_mb=settings.max_memory_mb,
                max_timeout_seconds=settings.max_timeout_seconds,
                max_output_bytes=settings.max_output_bytes,
                network_modes={"disabled", "allowlist"},
            )
            try:
                limits = policy.validate(**body.limits.model_dump())
            except PolicyError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc

            execution_id = f"exec_{uuid.uuid4().hex}"
            files = {item.name: item.content for item in body.files}
            if testing:
                app.state.memory_store[execution_id] = {
                    "execution_id": execution_id,
                    "tenant_id": principal.tenant_id,
                    "user_id": principal.user_id,
                    "status": "queued",
                    "exit_code": None,
                    "stdout": "",
                    "stderr": "",
                    "metrics": None,
                }
            else:
                execution = Execution(
                    id=execution_id,
                    tenant_id=principal.tenant_id,
                    user_id=principal.user_id,
                    status=ExecutionStatus.queued,
                    code=body.code,
                    cpu_millis=limits.cpu_millis,
                    memory_mb=limits.memory_mb,
                    timeout_seconds=limits.timeout_seconds,
                    output_limit_bytes=limits.output_limit_bytes,
                    network_mode=limits.network_mode,
                )
                session.add(execution)
                session.add(
                    AuditEvent(
                        tenant_id=principal.tenant_id,
                        user_id=principal.user_id,
                        action="execution.created",
                        resource_id=execution_id,
                        ip=request.client.host if request.client else None,
                        user_agent=request.headers.get("user-agent"),
                    )
                )
                await session.commit()
                assert queue is not None
                await queue.publish_execution(
                    SandboxExecutionRequest(
                        execution_id=execution_id,
                        tenant_id=principal.tenant_id,
                        user_id=principal.user_id,
                        code=body.code,
                        files=files,
                        limits=ExecutionLimits(**limits.__dict__),
                    )
                )
            EXECUTIONS_CREATED.labels(tenant=principal.tenant_id).inc()
            return ExecuteAccepted(execution_id=execution_id, status="queued")

    @app.get("/execution/{execution_id}", response_model=ExecutionStatusResponse)
    @app.get("/execution/{execution_id}/status", response_model=ExecutionStatusResponse)
    async def execution_status(
        execution_id: str,
        principal: Principal = Depends(authenticate),
        session: AsyncSession = Depends(get_session),
    ):
        if testing:
            item = _memory_execution(app, execution_id, principal)
            return ExecutionStatusResponse(
                execution_id=execution_id,
                status=item["status"],
                exit_code=item["exit_code"],
            )

        execution = await _get_execution(session, execution_id, principal)
        metric = execution.metrics
        return ExecutionStatusResponse(
            execution_id=execution.id,
            status=execution.status.value,
            exit_code=execution.exit_code,
            duration_ms=metric.duration_ms if metric else None,
            cpu_ms=metric.cpu_ms if metric else None,
            memory_peak_mb=metric.memory_peak_mb if metric else None,
        )

    @app.get("/execution/{execution_id}/logs", response_model=LogsResponse)
    async def execution_logs(
        execution_id: str,
        principal: Principal = Depends(authenticate),
        session: AsyncSession = Depends(get_session),
    ):
        if testing:
            item = _memory_execution(app, execution_id, principal)
            return LogsResponse(stdout=item["stdout"], stderr=item["stderr"], truncated=False)
        execution = await _get_execution(session, execution_id, principal)
        return LogsResponse(stdout=execution.stdout, stderr=execution.stderr, truncated=False)

    @app.get("/execution/{execution_id}/logs/stream")
    async def execution_log_stream(
        execution_id: str,
        principal: Principal = Depends(authenticate),
        session: AsyncSession = Depends(get_session),
    ):
        if testing:
            item = _memory_execution(app, execution_id, principal)
            stdout = item["stdout"]
            stderr = item["stderr"]
        else:
            execution = await _get_execution(session, execution_id, principal)
            stdout = execution.stdout
            stderr = execution.stderr

        async def events():
            yield f"event: stdout\ndata: {stdout}\n\n"
            if stderr:
                yield f"event: stderr\ndata: {stderr}\n\n"
            yield "event: end\ndata: complete\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    return app


async def _get_execution(
    session: AsyncSession, execution_id: str, principal: Principal
) -> Execution:
    result = await session.execute(select(Execution).where(Execution.id == execution_id))
    execution = result.scalar_one_or_none()
    if execution is None or execution.tenant_id != principal.tenant_id:
        raise HTTPException(status_code=404, detail="execution not found")
    return execution


def _memory_execution(app: FastAPI, execution_id: str, principal: Principal) -> dict:
    item = app.state.memory_store.get(execution_id)
    if item is None or item["tenant_id"] != principal.tenant_id:
        raise HTTPException(status_code=404, detail="execution not found")
    return item


async def persist_result(session: AsyncSession, result) -> None:
    execution = await session.get(Execution, result.execution_id)
    if execution is None:
        return
    execution.status = ExecutionStatus(result.status)
    execution.exit_code = result.exit_code
    execution.stdout = result.stdout
    execution.stderr = result.stderr
    execution.killed_reason = result.killed_reason
    execution.finished_at = datetime.now(UTC)
    session.merge(
        ExecutionMetric(
            execution_id=result.execution_id,
            duration_ms=result.metrics.duration_ms,
            cpu_ms=result.metrics.cpu_ms,
            memory_peak_mb=result.metrics.memory_peak_mb,
            output_bytes=result.metrics.output_bytes,
        )
    )
    await session.commit()
