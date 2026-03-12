'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  RoomAudioRenderer,
  SessionProvider,
  useAgent,
  useLocalParticipant,
  useSession,
  useTranscriptions,
  useVoiceAssistant,
  type AgentState,
  type UseSessionReturn,
} from '@livekit/components-react';
import { ConnectionState, TokenSource, type TextStreamReader } from 'livekit-client';
import {
  AlertCircle,
  Brain,
  CheckCircle2,
  Loader2,
  Mic,
  MicOff,
  Square,
  User2,
} from 'lucide-react';

import { AgentAudioVisualizerAura } from '@/components/agents-ui/agent-audio-visualizer-aura';
import {
  BACKEND_URL,
  LIVEKIT_AGENT_NAME,
  getBackendReadiness,
  type BackendReadiness,
  type SourcePreview,
} from '@/lib/api';
import { cn } from '@/lib/utils';

const TOPIC_AGENT_EVENTS = 'lk.agent.events';
const DEFAULT_LIVE_TRANSCRIPT =
  'Start speaking and the transcript will stream here in real time.';
const TRANSCRIPTION_FINAL_ATTR = 'lk.transcription_final';

type MessageRole = 'assistant' | 'user';

type ClientConversationMessage = {
  id: string;
  type: 'message';
  role: 'developer' | 'system' | 'user' | 'assistant';
  content: Array<string | Record<string, unknown>>;
};

type ClientConversationItemAddedEvent = {
  type: 'conversation_item_added';
  item: ClientConversationMessage;
};

type ClientFunctionCallOutput = {
  output: string;
  is_error: boolean;
};

type ClientFunctionToolsExecutedEvent = {
  type: 'function_tools_executed';
  function_call_outputs: Array<ClientFunctionCallOutput | null>;
};

type ClientErrorEvent = {
  type: 'error';
  message: string;
};

type ClientEvent =
  | ClientConversationItemAddedEvent
  | ClientFunctionToolsExecutedEvent
  | ClientErrorEvent;

type TranscriptEntry = {
  id: string;
  role: MessageRole;
  text: string;
  receivedAt: number;
  isFinal: boolean;
  sources?: SourcePreview[];
};

function createId() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function formatClock(timestamp: number) {
  return new Date(timestamp).toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
  });
}

function normalizeText(value: string) {
  return value
    .trim()
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s]/gu, ' ')
    .replace(/\s+/g, ' ');
}

function extractTextContent(content: Array<string | Record<string, unknown>>) {
  return content
    .filter((item): item is string => typeof item === 'string')
    .join('\n')
    .trim();
}

function uniqueSources(sources: SourcePreview[]) {
  const seen = new Set<string>();
  return sources.filter((source) => {
    const key = `${source.rank}:${source.source}:${source.snippet}`;
    if (seen.has(key)) {
      return false;
    }
    seen.add(key);
    return true;
  });
}

function parseToolSources(raw: string) {
  try {
    const parsed = JSON.parse(raw) as { sources?: SourcePreview[] };
    if (!Array.isArray(parsed.sources)) {
      return [];
    }
    return parsed.sources.filter(
      (item): item is SourcePreview =>
        typeof item?.rank === 'number' &&
        typeof item?.source === 'string' &&
        typeof item?.snippet === 'string',
    );
  } catch {
    return [];
  }
}

function agentStatusCopy(agentState: AgentState, microphoneEnabled: boolean) {
  switch (agentState) {
    case 'connecting':
      return {
        label: 'Connecting',
        hint: 'Joining the room and waiting for the agent worker.',
      };
    case 'pre-connect-buffering':
      return {
        label: 'Buffering',
        hint: 'Capturing audio while the realtime session locks in.',
      };
    case 'initializing':
      return {
        label: 'Initializing',
        hint: 'Preparing the voice model and retrieval toolchain.',
      };
    case 'listening':
      return {
        label: microphoneEnabled ? 'Listening' : 'Mic muted',
        hint: microphoneEnabled
          ? 'Microphone is live. Speak naturally.'
          : 'The session is connected, but the microphone is muted.',
      };
    case 'thinking':
      return {
        label: 'Thinking',
        hint: 'The agent is grounding the current turn.',
      };
    case 'speaking':
      return {
        label: 'Speaking',
        hint: 'The agent is responding in real time.',
      };
    case 'failed':
      return {
        label: 'Needs attention',
        hint: 'The realtime session failed. Check the error state.',
      };
    case 'disconnected':
      return {
        label: 'Disconnected',
        hint: 'The room is not connected yet.',
      };
    default:
      return {
        label: microphoneEnabled ? 'Mic live' : 'Ready',
        hint: microphoneEnabled
          ? 'Voice mode is open and waiting for speech.'
          : 'Tap the mic to begin.',
      };
  }
}

