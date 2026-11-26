"""ASGI entry point; startup has no hardware side effects."""

from fastapi import FastAPI

from routeride.api.health import router


def create_app() -> FastAPI:
    app = FastAPI(title="RouteRide", version="0.1.0")
    app.include_router(router)
    return app


app = create_app()
