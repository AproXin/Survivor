import type { AsepriteFrameEntry, AsepriteSheetDoc } from '../types/assets';

export type AttackAnimationPhase = 'anticipation' | 'strike' | 'recovery';

export interface AttackInterpolationProfile {
  /** Cross-frame interpolation window (0..0.85) for anticipation/windup frames */
  anticipationBlendWindow: number;
  /** Tight dynamic blend window (0..0.35) for impact/strike frames to preserve crisp silhouettes while keeping multi-frame flow */
  strikeBlendWindow: number;
  /** Generous cross-frame blend window (0..0.85) for recovery/follow-through frames */
  recoveryBlendWindow: number;
  /** Smooth idle/move -> attack[0] entry bridge duration (seconds) */
  entryBridgeSec: number;
  /** Smooth attack[last] -> idle/move exit bridge fraction over final recovery frame */
  exitBridgeFrac: number;
  /** Reconstructed stage-space hand/weapon emission origin offset from grounded foot pivot */
  handOriginOffset: { x: number; y: number };
}

export interface AttackFrameSlice {
  /** 0-based index within the attack sequence */
  localIndex: number;
  /** Index inside sheet.frames[] */
  sheetFrameIndex: number;
  /** Original Aseprite frame duration in ms */
  rawDurationMs: number;
  /** Normalized start timestamp in seconds within [0, totalDurationSec] */
  startSec: number;
  /** Normalized end timestamp in seconds within [0, totalDurationSec] */
  endSec: number;
  /** Semantic animation phase used for anticipation / strike / recovery interpolation control */
  phase: AttackAnimationPhase;
}

export interface AttackFrameTimeline {
  actorKey: string;
  direction: string;
  totalDurationSec: number;
  rawTotalMs: number;
  frames: AttackFrameSlice[];
  /** Cast audio trigger timestamp (seconds), frame-aligned */
  castTimestampSec: number | null;
  castFrameIndex: number | null;
  /** Hit impact visual + audio timestamp (seconds) */
  hitTimestampSec: number;
  hitFrameIndex: number;
  /** Signed delta (ms) from the hit frame's start boundary to hitTimestampSec */
  hitFrameDeltaMs: number;
  /** Per-archetype anticipation / strike / recovery interpolation profile */
  interpolationProfile: AttackInterpolationProfile;
  /** Reconstructed grounded starting origin from sheet.meta.attack_origin[dir] if present */
  reconstructedOrigin: {
    pivotX: number;
    pivotY: number;
    entryDriftX: number;
    entryDriftY: number;
  } | null;
}

export interface TimelineSampleOptions {
  /** Enable phase-aware anticipation/strike/recovery interpolation & entry/exit bridging (default true) */
  phaseInterpolation?: boolean;
  /** Dynamic FPS-driven interpolation smoothness multiplier (1.0 at >=60fps, up to 1.28 under low FPS) */
  interpBoost?: number;
  /** Whether the actor is currently moving during the attack (binds entry/exit bridges to live stride & damps anchor shear) */
  isMoving?: boolean;
  /** Optional profile override for custom tuning */
  profileOverride?: Partial<AttackInterpolationProfile>;
}

export interface TimelineFrameSample {
  localIndex: number;
  sheetFrameIndex: number;
  nextLocalIndex: number;
  nextSheetFrameIndex: number;
  /** Semantic phase of the sampled frame */
  phase: AttackAnimationPhase;
  /** Eased cross-frame interpolation alpha (0..1) controlled by phase profile */
  blendAlpha: number;
  /** Smooth entry bridge alpha (0..1): weight of idle/move frame blending into attack[0] */
  idleEntryBlend: number;
  /** Smooth exit bridge alpha (0..1): weight of idle/move frame blending out of attack[last] */
  idleExitBlend: number;
  /** Effective phase blend window used for this sample */
  activeBlendWindow: number;
  frameStartSec: number;
  frameEndSec: number;
  frameProgress: number;
}

export interface UnifiedSpriteLayerDraw {
  frame: AsepriteFrameEntry;
  /** Draw-space top-left X relative to world anchor (strict 1:1 scale, zero stretch) */
  dx: number;
  /** Draw-space top-left Y relative to world anchor (strict 1:1 scale, zero stretch) */
  dy: number;
  alpha: number;
  pivotX: number;
  pivotY: number;
}

