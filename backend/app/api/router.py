from fastapi import APIRouter

from app.api.routes import health, tasks, tipping_point

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(tasks.router)
api_router.include_router(tipping_point.router)
