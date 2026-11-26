"""ASGI entry point; startup never connects a trainer."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from routeride.api.demo import router as demo_router
from routeride.api.health import router
from routeride.api.physics import router as physics_router
from routeride.api.routes import router as routes_router
from routeride.application.demo import DemoSession


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    demo = DemoSession()
    app.state.demo_session = demo
    try:
        yield
    finally:
        await demo.close()


def create_app() -> FastAPI:
    app = FastAPI(title="RouteRide", version="0.1.0", lifespan=lifespan)
    app.include_router(router)
    app.include_router(demo_router)
    app.include_router(routes_router)
    app.include_router(physics_router)
    return app


app = create_app()