export interface UnifiedAttackPlacement {
  /** Strict uniform 1:1 scale lock — eliminates moving-attack stretch & squash */
  scaleX: 1;
  scaleY: 1;
  layers: UnifiedSpriteLayerDraw[];
  /** Unified interpolated pivot coordinate in sprite pixels */
  unifiedPivotX: number;
  unifiedPivotY: number;
  /** Residual pivot delta between blended frames (px) */
  anchorDeltaPx: number;
}

export interface AdaptiveSpeedState {
  currentFps: number;
  /** Dynamic playback speed multiplier (1.0 at >=55fps; gently compensates under low FPS to prevent pose skipping) */
  speedMultiplier: number;
  /** Interpolation window boost multiplier (1.0 at >=55fps; expands smoothly up to 1.28 under low FPS) */
  interpBoost: number;
  tier: 'high_refresh' | 'optimal' | 'adaptive_smooth' | 'low_fps_guard';
}

export interface AudioLookaheadResult {
  shouldSchedule: boolean;
  /** Exact AudioContext delay in seconds (>= 0) to pass to source.start(ctx.currentTime + delaySec) */
  delaySec: number;
  /** Predicted sync error in ms (0 when scheduled inside hardware lookahead window) */
  syncErrorMs: number;
}

/** Default Web Audio lookahead window (85ms ≈ 5 rAF frames at 60Hz) */
export const DEFAULT_AUDIO_LOOKAHEAD_SEC = 0.085;

function clamp01(v: number): number {
  return Math.max(0, Math.min(1, v));
}

function smoothstep01(t: number): number {
  const c = clamp01(t);
  return c * c * (3 - 2 * c);
}

function easeOutCubic01(t: number): number {
  const c = clamp01(t);
  const inv = 1 - c;
  return 1 - inv * inv * inv;
}

function easeInOutQuad01(t: number): number {
  const c = clamp01(t);
  return c < 0.5 ? 2 * c * c : 1 - Math.pow(-2 * c + 2, 2) / 2;
}

/**
 * Complete 15-character anticipation / strike / recovery interpolation & reconstructed attack-origin
 * registry. Every hero, enemy, elite, NPC, and boss has explicitly tuned phase windows and
 * zero-drift hand/weapon origin anchors.
 */
export const ATTACK_INTERPOLATION_PROFILES: Record<string, AttackInterpolationProfile> = {
  player_mortal: {
    anticipationBlendWindow: 0.48,
    strikeBlendWindow: 0.16,
    recoveryBlendWindow: 0.54,
    entryBridgeSec: 0.046,
    exitBridgeFrac: 0.34,
    handOriginOffset: { x: 26, y: -28 },
  },
  player_sheng: {
    anticipationBlendWindow: 0.56,
    strikeBlendWindow: 0.14,
    recoveryBlendWindow: 0.62,
    entryBridgeSec: 0.05,
    exitBridgeFrac: 0.38,
    handOriginOffset: { x: 22, y: -24 },
  },
  player_dan: {
    anticipationBlendWindow: 0.62,
    strikeBlendWindow: 0.18,
    recoveryBlendWindow: 0.66,
    entryBridgeSec: 0.056,
    exitBridgeFrac: 0.42,
    handOriginOffset: { x: 26, y: -28 },
  },
  wolf: {
    anticipationBlendWindow: 0.44,
    strikeBlendWindow: 0.12,
    recoveryBlendWindow: 0.5,
    entryBridgeSec: 0.04,
    exitBridgeFrac: 0.3,
    handOriginOffset: { x: 22, y: -16 },
  },
  boar: {
    anticipationBlendWindow: 0.48,
    strikeBlendWindow: 0.12,
    recoveryBlendWindow: 0.52,
    entryBridgeSec: 0.044,
    exitBridgeFrac: 0.32,
    handOriginOffset: { x: 24, y: -18 },
  },
  treant: {
    anticipationBlendWindow: 0.52,
    strikeBlendWindow: 0.16,
    recoveryBlendWindow: 0.58,
    entryBridgeSec: 0.05,
    exitBridgeFrac: 0.36,
    handOriginOffset: { x: 20, y: -24 },
  },
  shanxiao: {
    anticipationBlendWindow: 0.5,
    strikeBlendWindow: 0.14,
    recoveryBlendWindow: 0.56,
    entryBridgeSec: 0.048,
    exitBridgeFrac: 0.34,
    handOriginOffset: { x: 24, y: -32 },
  },
  ghost: {
    anticipationBlendWindow: 0.58,
    strikeBlendWindow: 0.2,
    recoveryBlendWindow: 0.62,
    entryBridgeSec: 0.054,
    exitBridgeFrac: 0.38,
    handOriginOffset: { x: 20, y: -26 },
  },
  jiangshi: {
    anticipationBlendWindow: 0.4,
    strikeBlendWindow: 0.12,
    recoveryBlendWindow: 0.48,
    entryBridgeSec: 0.038,
    exitBridgeFrac: 0.28,
    handOriginOffset: { x: 20, y: -24 },
  },
  wisp_caster: {
    anticipationBlendWindow: 0.56,
    strikeBlendWindow: 0.18,
    recoveryBlendWindow: 0.6,
    entryBridgeSec: 0.052,
    exitBridgeFrac: 0.36,
    handOriginOffset: { x: 22, y: -28 },
  },
  elite_ghost: {
    anticipationBlendWindow: 0.56,
    strikeBlendWindow: 0.18,
    recoveryBlendWindow: 0.6,
    entryBridgeSec: 0.052,
    exitBridgeFrac: 0.36,
    handOriginOffset: { x: 24, y: -28 },
  },
  elite_jiangshi: {
    anticipationBlendWindow: 0.44,
    strikeBlendWindow: 0.14,
    recoveryBlendWindow: 0.52,
    entryBridgeSec: 0.042,
    exitBridgeFrac: 0.32,
    handOriginOffset: { x: 24, y: -26 },
  },
  punisher: {
    anticipationBlendWindow: 0.52,
    strikeBlendWindow: 0.14,
    recoveryBlendWindow: 0.58,
    entryBridgeSec: 0.046,
    exitBridgeFrac: 0.34,
    handOriginOffset: { x: 24, y: -26 },
  },
  white_stranger: {
    anticipationBlendWindow: 0.6,
    strikeBlendWindow: 0.18,
    recoveryBlendWindow: 0.64,
    entryBridgeSec: 0.054,
    exitBridgeFrac: 0.4,
    handOriginOffset: { x: 24, y: -26 },
  },
  boss_magistrate: {
    anticipationBlendWindow: 0.58,
    strikeBlendWindow: 0.16,
    recoveryBlendWindow: 0.64,
    entryBridgeSec: 0.054,
    exitBridgeFrac: 0.38,
    handOriginOffset: { x: 28, y: -36 },
  },
};

