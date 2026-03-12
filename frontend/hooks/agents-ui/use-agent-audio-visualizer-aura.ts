import { useEffect, useState } from 'react';
import { type LocalAudioTrack, type RemoteAudioTrack } from 'livekit-client';
import {
  type AgentState,
  type TrackReference,
  type TrackReferenceOrPlaceholder,
  useTrackVolume,
} from '@livekit/components-react';

const DEFAULT_SPEED = 10;
const DEFAULT_AMPLITUDE = 1.2;
const DEFAULT_FREQUENCY = 0.4;
const DEFAULT_SCALE = 0.2;
const DEFAULT_BRIGHTNESS = 1.0;

type AuraParams = {
  speed: number;
  scale: number;
  amplitude: number;
  frequency: number;
  brightness: number;
};

export function useAgentAudioVisualizerAura(
  state: AgentState | undefined,
  audioTrack?: LocalAudioTrack | RemoteAudioTrack | TrackReferenceOrPlaceholder,
) {
  const [params, setParams] = useState<AuraParams>({
    speed: DEFAULT_SPEED,
    scale: DEFAULT_SCALE,
    amplitude: DEFAULT_AMPLITUDE,
    frequency: DEFAULT_FREQUENCY,
    brightness: DEFAULT_BRIGHTNESS,
  });

  const volume = useTrackVolume(audioTrack as TrackReference, {
    fftSize: 512,
    smoothingTimeConstant: 0.55,
  });

  useEffect(() => {
    switch (state) {
      case 'idle':
      case 'failed':
      case 'disconnected':
        setParams({
          speed: 10,
          scale: 0.2,
          amplitude: 1.2,
          frequency: 0.4,
          brightness: 1.0,
        });
        return;
      case 'listening':
      case 'pre-connect-buffering':
        setParams({
          speed: 20,
          scale: 0.3,
          amplitude: 1.0,
          frequency: 0.7,
          brightness: 1.8,
        });
        return;
      case 'thinking':
      case 'connecting':
      case 'initializing':
        setParams({
          speed: 30,
          scale: 0.3,
          amplitude: 0.5,
          frequency: 1.0,
          brightness: 1.9,
        });
        return;
      case 'speaking':
        setParams({
          speed: 70,
          scale: 0.3,
          amplitude: 0.75,
          frequency: 1.25,
          brightness: 1.5,
        });
        return;
    }
  }, [state]);

  useEffect(() => {
    if (state === 'speaking' && volume > 0) {
      setParams((current) => ({
        ...current,
        scale: 0.2 + 0.2 * volume,
      }));
    }
  }, [state, volume]);

  return {
    speed: params.speed,
    scale: params.scale,
    amplitude: params.amplitude,
    frequency: params.frequency,
    brightness: params.brightness,
  };
}
