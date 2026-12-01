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
  jadeDeep: '#1B4244',
  jadeMid: '#46968A',
  jadeBright: '#88E2CA',
  moonCyan: '#C8F7E8',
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
 * Mirrors InkCombatVfx.compute_attack_body_motion from scripts/combat_vfx.gd:
 * Strict uniform 1:1 scale (zero non-uniform stretch/squash on Cel-Ink sprites)
 * and motion-damped subtle forward nudge to eliminate moving-attack anchor drift.
 */
export function computeAttackBodyMotion(
  animRemaining: number,
  animDuration: number,
  aimDir: Vec2,
  style: AttackMotionStyle,
  isMoving = false,
): AttackBodyMotion {
  if (animRemaining <= 0 || animDuration <= 0.001) {
    return { offset: { x: 0, y: 0 }, scale: { x: 1, y: 1 } };
  }
  const progress = clamp(1 - animRemaining / animDuration, 0, 1);
  const len = Math.hypot(aimDir.x, aimDir.y);
  const dx = len > 0.001 ? aimDir.x / len : 1;
  const dy = len > 0.001 ? aimDir.y / len : 0;
  const moveDamp = isMoving ? 0.35 : 1.0;

  let lungePx = 0;

  if (style === 'sheng') {
    if (progress < 0.16) {
      const k = progress / 0.16;
      lungePx = -1.8 * k;
    } else if (progress < 0.46) {
      const k2 = easeOutCubic((progress - 0.16) / 0.3);
      lungePx = lerp(-1.8, 4.6, k2);
    } else {
      const k3 = easeOutQuad((progress - 0.46) / 0.54);
      lungePx = lerp(4.6, 0, k3);
    }
  } else if (style === 'dan') {
    const wave = Math.sin(progress * Math.PI);
    lungePx = wave * 3.2;
  } else if (style === 'lantern_fireball' || style === 'lantern_cone') {
    if (progress < 0.22) {
      const k = progress / 0.22;
      lungePx = -1.5 * k;
    } else {
      const peak = Math.sin(((progress - 0.22) / 0.78) * Math.PI);
      lungePx = peak * 3.6;
    }
  } else {
    const p = Math.sin(progress * Math.PI);
    lungePx = p * 4.5;
  }

  return {
    offset: { x: dx * lungePx * moveDamp, y: dy * lungePx * moveDamp },
    scale: { x: 1, y: 1 },
  };
}

export interface ShengVfxPhases {
  hiltAlpha: number;
  thrustAlpha: number;
  thrustReachFrac: number;
  tailDetachFrac: number;
  collarAlpha: number;
}

/**
 * Computes Sheng's 3-phase seamless hilt-anchored sword thrust envelope:
 * - Phase 1 (0..22%): Iaijutsu hilt flash right at sword hand
 * - Overlap (8..22%): Both hilt glint and thrust beam overlap smoothly (zero dark frame!)
 * - Phase 2 (8..50%): Beam root stays locked to sword hand (tailDetachFrac === 0)
 * - Phase 3 (50..100%): Tail sweeps smoothly forward while beam alpha eases out cleanly
 */
