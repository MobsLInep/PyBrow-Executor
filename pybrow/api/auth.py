from dataclasses import dataclass

from fastapi import Header, HTTPException, Request, status

from pybrow.config import get_settings


@dataclass(frozen=True)
class Principal:
    user_id: str
    tenant_id: str


async def authenticate(
    request: Request,
    authorization: str | None = Header(default=None),
    x_tenant_id: str | None = Header(default=None),
    x_user_id: str | None = Header(default="user-test"),
) -> Principal:
    settings = get_settings()
    expected = f"Bearer {settings.api_auth_token}"
    if authorization != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="authentication required")
    tenant_id = x_tenant_id or "tenant-test"
    request.state.tenant_id = tenant_id
    request.state.user_id = x_user_id or "user-test"
    return Principal(user_id=request.state.user_id, tenant_id=tenant_id)

