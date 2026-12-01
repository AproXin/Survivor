import type { SystemVfxId } from './systemVfxEngine';
import { detectLeadingSilenceOffset } from './frameAudioSync';

export type SfxKey =
  | 'lantern'
  | 'sword'
  | 'sleeve'
  | 'hit'
  | 'flip'
  | 'level'
  | 'violation'
  | 'xp'
  | 'opera_xiaoluo'
  | 'magistrate_gavel'
  | 'soul_chain'
  | 'oil_refill'
  | 'ghost_wail'
  | 'jiangshi_stomp'
  | 'paper_fan'
  | 'night_bell';

export const ALL_SFX_KEYS: readonly SfxKey[] = [
  'lantern',
  'sword',
  'sleeve',
  'hit',
  'flip',
  'level',
  'violation',
  'xp',
  'opera_xiaoluo',
  'magistrate_gavel',
  'soul_chain',
  'oil_refill',
  'ghost_wail',
  'jiangshi_stomp',
  'paper_fan',
  'night_bell',
] as const;

export interface ActorSfxCastCue {
  key: SfxKey;
  /** Normalized strike progress (0..1) when the cast/swing visual actually begins */
  triggerFrac: number;
  volume: number;
}

export interface ActorSfxSchedule {
  cast?: ActorSfxCastCue;
  /** Impact cue strictly frame-locked to strike.hitTime */
  hit: {
    key: SfxKey;
    volume: number;
  };
}

export interface StrikeSfxState {
  castSfxTriggered: boolean;
  hitSfxTriggered: boolean;
}

export interface StrikeSfxEvents {
  fireCast: boolean;
  fireHit: boolean;
}

const ACTOR_SFX_MAP: Record<string, SfxKey> = {
  player_mortal: 'lantern',
  player_sheng: 'sword',
  player_dan: 'sleeve',
  wolf: 'hit',
  boar: 'jiangshi_stomp',
  treant: 'hit',
  shanxiao: 'jiangshi_stomp',
  ghost: 'ghost_wail',
  jiangshi: 'jiangshi_stomp',
  wisp_caster: 'ghost_wail',
  elite_ghost: 'ghost_wail',
  elite_jiangshi: 'jiangshi_stomp',
  punisher: 'soul_chain',
  boss_magistrate: 'magistrate_gavel',
  white_stranger: 'paper_fan',
};

const ACTOR_SFX_SCHEDULES: Record<string, ActorSfxSchedule> = {
  player_mortal: {
    cast: { key: 'lantern', triggerFrac: 0.12, volume: 0.74 },
    hit: { key: 'hit', volume: 0.62 },
  },
  player_sheng: {
    cast: { key: 'sword', triggerFrac: 0.09, volume: 0.78 },
    hit: { key: 'hit', volume: 0.68 },
  },
  player_dan: {
    cast: { key: 'sleeve', triggerFrac: 0.06, volume: 0.76 },
    hit: { key: 'opera_xiaoluo', volume: 0.62 },
  },
  wolf: {
    cast: { key: 'sleeve', triggerFrac: 0.1, volume: 0.44 },
    hit: { key: 'hit', volume: 0.76 },
  },
  boar: {
    cast: { key: 'jiangshi_stomp', triggerFrac: 0.12, volume: 0.42 },
    hit: { key: 'jiangshi_stomp', volume: 0.84 },
  },
  treant: {
    cast: { key: 'sleeve', triggerFrac: 0.1, volume: 0.4 },
    hit: { key: 'hit', volume: 0.74 },
  },
  shanxiao: {
    cast: { key: 'jiangshi_stomp', triggerFrac: 0.1, volume: 0.46 },
    hit: { key: 'jiangshi_stomp', volume: 0.86 },
  },
  ghost: {
    cast: { key: 'ghost_wail', triggerFrac: 0.1, volume: 0.74 },
    hit: { key: 'hit', volume: 0.62 },
  },
  jiangshi: {
    cast: { key: 'jiangshi_stomp', triggerFrac: 0.1, volume: 0.45 },
    hit: { key: 'jiangshi_stomp', volume: 0.8 },
  },
  wisp_caster: {
    cast: { key: 'ghost_wail', triggerFrac: 0.1, volume: 0.72 },
    hit: { key: 'hit', volume: 0.6 },
  },
  elite_ghost: {
    cast: { key: 'ghost_wail', triggerFrac: 0.08, volume: 0.78 },
    hit: { key: 'hit', volume: 0.72 },
  },
  elite_jiangshi: {
    cast: { key: 'jiangshi_stomp', triggerFrac: 0.1, volume: 0.48 },
    hit: { key: 'jiangshi_stomp', volume: 0.86 },
  },
  punisher: {
    cast: { key: 'soul_chain', triggerFrac: 0.08, volume: 0.8 },
    hit: { key: 'hit', volume: 0.7 },
  },
  boss_magistrate: {
    cast: { key: 'paper_fan', triggerFrac: 0.08, volume: 0.68 },
    hit: { key: 'magistrate_gavel', volume: 0.86 },
  },
  white_stranger: {
    cast: { key: 'paper_fan', triggerFrac: 0.08, volume: 0.74 },
    hit: { key: 'opera_xiaoluo', volume: 0.56 },
  },
};

