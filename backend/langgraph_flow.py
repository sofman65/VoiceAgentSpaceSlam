"""Brain orchestration for the HTTP voice flow."""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from langgraph.graph import StateGraph, END
from tenacity import retry, stop_after_attempt, wait_exponential

from backend.stt import stt_deepgram
from backend.rag import answer as rag_answer


@dataclass
class VoiceState:
    audio_bytes: bytes
    content_type: str
    transcript: str = ""
    answer: str = ""
    hits: Optional[List[Dict[str, Any]]] = None


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.5, min=0.5, max=4))
def speech_to_text_node(state: VoiceState) -> VoiceState:
    """Step 1: raw audio -> transcript."""
    transcript = stt_deepgram(state.audio_bytes, state.content_type)
    state.transcript = transcript or ""
    return state


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=0.5, min=0.5, max=4))
def brain_node(state: VoiceState) -> VoiceState:
    """Step 2: transcript -> grounded answer + retrieved hits."""
    if not state.transcript.strip():
        state.answer = ""
        state.hits = []
        return state
    ans, hits = rag_answer(state.transcript)
    state.answer = ans
    state.hits = hits
    return state


def build_graph():
    g = StateGraph(VoiceState)
    g.add_node("speech_to_text", speech_to_text_node)
    g.add_node("brain", brain_node)
    g.set_entry_point("speech_to_text")
    g.add_edge("speech_to_text", "brain")
    g.add_edge("brain", END)
    return g.compile()


GRAPH = build_graph()
