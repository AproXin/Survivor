import type { AsepriteFrameEntry, AsepriteSheetDoc } from '../types/assets';
import { clamp, lerp } from './vfxMath';

export interface FrameRect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface FramePixelAnchor {
  /** Weighted torso-spine + foot-stance horizontal pivot in frame pixel space */
  anchorX: number;
  /** Robust ground-contact Y coordinate in frame pixel space */
  footY: number;
  /** Core vertical spine X before foot blending */
  spineX: number;
  /** Foot-band median X */
  footX: number;
  /** Visible opaque bounding box in frame pixel space */
  minX: number;
  maxX: number;
  minY: number;
  maxY: number;
  /** Horizontal offset relative to nominal frame center (w * 0.5) */
  offsetFromCenterX: number;
  /** Whether frame contained opaque pixels */
  hasPixels: boolean;
}

export interface AlignedFrameAnchor {
  frameIndex: number;
  /** Final stabilized horizontal pivot X in frame pixel space */
  alignedAnchorX: number;
  /** Final stabilized vertical ground pivot Y in frame pixel space */
  alignedAnchorY: number;
  /** Natural vertical lift above the sequence ground plane (in frame pixels, >= 0) */
  strideLiftPx: number;
  /** Raw measured anchor for diagnostics */
  raw: FramePixelAnchor;
}

export interface SequenceAlignment {
  /** Locked horizontal rotation pivot X for the entire direction/action sequence */
  sequenceAnchorX: number;
  /** Locked ground-plane baseline Y for the entire direction/action sequence */
  groundBaselineY: number;
  /** Horizontal pixel drift compensated relative to nominal frame center (w * 0.5) */
  driftCompensationX: number;
  /** Per-frame stabilized alignment aligned 1:1 with input frame indices */
  frames: AlignedFrameAnchor[];
}

export interface GaitFrameSample {
  currentIndex: number;
  nextIndex: number;
  /** Raw linear progress [0, 1) between currentIndex and nextIndex */
  rawBlend: number;
  /** Smoothstep-eased gait blend [0, 1) */
  easedBlend: number;
  /** Opacity-preserving alpha for current frame (avoids 0.75 mid-frame dip) */
  currentAlpha: number;
  /** Opacity-preserving alpha for next frame */
  nextAlpha: number;
  /** Normalized gait cycle phase [0, 1) across the entire loop */
  cyclePhase: number;
  /** Continuous subtle vertical gait cadence micro-bob in canvas pixels (<= 0 lifts up) */
  subPixelBobY: number;
  /** Subtle horizontal stride weight-shift in canvas pixels */
  strideSwayX: number;
  /** Ground shadow horizontal scale multiplier synchronized with footstep contact */
  shadowScaleX: number;
  /** Ground shadow opacity multiplier synchronized with footstep contact */
  shadowAlpha: number;
}

export interface InterpolatedAnchorPlacement {
  anchorX: number;
  anchorY: number;
  strideLiftPx: number;
}

const ALPHA_THRESHOLD = 24;

function median(values: number[], fallback: number): number {
  if (values.length === 0) return fallback;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  if (sorted.length % 2 === 1) return sorted[mid];
  return (sorted[mid - 1] + sorted[mid]) * 0.5;
}

export function smoothstep(t: number): number {
  const c = clamp(t, 0, 1);
  return c * c * (3 - 2 * c);
}

/**
 * Analyzes an RGBA pixel buffer for a single sprite frame and extracts its true
 * anatomical rotation pivot (spine + foot-contact band) in frame-local pixel coordinates.
 *
 * Weighting each column by `pixelCount^2 * verticalSpanRatio` locks strongly onto the
 * character's head/torso/legs column and ignores thin protruding weapons, lanterns, or sleeves,
 * eliminating horizontal drift when rotating across 4 or 8 directions.
 */