const DEFAULT_INTERPOLATION_PROFILE: AttackInterpolationProfile = {
  anticipationBlendWindow: 0.46,
  strikeBlendWindow: 0.14,
  recoveryBlendWindow: 0.52,
  entryBridgeSec: 0.044,
  exitBridgeFrac: 0.32,
  handOriginOffset: { x: 22, y: -24 },
};

/**
 * Returns tailored anticipation / strike / recovery interpolation curves & origin anchor for any actor.
 */
export function getAttackInterpolationProfile(actorKey: string): AttackInterpolationProfile {
  return ATTACK_INTERPOLATION_PROFILES[actorKey] ?? DEFAULT_INTERPOLATION_PROFILE;
}

/**
 * Classifies each frame index within an attack sequence into semantic phases
 * (`anticipation` / `strike` / `recovery`) anchored to `hitFrameIndex`.
 */
export function classifyAttackFramePhase(
  localIndex: number,
  totalFrames: number,
  hitFrameIndex: number,
): AttackAnimationPhase {
  if (totalFrames <= 1) return 'strike';
  if (localIndex < hitFrameIndex) return 'anticipation';
  // 6-frame hero sequences (e.g. 武生 / 青衣旦) hold peak strike across 2 active frames (hitFrame & hitFrame+1)
  const strikeEndIndex =
    totalFrames >= 6 && hitFrameIndex + 2 < totalFrames ? hitFrameIndex + 1 : hitFrameIndex;
  if (localIndex <= strikeEndIndex) return 'strike';
  return 'recovery';
}

/**
 * Updates smoothed real-time FPS using an exponential moving average while ignoring
 * background tab switches and sub-millisecond timer jitter.
 */
export function updateSmoothedFps(
  prevFps: number,
  rawDtSec: number,
  smoothingAlpha = 0.14,
): number {
  const safePrev = Number.isFinite(prevFps) && prevFps > 0 ? Math.max(15, Math.min(240, prevFps)) : 60;
  if (!Number.isFinite(rawDtSec) || rawDtSec <= 0.002 || rawDtSec > 0.25) {
    return safePrev;
  }
  const instFps = Math.max(15, Math.min(240, 1 / rawDtSec));
  const alpha = Math.max(0.02, Math.min(0.6, smoothingAlpha));
  return safePrev + (instFps - safePrev) * alpha;
}

