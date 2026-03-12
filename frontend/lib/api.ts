export const BACKEND_URL =
  process.env.NEXT_PUBLIC_BACKEND_URL ?? "http://localhost:8000";
export const LIVEKIT_AGENT_NAME =
  process.env.NEXT_PUBLIC_LIVEKIT_AGENT_NAME ?? "grounded-voice-agent";

export type SourcePreview = {
  rank: number;
  source: string;
  snippet: string;
};

export type VoiceQueryPayload = {
  transcript: string;
  answer: string;
  sources: SourcePreview[];
};

export type BackendReadiness = {
  ready: boolean;
  service: string;
  environment: string;
  schema_ready: boolean;
  configured_services: Record<string, boolean>;
  missing_env: string[];
  startup_error?: string | null;
};

function extensionForMimeType(mimeType: string) {
  if (mimeType.includes("webm")) return "webm";
  if (mimeType.includes("wav")) return "wav";
  if (mimeType.includes("ogg")) return "ogg";
  if (mimeType.includes("mp4")) return "mp4";
  if (mimeType.includes("mpeg") || mimeType.includes("mp3")) return "mp3";
  return "bin";
}

function parseBody<T>(raw: string): T | null {
  try {
    return JSON.parse(raw) as T;
  } catch {
    return null;
  }
}

async function readError(res: Response) {
  const raw = await res.text().catch(() => "");
  const parsed = parseBody<{ detail?: string }>(raw);
  return parsed?.detail || raw || res.statusText || "Unknown error";
}

export async function voiceQueryJson(blob: Blob, mimeType: string) {
  const fd = new FormData();
  const ext = extensionForMimeType(mimeType);
  fd.append("audio", blob, `recording.${ext}`);

  const res = await fetch(`${BACKEND_URL}/voice_query_json`, {
    method: "POST",
    body: fd,
  });

  if (!res.ok) {
    throw new Error(`voice_query_json failed (${res.status}): ${await readError(res)}`);
  }

  return (await res.json()) as VoiceQueryPayload;
}

export async function textQueryJson(text: string) {
  const res = await fetch(`${BACKEND_URL}/text_query_json`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  });

  if (!res.ok) {
    throw new Error(`text_query_json failed (${res.status}): ${await readError(res)}`);
  }

  return (await res.json()) as VoiceQueryPayload;
}

export async function ttsStream(text: string) {
  const res = await fetch(`${BACKEND_URL}/tts_stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });

  if (!res.ok) {
    throw new Error(`tts_stream failed (${res.status}): ${await readError(res)}`);
  }

  return res;
}

export async function getBackendReadiness() {
  const res = await fetch(`${BACKEND_URL}/ready`, {
    method: "GET",
    cache: "no-store",
  });

  const raw = await res.text();
  const parsed = parseBody<BackendReadiness>(raw);
  if (parsed) {
    return parsed;
  }

  if (!res.ok) {
    throw new Error(`ready failed (${res.status}): ${raw || res.statusText}`);
  }

  throw new Error("ready returned an unexpected response.");
}
