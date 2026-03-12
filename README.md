# speech-brain-speech

Production-ready realtime voice agent starter built around one simple architecture:

`speech in -> brain -> speech out`

Suggested GitHub description:

`Production-ready realtime voice agent starter with LiveKit, OpenAI Realtime, Weaviate RAG, and Deepgram TTS.`

## What This Repo Is

This repo shows how to build a real voice agent instead of a toy demo.

The core idea is simple:

1. Speech comes in.
2. A normal AI backend does the actual reasoning work.
3. Speech comes back out.

The "brain" is the important part. It is the same kind of backend you would build for a serious chatbot or assistant:

- retrieval
- tool calls
- grounded answers
- orchestration
- production-style API boundaries

## Architecture

### 1. Speech In

Audio enters the system and becomes text.

- Realtime path: OpenAI Realtime through LiveKit
- HTTP path: Deepgram speech-to-text for non-realtime endpoints

Main files:

- [backend/stt.py](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/backend/stt.py)
- [backend/livekit_agent.py](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/backend/livekit_agent.py)

### 2. Brain

This is where the actual agent logic lives.

- transcript enters the orchestration layer
- relevant chunks are retrieved from Weaviate
- OpenAI generates a grounded answer
- tool output is attached back to the conversation

Main files:

- [backend/langgraph_flow.py](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/backend/langgraph_flow.py)
- [backend/rag.py](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/backend/rag.py)
- [backend/app.py](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/backend/app.py)

### 3. Speech Out

The final answer becomes audio.

- Realtime path: streamed through the LiveKit session
- HTTP replay path: Deepgram Aura TTS

Main file:

- [backend/tts.py](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/backend/tts.py)

## Stack

- Frontend: Next.js 15, React 19, TypeScript, Tailwind CSS
- Voice transport: LiveKit
- Voice model: OpenAI Realtime
- Retrieval: Weaviate
- Replay / HTTP speech utilities: Deepgram
- Backend API: FastAPI

## Repo Structure

```text
backend/     FastAPI app, LiveKit worker, STT, RAG, TTS
frontend/    Next.js app with the realtime voice UI
data/docs/   Local knowledge-base files ingested into Weaviate
```

## Features

- realtime voice session with LiveKit
- clean stage-style UI for recording demos
- live transcript for both user and assistant
- grounded answers from a local document set
- proof snippets attached to assistant turns
- readiness checks and provider-aware error handling
- Dockerfiles, CI, and env-driven config

## Quickstart

### 1. Install backend dependencies

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

### 2. Install frontend dependencies

```bash
cd frontend
cp .env.local.example .env.local
npm ci
cd ..
```

### 3. Fill in environment variables

Minimum required for the realtime grounded path:

- `OPENAI_API_KEY`
- `WEAVIATE_URL`
- `WEAVIATE_API_KEY`
- `LIVEKIT_URL`
- `LIVEKIT_API_KEY`
- `LIVEKIT_API_SECRET`

Optional:

- `DEEPGRAM_API_KEY`
  Used for replay TTS and legacy HTTP speech endpoints.

### 4. Add retrieval documents

Put your `.md`, `.txt`, `.mdx`, or `.rst` files in [data/docs](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/data/docs).

### 5. Ingest the knowledge base

```bash
./.venv/bin/python -m backend.ingest --reset
```

### 6. Run the app

In separate terminals:

```bash
make backend
make agent
make frontend
```

Open:

- App: `http://localhost:3000`
- API docs: `http://localhost:8000/docs`
- Health: `http://localhost:8000/health`
- Readiness: `http://localhost:8000/ready`

## Production Capture Mode

For a clean screen recording, do not use Next.js dev mode.

Run:

```bash
make backend
make agent
cd frontend
npm run build
npm run start
```

Why:

- removes the Next.js dev badge
- uses the production build
- gives you a cleaner surface for short-form video capture

## API Endpoints

### `GET /health`

Simple liveness check.

### `GET /ready`

Readiness check for env config and retrieval layer startup.

### `POST /livekit/token`

Creates the participant token used by the frontend voice session.

### `POST /text_query_json`

Non-realtime grounded text query endpoint.

### `POST /voice_query_json`

Legacy HTTP voice query flow.

This is useful for testing the non-realtime path, but the main UI uses LiveKit + OpenAI Realtime.

### `POST /tts_stream`

Replay / utility TTS endpoint that returns `audio/mpeg`.

## Best Files For Code B-Roll

If you are making a short-form video, these are the cleanest files to show on screen:

- [backend/stt.py](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/backend/stt.py)
- [backend/langgraph_flow.py](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/backend/langgraph_flow.py)
- [backend/rag.py](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/backend/rag.py)
- [backend/tts.py](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/backend/tts.py)
- [backend/livekit_agent.py](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/backend/livekit_agent.py)
- [backend/app.py](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/backend/app.py)
- [frontend/components/voice-agent.tsx](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/frontend/components/voice-agent.tsx)

These map directly to the story:

- speech in
- brain
- speech out
- product UI

## Verification

Backend:

```bash
./.venv/bin/python -m compileall backend
```

Frontend:

```bash
cd frontend
npm run check
NEXT_PUBLIC_BACKEND_URL=http://localhost:8000 npm run build
```

Or use:

```bash
make check
```

## Deployment Notes

- Deploy the FastAPI app and the LiveKit worker separately.
- Keep the frontend pointed at the backend with `NEXT_PUBLIC_BACKEND_URL`.
- In production, use a real hosted LiveKit deployment.
- Replace the sample docs in [data/docs](/Users/lsofianos/Documents/VoiceAgentSpaceSlam/data/docs) with domain-specific material.

## Good Positioning

Do not position this repo as "just another voice bot."

Better framing:

- a production-style voice agent starter
- a `speech -> brain -> speech` architecture you can reuse
- a grounded AI stack, not a shallow demo

That is both more accurate and more useful to engineers.