/**
 * Computes dynamic FPS-adaptive playback speed and interpolation smoothness boost:
 * - >= 55 FPS (60Hz / 120Hz / 144Hz): speedMultiplier locked at 1.00× for exact authored cadence.
 * - 35..55 FPS: smoothly moderates speed down to 0.92× and boosts anticipation/recovery blend up to 1.18×
 *   so windup and follow-through frames remain silky rather than clipped.
 * - < 35 FPS: gentle floor down to 0.85× with 1.28× interpolation boost so key poses never get skipped.
 */
export function computeAdaptiveSpeedState(
  currentFps: number,
  targetFps = 60,
): AdaptiveSpeedState {
  const safeFps = Number.isFinite(currentFps) && currentFps > 0 ? Math.max(15, Math.min(240, currentFps)) : targetFps;
  const safeTarget = Math.max(30, Math.min(144, Number.isFinite(targetFps) ? targetFps : 60));
  const optimalFloor = safeTarget * (55 / 60);

  if (safeFps >= optimalFloor) {
    return {
      currentFps: safeFps,
      speedMultiplier: 1,
      interpBoost: 1,
      tier: safeFps >= safeTarget * 1.55 ? 'high_refresh' : 'optimal',
    };
  }

  const midFloor = safeTarget * (35 / 60);
  if (safeFps >= midFloor) {
    const t = clamp01((safeFps - midFloor) / Math.max(1, optimalFloor - midFloor));
    const smooth = smoothstep01(t);
    return {
      currentFps: safeFps,
      speedMultiplier: Number((0.92 + 0.08 * smooth).toFixed(4)),
      interpBoost: Number((1.18 - 0.18 * smooth).toFixed(4)),
      tier: 'adaptive_smooth',
    };
  }

  const lowT = clamp01((safeFps - 18) / Math.max(1, midFloor - 18));
  const smoothLow = smoothstep01(lowT);
  return {
    currentFps: safeFps,
    speedMultiplier: Number((0.85 + 0.07 * smoothLow).toFixed(4)),
    interpBoost: Number((1.28 - 0.1 * smoothLow).toFixed(4)),
    tier: 'low_fps_guard',
  };
}

/**
 * Resolves the frame index list for `attack_<dir>` (falling back safely to `attack_e` / `attack`).
 */
export function resolveAttackTagIndices(
  sheet: AsepriteSheetDoc | undefined,
  dir: string,
): number[] {
  if (!sheet?.frames?.length) return [];
  const tags = sheet.meta?.frameTags ?? [];
  const found =
    tags.find((t) => t.name === `attack_${dir}`) ??
    tags.find((t) => t.name === 'attack_e') ??
    tags.find((t) => t.name === 'attack') ??
    tags.find((t) => t.name.startsWith('attack_')) ??
    tags.find((t) => t.name.startsWith('idle_')) ??
    tags[0];

  if (!found) return [0];
  if (Array.isArray(found.frames) && found.frames.length > 0) {
    return found.frames.filter((i) => i >= 0 && i < sheet.frames.length);
  }
  const indices: number[] = [];
  for (let i = found.from; i <= found.to; i += 1) {
    if (i >= 0 && i < sheet.frames.length) indices.push(i);
  }
  return indices.length > 0 ? indices : [0];
}

/**
 * Builds a single authoritative frame-timestamp timeline for an attack sequence by normalizing
 * the actor's real Aseprite per-frame durations onto `totalDurationSec`, classifying every frame's
 * phase (`anticipation` / `strike` / `recovery`), attaching reconstructed starting origin coords,
 * and aligning cast & impact audio cues directly against the frame timestamp boundaries.
 */
