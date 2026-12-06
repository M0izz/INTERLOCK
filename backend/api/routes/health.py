from fastapi import APIRouter

from api import __version__
from api.engine_status import get_engine_status
from api.schemas import ApiStatus, HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    engine = get_engine_status()
    return HealthResponse(
        status="ok" if engine.available else "degraded",
        api=ApiStatus(status="ok", version=__version__),
        engine=engine,
    )
