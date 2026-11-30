"""The OpenAI-compatible inference gateway: ``POST /v1/responses`` and ``GET /v1/models``.

See ``habitat.contracts.inference`` for the behaviour this implements. In short: authenticate, police,
count turns, reserve the worst case, forward with the real key as a cancellable tracked call, settle.
Every path that reserved settles exactly once (a ``finally`` guard keeps the full reservation if anything
unexpected happens). The provider key never leaves this module except in the upstream request header.
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
from typing import Any

import httpx2
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from habitat.config import Settings
from habitat.contracts import (
    BudgetExceeded,
    CallRecord,
    CallRegistry,
    K,
    KillEngaged,
    Ledger,
    MissionService,
    PriceTable,
    Session,
    SessionRegistry,
    SpendLedger,
    Unauthorized,
    Usage,
    new_id,
)

MAX_BODY_BYTES = 2 * 1024 * 1024
UPSTREAM_TIMEOUT_S = 180.0
DECISION_TEXT_LIMIT = 2000

ALLOWED_TOOL_CHOICE_STRINGS = {"auto", "none", "required"}
ALLOWED_INCLUDES = {"reasoning.encrypted_content"}


class _Refusal(Exception):
    def __init__(self, status: int, rule: str, message: str):
        super().__init__(message)
        self.status = status
        self.rule = rule
        self.message = message


def _error(status: int, rule: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"message": message, "type": "habitat_refusal", "code": rule, "param": None}},
        status_code=status,
    )


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def police(body: dict[str, Any], *, session: Session, prices: PriceTable, max_output_tokens: int) -> dict[str, Any]:
    """Return the body to forward, or raise ``_Refusal`` (403) naming the violated rule."""
    if body.get("stream"):
        raise _Refusal(403, "request.stream", "Streaming is not supported by the habitat gateway.")
    if body.get("background"):
        raise _Refusal(403, "request.background", "Background responses are not permitted.")
    model = body.get("model")
    if not isinstance(model, str) or model != session.model:
        raise _Refusal(403, "request.model", f"This session may only use model {session.model!r}.")
    if not prices.has(model):
        raise _Refusal(403, "request.model", f"Model {model!r} has no known price; it cannot be used.")
    if "prompt" in body and body["prompt"] is not None:
        # Stored prompts are configured server-side and can carry tools the gateway cannot see.
        raise _Refusal(403, "request.prompt", "Stored prompt references are not permitted.")

    tools = body.get("tools")
    if tools is not None:
        if not isinstance(tools, list):
            raise _Refusal(403, "request.tools", "`tools` must be a list of function tools.")
        for tool in tools:
            if not isinstance(tool, dict) or tool.get("type") != "function":
                kind = tool.get("type") if isinstance(tool, dict) else type(tool).__name__
                raise _Refusal(403, "request.tools", f"Only function tools are permitted (got {str(kind)[:64]!r}).")

    choice = body.get("tool_choice")
    if choice is not None:
        ok = False
        if isinstance(choice, str):
            ok = choice in ALLOWED_TOOL_CHOICE_STRINGS
        elif isinstance(choice, dict):
            ctype = choice.get("type")
            if ctype == "function":
                ok = True
            elif ctype == "allowed_tools":
                allowed = choice.get("tools")
                ok = isinstance(allowed, list) and all(
                    isinstance(t, dict) and t.get("type") == "function" for t in allowed
                )
        if not ok:
            raise _Refusal(403, "request.tool_choice", "`tool_choice` may only select function tools.")

    include = body.get("include")
    if include is not None:
        if not isinstance(include, list) or any(item not in ALLOWED_INCLUDES for item in include):
            raise _Refusal(403, "request.include", "Only `reasoning.encrypted_content` may be included.")

    out = dict(body)
    requested = out.get("max_output_tokens")
    if isinstance(requested, bool) or not isinstance(requested, int) or requested > max_output_tokens:
        out["max_output_tokens"] = max_output_tokens
    return out


def _usage(payload: dict[str, Any]) -> Usage:
    u = payload.get("usage") or {}

    def num(v: Any) -> int:
        return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0

    return Usage(
        input_tokens=num(u.get("input_tokens")),
        cached_input_tokens=num((u.get("input_tokens_details") or {}).get("cached_tokens")),
        output_tokens=num(u.get("output_tokens")),
        reasoning_tokens=num((u.get("output_tokens_details") or {}).get("reasoning_tokens")),
    )


def decision_summary(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Compact audit record of what the model decided: item types, function calls, message text (truncated)."""
    out: list[dict[str, Any]] = []
    items = payload.get("output")
    if not isinstance(items, list):
        return out
    for item in items:
        if not isinstance(item, dict):
            continue
        entry: dict[str, Any] = {"type": item.get("type")}
        if item.get("type") == "function_call":
            entry["name"] = item.get("name")
            args = item.get("arguments")
            entry["arguments"] = (args if isinstance(args, str) else json.dumps(args))[:DECISION_TEXT_LIMIT]
        elif item.get("type") == "message":
            parts = item.get("content") if isinstance(item.get("content"), list) else []
            text = "".join(
                p.get("text", "") for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str)
            )
            entry["text"] = text[:DECISION_TEXT_LIMIT]
        out.append(entry)
    return out