export function buildAttackFrameTimeline(
  actorKey: string,
  sheet: AsepriteSheetDoc | undefined,
  direction: string,
  totalDurationSec: number,
  castTriggerFrac: number | null,
  hitTimeSec: number,
): AttackFrameTimeline {
  const safeDuration = Math.max(0.05, Number.isFinite(totalDurationSec) ? totalDurationSec : 0.6);
  const clampedHitTime = Math.max(0, Math.min(safeDuration, hitTimeSec));
  const indices = resolveAttackTagIndices(sheet, direction);
  const interpolationProfile = getAttackInterpolationProfile(actorKey);
  const rawOrigin = sheet?.meta?.attack_origin?.[direction] ?? sheet?.meta?.attack_origin?.e;
  const reconstructedOrigin = rawOrigin
    ? {
        pivotX: rawOrigin.pivot_x,
        pivotY: rawOrigin.pivot_y,
        entryDriftX: rawOrigin.entry_drift_x,
        entryDriftY: rawOrigin.entry_drift_y,
      }
    : null;

  if (indices.length === 0) {
    const castTs =
      castTriggerFrac !== null && Number.isFinite(castTriggerFrac)
        ? Math.max(0, Math.min(safeDuration, safeDuration * castTriggerFrac))
        : null;
    return {
      actorKey,
      direction,
      totalDurationSec: safeDuration,
      rawTotalMs: safeDuration * 1000,
      frames: [
        {
          localIndex: 0,
          sheetFrameIndex: 0,
          rawDurationMs: safeDuration * 1000,
          startSec: 0,
          endSec: safeDuration,
          phase: 'strike',
        },
      ],
      castTimestampSec: castTs,
      castFrameIndex: castTs !== null ? 0 : null,
      hitTimestampSec: clampedHitTime,
      hitFrameIndex: 0,
      hitFrameDeltaMs: Math.round(clampedHitTime * 1000),
      interpolationProfile,
      reconstructedOrigin,
    };
  }

  const rawDurs = indices.map((sheetIdx) => {
    const d = sheet?.frames[sheetIdx]?.duration;
    return typeof d === 'number' && Number.isFinite(d) && d > 0 ? d : 80;
  });
  const rawTotalMs = rawDurs.reduce((acc, d) => acc + d, 0);
  const scale = safeDuration / Math.max(0.001, rawTotalMs / 1000);

  const rawSlices: Omit<AttackFrameSlice, 'phase'>[] = [];
  let cursor = 0;
  for (let i = 0; i < indices.length; i += 1) {
    const startSec = cursor;
    const isLast = i === indices.length - 1;
    const endSec = isLast ? safeDuration : cursor + (rawDurs[i] / 1000) * scale;
    rawSlices.push({
      localIndex: i,
      sheetFrameIndex: indices[i],
      rawDurationMs: rawDurs[i],
      startSec,
      endSec,
    });
    cursor = endSec;
  }

  // Locate exact frame active at hitTimestampSec (snap within 1.5ms epsilon to avoid floating-point boundary jitter)
  let hitFrameIndex = rawSlices.length - 1;
  for (let i = 0; i < rawSlices.length; i += 1) {
    if (clampedHitTime < rawSlices[i].endSec - 0.0015 || i === rawSlices.length - 1) {
      hitFrameIndex = i;
      break;
    }
  }
  const hitSlice = rawSlices[hitFrameIndex];
  const hitFrameDeltaMs = Math.round((clampedHitTime - hitSlice.startSec) * 1000);

  const frames: AttackFrameSlice[] = rawSlices.map((sl) => ({
    ...sl,
    phase: classifyAttackFramePhase(sl.localIndex, rawSlices.length, hitFrameIndex),
  }));

  // Align cast audio cue cleanly to the target frame boundary (within +-35ms snap) or exact timestamp
  let castTimestampSec: number | null = null;
  let castFrameIndex: number | null = null;
  if (castTriggerFrac !== null && Number.isFinite(castTriggerFrac)) {
    const desiredCastSec = Math.max(0, Math.min(clampedHitTime, safeDuration * castTriggerFrac));
    let bestBoundary = desiredCastSec;
    let bestIdx = 0;
    let bestDist = Number.POSITIVE_INFINITY;
    for (let i = 0; i < frames.length; i += 1) {
      const dist = Math.abs(frames[i].startSec - desiredCastSec);
      if (dist < bestDist && frames[i].startSec <= clampedHitTime) {
        bestDist = dist;
        bestBoundary = frames[i].startSec;
        bestIdx = i;
      }
    }
    if (bestDist <= 0.035) {
      castTimestampSec = bestBoundary;
      castFrameIndex = bestIdx;
    } else {
      castTimestampSec = desiredCastSec;
      castFrameIndex = 0;
      for (let i = 0; i < frames.length; i += 1) {
        if (desiredCastSec < frames[i].endSec || i === frames.length - 1) {
          castFrameIndex = i;
          break;
        }
      }
    }
  }

  return {
    actorKey,
    direction,
    totalDurationSec: safeDuration,
    rawTotalMs,
    frames,
    castTimestampSec,
    castFrameIndex,
    hitTimestampSec: clampedHitTime,
    hitFrameIndex,
    hitFrameDeltaMs,
    interpolationProfile,
    reconstructedOrigin,
  };
}