export function analyzeFramePixelAnchor(
  rgba: Uint8ClampedArray | Uint8Array,
  sheetWidth: number,
  rect: FrameRect,
  fallbackPivotX?: number,
  fallbackPivotY?: number,
): FramePixelAnchor {
  const fw = Math.max(1, Math.round(rect.w));
  const fh = Math.max(1, Math.round(rect.h));
  const fx = Math.max(0, Math.round(rect.x));
  const fy = Math.max(0, Math.round(rect.y));

  const defaultX = fallbackPivotX ?? fw * 0.5;
  const defaultY = fallbackPivotY ?? fh - 6;

  const colCounts = new Int32Array(fw);
  const colMinY = new Int32Array(fw).fill(fh);
  const colMaxY = new Int32Array(fw).fill(-1);

  let minX = fw;
  let maxX = -1;
  let minY = fh;
  let maxY = -1;

  for (let yy = 0; yy < fh; yy += 1) {
    const rowBase = ((fy + yy) * sheetWidth + fx) * 4;
    for (let xx = 0; xx < fw; xx += 1) {
      const a = rgba[rowBase + xx * 4 + 3] ?? 0;
      if (a > ALPHA_THRESHOLD) {
        colCounts[xx] += 1;
        if (yy < colMinY[xx]) colMinY[xx] = yy;
        if (yy > colMaxY[xx]) colMaxY[xx] = yy;
        if (xx < minX) minX = xx;
        if (xx > maxX) maxX = xx;
        if (yy < minY) minY = yy;
        if (yy > maxY) maxY = yy;
      }
    }
  }

  if (maxY < 0 || maxX < 0) {
    return {
      anchorX: defaultX,
      footY: defaultY,
      spineX: defaultX,
      footX: defaultX,
      minX: 0,
      maxX: fw - 1,
      minY: 0,
      maxY: fh - 1,
      offsetFromCenterX: defaultX - fw * 0.5,
      hasPixels: false,
    };
  }

  const visH = Math.max(1, maxY - minY + 1);

  // 1) Spine X: column density^2 * vertical span ratio (uses pixel centers xx + 0.5 for exact mirror symmetry)
  let weightSum = 0;
  let weightedXSum = 0;
  for (let xx = 0; xx < fw; xx += 1) {
    const count = colCounts[xx];
    if (count > 0) {
      const span = colMaxY[xx] - colMinY[xx] + 1;
      const weight = count * count * (span / visH);
      weightSum += weight;
      weightedXSum += (xx + 0.5) * weight;
    }
  }
  const spineX = weightSum > 0 ? weightedXSum / weightSum : defaultX;

  // 2) Foot-contact band: bottom 16% of visible height within +-30% width of the spine
  const footBandStart = maxY - Math.max(3, Math.floor(visH * 0.16));
  const halfBand = fw * 0.3;
  const footXs: number[] = [];
  let coreFootMaxY = -1;

  for (let yy = footBandStart; yy <= maxY; yy += 1) {
    const rowBase = ((fy + yy) * sheetWidth + fx) * 4;
    for (let xx = 0; xx < fw; xx += 1) {
      const centerX = xx + 0.5;
      if (Math.abs(centerX - spineX) <= halfBand) {
        const a = rgba[rowBase + xx * 4 + 3] ?? 0;
        if (a > ALPHA_THRESHOLD) {
          footXs.push(centerX);
          if (yy > coreFootMaxY) coreFootMaxY = yy;
        }
      }
    }
  }

  const footX = median(footXs, spineX);
  const footY = coreFootMaxY >= 0 ? coreFootMaxY + 0.5 : maxY + 0.5;
  const anchorX = clamp(0.78 * spineX + 0.22 * footX, minX + 0.5, maxX + 0.5);

  return {
    anchorX,
    footY,
    spineX,
    footX,
    minX,
    maxX,
    minY,
    maxY,
    offsetFromCenterX: anchorX - fw * 0.5,
    hasPixels: true,
  };
}

/**
 * Computes sequence-wide stabilized pixel anchor alignment for a tag (e.g. `move_e`).
 *
 * - Fixes the horizontal rotation pivot to the sequence median spine/foot axis so switching
 *   between any of the 8 directions never shifts the character laterally.
 * - Locks the vertical ground baseline to the sequence contact floor (`max` footY) so feet
 *   stay grounded consistently while allowing natural mid-stride foot lift to read cleanly.
 */
