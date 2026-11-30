"""Owner API for connectors: ``GET /api/connections`` and ``POST /api/connections/{name}/{action}``."""
from __future__ import annotations

from typing import Any, Callable

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route


def routes(get_registry: Callable[[], Any]) -> list[Route]:
    async def listing(request: Request) -> JSONResponse:
        return JSONResponse(get_registry().list())

    async def run(request: Request) -> JSONResponse:
        registry = get_registry()
        name, action = request.path_params["name"], request.path_params["action"]
        if name not in registry.names():
            return JSONResponse({"error": f"no connection named {name!r}"}, status_code=404)
        try:
            body = await request.json()
        except Exception:
            body = {}
        if not isinstance(body, dict):
            return JSONResponse({"error": "the body must be a JSON object"}, status_code=400)
        try:
            result = registry.act(name, action, body)
        except KeyError:
            return JSONResponse({"error": f"connection {name!r} has no action {action!r}"}, status_code=400)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        except Exception as exc:
            return JSONResponse({"error": f"{name}/{action} failed ({type(exc).__name__})",
                                 "connection": registry.get(name).info()}, status_code=500)
        return JSONResponse({"connection": registry.get(name).info(), "result": result})

    return [Route("/api/connections", listing, methods=["GET"]),
            Route("/api/connections/{name}/{action}", run, methods=["POST"])]
