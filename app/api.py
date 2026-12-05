from fastapi import APIRouter

from app.config import ROUTE_HEALTH

router = APIRouter()


@router.get(ROUTE_HEALTH)
def health():
    return {"status": "ok"}