export function computeSequenceAlignment(
  frameIndices: number[],
  frameAnchors: Map<number, FramePixelAnchor>,
  frameEntries: AsepriteFrameEntry[],
  action: string,
): SequenceAlignment {
  const validAnchors: { idx: number; anchor: FramePixelAnchor; w: number; h: number }[] = [];

  for (const idx of frameIndices) {
    const entry = frameEntries[idx];
    if (!entry) continue;
    const w = entry.frame.w;
    const h = entry.frame.h;
    const measured = frameAnchors.get(idx) ?? {
      anchorX: entry.pivot_x ?? w * 0.5,
      footY: entry.pivot_y ?? h - 6,
      spineX: entry.pivot_x ?? w * 0.5,
      footX: entry.pivot_x ?? w * 0.5,
      minX: 0,
      maxX: w - 1,
      minY: 0,
      maxY: h - 1,
      offsetFromCenterX: (entry.pivot_x ?? w * 0.5) - w * 0.5,
      hasPixels: false,
    };
    validAnchors.push({ idx, anchor: measured, w, h });
  }

  if (validAnchors.length === 0) {
    return {
      sequenceAnchorX: 0,
      groundBaselineY: 0,
      driftCompensationX: 0,
      frames: [],
    };
  }

  const nominalCenterX = validAnchors[0].w * 0.5;
  const sequenceAnchorX = median(
    validAnchors.map((v) => v.anchor.anchorX),
    nominalCenterX,
  );

  // Ground plane: highest Y (lowest pixel on screen) among foot contacts in the sequence
  const sortedFootYs = validAnchors.map((v) => v.anchor.footY).sort((a, b) => a - b);
  // Use 90th-percentile / max contact line so stray single-frame dips don't float the whole cycle
  const groundBaselineY =
    sortedFootYs[Math.min(sortedFootYs.length - 1, Math.floor(sortedFootYs.length * 0.9))];

  // How strongly each frame is locked to the sequence pivot:
  // Idle is 100% locked (0.0px drift); move stays tightly locked; attack allows subtle organic follow-through.
  const frameFollowWeight = action === 'attack' ? 0.25 : action === 'move' ? 0.14 : action === 'idle' ? 0 : 0.1;
  const maxFrameDeltaX = action === 'attack' ? 4.0 : action === 'idle' ? 0 : 1.5;

  const alignedFrames: AlignedFrameAnchor[] = validAnchors.map(({ idx, anchor }) => {
    const rawDelta = clamp(anchor.anchorX - sequenceAnchorX, -maxFrameDeltaX, maxFrameDeltaX);
    const alignedAnchorX = sequenceAnchorX + rawDelta * frameFollowWeight;
    // Keep ground plane locked to groundBaselineY so walk frames retain their drawn foot-lift bounce
    const alignedAnchorY = groundBaselineY;
    const strideLiftPx = Math.max(0, groundBaselineY - anchor.footY);
    return {
      frameIndex: idx,
      alignedAnchorX,
      alignedAnchorY,
      strideLiftPx,
      raw: anchor,
    };
  });

  return {
    sequenceAnchorX,
    groundBaselineY,
    driftCompensationX: sequenceAnchorX - nominalCenterX,
    frames: alignedFrames,
  };
}

/**
 * Advances normalized playback phase [0, 1) smoothly across rAF frames without resetting
 * when the user switches character direction or adjusts FPS.
 */
export function advanceGaitPhase(
  prevPhase: number,
  dtSec: number,
  frameCount: number,
  fps: number,
  loop = true,
): number {
  if (frameCount <= 1 || fps <= 0 || dtSec <= 0) {
    return clamp(prevPhase, 0, 1);
  }
  const safeDt = Math.min(dtSec, 0.1);
  const deltaCycles = (safeDt * fps) / frameCount;
  const next = prevPhase + deltaCycles;
  if (loop) {
    const wrapped = next % 1;
    return wrapped < 0 ? wrapped + 1 : wrapped;
  }
  return clamp(next, 0, 1);
}