const SYSTEM_VFX_SFX_MAP: Record<SystemVfxId, SfxKey> = {
  flip_yang_sheng: 'sword',
  flip_yin_dan: 'opera_xiaoluo',
  realm_shift: 'flip',
  lantern_refill: 'oil_refill',
  taboo_warning: 'violation',
  levelup_pickup: 'level',
};

export function getActorSfxKey(actorKey: string): SfxKey {
  return ACTOR_SFX_MAP[actorKey] ?? 'hit';
}

export function getActorSfxSchedule(actorKey: string): ActorSfxSchedule {
  return (
    ACTOR_SFX_SCHEDULES[actorKey] ?? {
      cast: { key: getActorSfxKey(actorKey), triggerFrac: 0.08, volume: 0.72 },
      hit: { key: 'hit', volume: 0.68 },
    }
  );
}

export function getSystemVfxSfxKey(systemId: SystemVfxId): SfxKey {
  return SYSTEM_VFX_SFX_MAP[systemId] ?? 'flip';
}

export function getSfxUrl(key: SfxKey): string {
  return `/assets/audio/sfx/sfx_${key}.wav`;
}

/**
 * Gently adapts audio playback rate to slow-motion timeScale without muddying pitch.
 */
export function computeSfxPlaybackRate(timeScale: number): number {
  if (!Number.isFinite(timeScale) || timeScale >= 0.99) return 1.0;
  if (timeScale <= 0.3) return 0.68;
  if (timeScale <= 0.6) return 0.82;
  return Math.max(0.68, Math.min(1.0, 0.56 + timeScale * 0.44));
}

/**
 * Pure frame-locked evaluator for dual-phase attack SFX sync (cast cue + impact cue at hitTime).
 */
export function evaluateStrikeSfxEvents(
  state: StrikeSfxState,
  schedule: ActorSfxSchedule,
  elapsed: number,
  duration: number,
  hitTime: number,
): StrikeSfxEvents {
  const safeDur = Math.max(0.01, duration);
  const castTime = schedule.cast ? safeDur * schedule.cast.triggerFrac : Number.POSITIVE_INFINITY;
  const fireCast = Boolean(schedule.cast && !state.castSfxTriggered && elapsed >= castTime);
  const fireHit = !state.hitSfxTriggered && elapsed >= hitTime;
  return { fireCast, fireHit };
}

// --- Zero-Latency Web Audio API Buffer Engine (with HTMLAudio fallback) ---

export interface SfxPlaybackHandle {
  key: SfxKey;
  scheduledAtCtxTime: number;
  cancel: () => void;
}

