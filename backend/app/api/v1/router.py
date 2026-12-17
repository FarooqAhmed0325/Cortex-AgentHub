from fastapi import APIRouter

from app.api.v1 import auth, config_routes, monitoring_routes, workflow_routes, workspaces

api_router = APIRouter(prefix="/api/v1")
for module in (auth, workspaces, config_routes, workflow_routes, monitoring_routes):
    api_router.include_router(module.router)