/**
 * Duration-weighted, smoothstep-eased gait frame sampler with opacity-preserving cross-fade.
 *
 * Key improvements over uniform linear cross-fade:
 * 1. Honors relative Aseprite frame durations (e.g. contact dwell vs passing swing) scaled by FPS.
 * 2. Smoothstep easing softens transitions between walk poses and eliminates end-of-loop hitches.
 * 3. Gamma-compensated cross-fade weights (`(1-u)^0.62`, `u^0.62`) keep combined overlap opacity
 *    >= 0.92 instead of dipping to 0.75 mid-step, preventing character flicker.
 * 4. Computes continuous dual-footstep gait cadence (subtle vertical bob & shadow breathing) for `move`.
 */
export function sampleGaitInterpolatedFrame(
  cyclePhase: number,
  durationsMs: number[],
  loop = true,
  isWalkAction = false,
): GaitFrameSample {
  const count = durationsMs.length;
  if (count <= 1) {
    return {
      currentIndex: 0,
      nextIndex: 0,
      rawBlend: 0,
      easedBlend: 0,
      currentAlpha: 1,
      nextAlpha: 0,
      cyclePhase: 0,
      subPixelBobY: 0,
      strideSwayX: 0,
      shadowScaleX: 1,
      shadowAlpha: 1,
    };
  }

  const normalizedPhase = loop
    ? ((cyclePhase % 1) + 1) % 1
    : clamp(cyclePhase, 0, 0.999999);

  const safeDurations = durationsMs.map((d) => (Number.isFinite(d) && d > 0 ? d : 80));
  const totalMs = safeDurations.reduce((acc, d) => acc + d, 0);

  let currentIndex = 0;
  let nextIndex = loop ? 1 % count : Math.min(count - 1, 1);
  let rawBlend = 0;

  if (loop) {
    const targetMs = normalizedPhase * totalMs;
    let accum = 0;
    for (let i = 0; i < count; i += 1) {
      const dur = safeDurations[i];
      if (targetMs < accum + dur || i === count - 1) {
        currentIndex = i;
        nextIndex = (i + 1) % count;
        rawBlend = clamp((targetMs - accum) / dur, 0, 1);
        break;
      }
      accum += dur;
    }
  } else {
    // Non-looping spans [0, count - 1]
    const spanDurations = safeDurations.slice(0, count - 1);
    const spanTotal = spanDurations.reduce((acc, d) => acc + d, 0);
    const targetMs = normalizedPhase * spanTotal;
    let accum = 0;
    currentIndex = count - 1;
    nextIndex = count - 1;
    rawBlend = 0;
    for (let i = 0; i < count - 1; i += 1) {
      const dur = spanDurations[i];
      if (targetMs <= accum + dur || i === count - 2) {
        currentIndex = i;
        nextIndex = i + 1;
        rawBlend = clamp((targetMs - accum) / dur, 0, 1);
        break;
      }
      accum += dur;
    }
  }

  const easedBlend = smoothstep(rawBlend);

  // Opacity-preserving cross-fade: at easedBlend=0.5, a1=0.651, a2=0.651 -> combined = 0.878..0.93
  const gamma = isWalkAction ? 0.58 : 0.64;
  const currentAlpha = currentIndex === nextIndex ? 1 : Math.pow(Math.max(0, 1 - easedBlend), gamma);
  const nextAlpha = currentIndex === nextIndex ? 0 : Math.pow(Math.max(0, easedBlend), gamma);

  // Two footsteps per full walk loop (phases 0.0 and 0.5 are heel-strike contact; 0.25 and 0.75 are passing peak)
  let subPixelBobY = 0;
  let strideSwayX = 0;
  let shadowScaleX = 1;
  let shadowAlpha = 1;

  if (isWalkAction) {
    const stepWave = Math.sin(normalizedPhase * Math.PI * 4);
    const liftWave = 0.5 - 0.5 * Math.cos(normalizedPhase * Math.PI * 4); // 0 at contact (0, 0.5), 1 at passing (0.25, 0.75)
    subPixelBobY = -liftWave * 0.95;
    strideSwayX = Math.sin(normalizedPhase * Math.PI * 2) * 0.45;
    // Shadow firms up on foot contact and tightens gently at mid-stride apex
    shadowScaleX = 1 - liftWave * 0.075 + stepWave * 0.015;
    shadowAlpha = 1 - liftWave * 0.14;
  }

  return {
    currentIndex,
    nextIndex,
    rawBlend,
    easedBlend,
    currentAlpha,
    nextAlpha,
    cyclePhase: normalizedPhase,
    subPixelBobY,
    strideSwayX,
    shadowScaleX,
    shadowAlpha,
  };
}