let sharedAudioCtx: AudioContext | null = null;
const decodedBuffers = new Map<SfxKey, AudioBuffer>();
const bufferTrimOffsets = new Map<SfxKey, number>();
const pendingDecodes = new Map<SfxKey, Promise<AudioBuffer | null>>();
const htmlAudioCache = new Map<SfxKey, HTMLAudioElement>();
const activeScheduledHandles = new Set<SfxPlaybackHandle>();

function getAudioContext(): AudioContext | null {
  if (typeof window === 'undefined') return null;
  const AudioCtxCtor =
    window.AudioContext ??
    (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioCtxCtor) return null;
  if (!sharedAudioCtx) {
    try {
      sharedAudioCtx = new AudioCtxCtor();
    } catch {
      return null;
    }
  }
  if (sharedAudioCtx.state === 'suspended') {
    sharedAudioCtx.resume().catch(() => {
      // Ignore autoplay policy rejection until user gesture
    });
  }
  return sharedAudioCtx;
}

/**
 * Returns the browser Web Audio hardware pipeline latency (baseLatency + outputLatency)
 * in seconds, safely clamped to [0, 0.06] so lookahead scheduling compensates accurately.
 */
export function getAudioOutputLatencySec(): number {
  const ctx = sharedAudioCtx;
  if (!ctx) return 0;
  const base = typeof ctx.baseLatency === 'number' && Number.isFinite(ctx.baseLatency) ? ctx.baseLatency : 0;
  const out =
    typeof (ctx as AudioContext & { outputLatency?: number }).outputLatency === 'number' &&
    Number.isFinite((ctx as AudioContext & { outputLatency?: number }).outputLatency)
      ? ((ctx as AudioContext & { outputLatency?: number }).outputLatency ?? 0)
      : 0;
  return Math.max(0, Math.min(0.06, base + out));
}

async function decodeSfxKey(key: SfxKey): Promise<AudioBuffer | null> {
  const existing = decodedBuffers.get(key);
  if (existing) return existing;
  const inflight = pendingDecodes.get(key);
  if (inflight) return inflight;

  const ctx = getAudioContext();
  if (!ctx || typeof fetch === 'undefined') return null;

  const task = (async (): Promise<AudioBuffer | null> => {
    try {
      const resp = await fetch(getSfxUrl(key));
      if (!resp.ok) return null;
      const arrBuf = await resp.arrayBuffer();
      const decoded = await ctx.decodeAudioData(arrBuf.slice(0));
      decodedBuffers.set(key, decoded);
      if (decoded.numberOfChannels > 0) {
        const ch0 = decoded.getChannelData(0);
        bufferTrimOffsets.set(key, detectLeadingSilenceOffset(ch0, decoded.sampleRate));
      } else {
        bufferTrimOffsets.set(key, 0);
      }
      return decoded;
    } catch {
      return null;
    } finally {
      pendingDecodes.delete(key);
    }
  })();

  pendingDecodes.set(key, task);
  return task;
}

/**
 * Preloads and decodes WAV buffers into Web Audio memory for <5ms frame-locked playback.
 * Safe no-op in Node / headless test environments.
 */
export function preloadSfxBuffers(keys: readonly SfxKey[] = ALL_SFX_KEYS): void {
  if (typeof window === 'undefined') return;
  const ctx = getAudioContext();
  if (!ctx) return;
  for (const key of keys) {
    if (!decodedBuffers.has(key) && !pendingDecodes.has(key)) {
      void decodeSfxKey(key);
    }
  }
}

/**
 * Cancels pending hardware-scheduled audio cues cleanly (e.g. on actor switch, speed change, or mute).
 */
export function cancelScheduledSfx(handles?: readonly SfxPlaybackHandle[]): void {
  if (handles) {
    for (const h of handles) {
      h.cancel();
    }
    return;
  }
  for (const h of Array.from(activeScheduledHandles)) {
    h.cancel();
  }
}

/**
 * Hardware-clock lookahead WAV scheduler powered by Web Audio API (`AudioContext.currentTime`).
 * Starts playback at `ctx.currentTime + delaySec` directly at the trimmed acoustic transient offset,
 * eliminating rAF polling jitter and audio pipeline startup delay.
 */
