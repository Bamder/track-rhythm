from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api import router
from app.config import API_PREFIX, ROUTE_HEALTH, STATIC_DIR, STATIC_MOUNT_NAME
from app.transport.ws import router as ws_router


app = FastAPI()


@app.middleware("http")
async def no_cache_static(request, call_next):
    # Keep ES modules fresh during development.
    response = await call_next(request)
    if not request.url.path.startswith(API_PREFIX):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get(ROUTE_HEALTH)
def health():
    return {"status": "ok"}


app.include_router(router, prefix=API_PREFIX)
app.include_router(ws_router)
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name=STATIC_MOUNT_NAME)
