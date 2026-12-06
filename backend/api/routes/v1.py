"""Version 1 API. Future engine-backed resources are mounted on this router."""

from fastapi import APIRouter, Request

from api import __version__
from api.routes import analysis
from api.schemas import ApiInfo

router = APIRouter(prefix="/v1", tags=["v1"])
router.include_router(analysis.router)


@router.get("", response_model=ApiInfo)
async def api_info(request: Request) -> ApiInfo:
    return ApiInfo(name=request.app.title, api_version="v1", version=__version__)
