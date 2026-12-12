from __future__ import annotations

import asyncio
import hmac
import json
import logging
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

import dataclasses

from ..ai.base import Message, Provider, ProviderError, ProviderNotConfigured
from ..ai.modes import MODES, build_system_prompt
from ..ai.orchestrator import run_turn, run_turn_stream, trim_history
from ..ai.registry import build_provider
from ..ai.tools import ToolRegistry
from ..config import Settings, get_settings
from ..store.conversations import ConversationStore
from .ratelimit import SlidingWindowLimiter

log = logging.getLogger("tutor")
ModeName = Literal["general", "simple", "lecture", "step_by_step", "exam_prep", "revision", "socratic", "practical", "quick"]


class CreateConversation(BaseModel):
    title: str = Field("New conversation", min_length=1, max_length=120)
    mode: ModeName = "general"


class UpdateConversation(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=120)
    mode: ModeName | None = None


class SendMessage(BaseModel):
    content: str = Field(min_length=1, max_length=20000)
    mode: ModeName | None = None


def error_body(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def create_app(settings: Settings | None = None, provider: Provider | None = None,
               store: ConversationStore | None = None, tools: ToolRegistry | None = None) -> FastAPI:
    settings = settings or get_settings()
    store = store or ConversationStore(settings.database_path)
    tools = tools or ToolRegistry()
    limiter = SlidingWindowLimiter(settings.rate_limit_per_min)
    state: dict[str, Provider | None] = {"provider": provider}

    app = FastAPI(title="Engineering AI Tutor API", version="0.2.0", docs_url=None, redoc_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.allowed_origins), allow_methods=["GET", "POST", "PATCH", "DELETE"],
                       allow_headers=["Authorization", "Content-Type"], allow_credentials=False)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                             "Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})
        return resp

    @app.exception_handler(ProviderError)
    async def provider_error(_: Request, e: ProviderError):
        log.warning("provider error %s: %s", e.code, e)  # detail stays in server logs only
        return JSONResponse(error_body(e.code, e.public_message), status_code=e.http_status)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, e: HTTPException):
        return JSONResponse(error_body("http_error", str(e.detail)), status_code=e.status_code, headers=e.headers)

    @app.exception_handler(Exception)
    async def unhandled(_: Request, e: Exception):
        log.exception("unhandled error")
        return JSONResponse(error_body("internal_error", "Something went wrong."), status_code=500)

    from fastapi.exceptions import RequestValidationError

    @app.exception_handler(RequestValidationError)
    async def validation(_: Request, e: RequestValidationError):
        fields = [".".join(str(p) for p in err["loc"][1:]) or "body" for err in e.errors()]
        return JSONResponse(error_body("validation_error", f"Invalid input: {', '.join(fields)}"), status_code=422)

    def auth(request: Request, authorization: str | None = Header(default=None)) -> str:
        if not settings.app_api_token:
            raise HTTPException(503, "Server authentication is not configured.")  # fail closed
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not hmac.compare_digest(token.encode(), settings.app_api_token.encode()):
            raise HTTPException(401, "Invalid or missing credentials.", headers={"WWW-Authenticate": "Bearer"})
        return token

    def get_provider() -> Provider:
        if state["provider"] is None:
            state["provider"] = build_provider(settings)  # raises ProviderNotConfigured -> 503
        return state["provider"]  # type: ignore[return-value]

    def conv_or_404(cid: str) -> dict:
        c = store.get(cid)
        if c is None:
            raise HTTPException(404, "Conversation not found.")
        return c

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    api = "/api/v1"

    @app.get(f"{api}/provider", dependencies=[Depends(auth)])
    async def provider_status():
        """Free, local status check for the UI (never calls a paid API)."""
        try:
            prov = get_provider()
        except ProviderNotConfigured as e:
            return {"status": "not_configured", "provider": settings.ai_provider, "model": "", "detail": "Set AI_PROVIDER=ollama (default) or configure the optional Anthropic provider.",
                    "installed_models": [], "capabilities": {}}
        return dataclasses.asdict(await prov.health())

    @app.get(f"{api}/modes", dependencies=[Depends(auth)])
    async def modes():
        return [{"id": k, "label": v["label"]} for k, v in MODES.items()]

    @app.get(f"{api}/tools", dependencies=[Depends(auth)])
    async def list_tools():
        return [{"name": t.name, "description": t.description} for t in tools.specs]

    @app.post(f"{api}/conversations", status_code=201, dependencies=[Depends(auth)])
    async def create_conversation(body: CreateConversation):
        return store.create(body.title, body.mode)

    @app.get(f"{api}/conversations", dependencies=[Depends(auth)])
    async def list_conversations():
        return store.list()

    @app.get(f"{api}/conversations/{{cid}}", dependencies=[Depends(auth)])
    async def get_conversation(cid: str):
        c = conv_or_404(cid)
        return {**c, "messages": store.messages(cid)}

    @app.delete(f"{api}/conversations/{{cid}}", status_code=204, dependencies=[Depends(auth)])
    async def delete_conversation(cid: str):
        if not store.delete(cid):
            raise HTTPException(404, "Conversation not found.")

    @app.post(f"{api}/conversations/{{cid}}/messages", dependencies=[Depends(auth)])
    async def send_message(cid: str, body: SendMessage, request: Request, token: str = Depends(auth)):
        conv = conv_or_404(cid)
        if not limiter.allow(token[:16] + (request.client.host if request.client else "")):
            raise HTTPException(429, "Rate limit exceeded. Try again in a minute.")
        prov = get_provider()  # fail before saving anything if the provider is unavailable
        mode = body.mode or conv["mode"]
        prior = [Message(role=m["role"], text=m["content"]) for m in store.messages(cid)]
        user_msg = store.add_message(cid, "user", body.content, mode)
        history = trim_history(prior + [Message(role="user", text=body.content)], settings.max_context_tokens)
        try:
            result = await run_turn(provider=prov, system=build_system_prompt(mode), history=history, tools=tools,
                                    max_tokens=settings.max_output_tokens, max_tool_rounds=settings.max_tool_rounds)
        except Exception:
            store.delete_message(cid, user_msg["id"])  # do not keep an unanswered message in history
            raise
        if conv["title"] == "New conversation":
            store.set_title_mode(cid, title=body.content.strip()[:60])
        if mode != conv["mode"]:
            store.set_title_mode(cid, mode=mode)
        reply = store.add_message(cid, "assistant", result.text, mode, result.tool_trace,
                                  result.usage.input_tokens, result.usage.output_tokens)
        return {"user_message": user_msg, "assistant_message": reply,
                "usage": {"input_tokens": result.usage.input_tokens, "output_tokens": result.usage.output_tokens},
                "provider": prov.name, "model": prov.model}

    @app.patch(f"{api}/conversations/{{cid}}", dependencies=[Depends(auth)])
    async def update_conversation(cid: str, body: UpdateConversation):
        conv_or_404(cid)
        store.set_title_mode(cid, title=body.title, mode=body.mode)
        return store.get(cid)

    def sse(event: str, data: dict) -> str:
        return f"event: {event}\ndata: {json.dumps(data)}\n\n"

    @app.post(f"{api}/conversations/{{cid}}/messages/stream")
    async def send_message_stream(cid: str, body: SendMessage, request: Request, token: str = Depends(auth)):
        conv = conv_or_404(cid)
        if not limiter.allow(token[:16] + (request.client.host if request.client else "")):
            raise HTTPException(429, "Rate limit exceeded. Try again in a minute.")
        prov = get_provider()  # configuration errors surface as normal HTTP errors before streaming starts
        mode = body.mode or conv["mode"]
        prior = [Message(role=m["role"], text=m["content"]) for m in store.messages(cid)]
        user_msg = store.add_message(cid, "user", body.content, mode)
        history = trim_history(prior + [Message(role="user", text=body.content)], settings.max_context_tokens)

        async def gen():
            yield sse("start", {"user_message": user_msg})
            try:
                async for ev in run_turn_stream(provider=prov, system=build_system_prompt(mode), history=history, tools=tools,
                                                max_tokens=settings.max_output_tokens, max_tool_rounds=settings.max_tool_rounds):
                    if ev["type"] == "done":
                        result = ev["result"]
                        if conv["title"] == "New conversation":
                            store.set_title_mode(cid, title=body.content.strip()[:60])
                        if mode != conv["mode"]:
                            store.set_title_mode(cid, mode=mode)
                        reply = store.add_message(cid, "assistant", result.text, mode, result.tool_trace,
                                                  result.usage.input_tokens, result.usage.output_tokens)
                        yield sse("done", {"assistant_message": reply, "provider": prov.name, "model": prov.model,
                                           "usage": {"input_tokens": result.usage.input_tokens, "output_tokens": result.usage.output_tokens}})
                    else:
                        yield sse(ev["type"], {k: v for k, v in ev.items() if k != "type"})
            except asyncio.CancelledError:  # client pressed Stop / disconnected
                store.delete_message(cid, user_msg["id"])
                raise
            except Exception as e:
                store.delete_message(cid, user_msg["id"])  # retry resends cleanly
                if isinstance(e, ProviderError):
                    log.warning("provider error %s: %s", e.code, e)
                    yield sse("error", {"code": e.code, "message": e.public_message})
                else:
                    log.exception("stream failed")
                    yield sse("error", {"code": "internal_error", "message": "Something went wrong."})

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    return app


def app_factory() -> FastAPI:  # uvicorn --factory app.api.main:app_factory
    return create_app()