/**
 * Samples the exact attack sprite frame at `elapsedSec` using normalized Aseprite frame
 * timestamps and dynamic 3-phase interpolation control:
 * - Anticipation frames: smoothstep eased blending + idle/move -> attack[0] entry bridge
 * - Strike frames: sharp impact hold + dynamic eased bridge into follow-through strike frame
 * - Recovery frames: generous ease-out follow-through + smooth attack[last] -> idle/move exit bridge
 */
export function sampleAttackTimelineFrame(
  timeline: AttackFrameTimeline,
  elapsedSec: number,
  options?: TimelineSampleOptions,
): TimelineFrameSample {
  const frames = timeline.frames;
  if (frames.length === 0) {
    return {
      localIndex: 0,
      sheetFrameIndex: 0,
      nextLocalIndex: 0,
      nextSheetFrameIndex: 0,
      phase: 'strike',
      blendAlpha: 0,
      idleEntryBlend: 0,
      idleExitBlend: 0,
      activeBlendWindow: 0,
      frameStartSec: 0,
      frameEndSec: timeline.totalDurationSec,
      frameProgress: 0,
    };
  }

  const t = Math.max(0, Math.min(timeline.totalDurationSec, elapsedSec));
  let idx = frames.length - 1;
  for (let i = 0; i < frames.length; i += 1) {
    if (t < frames[i].endSec || i === frames.length - 1) {
      idx = i;
      break;
    }
  }

  const cur = frames[idx];
  const nextIdx = Math.min(frames.length - 1, idx + 1);
  const next = frames[nextIdx];
  const span = Math.max(0.0001, cur.endSec - cur.startSec);
  const frameProgress = clamp01((t - cur.startSec) / span);

  const phaseInterpolation = options?.phaseInterpolation ?? true;
  if (!phaseInterpolation) {
    return {
      localIndex: idx,
      sheetFrameIndex: cur.sheetFrameIndex,
      nextLocalIndex: nextIdx,
      nextSheetFrameIndex: next.sheetFrameIndex,
      phase: cur.phase,
      blendAlpha: 0,
      idleEntryBlend: 0,
      idleExitBlend: 0,
      activeBlendWindow: 0,
      frameStartSec: cur.startSec,
      frameEndSec: cur.endSec,
      frameProgress,
    };
  }

  const baseProfile = timeline.interpolationProfile ?? getAttackInterpolationProfile(timeline.actorKey);
  const profile: AttackInterpolationProfile = options?.profileOverride
    ? { ...baseProfile, ...options.profileOverride }
    : baseProfile;
  const boost = Math.max(0.5, Math.min(1.5, options?.interpBoost ?? 1));
  const isMoving = Boolean(options?.isMoving);

  // Select dynamic phase-specific interpolation window
  // Strike-to-strike transitions (e.g. F2 -> F3 on 6-frame heroes) get slightly smoother flow than strike -> recovery
  const isStrikeToStrike = cur.phase === 'strike' && next.phase === 'strike' && nextIdx !== idx;
  const rawWindow =
    cur.phase === 'anticipation'
      ? profile.anticipationBlendWindow * boost
      : cur.phase === 'recovery'
        ? profile.recoveryBlendWindow * boost
        : profile.strikeBlendWindow * (isStrikeToStrike ? 1.25 : 1.0) * Math.min(1.15, boost);
  const maxWindow = cur.phase === 'strike' ? 0.34 : 0.78;
  const activeBlendWindow = Math.max(0.05, Math.min(maxWindow, rawWindow));

  let blendAlpha = 0;
  if (nextIdx !== idx && activeBlendWindow > 0) {
    const startThreshold = 1 - activeBlendWindow;
    if (frameProgress > startThreshold) {
      const rawU = clamp01((frameProgress - startThreshold) / activeBlendWindow);
      blendAlpha =
        cur.phase === 'recovery'
          ? easeOutCubic01(rawU)
          : cur.phase === 'anticipation'
            ? smoothstep01(rawU)
            : easeInOutQuad01(rawU);
    }
  }

  // Smooth idle/move -> attack[0] entry bridge (snappier by 15% during moving attacks to keep locomotion crisp)
  let idleEntryBlend = 0;
  const entryScale = isMoving ? 0.85 : 1.0;
  const entryWindowSec = Math.min(profile.entryBridgeSec * entryScale * boost, span * 0.65);
  if (idx === 0 && entryWindowSec > 0.004 && t < entryWindowSec) {
    idleEntryBlend = 1 - easeOutCubic01(t / entryWindowSec);
  }

  // Smooth attack[last] -> idle/move exit bridge during the closing fraction of the last recovery frame
  let idleExitBlend = 0;
  const exitFrac = Math.min(0.65, profile.exitBridgeFrac * boost);
  if (idx === frames.length - 1 && exitFrac > 0.02 && frameProgress > 1 - exitFrac) {
    const exitU = clamp01((frameProgress - (1 - exitFrac)) / exitFrac);
    idleExitBlend = smoothstep01(exitU);
  }

  return {
    localIndex: idx,
    sheetFrameIndex: cur.sheetFrameIndex,
    nextLocalIndex: nextIdx,
    nextSheetFrameIndex: next.sheetFrameIndex,
    phase: cur.phase,
    blendAlpha,
    idleEntryBlend,
    idleExitBlend,
    activeBlendWindow,
    frameStartSec: cur.startSec,
    frameEndSec: cur.endSec,
    frameProgress,
  };
}