type TranscriptEntryCardProps = {
  entry: TranscriptEntry;
};

function TranscriptEntryCard({ entry }: TranscriptEntryCardProps) {
  const isAssistant = entry.role === 'assistant';

  return (
    <article
      className={cn(
        'rounded-[1.6rem] border px-4 py-4 transition',
        isAssistant
          ? 'border-white/10 bg-white/[0.04]'
          : 'border-cyan-400/20 bg-cyan-400/[0.08]',
        !entry.isFinal && 'shadow-[0_0_0_1px_rgba(34,211,238,0.12)]',
      )}
    >
      <div className="mb-3 flex flex-wrap items-center gap-2 text-[11px] uppercase tracking-[0.24em] text-muted-foreground">
        <span className="inline-flex h-7 w-7 items-center justify-center rounded-full border border-white/10 bg-black/20">
          {isAssistant ? (
            <Brain className="h-3.5 w-3.5 text-cyan-300" />
          ) : (
            <User2 className="h-3.5 w-3.5 text-cyan-100" />
          )}
        </span>
        <span>{isAssistant ? 'Assistant' : 'You'}</span>
        <span className="rounded-full border border-white/10 px-2 py-0.5">
          {entry.isFinal ? 'Final' : 'Live'}
        </span>
      </div>

      <p className="whitespace-pre-wrap text-[15px] leading-7 text-foreground">{entry.text}</p>

      {isAssistant && entry.sources && entry.sources.length > 0 && (
        <div className="mt-4 rounded-[1.15rem] border border-white/10 bg-black/24 p-3">
          <div className="mb-3 flex items-center gap-2 text-[11px] uppercase tracking-[0.22em] text-muted-foreground">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-300" />
            Grounding
          </div>
          <div className="space-y-2">
            {entry.sources.map((source) => (
              <div
                key={`${entry.id}-${source.rank}-${source.source}`}
                className="rounded-[1rem] border border-white/8 bg-white/[0.03] p-3"
              >
                <div className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
                  <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-cyan-400/12 px-1.5 text-[11px] font-semibold text-cyan-300">
                    {source.rank}
                  </span>
                  <span className="truncate">{source.source || 'unknown source'}</span>
                </div>
                <p className="text-sm leading-6 text-foreground/86">{source.snippet}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </article>
  );
}

type VoiceAgentSessionProps = {
  session: UseSessionReturn;
};

function VoiceAgentSession({ session }: VoiceAgentSessionProps) {
  const agent = useAgent(session);
  const assistant = useVoiceAssistant();
  const transcriptions = useTranscriptions({ room: session.room });
  const { isMicrophoneEnabled } = useLocalParticipant({ room: session.room });

  const [error, setError] = useState('');
  const [backendReadiness, setBackendReadiness] = useState<BackendReadiness | null>(null);
  const [micPending, setMicPending] = useState(false);
  const [sourcesByText, setSourcesByText] = useState<Record<string, SourcePreview[]>>({});

  const sessionRef = useRef(session);
  const sessionStartedRef = useRef(false);
  const connectPromiseRef = useRef<Promise<void> | null>(null);
  const pendingSourcesRef = useRef<SourcePreview[]>([]);
  const feedEndRef = useRef<HTMLDivElement | null>(null);
  const firstSeenAtRef = useRef(new Map<string, number>());

  const microphoneEnabled = isMicrophoneEnabled;
  const liveStatus = agentStatusCopy(agent.state, microphoneEnabled);
  const sessionConnected = session.connectionState === ConnectionState.Connected;
  const footerHint = !sessionConnected
    ? 'Tap the mic to run the full speech -> brain -> speech loop.'
    : liveStatus.hint;

  useEffect(() => {
    void refreshBackendReadiness();
  }, []);

  useEffect(() => {
    sessionRef.current = session;
  }, [session]);

  const connectSession = useCallback(async () => {
    if (connectPromiseRef.current) {
      await connectPromiseRef.current;
      return;
    }

    const activeSession = sessionRef.current;
    const state = activeSession.connectionState;
    if (
      state === ConnectionState.Connected ||
      state === ConnectionState.Reconnecting ||
      state === ConnectionState.SignalReconnecting
    ) {
      await activeSession.waitUntilConnected();
      return;
    }

    const pending =
      state === ConnectionState.Connecting
        ? activeSession.waitUntilConnected()
        : (async () => {
            await activeSession.start({
              tracks: {
                microphone: {
                  enabled: false,
                },
              },
            });
            await activeSession.waitUntilConnected();
          })();

    const pendingPromise = Promise.resolve(pending);
    const pendingWithCleanup = pendingPromise.finally(() => {
      if (connectPromiseRef.current === pendingWithCleanup) {
        connectPromiseRef.current = null;
      }
    });
    connectPromiseRef.current = pendingWithCleanup;
    await pendingWithCleanup;
  }, []);

  useEffect(() => {
    if (sessionStartedRef.current) {
      return;
    }

    sessionStartedRef.current = true;
    let cancelled = false;

    const startSession = async () => {
      try {
        await connectSession();
      } catch (caughtError) {
        if (!cancelled) {
          setError(
            caughtError instanceof Error
              ? caughtError.message
              : 'Failed to connect the LiveKit session.',
          );
        }
      }
    };

    void startSession();

    return () => {
      cancelled = true;
      void sessionRef.current.end().catch(() => undefined);
    };
  }, [connectSession]);

  useEffect(() => {
    const room = session.room;

    const onStream = (reader: TextStreamReader) => {
      void (async () => {
        const raw = await reader.readAll().catch(() => '');
        if (!raw) {
          return;
        }

        let parsed: ClientEvent;
        try {
          parsed = JSON.parse(raw) as ClientEvent;
        } catch {
          return;
        }

        if (parsed.type === 'function_tools_executed') {
          const merged = parsed.function_call_outputs.flatMap((item) =>
            item && !item.is_error ? parseToolSources(item.output) : [],
          );
          if (merged.length > 0) {
            pendingSourcesRef.current = uniqueSources([
              ...pendingSourcesRef.current,
              ...merged,
            ]);
          }
          return;
        }

        if (parsed.type === 'conversation_item_added') {
          const item = parsed.item;
          if (item.type !== 'message' || item.role !== 'assistant') {
            if (item.role === 'user') {
              pendingSourcesRef.current = [];
            }
            return;
          }

          const content = extractTextContent(item.content);
          if (!content) {
            return;
          }

          const normalized = normalizeText(content);
          const sources = uniqueSources([...pendingSourcesRef.current]);
          pendingSourcesRef.current = [];

          if (sources.length > 0) {
            setSourcesByText((current) => ({
              ...current,
              [normalized]: sources,
            }));
          }
          return;
        }

        if (parsed.type === 'error') {
          setError(parsed.message || 'The agent session reported an error.');
        }
      })();
    };

    room.registerTextStreamHandler(TOPIC_AGENT_EVENTS, onStream);
    return () => {
      try {
        room.unregisterTextStreamHandler(TOPIC_AGENT_EVENTS);
      } catch {
        // Ignore duplicate cleanup during hot reload.
      }
    };
  }, [session.room]);

  useEffect(() => {
    if (agent.state === 'failed' && !assistant.agent) {
      setError(
        'The LiveKit room connected, but no agent worker joined. Start `make agent` and verify the LIVEKIT_* env vars.',
      );
    }
  }, [agent.state, assistant.agent]);

  async function refreshBackendReadiness() {
    try {
      setBackendReadiness(await getBackendReadiness());
    } catch {
      setBackendReadiness(null);
    }
  }

  async function ensureConnected(withMicrophone: boolean) {
    await connectSession();

    if (withMicrophone && !sessionRef.current.room.localParticipant.isMicrophoneEnabled) {
      await sessionRef.current.room.localParticipant.setMicrophoneEnabled(true, {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      });
    }
  }

  async function toggleMicrophone() {
    if (micPending || agent.state === 'thinking') {
      return;
    }

    setError('');
    setMicPending(true);

    try {
      if (session.connectionState !== ConnectionState.Connected) {
        await ensureConnected(true);
      } else if (microphoneEnabled) {
        await session.room.localParticipant.setMicrophoneEnabled(false);
      } else {
        await session.room.localParticipant.setMicrophoneEnabled(true, {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        });
      }
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : 'Failed to update the microphone state.',
      );
    } finally {
      setMicPending(false);
      await refreshBackendReadiness();
    }
  }

  const transcriptEntries = useMemo(() => {
    const entries = transcriptions
      .filter((stream) => stream.text.trim())
      .map((stream) => {
        const firstSeenAt =
          firstSeenAtRef.current.get(stream.streamInfo.id) ?? Date.now();
        if (!firstSeenAtRef.current.has(stream.streamInfo.id)) {
          firstSeenAtRef.current.set(stream.streamInfo.id, firstSeenAt);
        }

        const isFinalAttr = stream.streamInfo.attributes?.[TRANSCRIPTION_FINAL_ATTR];
        const isFinal = isFinalAttr === 'true' || isFinalAttr === '1';
        const role: MessageRole =
          stream.participantInfo.identity === session.room.localParticipant.identity
            ? 'user'
            : 'assistant';
        const text = stream.text.trim();

        return {
          id: stream.streamInfo.id,
          role,
          text,
          isFinal,
          receivedAt: firstSeenAt,
          sources:
            role === 'assistant' ? sourcesByText[normalizeText(text)] : undefined,
        } satisfies TranscriptEntry;
      })
      .sort((left, right) => left.receivedAt - right.receivedAt);

    return entries;
  }, [session.room.localParticipant.identity, sourcesByText, transcriptions]);

  const emptyTranscript = transcriptEntries.length === 0;

  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [transcriptEntries]);

  return (
    <>
      <RoomAudioRenderer />

      <section className="grid h-full min-h-0 w-full gap-3 md:gap-4 lg:grid-cols-[minmax(0,1fr)_360px] lg:grid-rows-1 xl:grid-cols-[minmax(0,1fr)_430px] max-lg:grid-rows-[minmax(0,1fr)_minmax(260px,38svh)]">
        <div className="relative min-h-0 overflow-hidden rounded-[2rem] border border-white/10 bg-[radial-gradient(circle_at_top,rgba(31,213,249,0.16),transparent_30%),radial-gradient(circle_at_bottom,rgba(18,52,86,0.16),transparent_38%),linear-gradient(180deg,rgba(5,9,18,0.98),rgba(3,6,12,0.96))] shadow-[0_40px_140px_rgba(0,0,0,0.45)]">
          <div className="pointer-events-none absolute inset-0 bg-[linear-gradient(180deg,rgba(255,255,255,0.03),transparent_16%,transparent_78%,rgba(255,255,255,0.02))]" />
          <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_center,rgba(31,213,249,0.08),transparent_48%)]" />

          <div className="relative flex h-full flex-col items-center justify-center gap-8 px-5 pb-24 pt-24 sm:gap-10 sm:px-8 sm:pb-28 sm:pt-28 lg:px-10">
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
              <div className="h-[60vmax] w-[60vmax] rounded-full bg-cyan-400/8 blur-3xl" />
            </div>

            <button
              type="button"
              onClick={() => void toggleMicrophone()}
              disabled={micPending || agent.state === 'failed'}
              className={cn(
                'relative z-10 inline-flex h-20 w-20 items-center justify-center rounded-full border text-foreground backdrop-blur-md transition sm:h-24 sm:w-24 md:h-28 md:w-28',
                microphoneEnabled
                  ? 'border-red-400/30 bg-red-500/16 text-red-100 shadow-[0_0_100px_rgba(248,113,113,0.22)] hover:bg-red-500/22'
                  : 'border-white/10 bg-white/8 hover:border-cyan-400/30 hover:text-cyan-100',
                (micPending || agent.state === 'failed') && 'cursor-not-allowed opacity-50',
              )}
              aria-label={microphoneEnabled ? 'Pause microphone' : 'Enable microphone'}
            >
              {micPending ? (
                <Loader2 className="h-10 w-10 animate-spin" />
              ) : microphoneEnabled ? (
                <Square className="h-10 w-10 fill-current" />
              ) : assistant.agent ? (
                <Mic className="h-10 w-10" />
              ) : (
                <MicOff className="h-10 w-10" />
              )}
            </button>

            <AgentAudioVisualizerAura
              size="xl"
              color="#1FD5F9"
              colorShift={0.22}
              state={agent.state}
              themeMode="dark"
              className="pointer-events-none h-[min(46vh,78vw)] w-[min(46vh,78vw)] max-h-[720px] max-w-[720px] opacity-95 sm:h-[min(50vh,72vw)] sm:w-[min(50vh,72vw)] lg:h-[min(62vh,54vw)] lg:w-[min(62vh,54vw)] xl:h-[min(68vh,50vw)] xl:w-[min(68vh,50vw)]"
            />
          </div>

          <div className="absolute inset-x-0 bottom-0 z-20 p-4 sm:p-6">
            {error ? (
              <div className="mx-auto max-w-xl rounded-[1.5rem] border border-red-400/20 bg-red-500/10 px-4 py-3 text-sm text-red-200 backdrop-blur-xl">
                <div className="flex items-start gap-3">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <div>{error}</div>
                </div>
              </div>
            ) : (
              <div className="mx-auto flex max-w-md items-center justify-center rounded-full border border-white/10 bg-black/28 px-5 py-3 text-center text-sm text-muted-foreground backdrop-blur-xl sm:max-w-xl">
                {footerHint}
              </div>
            )}
          </div>
        </div>

        <aside className="flex min-h-0 flex-col overflow-hidden rounded-[2rem] border border-white/10 bg-[linear-gradient(180deg,rgba(5,10,18,0.96),rgba(6,12,22,0.92))] shadow-[0_30px_120px_rgba(0,0,0,0.34)]">
          <div className="border-b border-white/10 px-4 py-4 sm:px-5 sm:py-5">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="text-[11px] uppercase tracking-[0.26em] text-muted-foreground">
                  Live transcript
                </p>
                <h2 className="mt-1 text-lg font-semibold text-foreground">Conversation trace</h2>
              </div>
            </div>

            <p className="mt-3 text-sm leading-6 text-muted-foreground">
              Speech in and speech out stream here as they happen.
            </p>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4">
            {emptyTranscript ? (
              <div className="flex h-full items-center justify-center">
                <div className="w-full max-w-sm rounded-[1.6rem] border border-white/10 bg-white/[0.03] px-5 py-5 text-sm leading-7 text-muted-foreground">
                  {DEFAULT_LIVE_TRANSCRIPT}
                </div>
              </div>
            ) : (
              <div className="space-y-3">
                {transcriptEntries.map((entry) => (
                  <TranscriptEntryCard key={entry.id} entry={entry} />
                ))}
                <div ref={feedEndRef} />
              </div>
            )}
          </div>
        </aside>
      </section>
    </>
  );
}

function MountedVoiceAgent() {
  const roomName = useMemo(() => `voice-agent-${createId().slice(0, 8)}`, []);
  const participantIdentity = useMemo(() => `web-${createId()}`, []);
  const tokenSource = useMemo(() => TokenSource.endpoint(`${BACKEND_URL}/livekit/token`), []);

  const session = useSession(tokenSource, {
    roomName,
    participantName: 'Web User',
    participantIdentity,
    agentName: LIVEKIT_AGENT_NAME,
    participantMetadata: JSON.stringify({ source: 'web-app' }),
    agentConnectTimeoutMilliseconds: 15_000,
  });

  return (
    <SessionProvider session={session}>
      <VoiceAgentSession session={session} />
    </SessionProvider>
  );
}

export default function VoiceAgent() {
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  if (!mounted) {
    return (
      <div className="h-full w-full overflow-hidden rounded-[2rem] border border-white/10 bg-[radial-gradient(circle_at_top,rgba(31,213,249,0.12),transparent_30%),linear-gradient(180deg,rgba(5,9,18,0.98),rgba(3,6,12,0.96))] shadow-[0_40px_140px_rgba(0,0,0,0.45)]" />
    );
  }

  return <MountedVoiceAgent />;
}