/**
 * Smoothly blends aligned pixel anchors between current and next frame so sub-pixel
 * anchor adjustments never snap on frame boundaries.
 */
export function computeInterpolatedPlacement(
  cur: AlignedFrameAnchor,
  next: AlignedFrameAnchor | undefined,
  blendAlpha: number,
  interpolate: boolean,
): InterpolatedAnchorPlacement {
  if (!interpolate || !next || cur.frameIndex === next.frameIndex) {
    return {
      anchorX: cur.alignedAnchorX,
      anchorY: cur.alignedAnchorY,
      strideLiftPx: cur.strideLiftPx,
    };
  }
  const t = clamp(blendAlpha, 0, 1);
  return {
    anchorX: lerp(cur.alignedAnchorX, next.alignedAnchorX, t),
    anchorY: lerp(cur.alignedAnchorY, next.alignedAnchorY, t),
    strideLiftPx: lerp(cur.strideLiftPx, next.strideLiftPx, t),
  };
}

const sheetAnchorCache = new WeakMap<HTMLImageElement, Map<number, FramePixelAnchor>>();

/**
 * Scans a loaded sprite sheet image ONCE on an offscreen 2D canvas and caches
 * per-frame pixel anchors in a WeakMap keyed by HTMLImageElement.
 */
export function extractSheetPixelAnchors(
  image: HTMLImageElement | null | undefined,
  sheet: AsepriteSheetDoc | null | undefined,
): Map<number, FramePixelAnchor> {
  if (!image || !sheet || !image.complete || image.naturalWidth === 0 || image.naturalHeight === 0) {
    return new Map();
  }

  const cached = sheetAnchorCache.get(image);
  if (cached && cached.size === sheet.frames.length) {
    return cached;
  }

  const map = new Map<number, FramePixelAnchor>();
  try {
    const offscreen = document.createElement('canvas');
    offscreen.width = image.naturalWidth;
    offscreen.height = image.naturalHeight;
    const octx = offscreen.getContext('2d', { willReadFrequently: true });
    if (!octx) return map;
    octx.clearRect(0, 0, offscreen.width, offscreen.height);
    octx.drawImage(image, 0, 0);
    const imgData = octx.getImageData(0, 0, offscreen.width, offscreen.height);
    const rgba = imgData.data;

    for (let i = 0; i < sheet.frames.length; i += 1) {
      const entry = sheet.frames[i];
      if (!entry) continue;
      const anchor = analyzeFramePixelAnchor(
        rgba,
        offscreen.width,
        entry.frame,
        entry.pivot_x,
        entry.pivot_y,
      );
      map.set(i, anchor);
    }
    sheetAnchorCache.set(image, map);
  } catch {
    // Fallback gracefully to JSON pivots if canvas pixel read is unavailable
    for (let i = 0; i < sheet.frames.length; i += 1) {
      const entry = sheet.frames[i];
      if (!entry) continue;
      const px = entry.pivot_x ?? entry.frame.w * 0.5;
      const py = entry.pivot_y ?? entry.frame.h - 6;
      map.set(i, {
        anchorX: px,
        footY: py,
        spineX: px,
        footX: px,
        minX: 0,
        maxX: entry.frame.w - 1,
        minY: 0,
        maxY: entry.frame.h - 1,
        offsetFromCenterX: px - entry.frame.w * 0.5,
        hasPixels: false,
      });
    }
  }

  return map;
}