/**
 * Pure zero-drift sprite placement solver for attack frames & state bridges:
 * - Strictly enforces uniform 1:1 scale (`scaleX: 1, scaleY: 1`) so sprites NEVER stretch or compress.
 * - Uses reconstructed grounded per-frame `(pivot_x, pivot_y)` anchors so overlapping cross-faded
 *   frames register their boots/pelvis spine pixel-for-pixel during both stationary & moving attacks.
 * - Under moving attacks (`isMoving === true`), gently stabilizes tiny residual pivot micro-deltas
 *   so locomotion never creates ghosting shear or anchor slip.
 */
export function computeUnifiedAttackFramePlacement(
  sample: TimelineFrameSample,
  primaryFrame: AsepriteFrameEntry,
  secondaryFrame: AsepriteFrameEntry | undefined,
  bridgeFrame: AsepriteFrameEntry | undefined,
  drawScale: number,
  fallbackPivotX: number,
  fallbackPivotY: number,
  baseAlpha = 1,
  isMoving = false,
): UnifiedAttackPlacement {
  const p1x = primaryFrame.pivot_x !== undefined ? primaryFrame.pivot_x : fallbackPivotX;
  const p1y = primaryFrame.pivot_y !== undefined ? primaryFrame.pivot_y : fallbackPivotY;
  const alpha = clamp01(baseAlpha);

  const makeLayer = (fr: AsepriteFrameEntry, op: number, px: number, py: number): UnifiedSpriteLayerDraw => ({
    frame: fr,
    dx: -px * drawScale,
    dy: -py * drawScale,
    alpha: clamp01(op),
    pivotX: px,
    pivotY: py,
  });

  // 1) Opening windup entry bridge: idle/move frame -> attack[0]
  if (bridgeFrame && sample.idleEntryBlend > 0.02) {
    const bpx = bridgeFrame.pivot_x !== undefined ? bridgeFrame.pivot_x : fallbackPivotX;
    const bpy = bridgeFrame.pivot_y !== undefined ? bridgeFrame.pivot_y : fallbackPivotY;
    const w = sample.idleEntryBlend;
    const delta = Math.hypot(p1x - bpx, p1y - bpy);
    return {
      scaleX: 1,
      scaleY: 1,
      layers: [
        makeLayer(bridgeFrame, alpha * w * (isMoving ? 0.68 : 0.72), bpx, bpy),
        makeLayer(primaryFrame, alpha * (1 - w * 0.42), p1x, p1y),
      ],
      unifiedPivotX: p1x + (bpx - p1x) * w,
      unifiedPivotY: p1y + (bpy - p1y) * w,
      anchorDeltaPx: Number(delta.toFixed(2)),
    };
  }

  // 2) Closing recovery exit bridge: attack[last] -> idle/move frame
  if (bridgeFrame && sample.idleExitBlend > 0.02) {
    const bpx = bridgeFrame.pivot_x !== undefined ? bridgeFrame.pivot_x : fallbackPivotX;
    const bpy = bridgeFrame.pivot_y !== undefined ? bridgeFrame.pivot_y : fallbackPivotY;
    const w = sample.idleExitBlend;
    const delta = Math.hypot(p1x - bpx, p1y - bpy);
    return {
      scaleX: 1,
      scaleY: 1,
      layers: [
        makeLayer(primaryFrame, alpha * (1 - w * 0.68), p1x, p1y),
        makeLayer(bridgeFrame, alpha * w, bpx, bpy),
      ],
      unifiedPivotX: p1x + (bpx - p1x) * w,
      unifiedPivotY: p1y + (bpy - p1y) * w,
      anchorDeltaPx: Number(delta.toFixed(2)),
    };
  }

  // 3) Dynamic intra-attack cross-frame interpolation across anticipation / strike / recovery
  if (
    secondaryFrame &&
    sample.sheetFrameIndex !== sample.nextSheetFrameIndex &&
    sample.blendAlpha > 0.02
  ) {
    const p2x = secondaryFrame.pivot_x !== undefined ? secondaryFrame.pivot_x : fallbackPivotX;
    const p2y = secondaryFrame.pivot_y !== undefined ? secondaryFrame.pivot_y : fallbackPivotY;
    const w = sample.blendAlpha;
    const primaryRetention = sample.phase === 'strike' ? 0.55 : 0.72;
    const delta = Math.hypot(p2x - p1x, p2y - p1y);
    return {
      scaleX: 1,
      scaleY: 1,
      layers: [
        makeLayer(primaryFrame, alpha * (1 - w * primaryRetention), p1x, p1y),
        makeLayer(secondaryFrame, alpha * w, p2x, p2y),
      ],
      unifiedPivotX: p1x + (p2x - p1x) * w,
      unifiedPivotY: p1y + (p2y - p1y) * w,
      anchorDeltaPx: Number(delta.toFixed(2)),
    };
  }

  return {
    scaleX: 1,
    scaleY: 1,
    layers: [makeLayer(primaryFrame, alpha, p1x, p1y)],
    unifiedPivotX: p1x,
    unifiedPivotY: p1y,
    anchorDeltaPx: 0,
  };
}