export function computeShengVfxPhases(progress: number): ShengVfxPhases {
  const p = clamp(progress, 0, 1);
  const hiltAlpha = p < 0.22 ? Math.sin((p / 0.22) * Math.PI) : 0;
  const thrustReachFrac = p < 0.08 ? 0 : easeOutCubic(clamp((p - 0.08) / 0.34, 0, 1));
  const enterA = p < 0.08 ? 0 : clamp((p - 0.08) / 0.09, 0, 1);
  const exitA = p >= 1 ? 0 : 1 - Math.pow(clamp((p - 0.56) / 0.44, 0, 1), 1.35);
  const thrustAlpha = enterA * exitA;
  const tailU = clamp((p - 0.5) / 0.5, 0, 1);
  const tailDetachFrac = easeOutQuad(tailU) * 0.58;
  const collarAlpha = tailU < 0.45 ? thrustAlpha * (1 - tailU / 0.45) : 0;
  return {
    hiltAlpha,
    thrustAlpha,
    thrustReachFrac,
    tailDetachFrac,
    collarAlpha,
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

export type SpriteDirection = 'e' | 'se' | 's' | 'sw' | 'w' | 'nw' | 'n' | 'ne';

export interface DirectionSpec {
  dir: SpriteDirection;
  label: string;
  angle: number;
  oppositeDir: SpriteDirection;
}

export const DIRECTION_SPECS: readonly DirectionSpec[] = [
  { dir: 'e', label: '东', angle: 0, oppositeDir: 'w' },
  { dir: 'se', label: '东南', angle: Math.PI * 0.25, oppositeDir: 'nw' },
  { dir: 's', label: '南', angle: Math.PI * 0.5, oppositeDir: 'n' },
  { dir: 'sw', label: '西南', angle: Math.PI * 0.75, oppositeDir: 'ne' },
  { dir: 'w', label: '西', angle: Math.PI, oppositeDir: 'e' },
  { dir: 'nw', label: '西北', angle: -Math.PI * 0.75, oppositeDir: 'se' },
  { dir: 'n', label: '北', angle: -Math.PI * 0.5, oppositeDir: 's' },
  { dir: 'ne', label: '东北', angle: -Math.PI * 0.25, oppositeDir: 'sw' },
] as const;

const OPPOSITE_DIR_MAP: Record<SpriteDirection, SpriteDirection> = {
  e: 'w',
  se: 'nw',
  s: 'n',
  sw: 'ne',
  w: 'e',
  nw: 'se',
  n: 's',
  ne: 'sw',
};

export function angleToSpriteDirection(angleRad: number): SpriteDirection {
  const octant = Math.round(angleRad / (Math.PI / 4));
  const idx = ((octant % 8) + 8) % 8;
  return DIRECTION_SPECS[idx].dir;
}

export function getOppositeSpriteDirection(dir: SpriteDirection): SpriteDirection {
  return OPPOSITE_DIR_MAP[dir];
}

export interface AimFrame {
  angle: number;
  ux: number;
  uy: number;
  nx: number;
  ny: number;
  distance: number;
  spriteDir: SpriteDirection;
  oppositeDir: SpriteDirection;
}

export function computeAimFrame(ox: number, oy: number, tx: number, ty: number): AimFrame {
  const dx = tx - ox;
  const dy = ty - oy;
  const dist = Math.hypot(dx, dy);
  const ux = dist > 0.001 ? dx / dist : 1;
  const uy = dist > 0.001 ? dy / dist : 0;
  const angle = Math.atan2(uy, ux);
  const spriteDir = angleToSpriteDirection(angle);
  return {
    angle,
    ux,
    uy,
    nx: -uy,
    ny: ux,
    distance: dist > 0.001 ? dist : 1,
    spriteDir,
    oppositeDir: getOppositeSpriteDirection(spriteDir),
  };
}

export function projectAlongAim(
  ox: number,
  oy: number,
  ux: number,
  uy: number,
  nx: number,
  ny: number,
  forward: number,
  lateral = 0,
): Vec2 {
  return {
    x: ox + ux * forward + nx * lateral,
    y: oy + uy * forward + ny * lateral,
  };
}

/**
 * Computes the calibrated 2.5D weapon/lantern/sword-hand release point along any 360° aim vector.
 */
export function computeDirectionalWeaponOrigin(
  actorKey: string,
  ox: number,
  oy: number,
  ux: number,
  uy: number,
): Vec2 {
  if (actorKey === 'player_mortal') {
    return { x: ox + ux * 36, y: oy - 24 + uy * 20 };
  }
  if (actorKey === 'player_sheng') {
    return { x: ox + ux * 26, y: oy - 33 + uy * 12 };
  }
  if (actorKey === 'player_dan') {
    return { x: ox + ux * 22, y: oy - 25 + uy * 14 };
  }
  if (actorKey === 'punisher') {
    return { x: ox + ux * 38, y: oy - 48 + uy * 20 };
  }
  if (actorKey === 'wisp_caster') {
    return { x: ox + ux * 34, y: oy - 32 + uy * 18 };
  }
  return { x: ox + ux * 28, y: oy - 28 + uy * 16 };
}

export interface StageActorPose {
  x: number;
  y: number;
  airborneHeight: number;
}

function maxRayDistanceInArena(
  ox: number,
  oy: number,
  ux: number,
  uy: number,
  minX = 72,
  maxX = 848,
  minY = 118,
  maxY = 372,
): number {
  let tMax = 380;
  if (ux > 0.001) tMax = Math.min(tMax, (maxX - ox) / ux);
  else if (ux < -0.001) tMax = Math.min(tMax, (minX - ox) / ux);
  if (uy > 0.001) tMax = Math.min(tMax, (maxY - oy) / uy);
  else if (uy < -0.001) tMax = Math.min(tMax, (minY - oy) / uy);
  return Math.max(84, tMax);
}

function clampToArena(pt: Vec2, minX = 68, maxX = 852, minY = 114, maxY = 374): Vec2 {
  return {
    x: clamp(pt.x, minX, maxX),
    y: clamp(pt.y, minY, maxY),
  };
}

/**
 * Returns optimal training dummy positions tailored to each skill's tactical geometry
 * and oriented along any 360° aimAngle:
 * - player_sheng / punisher: straight 3-target collinear piercing line (直线3穿透)
 * - shanxiao / boss_magistrate / elites: tight AoE impact cluster inside seal / slam zone
 * - default / player_dan / wisp_caster: wide fan formation oriented toward aimAngle
 */
export function getStageDummyFormation(
  actorKey: string,
  originX = 265,
  originY = 232,
  aimAngle = 0,
  targetDistance?: number,
): Vec2[] {
  // Preserve exact legacy coordinates when called with default East stage origin
  if (originX === 265 && originY === 232 && aimAngle === 0 && targetDistance === undefined) {
    if (actorKey === 'player_sheng' || actorKey === 'punisher') {
      return [
        { x: 518, y: 232 },
        { x: 612, y: 232 },
        { x: 704, y: 232 },
      ];
    }
    if (
      actorKey === 'shanxiao' ||
      actorKey === 'boss_magistrate' ||
      actorKey === 'elite_jiangshi' ||
      actorKey === 'elite_ghost'
    ) {
      return [
        { x: 590, y: 232 },
        { x: 646, y: 182 },
        { x: 646, y: 282 },
      ];
    }
    return [
      { x: 590, y: 232 },
      { x: 666, y: 154 },
      { x: 666, y: 310 },
    ];
  }

  const ux = Math.cos(aimAngle);
  const uy = Math.sin(aimAngle);
  const nx = -uy;
  const ny = ux;
  const maxRay = maxRayDistanceInArena(originX, originY, ux, uy);

  if (actorKey === 'player_sheng' || actorKey === 'punisher') {
    // Strictly collinear 3-target piercing line along (ux, uy) with full head clearance inside arena
    const defaultStep = Math.min(82, Math.max(36, (maxRay - 58) * 0.46));
    const maxFirst = Math.max(54, maxRay - defaultStep * 2);
    const defaultFirst = Math.min(182, Math.max(54, maxRay * 0.42));
    const d0 = targetDistance !== undefined ? clamp(targetDistance, 54, maxFirst) : defaultFirst;
    const step = Math.min(84, Math.max(32, (maxRay - d0) * 0.48));
    return [0, 1, 2].map((i) => ({
      x: originX + ux * (d0 + step * i),
      y: originY + uy * (d0 + step * i),
    }));
  }

  if (
    actorKey === 'shanxiao' ||
    actorKey === 'boss_magistrate' ||
    actorKey === 'elite_jiangshi' ||
    actorKey === 'elite_ghost'
  ) {
    const defaultD = Math.min(228, Math.max(92, maxRay * 0.68));
    const d0 = targetDistance !== undefined ? clamp(targetDistance, 88, Math.max(92, maxRay - 38)) : defaultD;
    const backStep = Math.min(44, Math.max(22, maxRay - d0));
    const latSpan = 44;
    return [
      clampToArena(projectAlongAim(originX, originY, ux, uy, nx, ny, d0, 0)),
      clampToArena(projectAlongAim(originX, originY, ux, uy, nx, ny, d0 + backStep, -latSpan)),
      clampToArena(projectAlongAim(originX, originY, ux, uy, nx, ny, d0 + backStep, latSpan)),
    ];
  }

  const defaultD = Math.min(238, Math.max(96, maxRay * 0.7));
  const d0 = targetDistance !== undefined ? clamp(targetDistance, 92, Math.max(96, maxRay - 36)) : defaultD;
  const backStep = Math.min(54, Math.max(24, maxRay - d0));
  const latSpan = 64;
  return [
    clampToArena(projectAlongAim(originX, originY, ux, uy, nx, ny, d0, 0)),
    clampToArena(projectAlongAim(originX, originY, ux, uy, nx, ny, d0 + backStep, -latSpan)),
    clampToArena(projectAlongAim(originX, originY, ux, uy, nx, ny, d0 + backStep, latSpan)),
  ];
}

/**
 * Computes physical 2D world-space lunge / pounce / hop / leap trajectories for melee attackers
 * along ANY 360° direction so melee strikes genuinely make physical contact with the monster.
 */
export function computeStageActorTrajectory(
  actorKey: string,
  progress: number,
  originX: number,
  originY: number,
  targetX: number,
  targetY = originY,
): StageActorPose {
  const p = clamp(progress, 0, 1);
  const dx = targetX - originX;
  const dy = targetY - originY;
  const dist = Math.hypot(dx, dy);
  const ux = dist > 0.001 ? dx / dist : 1;
  const uy = dist > 0.001 ? dy / dist : 0;

  const contactPoint = (standoff: number): Vec2 => {
    const travel = Math.max(0, dist - standoff);
    return { x: originX + ux * travel, y: originY + uy * travel };
  };

  if (actorKey === 'wolf') {
    const contact = contactPoint(70);
    const windX = originX - ux * 14;
    const windY = originY - uy * 14;
    if (p < 0.1) {
      const k = p / 0.1;
      return { x: lerp(originX, windX, k), y: lerp(originY, windY, k), airborneHeight: 0 };
    }
    if (p < 0.34) {
      const k = easeOutCubic((p - 0.1) / 0.24);
      const lift = Math.sin(k * Math.PI) * 26;
      return { x: lerp(windX, contact.x, k), y: lerp(windY, contact.y, k) - lift, airborneHeight: lift };
    }
    if (p < 0.56) {
      return { x: contact.x, y: contact.y, airborneHeight: 0 };
    }
    const back = easeOutQuad((p - 0.56) / 0.44);
    const hopBack = Math.sin(back * Math.PI) * 18;
    return {
      x: lerp(contact.x, originX, back),
      y: lerp(contact.y, originY, back) - hopBack,
      airborneHeight: hopBack,
    };
  }

  if (actorKey === 'jiangshi' || actorKey === 'elite_jiangshi') {
    const contact = contactPoint(66);
    const hopAmp = actorKey === 'elite_jiangshi' ? 42 : 28;
    if (p < 0.34) {
      const k = p / 0.34;
      const twoHops = Math.abs(Math.sin(k * Math.PI * 2)) * hopAmp;
      const e = easeOutQuad(k);
      return {
        x: lerp(originX, contact.x, e),
        y: lerp(originY, contact.y, e) - twoHops,
        airborneHeight: twoHops,
      };
    }
    if (p < 0.58) {
      const slamLift = p < 0.42 ? Math.sin(((p - 0.34) / 0.08) * Math.PI) * 14 : 0;
      return { x: contact.x, y: contact.y - slamLift, airborneHeight: slamLift };
    }
    const back = (p - 0.58) / 0.42;
    const retHops = Math.abs(Math.sin(back * Math.PI * 2)) * 22;
    const e = easeOutQuad(back);
    return {
      x: lerp(contact.x, originX, e),
      y: lerp(contact.y, originY, e) - retHops,
      airborneHeight: retHops,
    };
  }

  if (actorKey === 'elite_ghost') {
    const contact = contactPoint(88);
    if (p < 0.32) {
      const k = easeOutCubic(p / 0.32);
      const glide = Math.sin(k * Math.PI) * 18;
      return {
        x: lerp(originX, contact.x, k),
        y: lerp(originY, contact.y, k) - glide,
        airborneHeight: glide,
      };
    }
    if (p < 0.62) {
      return { x: contact.x, y: contact.y - 6, airborneHeight: 6 };
    }
    const ret = easeOutQuad((p - 0.62) / 0.38);
    return {
      x: lerp(contact.x, originX, ret),
      y: lerp(contact.y, originY, ret) - (1 - ret) * 6,
      airborneHeight: (1 - ret) * 6,
    };
  }

  if (actorKey === 'boar') {
    const contact = contactPoint(68);
    if (p < 0.4) {
      const paw = Math.sin((p / 0.4) * Math.PI) * -14;
      return { x: originX + ux * paw, y: originY + uy * paw, airborneHeight: 0 };
    }
    if (p < 0.68) {
      const rush = easeOutCubic((p - 0.4) / 0.28);
      return { x: lerp(originX, contact.x, rush), y: lerp(originY, contact.y, rush), airborneHeight: 0 };
    }
    if (p < 0.78) {
      return { x: contact.x, y: contact.y, airborneHeight: 0 };
    }
    const ret = easeOutQuad((p - 0.78) / 0.22);
    return { x: lerp(contact.x, originX, ret), y: lerp(contact.y, originY, ret), airborneHeight: 0 };
  }

  if (actorKey === 'shanxiao') {
    const contact = contactPoint(72);
    const jumpP = clamp(p / 0.48, 0, 1);
    const backP = clamp((p - 0.66) / 0.34, 0, 1);
    const lift = p < 0.48 ? Math.sin(jumpP * Math.PI) * 105 : 0;
    const posT = p < 0.48 ? easeOutQuad(jumpP) : 1 - easeOutQuad(backP);
    return {
      x: lerp(originX, contact.x, posT),
      y: lerp(originY, contact.y, posT) - lift,
      airborneHeight: lift,
    };
  }

  return { x: originX, y: originY, airborneHeight: 0 };
}


