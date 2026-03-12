import asyncio
import json

from livekit import agents
from livekit.agents import Agent, AgentSession, RunContext, WorkerOptions, cli, function_tool
from livekit.agents.voice.room_io import AudioInputOptions, RoomOptions
from livekit.plugins import openai
from openai.types import realtime
from openai.types.realtime.realtime_audio_input_turn_detection import SemanticVad

from backend.config import get_settings, require_realtime_agent_settings
from backend.rag import format_sources, retrieve

KNOWLEDGE_TOOL_NAME = "search_knowledge_base"

AGENT_INSTRUCTIONS = """
You are a grounded realtime voice agent for a software project repository.
Help with architecture, setup, deployment, retrieval behavior, and implementation details.

Rules:
- For any factual question about the project, docs, architecture, or deployment, call search_knowledge_base before answering.
- Use only the tool output for factual claims about the indexed knowledge base.
- If the tool returns no sources, say you do not know based on the indexed docs.
- Keep spoken answers concise and direct.
- For text replies, stay concise but useful.
""".strip()


def _build_grounding_payload(query: str) -> dict[str, object]:
    hits = retrieve(query)
    context_parts: list[str] = []
    for index, hit in enumerate(hits, start=1):
        source = (hit.get("source") or "").strip() or "unknown source"
        chunk = (hit.get("chunk") or "").strip()
        if not chunk:
            continue
        context_parts.append(f"[{index}] ({source})\n{chunk}")

    context = "\n\n".join(context_parts)[:8_000]
    return {
        "query": query,
        "context": context,
        "sources": format_sources(hits, top_n=3),
    }


class GroundedVoiceAgent(Agent):
    def __init__(self) -> None:
        super().__init__(instructions=AGENT_INSTRUCTIONS)

    @function_tool(
        name=KNOWLEDGE_TOOL_NAME,
        description=(
            "Retrieve relevant context and proof snippets from the indexed project knowledge base "
            "before answering factual questions."
        ),
    )
    async def search_knowledge_base(self, query: str, ctx: RunContext) -> str:
        del ctx
        payload = await asyncio.to_thread(_build_grounding_payload, query)
        return json.dumps(payload, ensure_ascii=True)


def _build_realtime_model() -> openai.realtime.RealtimeModel:
    settings = require_realtime_agent_settings()
    return openai.realtime.RealtimeModel(
        model=settings.openai_realtime_model,
        voice=settings.openai_realtime_voice,
        modalities=["text", "audio"],
        input_audio_transcription=realtime.AudioTranscription(model="gpt-4o-transcribe"),
        input_audio_noise_reduction="near_field",
        turn_detection=SemanticVad(
            type="semantic_vad",
            create_response=True,
            eagerness="auto",
            interrupt_response=True,
        ),
    )


async def entrypoint(ctx: agents.JobContext) -> None:
    session = AgentSession(llm=_build_realtime_model())
    await session.start(
        agent=GroundedVoiceAgent(),
        room=ctx.room,
        room_options=RoomOptions(
            text_input=True,
            audio_input=AudioInputOptions(pre_connect_audio=True),
            audio_output=True,
            text_output=True,
            delete_room_on_close=False,
        ),
    )


def build_worker_options() -> WorkerOptions:
    settings = require_realtime_agent_settings()
    return WorkerOptions(
        entrypoint_fnc=entrypoint,
        agent_name=settings.livekit_agent_name,
        ws_url=settings.livekit_url,
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
    )


if __name__ == "__main__":
    get_settings()
    cli.run_app(build_worker_options())
