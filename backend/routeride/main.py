"""ASGI entry point; startup never connects a trainer."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from routeride.api.demo import router as demo_router
from routeride.api.health import router
from routeride.api.live import router as live_router
from routeride.api.physics import router as physics_router
from routeride.api.routes import router as routes_router
from routeride.api.sessions import router as sessions_router
from routeride.application.demo import DemoSession
from routeride.application.training import SessionManager


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    demo = DemoSession()
    app.state.demo_session = demo
    training = app.state.training_override or SessionManager()
    app.state.training_sessions = training
    try:
        yield
    finally:
        try:
            await training.close()
        finally:
            await demo.close()


def create_app(training_manager: SessionManager | None = None) -> FastAPI:
    app = FastAPI(title="RouteRide", version="0.1.0", lifespan=lifespan)
    app.state.training_override = training_manager
    app.include_router(router)
    app.include_router(demo_router)
    app.include_router(routes_router)
    app.include_router(physics_router)
    app.include_router(sessions_router)
    app.include_router(live_router)
    return app


app = create_app()
