import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any, Mapping

from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from livekit import api as livekit_api
from livekit.protocol import agent_dispatch as livekit_agent_dispatch
from livekit.protocol import room as livekit_room
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from backend.config import (
    get_settings,
    require_rag_settings,
    require_realtime_agent_settings,
    require_tts_settings,
    require_voice_query_settings,
)
from backend.errors import ConfigurationError, ProviderServiceError
from backend.weaviate_setup import ensure_schema
from backend.langgraph_flow import GRAPH, VoiceState
from backend.tts import tts_deepgram_stream
from backend.rag import answer as rag_answer, format_sources

ALLOWED_AUDIO_TYPES = (
    "audio/webm",
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/ogg",
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/aac",
    "audio/flac",
)


settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("voice-agent")


class SourcePreview(BaseModel):
    rank: int
    source: str
    snippet: str


class VoiceQueryResponse(BaseModel):
    transcript: str
    answer: str
    sources: list[SourcePreview]


class HealthResponse(BaseModel):
    ok: bool
    service: str
    environment: str


class ReadinessResponse(BaseModel):
    ready: bool
    service: str
    environment: str
    schema_ready: bool
    configured_services: dict[str, bool]
    missing_env: list[str]
    startup_error: str | None = None


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2_000)


class TextQueryRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2_000)


class LiveKitRoomAgentDispatch(BaseModel):
    agent_name: str | None = None
    metadata: str | None = None


class LiveKitRoomConfig(BaseModel):
    name: str | None = None
    agents: list[LiveKitRoomAgentDispatch] = Field(default_factory=list)


class LiveKitTokenRequest(BaseModel):
    room_name: str | None = None
    participant_name: str | None = None
    participant_identity: str | None = None
    participant_metadata: str | None = None
    participant_attributes: dict[str, str] = Field(default_factory=dict)
    room_config: LiveKitRoomConfig | None = None


class LiveKitTokenResponse(BaseModel):
    server_url: str
    participant_token: str


def _normalize_voice_output(raw: Any) -> VoiceState:
    if isinstance(raw, VoiceState):
        return raw
    if isinstance(raw, Mapping):
        return VoiceState(
            audio_bytes=raw.get("audio_bytes", b""),
            content_type=raw.get("content_type", ""),
            transcript=raw.get("transcript", "") or "",
            answer=raw.get("answer", "") or "",
            hits=raw.get("hits") or [],
        )
    raise ProviderServiceError("Voice graph returned an unexpected state payload.")


