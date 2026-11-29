export type AttackMotionStyle = 'lantern_fireball' | 'lantern_cone' | 'sheng' | 'dan' | 'enemy';

export interface Vec2 {
  x: number;
  y: number;
}

export interface AttackBodyMotion {
  offset: Vec2;
  scale: Vec2;
}

export interface InterpolatedFrameSample {
  currentIndex: number;
  nextIndex: number;
  blendAlpha: number;
}

export const INK_PALETTE = {
  inkDeep: '#06090B',
  inkNight: '#0E1418',
  inkSlate: '#1C2A30',
  greyDark: '#3D4A48',
  greyMid: '#5C6B6B',
  greyLight: '#8A9A94',
  sageDark: '#49554F',
  sageMid: '#6E7F74',
  sageLight: '#93A894',
  boneDark: '#B9B09A',
  bone: '#EDE6D6',
  boneBright: '#FAF6EA',
  amberDark: '#B97F22',
  amber: '#E8B34A',
  amberBright: '#F5D98A',
  vermilionDark: '#7C1E10',
  vermilion: '#C8402A',
  vermilionBright: '#E4654A',
} as const;

export function clamp(v: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, v));
}

export function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

export function easeOutCubic(t: number): number {
  const c = clamp(t, 0, 1);
  const inv = 1 - c;
  return 1 - inv * inv * inv;
}

export function easeOutQuad(t: number): number {
  const c = clamp(t, 0, 1);
  return 1 - (1 - c) * (1 - c);
}

/**
 * Mirrors InkCombatVfx.compute_attack_body_motion from scripts/combat_vfx.gd
 * so Web Workbench preview and Godot runtime share identical body-motion curves.
 */
export function computeAttackBodyMotion(
  animRemaining: number,
  animDuration: number,
  aimDir: Vec2,
  style: AttackMotionStyle,
): AttackBodyMotion {
  if (animRemaining <= 0 || animDuration <= 0.001) {
    return { offset: { x: 0, y: 0 }, scale: { x: 1, y: 1 } };
  }
  const progress = clamp(1 - animRemaining / animDuration, 0, 1);
  const len = Math.hypot(aimDir.x, aimDir.y);
  const dx = len > 0.001 ? aimDir.x / len : 1;
  const dy = len > 0.001 ? aimDir.y / len : 0;

  let lungePx = 0;
  let sx = 1;
  let sy = 1;

  if (style === 'sheng') {
    if (progress < 0.18) {
      const k = progress / 0.18;
      lungePx = -4 * k;
      sx = 1 - 0.08 * k;
      sy = 1 + 0.07 * k;
    } else if (progress < 0.48) {
      const k2 = easeOutCubic((progress - 0.18) / 0.3);
      lungePx = lerp(-4, 13.5, k2);
      sx = 1 + 0.14 * (1 - k2 * 0.35);
      sy = 1 - 0.09 * (1 - k2 * 0.35);
    } else {
      const k3 = easeOutQuad((progress - 0.48) / 0.52);
      lungePx = lerp(13.5, 0, k3);
      sx = lerp(1.09, 1, k3);
      sy = lerp(0.94, 1, k3);
    }
  } else if (style === 'dan') {
    const wave = Math.sin(progress * Math.PI);
    lungePx = wave * 8;
    sx = 1 + wave * 0.11;
    sy = 1 - wave * 0.07;
  } else if (style === 'lantern_fireball' || style === 'lantern_cone') {
    if (progress < 0.22) {
      const k = progress / 0.22;
      lungePx = -3.5 * k;
      sx = 1 - 0.06 * k;
      sy = 1 + 0.07 * k;
    } else {
      const peak = Math.sin(((progress - 0.22) / 0.78) * Math.PI);
      lungePx = peak * 10;
      sx = 1 + peak * 0.09;
      sy = 1 - peak * 0.06;
    }
  } else {
    const p = Math.sin(progress * Math.PI);
    lungePx = p * 8.5;
    sx = 1 + p * 0.1;
    sy = 1 - p * 0.07;
  }

  return {
    offset: { x: dx * lungePx, y: dy * lungePx },
    scale: { x: sx, y: sy },
  };
}

/**
 * Computes fractional frame indices & linear cross-fade alpha for smooth rAF sprite playback.
 */
export function sampleInterpolatedFrame(
  elapsedSec: number,
  frameCount: number,
  fps: number,
  loop = true,
): InterpolatedFrameSample {
  if (frameCount <= 1 || fps <= 0) {
    return { currentIndex: 0, nextIndex: 0, blendAlpha: 0 };
  }
  const safeElapsed = Math.max(0, elapsedSec);
  const rawPos = safeElapsed * fps;
  if (loop) {
    const wrapped = rawPos % frameCount;
    const currentIndex = Math.floor(wrapped) % frameCount;
    const nextIndex = (currentIndex + 1) % frameCount;
    return {
      currentIndex,
      nextIndex,
      blendAlpha: wrapped - Math.floor(wrapped),
    };
  }
  const clamped = Math.min(rawPos, frameCount - 1);
  const currentIndex = Math.floor(clamped);
  const nextIndex = Math.min(frameCount - 1, currentIndex + 1);
  return {
    currentIndex,
    nextIndex,
    blendAlpha: currentIndex === nextIndex ? 0 : clamped - currentIndex,
  };
}

/**
 * Enforces the Ink Night palette rule: vermilion is strictly banned on heroes and normal enemies,
 * and allowed only on Boss, Elites, and Punisher.
 */
export function isVermilionAllowed(actorKey: string): boolean {
  return (
    actorKey === 'boss_magistrate' ||
    actorKey === 'shanxiao' ||
    actorKey === 'elite_ghost' ||
    actorKey === 'elite_jiangshi' ||
    actorKey === 'punisher'
  );
}