class _Gateway:
    def __init__(
        self,
        *,
        settings: Settings,
        sessions: SessionRegistry,
        missions: MissionService,
        spend: SpendLedger,
        prices: PriceTable,
        calls: CallRegistry,
        ledger: Ledger,
        http_client: httpx2.AsyncClient | None,
    ):
        self.settings = settings
        self.sessions = sessions
        self.missions = missions
        self.spend = spend
        self.prices = prices
        self.calls = calls
        self.ledger = ledger
        self._client = http_client
        self._turns: dict[str, int] = {}
        self._turn_lock = threading.Lock()

    # -- helpers -------------------------------------------------------------------------------------------
    def _client_for_upstream(self) -> httpx2.AsyncClient:
        if self._client is None:
            self._client = httpx2.AsyncClient(timeout=UPSTREAM_TIMEOUT_S)
        return self._client

    def _scrub(self, data: bytes) -> bytes:
        key = self.settings.openai_api_key
        if key:
            data = data.replace(key.encode("utf-8"), b"[redacted]")
        return data

    def _refuse(self, session: Session | None, status: int, rule: str, message: str) -> JSONResponse:
        self.ledger.append(
            K.INFERENCE_REFUSED,
            mission_id=session.mission_id if session else None,
            session_id=session.id if session else None,
            data={"rule": rule, "reason": message},
        )
        return _error(status, rule, message)

    def _authenticate(self, request: Request) -> Session:
        token = _bearer(request)
        if not token:
            raise Unauthorized("missing bearer token")
        return self.sessions.authenticate(token)

    def _claim_turn(self, session: Session, max_turns: int) -> bool:
        with self._turn_lock:
            if session.id not in self._turns:
                prior = self.ledger.read(session_id=session.id, kinds=[K.INFERENCE_RESERVED])
                self._turns[session.id] = len(prior)
            if self._turns[session.id] + 1 > max_turns:
                return False
            self._turns[session.id] += 1
            return True

    def _release_turn(self, session: Session) -> None:
        with self._turn_lock:
            self._turns[session.id] = max(0, self._turns.get(session.id, 1) - 1)

    async def _read_body(self, request: Request) -> bytes | None:
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > MAX_BODY_BYTES:
            return None
        chunks: list[bytes] = []
        size = 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_BODY_BYTES:
                return None
            chunks.append(chunk)
        return b"".join(chunks)

    # -- endpoints -----------------------------------------------------------------------------------------
    async def models(self, request: Request) -> Response:
        try:
            session = self._authenticate(request)
        except Unauthorized:
            return _error(401, "auth.unauthorized", "Unknown, revoked or exited session.")
        return JSONResponse(
            {
                "object": "list",
                "data": [{"id": session.model, "object": "model", "created": 0, "owned_by": "habitat"}],
            }
        )

    async def responses(self, request: Request) -> Response:
        try:
            session = self._authenticate(request)
        except Unauthorized:
            return self._refuse(None, 401, "auth.unauthorized", "Unknown, revoked or exited session.")

        key = self.settings.openai_api_key
        if self.settings.provider != "openai" or not key:
            return self._refuse(
                session, 403, "provider.unconfigured", "No inference provider is configured for this habitat."
            )

        raw = await self._read_body(request)
        if raw is None:
            return self._refuse(session, 413, "request.too_large", "Request body exceeds 2 MB.")
        try:
            body = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            return self._refuse(session, 403, "request.invalid", "Request body must be a JSON object.")
        if not isinstance(body, dict):
            return self._refuse(session, 403, "request.invalid", "Request body must be a JSON object.")

        try:
            forward = police(
                body, session=session, prices=self.prices, max_output_tokens=self.settings.max_output_tokens
            )
        except _Refusal as r:
            return self._refuse(session, r.status, r.rule, r.message)

        try:
            mission = self.missions.get(session.mission_id)
        except Exception:
            return self._refuse(session, 403, "mission.unknown", "The session's mission cannot be found.")
        budget = mission.grant.budget

        if not self._claim_turn(session, budget.max_turns):
            return self._refuse(session, 402, "budget.turns", f"Turn budget of {budget.max_turns} model calls is spent.")

        model: str = forward["model"]
        payload = json.dumps(forward, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        reserved = self.prices.worst_case(
            model, request_bytes=len(payload), max_output_tokens=int(forward["max_output_tokens"])
        )
        try:
            rid = self.spend.reserve(
                mission_id=mission.id, session_id=session.id, amount_usd=reserved, mission_cap_usd=budget.max_cost_usd
            )
        except BudgetExceeded as e:
            self._release_turn(session)
            scope = e.scope if e.scope in ("mission", "global") else "global"
            spent = self.spend.spent(mission_id=mission.id) if scope == "mission" else self.spend.spent()
            ceiling = budget.max_cost_usd if scope == "mission" else self.spend.ceiling()
            self.ledger.append(
                K.BUDGET_EXHAUSTED,
                mission_id=mission.id,
                session_id=session.id,
                data={"scope": scope, "spent_usd": spent, "ceiling_usd": ceiling, "requested_usd": reserved},
            )
            return self._refuse(session, 402, f"budget.{scope}", f"The {scope} spending ceiling would be exceeded.")

        return await self._forward(session, mission.id, model, payload, rid, reserved, key)

    async def _forward(
        self, session: Session, mission_id: str, model: str, payload: bytes, rid: str, reserved: float, key: str
    ) -> Response:
        call_id = new_id("inf")
        ids = {"mission_id": mission_id, "session_id": session.id}
        settled: list[float] = []

        def settle(actual: float | None) -> float:
            if not settled:
                settled.append(self.spend.settle(rid, actual_usd=actual))
            return settled[0]

        try:
            self.ledger.append(
                K.INFERENCE_RESERVED, **ids, data={"call_id": call_id, "model": model, "reserved_usd": reserved}
            )
            url = self.settings.openai_base_url.rstrip("/") + "/responses"
            client = self._client_for_upstream()

            async def work() -> httpx2.Response:
                return await client.post(
                    url,
                    content=payload,
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    timeout=UPSTREAM_TIMEOUT_S,
                )

            record = CallRecord(call_id=call_id, session_id=session.id, mission_id=mission_id, kind="inference", name=model)
            started = time.monotonic()
            try:
                upstream = await self.calls.run(record, work)
            except KillEngaged:
                settle(0.0)  # refused before anything was sent
                return self._refuse(session, 403, "kill.engaged", "The habitat kill switch is engaged.")
            except asyncio.CancelledError:
                charged = settle(None)
                self.ledger.append(
                    K.INFERENCE_ABORTED, **ids, data={"call_id": call_id, "reason": "cancelled", "charged_usd": charged}
                )
                raise
            except httpx2.TransportError as e:
                charged = settle(None)
                reason = "timeout" if isinstance(e, httpx2.TimeoutException) else f"transport: {type(e).__name__}"
                self.ledger.append(
                    K.INFERENCE_ABORTED, **ids, data={"call_id": call_id, "reason": reason, "charged_usd": charged}
                )
                return _error(502, "upstream.unreachable", "The inference provider could not be reached.")
            latency_ms = int((time.monotonic() - started) * 1000)

            if upstream.status_code == 200:
                try:
                    data = upstream.json()
                    if not isinstance(data, dict):
                        raise ValueError("not an object")
                    usage = _usage(data)
                    cost = self.prices.cost(model, usage)
                except Exception:
                    charged = settle(None)
                    self.ledger.append(
                        K.INFERENCE_ABORTED,
                        **ids,
                        data={"call_id": call_id, "reason": "unreadable upstream response", "charged_usd": charged},
                    )
                    return _error(502, "upstream.invalid", "The inference provider returned an unreadable response.")
                charged = settle(cost)
                self.ledger.append(
                    K.INFERENCE_SETTLED,
                    **ids,
                    data={
                        "call_id": call_id,
                        "model": model,
                        "usage": usage.model_dump(),
                        "cost_usd": charged,
                        "reserved_usd": reserved,
                        "latency_ms": latency_ms,
                        "response_id": data.get("id"),
                        "decision": decision_summary(data),
                    },
                )
                return Response(content=upstream.content, status_code=200, media_type="application/json")

            status = upstream.status_code
            charged = settle(0.0 if 400 <= status < 500 else None)
            self.ledger.append(
                K.INFERENCE_SETTLED,
                **ids,
                data={
                    "call_id": call_id,
                    "model": model,
                    "usage": Usage().model_dump(),
                    "cost_usd": charged,
                    "reserved_usd": reserved,
                    "latency_ms": latency_ms,
                    "error": {"status": status},
                },
            )
            return Response(
                content=self._scrub(upstream.content),
                status_code=status,
                media_type=upstream.headers.get("content-type", "application/json"),
            )
        finally:
            if not settled:
                # Any path not handled above: outcome unknown, keep the full reservation.
                self.spend.settle(rid, actual_usd=None)


def create_gateway_routes(
    *,
    settings: Settings,
    sessions: SessionRegistry,
    missions: MissionService,
    spend: SpendLedger,
    prices: PriceTable,
    calls: CallRegistry,
    ledger: Ledger,
    http_client: httpx2.AsyncClient | None = None,
) -> list[Route]:
    gw = _Gateway(
        settings=settings,
        sessions=sessions,
        missions=missions,
        spend=spend,
        prices=prices,
        calls=calls,
        ledger=ledger,
        http_client=http_client,
    )
    return [
        Route("/v1/responses", gw.responses, methods=["POST"]),
        Route("/v1/models", gw.models, methods=["GET"]),
    ]