def _build_readiness_payload(app: FastAPI) -> ReadinessResponse:
    app_settings = get_settings()
    startup_error = getattr(app.state, "startup_error", None)
    schema_ready = bool(getattr(app.state, "schema_ready", False))
    ready = app_settings.is_full_agent_configured and schema_ready and not startup_error

    return ReadinessResponse(
        ready=ready,
        service=app_settings.app_name,
        environment=app_settings.environment,
        schema_ready=schema_ready,
        configured_services={
            "realtime_agent": app_settings.is_realtime_agent_configured,
            "livekit": app_settings.is_livekit_configured,
            "rag": app_settings.is_rag_configured,
            "stt": app_settings.is_stt_configured,
            "tts": app_settings.is_tts_configured,
        },
        missing_env=app_settings.missing_required_env,
        startup_error=startup_error,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.schema_ready = False
    app.state.startup_error = None

    if settings.is_rag_configured:
        try:
            ensure_schema()
            app.state.schema_ready = True
        except Exception as exc:
            app.state.startup_error = str(exc)
            logger.exception("Schema startup check failed.")
    else:
        logger.warning("Startup skipped schema check due to missing RAG env vars.")

    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_request_context(request: Request, call_next):
    request_id = request.headers.get("x-request-id", str(uuid.uuid4()))
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled error for %s %s", request.method, request.url.path)
        raise

    elapsed_ms = (time.perf_counter() - started) * 1000
    response.headers["x-request-id"] = request_id
    logger.info("%s %s -> %s (%.1fms)", request.method, request.url.path, response.status_code, elapsed_ms)
    return response


@app.exception_handler(ConfigurationError)
async def handle_configuration_error(_: Request, exc: ConfigurationError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(ProviderServiceError)
async def handle_provider_error(_: Request, exc: ProviderServiceError):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


def _is_supported_audio(content_type: str) -> bool:
    return any(content_type.startswith(prefix) for prefix in ALLOWED_AUDIO_TYPES)


def _require_schema_ready(app: FastAPI):
    startup_error = getattr(app.state, "startup_error", None)
    schema_ready = bool(getattr(app.state, "schema_ready", False))
    if startup_error or not schema_ready:
        detail = startup_error or "The retrieval layer is not ready. Check /ready for setup details."
        raise HTTPException(status_code=503, detail=detail)


def _build_livekit_room_config(
    request: LiveKitTokenRequest,
    room_name: str,
    agent_name: str,
) -> livekit_room.RoomConfiguration:
    config = livekit_room.RoomConfiguration(name=room_name)
    requested_agents = list(request.room_config.agents) if request.room_config else []

    if requested_agents:
        for item in requested_agents:
            if not item.agent_name:
                continue
            config.agents.append(
                livekit_agent_dispatch.RoomAgentDispatch(
                    agent_name=item.agent_name,
                    metadata=item.metadata or "",
                )
            )
    else:
        config.agents.append(livekit_agent_dispatch.RoomAgentDispatch(agent_name=agent_name))

    return config


@app.get("/", response_model=dict[str, str])
def root():
    return {
        "service": settings.app_name,
        "docs": "/docs",
        "health": "/health",
        "ready": "/ready",
    }


@app.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(
        ok=True,
        service=settings.app_name,
        environment=settings.environment,
    )


@app.get("/ready", response_model=ReadinessResponse)
def ready(response: Response):
    payload = _build_readiness_payload(app)
    response.status_code = 200 if payload.ready else 503
    return payload


@app.post("/voice_query_json", response_model=VoiceQueryResponse)
async def voice_query_json(audio: UploadFile = File(...)):
    app_settings = require_voice_query_settings()
    _require_schema_ready(app)

    if not audio.content_type:
        raise HTTPException(status_code=400, detail="Missing content type")
    if not _is_supported_audio(audio.content_type):
        raise HTTPException(status_code=415, detail=f"Unsupported audio content type: {audio.content_type}")

    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio")
    if len(audio_bytes) > app_settings.max_audio_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Audio file too large. Max size is {app_settings.max_audio_bytes} bytes.",
        )

    state = VoiceState(audio_bytes=audio_bytes, content_type=audio.content_type)
    raw_out = await run_in_threadpool(GRAPH.invoke, state)
    out = _normalize_voice_output(raw_out)

    return VoiceQueryResponse(
        transcript=out.transcript,
        answer=out.answer,
        sources=[SourcePreview(**item) for item in format_sources(out.hits or [], top_n=3)],
    )


@app.post("/text_query_json", response_model=VoiceQueryResponse)
async def text_query_json(req: TextQueryRequest):
    require_rag_settings()
    _require_schema_ready(app)

    prompt = (req.text or "").strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="Empty text")

    answer, hits = await run_in_threadpool(rag_answer, prompt)
    return VoiceQueryResponse(
        transcript=prompt,
        answer=answer,
        sources=[SourcePreview(**item) for item in format_sources(hits or [], top_n=3)],
    )


@app.post("/tts_stream")
def tts_stream(req: TTSRequest):
    require_tts_settings()
    text = (req.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Empty text")

    gen = tts_deepgram_stream(text)
    return StreamingResponse(
        gen,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/livekit/token", response_model=LiveKitTokenResponse)
def livekit_token(req: LiveKitTokenRequest, response: Response):
    app_settings = require_realtime_agent_settings()
    _require_schema_ready(app)

    room_name = (req.room_name or "").strip() or f"voice-agent-{uuid.uuid4().hex[:10]}"
    participant_identity = (req.participant_identity or "").strip() or f"web-{uuid.uuid4().hex}"
    participant_name = (req.participant_name or "").strip() or "Web User"
    room_config = _build_livekit_room_config(
        request=req,
        room_name=room_name,
        agent_name=app_settings.livekit_agent_name,
    )

    token = (
        livekit_api.AccessToken(
            api_key=app_settings.livekit_api_key,
            api_secret=app_settings.livekit_api_secret,
        )
        .with_ttl(timedelta(hours=1))
        .with_identity(participant_identity)
        .with_name(participant_name)
        .with_metadata((req.participant_metadata or "").strip())
        .with_attributes(req.participant_attributes or {})
        .with_grants(
            livekit_api.VideoGrants(
                room_join=True,
                room=room_name,
                can_publish=True,
                can_subscribe=True,
                can_publish_data=True,
            )
        )
        .with_room_config(room_config)
        .to_jwt()
    )

    response.headers["Cache-Control"] = "no-store"
    return LiveKitTokenResponse(
        server_url=app_settings.livekit_url or "",
        participant_token=token,
    )
