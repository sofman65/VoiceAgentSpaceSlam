import VoiceAgent from '@/components/voice-agent';

export default function Page() {
  return (
    <main className="relative h-dvh overflow-hidden bg-background">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_top_left,rgba(31,213,249,0.12),transparent_28%),radial-gradient(circle_at_85%_12%,rgba(255,255,255,0.08),transparent_16%),linear-gradient(180deg,transparent,rgba(0,0,0,0.28))]" />
      <div className="relative h-full w-full p-3 md:p-6">
        <VoiceAgent />
      </div>
    </main>
  );
}
