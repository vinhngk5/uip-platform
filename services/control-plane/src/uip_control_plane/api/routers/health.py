"""Router kiểm tra sức khỏe Control Plane (`/api/v1/health`)."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/health", tags=["Kiểm tra Sức khỏe"])


@router.get("/live", summary="Kiểm tra tiến trình Control Plane đang sống")
async def liveness() -> dict[str, str]:
    return {"status": "ok", "service": "uip-control-plane"}


@router.get("/ready", summary="Kiểm tra Control Plane sẵn sàng nhận yêu cầu")
async def readiness() -> dict[str, str]:
    return {"status": "ready", "service": "uip-control-plane"}
