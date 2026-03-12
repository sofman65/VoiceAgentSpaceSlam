# Architecture

The voice agent uses a modular architecture with separate components for speech input, reasoning, retrieval, and speech output.

Core flow:

1. The frontend records a short microphone clip in the browser.
2. The backend sends the clip to Deepgram for speech-to-text.
3. The transcript is passed into a retrieval-augmented generation pipeline.
4. Relevant document chunks are fetched from Weaviate.
5. OpenAI generates a grounded answer using the retrieved context.
6. Deepgram Aura converts the final answer into speech and streams it back to the browser.

Why this architecture is useful:

- Each provider can be swapped independently.
- Retrieval gives the model grounded context instead of relying only on memory.
- Source snippets can be shown in the UI to make answers more trustworthy.
- The repo is easier to explain in public because each layer has a clear responsibility.

Operationally, the backend exposes health and readiness endpoints so deployments can be checked before a demo is shared publicly.