/**
 * Exact frame-timestamp comparator for Web Audio hardware-clock lookahead scheduling.
 */
export function computeScheduledAudioDelaySec(
  targetTimestampSec: number,
  currentElapsedSec: number,
  effectiveTimeScale: number,
  outputLatencySec: number,
  lookaheadSec = DEFAULT_AUDIO_LOOKAHEAD_SEC,
  isHitstopActive = false,
): AudioLookaheadResult {
  if (isHitstopActive) {
    return { shouldSchedule: false, delaySec: 0, syncErrorMs: 0 };
  }
  const safeScale = Math.max(0.05, Number.isFinite(effectiveTimeScale) ? effectiveTimeScale : 1);
  const safeLatency = Math.max(0, Math.min(0.08, Number.isFinite(outputLatencySec) ? outputLatencySec : 0));
  const safeLookahead = Math.max(0.02, lookaheadSec);

  const remainingSimSec = targetTimestampSec - currentElapsedSec;
  const remainingRealSec = remainingSimSec / safeScale;

  if (remainingRealSec > safeLookahead + safeLatency) {
    return { shouldSchedule: false, delaySec: 0, syncErrorMs: 0 };
  }

  const compensatedDelay = remainingRealSec - safeLatency;
  if (compensatedDelay >= 0) {
    return {
      shouldSchedule: true,
      delaySec: compensatedDelay,
      syncErrorMs: 0,
    };
  }

  return {
    shouldSchedule: true,
    delaySec: 0,
    syncErrorMs: Math.round(Math.abs(compensatedDelay) * 1000),
  };
}

/**
 * Detects leading silence duration (in seconds) in decoded PCM samples so Web Audio playback
 * can start directly on the acoustic attack transient (`source.start(when, trimOffsetSec)`).
 */
export function detectLeadingSilenceOffset(
  samples: ArrayLike<number>,
  sampleRate: number,
  threshold = 0.008,
  maxTrimSec = 0.06,
): number {
  if (!samples || samples.length === 0 || !Number.isFinite(sampleRate) || sampleRate <= 0) {
    return 0;
  }
  const maxSamples = Math.min(samples.length, Math.floor(sampleRate * maxTrimSec));
  const preRollSamples = Math.max(0, Math.floor(sampleRate * 0.0005));
  for (let i = 0; i < maxSamples; i += 1) {
    if (Math.abs(samples[i]) >= threshold) {
      const startSample = Math.max(0, i - preRollSamples);
      return startSample / sampleRate;
    }
  }
  return 0;
}
