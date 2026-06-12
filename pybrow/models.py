import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from pybrow.db import Base


class ExecutionStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    timeout = "timeout"
    policy_denied = "policy_denied"
    internal_error = "internal_error"


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    role: Mapped[str] = mapped_column(String(32), default="user")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Execution(Base):
    __tablename__ = "executions"

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: f"exec_{uuid.uuid4().hex}"
    )
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[ExecutionStatus] = mapped_column(
        Enum(ExecutionStatus), default=ExecutionStatus.queued, index=True
    )
    code: Mapped[str] = mapped_column(Text)
    stdout: Mapped[str] = mapped_column(Text, default="")
    stderr: Mapped[str] = mapped_column(Text, default="")
    exit_code: Mapped[int | None] = mapped_column(Integer)
    killed_reason: Mapped[str | None] = mapped_column(String(64))
    cpu_millis: Mapped[int] = mapped_column(Integer)
    memory_mb: Mapped[int] = mapped_column(Integer)
    timeout_seconds: Mapped[int] = mapped_column(Integer)
    output_limit_bytes: Mapped[int] = mapped_column(Integer)
    network_mode: Mapped[str] = mapped_column(String(32), default="disabled")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    metrics: Mapped["ExecutionMetric"] = relationship(back_populates="execution")


class ExecutionMetric(Base):
    __tablename__ = "execution_metrics"

    execution_id: Mapped[str] = mapped_column(ForeignKey("executions.id"), primary_key=True)
    duration_ms: Mapped[int] = mapped_column(Integer)
    cpu_ms: Mapped[int] = mapped_column(Integer, default=0)
    memory_peak_mb: Mapped[int] = mapped_column(Integer, default=0)
    output_bytes: Mapped[int] = mapped_column(Integer, default=0)
    execution: Mapped[Execution] = relationship(back_populates="metrics")


class Quota(Base):
    __tablename__ = "quotas"

    tenant_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    executions_per_minute: Mapped[int] = mapped_column(Integer, default=60)
    executions_per_day: Mapped[int] = mapped_column(Integer, default=10_000)
    concurrent_executions: Mapped[int] = mapped_column(Integer, default=10)
    max_timeout_seconds: Mapped[int] = mapped_column(Integer, default=10)
    max_memory_mb: Mapped[int] = mapped_column(Integer, default=256)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(
        String(64), primary_key=True, default=lambda: f"aud_{uuid.uuid4().hex}"
    )
    tenant_id: Mapped[str] = mapped_column(String(64), index=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(128))
    resource_id: Mapped[str | None] = mapped_column(String(64))
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