export function scheduleSfxPreview(
  key: SfxKey,
  delaySec = 0,
  volume = 0.72,
  playbackRate = 1.0,
): SfxPlaybackHandle | null {
  if (typeof window === 'undefined') return null;
  const safeDelay = Math.max(0, Number.isFinite(delaySec) ? delaySec : 0);
  const safeVol = Math.max(0, Math.min(1, volume));
  const safeRate = Math.max(0.5, Math.min(2.0, playbackRate));

  const ctx = getAudioContext();
  if (ctx) {
    const buf = decodedBuffers.get(key);
    if (buf) {
      try {
        const src = ctx.createBufferSource();
        src.buffer = buf;
        src.playbackRate.value = safeRate;
        const gain = ctx.createGain();
        gain.gain.value = safeVol;
        src.connect(gain);
        gain.connect(ctx.destination);

        const trimOffset = bufferTrimOffsets.get(key) ?? 0;
        const startAt = ctx.currentTime + safeDelay;
        let stopped = false;

        const handle: SfxPlaybackHandle = {
          key,
          scheduledAtCtxTime: startAt,
          cancel: () => {
            if (stopped) return;
            stopped = true;
            activeScheduledHandles.delete(handle);
            try {
              src.stop();
            } catch {
              // Already stopped or not started
            }
            try {
              src.disconnect();
              gain.disconnect();
            } catch {
              // Ignore disconnect error
            }
          },
        };

        src.onended = () => {
          stopped = true;
          activeScheduledHandles.delete(handle);
          try {
            src.disconnect();
            gain.disconnect();
          } catch {
            // Ignore cleanup error
          }
        };

        activeScheduledHandles.add(handle);
        src.start(startAt, Math.min(trimOffset, Math.max(0, buf.duration - 0.01)));
        return handle;
      } catch {
        // Fall through to HTMLAudio fallback
      }
    } else {
      void decodeSfxKey(key);
    }
  }

  // Fallback when buffer is still decoding (only fire if due immediately or via cancelable timer)
  if (typeof Audio === 'undefined') return null;
  let timerId: number | null = null;
  let cancelled = false;
  const playHtml = () => {
    if (cancelled) return;
    try {
      let base = htmlAudioCache.get(key);
      if (!base) {
        base = new Audio(getSfxUrl(key));
        base.preload = 'auto';
        htmlAudioCache.set(key, base);
      }
      const inst = base.cloneNode(true) as HTMLAudioElement;
      inst.volume = safeVol;
      inst.playbackRate = safeRate;
      const promise = inst.play();
      if (promise && typeof promise.catch === 'function') {
        promise.catch(() => {
          // Ignore browser autoplay policy rejection before user interaction
        });
      }
    } catch {
      // Ignore audio device absence in headless CI/browser environments
    }
  };

  const handle: SfxPlaybackHandle = {
    key,
    scheduledAtCtxTime: 0,
    cancel: () => {
      cancelled = true;
      activeScheduledHandles.delete(handle);
      if (timerId !== null) {
        window.clearTimeout(timerId);
        timerId = null;
      }
    },
  };
  activeScheduledHandles.add(handle);
  if (safeDelay <= 0.004) {
    playHtml();
    activeScheduledHandles.delete(handle);
  } else {
    timerId = window.setTimeout(() => {
      timerId = null;
      activeScheduledHandles.delete(handle);
      playHtml();
    }, Math.round(safeDelay * 1000));
  }
  return handle;
}

/**
 * Sample-accurate browser WAV player powered by Web Audio API AudioBufferSourceNode (<5ms jitter).
 * Automatically falls back to HTMLAudioElement if a buffer is still decoding, and gracefully
 * no-ops in headless / autoplay-blocked environments.
 */
export function playSfxPreview(key: SfxKey, volume = 0.72, playbackRate = 1.0): void {
  scheduleSfxPreview(key, 0, volume, playbackRate);
}
