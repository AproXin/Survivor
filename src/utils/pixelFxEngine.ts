import {
  INK_PALETTE,
  type AimFrame,
  type Vec2,
  clamp,
  computeAimFrame,
  computeDirectionalWeaponOrigin,
  computeShengVfxPhases,
  easeOutCubic,
  easeOutQuad,
  isVermilionAllowed,
  lerp,
  projectAlongAim,
} from './vfxMath';

export interface PixelFxPaletteSet {
  primary: string;
  secondary: string;
  glow: string;
  core: string;
  usesVermilion: boolean;
}

const BAYER_4X4 = [
  [0, 8, 2, 10],
  [12, 4, 14, 6],
  [3, 11, 1, 9],
  [15, 7, 13, 5],
] as const;

/**
 * Deterministic seeded PRNG (mulberry32), inspired by patch-gg/pixelfx's deterministic Rng.
 */
export function createSeededRng(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * 4x4 ordered Bayer dither test for authentic crisp pixel-art translucency.
 */
export function bayerPass(x: number, y: number, alpha: number): boolean {
  if (alpha >= 0.96) return true;
  if (alpha <= 0.04) return false;
  const threshold = (BAYER_4X4[((y | 0) & 3 + 4) & 3][((x | 0) & 3 + 4) & 3] + 0.5) / 16;
  return alpha > threshold;
}

/**
 * Returns the palette lock for a given actor's PixelFX, strictly enforcing Zero-Vermilion
 * on all heroes and normal enemies, and allowing vermilion ONLY on Boss & Elites.
 */
export function getActorPixelFxPalette(actorKey: string): PixelFxPaletteSet {
  const vermilion = isVermilionAllowed(actorKey);
  if (vermilion) {
    return {
      primary: INK_PALETTE.vermilion,
      secondary: INK_PALETTE.inkDeep,
      glow: INK_PALETTE.vermilionBright,
      core: INK_PALETTE.boneBright,
      usesVermilion: true,
    };
  }
  if (actorKey === 'player_mortal') {
    return {
      primary: INK_PALETTE.amberDark,
      secondary: INK_PALETTE.amber,
      glow: INK_PALETTE.amberBright,
      core: INK_PALETTE.boneBright,
      usesVermilion: false,
    };
  }
  if (actorKey === 'player_dan' || actorKey === 'wisp_caster') {
    return {
      primary: INK_PALETTE.jadeDeep,
      secondary: INK_PALETTE.jadeMid,
      glow: INK_PALETTE.jadeBright,
      core: INK_PALETTE.boneBright,
      usesVermilion: false,
    };
  }
  if (actorKey === 'white_stranger') {
    return {
      primary: INK_PALETTE.inkSlate,
      secondary: INK_PALETTE.bone,
      glow: INK_PALETTE.moonCyan,
      core: INK_PALETTE.boneBright,
      usesVermilion: false,
    };
  }
  if (actorKey === 'treant' || actorKey === 'ghost') {
    return {
      primary: INK_PALETTE.sageDark,
      secondary: INK_PALETTE.sageMid,
      glow: INK_PALETTE.sageLight,
      core: INK_PALETTE.boneBright,
      usesVermilion: false,
    };
  }
  if (actorKey === 'boar') {
    return {
      primary: INK_PALETTE.amberDark,
      secondary: INK_PALETTE.boneDark,
      glow: INK_PALETTE.amberBright,
      core: INK_PALETTE.boneBright,
      usesVermilion: false,
    };
  }
  return {
    primary: INK_PALETTE.inkSlate,
    secondary: INK_PALETTE.greyLight,
    glow: INK_PALETTE.bone,
    core: INK_PALETTE.boneBright,
    usesVermilion: false,
  };
}

type BufferTarget = 'color' | 'light';

/**
 * Dual-Buffer Pixel-Art VFX Engine inspired by github.com/patch-gg/pixelfx (MIT):
 * - Color Buffer: opaque & 4x4 Bayer-dithered pigment pixels on an integer low-res grid
 * - Light Buffer: additive glow pixels composited with 'lighter' on top of the Color Buffer
 */
export class PixelFxDualBuffer {
  readonly width: number;
  readonly height: number;
  readonly pixelSize: number;
  readonly gridW: number;
  readonly gridH: number;
  private readonly colorCanvas: HTMLCanvasElement;
  private readonly colorCtx: CanvasRenderingContext2D;
  private readonly lightCanvas: HTMLCanvasElement;
  private readonly lightCtx: CanvasRenderingContext2D;

  constructor(width: number, height: number, pixelSize = 3) {
    this.width = width;
    this.height = height;
    this.pixelSize = Math.max(1, Math.round(pixelSize));
    this.gridW = Math.ceil(width / this.pixelSize);
    this.gridH = Math.ceil(height / this.pixelSize);

    this.colorCanvas = document.createElement('canvas');
    this.colorCanvas.width = this.gridW;
    this.colorCanvas.height = this.gridH;
    const cCtx = this.colorCanvas.getContext('2d');
    if (!cCtx) throw new Error('Failed to create PixelFX color buffer');
    this.colorCtx = cCtx;

    this.lightCanvas = document.createElement('canvas');
    this.lightCanvas.width = this.gridW;
    this.lightCanvas.height = this.gridH;
    const lCtx = this.lightCanvas.getContext('2d');
    if (!lCtx) throw new Error('Failed to create PixelFX light buffer');
    this.lightCtx = lCtx;
  }

  clear(): void {
    this.colorCtx.clearRect(0, 0, this.gridW, this.gridH);
    this.lightCtx.clearRect(0, 0, this.gridW, this.gridH);
  }

  private toGrid(v: number): number {
    return Math.round(v / this.pixelSize);
  }

  private getCtx(buf: BufferTarget): CanvasRenderingContext2D {
    return buf === 'light' ? this.lightCtx : this.colorCtx;
  }

  plotGrid(buf: BufferTarget, gx: number, gy: number, color: string, alpha = 1, dither = true): void {
    if (gx < 0 || gy < 0 || gx >= this.gridW || gy >= this.gridH) return;
    if (dither && !bayerPass(gx, gy, alpha)) return;
    const ctx = this.getCtx(buf);
    ctx.fillStyle = color;
    ctx.globalAlpha = dither ? (buf === 'light' ? clamp(alpha * 1.12, 0.25, 1) : 1) : clamp(alpha, 0, 1);
    ctx.fillRect(gx, gy, 1, 1);
  }

  fillDisc(
    buf: BufferTarget,
    cx: number,
    cy: number,
    radiusPx: number,
    color: string,
    alpha = 1,
    dither = true,
  ): void {
    const gcx = this.toGrid(cx);
    const gcy = this.toGrid(cy);
    const gr = Math.max(1, Math.round(radiusPx / this.pixelSize));
    const r2 = gr * gr;
    const ctx = this.getCtx(buf);
    ctx.fillStyle = color;
    for (let dy = -gr; dy <= gr; dy += 1) {
      const y = gcy + dy;
      if (y < 0 || y >= this.gridH) continue;
      for (let dx = -gr; dx <= gr; dx += 1) {
        const d2 = dx * dx + dy * dy;
        if (d2 > r2) continue;
        const x = gcx + dx;
        if (x < 0 || x >= this.gridW) continue;
        const edgeFade = d2 > r2 * 0.62 ? clamp(1 - (d2 - r2 * 0.62) / (r2 * 0.42), 0.18, 1) : 1;
        const effA = alpha * edgeFade;
        if (dither) {
          if (!bayerPass(x, y, effA)) continue;
          ctx.globalAlpha = buf === 'light' ? clamp(alpha, 0.28, 1) : 1;
        } else {
          ctx.globalAlpha = clamp(effA, 0, 1);
        }
        ctx.fillRect(x, y, 1, 1);
      }
    }
    ctx.globalAlpha = 1;
  }

  fillEllipse(
    buf: BufferTarget,
    cx: number,
    cy: number,
    rxPx: number,
    ryPx: number,
    color: string,
    alpha = 1,
    dither = true,
  ): void {
    const gcx = this.toGrid(cx);
    const gcy = this.toGrid(cy);
    const grx = Math.max(1, Math.round(rxPx / this.pixelSize));
    const gry = Math.max(1, Math.round(ryPx / this.pixelSize));
    const ctx = this.getCtx(buf);
    ctx.fillStyle = color;
    for (let dy = -gry; dy <= gry; dy += 1) {
      const y = gcy + dy;
      if (y < 0 || y >= this.gridH) continue;
      for (let dx = -grx; dx <= grx; dx += 1) {
        const norm = (dx * dx) / (grx * grx) + (dy * dy) / (gry * gry);
        if (norm > 1) continue;
        const x = gcx + dx;
        if (x < 0 || x >= this.gridW) continue;
        const effA = alpha * clamp(1 - norm * 0.85, 0.15, 1);
        if (dither) {
          if (!bayerPass(x, y, effA)) continue;
          ctx.globalAlpha = buf === 'light' ? clamp(alpha, 0.25, 1) : 1;
        } else {
          ctx.globalAlpha = clamp(effA, 0, 1);
        }
        ctx.fillRect(x, y, 1, 1);
      }
    }
    ctx.globalAlpha = 1;
  }

  strokeEllipseRing(
    buf: BufferTarget,
    cx: number,
    cy: number,
    rxPx: number,
    ryPx: number,
    thicknessPx: number,
    color: string,
    alpha = 1,
    startAng = 0,
    endAng = Math.PI * 2,
    dither = true,
  ): void {
    const steps = Math.max(24, Math.ceil((Math.max(rxPx, ryPx) * Math.abs(endAng - startAng)) / (this.pixelSize * 0.72)));
    const radDot = Math.max(this.pixelSize * 0.55, thicknessPx * 0.5);
    for (let i = 0; i <= steps; i += 1) {
      const a = lerp(startAng, endAng, i / steps);
      const px = cx + Math.cos(a) * rxPx;
      const py = cy + Math.sin(a) * ryPx;
      if (radDot <= this.pixelSize * 0.9) {
        this.plotGrid(buf, this.toGrid(px), this.toGrid(py), color, alpha, dither);
      } else {
        this.fillDisc(buf, px, py, radDot, color, alpha, dither);
      }
    }
  }

  /**
   * Strokes an ellipse or directional shock-arc rotated smoothly along `rotAngle`.
   */
  strokeOrientedRing(
    buf: BufferTarget,
    cx: number,
    cy: number,
    rxAlong: number,
    ryPerp: number,
    rotAngle: number,
    thicknessPx: number,
    color: string,
    alpha = 1,
    startAng = 0,
    endAng = Math.PI * 2,
    dither = true,
  ): void {
    const ux = Math.cos(rotAngle);
    const uy = Math.sin(rotAngle);
    const nx = -uy;
    const ny = ux;
    const steps = Math.max(
      20,
      Math.ceil((Math.max(rxAlong, ryPerp) * Math.abs(endAng - startAng)) / (this.pixelSize * 0.72)),
    );
    const radDot = Math.max(this.pixelSize * 0.55, thicknessPx * 0.5);
    for (let i = 0; i <= steps; i += 1) {
      const a = lerp(startAng, endAng, i / steps);
      const lx = Math.cos(a) * rxAlong;
      const ly = Math.sin(a) * ryPerp;
      const px = cx + ux * lx + nx * ly;
      const py = cy + uy * lx + ny * ly;
      if (radDot <= this.pixelSize * 0.9) {
        this.plotGrid(buf, this.toGrid(px), this.toGrid(py), color, alpha, dither);
      } else {
        this.fillDisc(buf, px, py, radDot, color, alpha, dither);
      }
    }
  }

  drawPixelLine(
    buf: BufferTarget,
    x0: number,
    y0: number,
    x1: number,
    y1: number,
    thicknessPx: number,
    color: string,
    alpha = 1,
    dither = true,
  ): void {
    const dist = Math.hypot(x1 - x0, y1 - y0);
    const steps = Math.max(1, Math.ceil(dist / (this.pixelSize * 0.68)));
    const rad = thicknessPx * 0.5;
    for (let i = 0; i <= steps; i += 1) {
      const t = i / steps;
      const px = lerp(x0, x1, t);
      const py = lerp(y0, y1, t);
      if (rad <= this.pixelSize * 0.75) {
        this.plotGrid(buf, this.toGrid(px), this.toGrid(py), color, alpha, dither);
      } else {
        this.fillDisc(buf, px, py, rad, color, alpha, dither);
      }
    }
  }

  drawTaperedRibbon(
    buf: BufferTarget,
    points: { x: number; y: number }[],
    widthsPx: number[],
    color: string,
    alpha = 1,
    dither = true,
  ): void {
    if (points.length < 2) return;
    for (let i = 0; i < points.length - 1; i += 1) {
      const a = points[i];
      const b = points[i + 1];
      const wa = widthsPx[i] ?? 4;
      const wb = widthsPx[i + 1] ?? wa;
      const segDist = Math.hypot(b.x - a.x, b.y - a.y);
      const sub = Math.max(1, Math.ceil(segDist / (this.pixelSize * 0.7)));
      for (let s = 0; s <= sub; s += 1) {
        const t = s / sub;
        const w = lerp(wa, wb, t);
        if (w <= 0.5) continue;
        this.fillDisc(buf, lerp(a.x, b.x, t), lerp(a.y, b.y, t), w * 0.5, color, alpha, dither);
      }
    }
  }

  drawPixelCrossSpark(
    cx: number,
    cy: number,
    sizePx: number,
    glowColor: string,
    coreColor: string,
    alpha = 1,
  ): void {
    const gx = this.toGrid(cx);
    const gy = this.toGrid(cy);
    const arm = Math.max(2, Math.round(sizePx / this.pixelSize));
    for (let i = -arm; i <= arm; i += 1) {
      const fall = 1 - Math.abs(i) / (arm + 1);
      this.plotGrid('light', gx + i, gy, glowColor, alpha * fall, true);
      this.plotGrid('light', gx, gy + i, glowColor, alpha * fall, true);
    }
    const diag = Math.max(1, Math.round(arm * 0.45));
    for (let i = -diag; i <= diag; i += 1) {
      this.plotGrid('light', gx + i, gy + i, coreColor, alpha * 0.82, true);
      this.plotGrid('light', gx + i, gy - i, coreColor, alpha * 0.82, true);
    }
    this.plotGrid('light', gx, gy, coreColor, alpha, false);
  }

  drawXSlash(
    cx: number,
    cy: number,
    sizePx: number,
    angleOffset: number,
    inkColor: string,
    glowColor: string,
    coreColor: string,
    alpha = 1,
  ): void {
    const a1 = -0.68 + angleOffset;
    const a2 = 0.72 + angleOffset;
    for (const a of [a1, a2]) {
      const dx = Math.cos(a) * sizePx;
      const dy = Math.sin(a) * sizePx;
      this.drawPixelLine('color', cx - dx, cy - dy, cx + dx, cy + dy, 9 * alpha + 2, inkColor, 0.94 * alpha);
      this.drawPixelLine('light', cx - dx * 0.92, cy - dy * 0.92, cx + dx * 0.92, cy + dy * 0.92, 5 * alpha + 1.5, glowColor, 0.95 * alpha);
      this.drawPixelLine('light', cx - dx * 0.7, cy - dy * 0.7, cx + dx * 0.7, cy + dy * 0.7, 2.5 * alpha + 1, coreColor, alpha);
    }
    this.drawPixelCrossSpark(cx, cy, sizePx * 0.65, glowColor, coreColor, alpha);
  }

  drawTalismanSlip(
    cx: number,
    cy: number,
    angle: number,
    bodyColor: string,
    glyphColor: string,
    alpha = 1,
  ): void {
    const dx = Math.cos(angle) * 11;
    const dy = Math.sin(angle) * 11;
    this.drawPixelLine('color', cx - dx, cy - dy, cx + dx, cy + dy, 10, INK_PALETTE.inkDeep, 0.95 * alpha);
    this.drawPixelLine('color', cx - dx * 0.82, cy - dy * 0.82, cx + dx * 0.82, cy + dy * 0.82, 7.5, bodyColor, 0.98 * alpha);
    this.drawPixelLine('light', cx - dx * 0.55, cy - dy * 0.55, cx + dx * 0.55, cy + dy * 0.55, 3, glyphColor, 0.95 * alpha);
  }

  /**
   * Sculpted multi-pixel lotus petal inspired by patch-gg/pixelfx weather/cherry-blossoms.
   */
  drawLotusPetal(
    cx: number,
    cy: number,
    angle: number,
    lenPx: number,
    bodyColor: string,
    glowColor: string,
    alpha = 1,
  ): void {
    const ux = Math.cos(angle);
    const uy = Math.sin(angle);
    const nx = -uy;
    const ny = ux;
    const p0 = { x: cx - ux * lenPx * 0.65, y: cy - uy * lenPx * 0.65 };
    const pm = { x: cx + nx * lenPx * 0.22, y: cy + ny * lenPx * 0.22 };
    const p1 = { x: cx + ux * lenPx * 0.72, y: cy + uy * lenPx * 0.72 };
    const pts = [p0, pm, p1];
    this.drawTaperedRibbon('color', pts, [2.2, lenPx * 0.58, 1.4], INK_PALETTE.inkDeep, 0.88 * alpha);
    this.drawTaperedRibbon('color', pts, [1.5, lenPx * 0.42, 1.1], bodyColor, 0.95 * alpha);
    this.drawTaperedRibbon('light', [pm, p1], [lenPx * 0.26, 1.0], glowColor, 0.96 * alpha);
  }

  /**
   * Tapered lunar crescent wave oriented along `aimAngle` (default East = 0).
   */
  drawOrientedCrescentWave(
    cx: number,
    cy: number,
    rxAlong: number,
    ryPerp: number,
    aimAngle: number,
    startRelAng: number,
    endRelAng: number,
    maxWidthPx: number,
    edgeColor: string,
    midColor: string,
    coreColor: string,
    alpha = 1,
  ): void {
    const ux = Math.cos(aimAngle);
    const uy = Math.sin(aimAngle);
    const nx = -uy;
    const ny = ux;
    const steps = 22;
    const outerPts: { x: number; y: number }[] = [];
    const outerWs: number[] = [];
    const wakePts: { x: number; y: number }[] = [];
    const wakeWs: number[] = [];
    const corePts: { x: number; y: number }[] = [];
    const coreWs: number[] = [];
    for (let i = 0; i <= steps; i += 1) {
      const u = i / steps;
      const ang = lerp(startRelAng, endRelAng, u);
      const env = Math.sin(Math.pow(u, 0.82) * Math.PI);
      const ca = Math.cos(ang);
      const sa = Math.sin(ang);

      const ox = ca * rxAlong;
      const oy = sa * ryPerp;
      outerPts.push({ x: cx + ux * ox + nx * oy, y: cy + uy * ox + ny * oy });
      outerWs.push(maxWidthPx * env + 1.8);

      const wx = ca * (rxAlong - maxWidthPx * 0.72);
      const wy = sa * (ryPerp - maxWidthPx * 0.45);
      wakePts.push({ x: cx + ux * wx + nx * wy, y: cy + uy * wx + ny * wy });
      wakeWs.push(maxWidthPx * 1.35 * env + 2.5);

      const kx = ca * (rxAlong + maxWidthPx * 0.16);
      const ky = sa * (ryPerp + maxWidthPx * 0.1);
      corePts.push({ x: cx + ux * kx + nx * ky, y: cy + uy * kx + ny * ky });
      coreWs.push(maxWidthPx * 0.44 * env + 1.2);
    }
    this.drawTaperedRibbon('color', wakePts, wakeWs, INK_PALETTE.jadeDeep, 0.46 * alpha, true);
    this.drawTaperedRibbon('color', outerPts, outerWs.map((w) => w + 4), INK_PALETTE.inkDeep, 0.92 * alpha);
    this.drawTaperedRibbon('color', outerPts, outerWs, edgeColor, 0.92 * alpha);
    this.drawTaperedRibbon('light', outerPts, outerWs.map((w) => w * 0.64), midColor, 0.9 * alpha);
    this.drawTaperedRibbon('light', corePts, coreWs, coreColor, 0.98 * alpha, false);
  }

  /**
   * Backward-compatible East-facing crescent wave wrapper.
   */
  drawCrescentWave(
    cx: number,
    cy: number,
    rxPx: number,
    ryPx: number,
    startAng: number,
    endAng: number,
    maxWidthPx: number,
    edgeColor: string,
    midColor: string,
    coreColor: string,
    alpha = 1,
  ): void {
    this.drawOrientedCrescentWave(
      cx,
      cy,
      rxPx,
      ryPx,
      0,
      startAng,
      endAng,
      maxWidthPx,
      edgeColor,
      midColor,
      coreColor,
      alpha,
    );
  }

  compositeTo(targetCtx: CanvasRenderingContext2D): void {
    targetCtx.save();
    targetCtx.imageSmoothingEnabled = false;
    targetCtx.globalCompositeOperation = 'source-over';
    targetCtx.drawImage(this.colorCanvas, 0, 0, this.gridW, this.gridH, 0, 0, this.width, this.height);
    targetCtx.globalCompositeOperation = 'lighter';
    targetCtx.drawImage(this.lightCanvas, 0, 0, this.gridW, this.gridH, 0, 0, this.width, this.height);
    targetCtx.restore();
  }
}

export interface PixelFxStrikeInput {
  actorKey: string;
  progress: number; // 0..1
  sweepSign: number;
  originX: number;
  originY: number;
  targetX: number;
  targetY: number;
  seed: number;
  targets?: Vec2[];
}

function resolveStrikeTargets(strike: PixelFxStrikeInput, aim: AimFrame): Vec2[] {
  if (strike.targets && strike.targets.length > 0) {
    return strike.targets;
  }
  const { targetX: tx, targetY: ty } = strike;
  if (strike.actorKey === 'player_sheng' || strike.actorKey === 'punisher') {
    return [
      { x: tx, y: ty },
      projectAlongAim(tx, ty, aim.ux, aim.uy, aim.nx, aim.ny, 82, 0),
      projectAlongAim(tx, ty, aim.ux, aim.uy, aim.nx, aim.ny, 164, 0),
    ];
  }
  if (
    strike.actorKey === 'shanxiao' ||
    strike.actorKey === 'boss_magistrate' ||
    strike.actorKey === 'elite_jiangshi' ||
    strike.actorKey === 'elite_ghost'
  ) {
    return [
      { x: tx, y: ty },
      projectAlongAim(tx, ty, aim.ux, aim.uy, aim.nx, aim.ny, 42, -44),
      projectAlongAim(tx, ty, aim.ux, aim.uy, aim.nx, aim.ny, 42, 44),
    ];
  }
  return [
    { x: tx, y: ty },
    projectAlongAim(tx, ty, aim.ux, aim.uy, aim.nx, aim.ny, 52, -64),
    projectAlongAim(tx, ty, aim.ux, aim.uy, aim.nx, aim.ny, 52, 64),
  ];
}

function computeClusterCenter(targets: Vec2[], fallbackX: number, fallbackY: number): Vec2 {
  if (!targets.length) return { x: fallbackX, y: fallbackY };
  let sx = 0;
  let sy = 0;
  for (const t of targets) {
    sx += t.x;
    sy += t.y;
  }
  return { x: sx / targets.length, y: sy / targets.length };
}

function computePiercingReach(origin: Vec2, targets: Vec2[], aim: AimFrame, bonusTail: number): number {
  let maxProj = aim.distance;
  for (const t of targets) {
    const proj = (t.x - origin.x) * aim.ux + (t.y - origin.y) * aim.uy;
    if (proj > maxProj) maxProj = proj;
  }
  return clamp(maxProj + bonusTail, 150, 468);
}

/**
 * Renders ground / back-layer PixelFX oriented directly toward the monster in full 360°.
 */
export function renderActorPixelFxBack(buf: PixelFxDualBuffer, strike: PixelFxStrikeInput): void {
  const { actorKey, progress: p, sweepSign, originX: ox, originY: oy, targetX: tx, targetY: ty } = strike;
  const rng = createSeededRng(strike.seed ^ 0x9e3779b9);
  const aim = computeAimFrame(ox, oy, tx, ty);
  const targets = resolveStrikeTargets(strike, aim);
  const cluster = computeClusterCenter(targets, tx, ty);

  if (actorKey === 'player_mortal') {
    const flightP = clamp((p - 0.12) / 0.41, 0, 1);
    if (p >= 0.08 && flightP < 1) {
      const u = easeOutQuad(flightP);
      const gx = lerp(ox + aim.ux * 36, tx - aim.ux * 8, u);
      const gy = lerp(oy + 10 + aim.uy * 20, ty + 10 - aim.uy * 8, u);
      buf.fillEllipse('light', gx, gy, 48, 20, INK_PALETTE.amber, 0.34);
      buf.fillEllipse('light', gx, gy, 22, 10, INK_PALETTE.amberBright, 0.46, false);
    }
    if (p >= 0.52) {
      const detP = clamp((p - 0.52) / 0.48, 0, 1);
      const fade = clamp(1 - detP, 0, 1);
      const r = 24 + easeOutCubic(detP) * 66;
      buf.fillEllipse('light', tx, ty + 10, r * 0.85, r * 0.4, INK_PALETTE.amber, 0.3 * fade);
      buf.strokeEllipseRing('color', tx, ty + 10, r, r * 0.46, 5, INK_PALETTE.amberDark, 0.86 * fade);
      buf.strokeEllipseRing('light', tx, ty + 10, r * 0.92, r * 0.42, 3, INK_PALETTE.amberBright, 0.92 * fade);
    }
  } else if (actorKey === 'player_sheng') {
    // Organic calligraphic dry-brush (飞白) ground ink-wake aimed strictly along the thrust ray!
    const phases = computeShengVfxPhases(p);
    if (phases.thrustAlpha > 0.02) {
      const maxReach = computePiercingReach({ x: ox, y: oy }, targets, aim, 44);
      const len = maxReach * phases.thrustReachFrac;
      const startOff = len * phases.tailDetachFrac;
      const wakePts: { x: number; y: number }[] = [];
      const wakeWs: number[] = [];
      for (let s = 0; s <= 12; s += 1) {
        const u = s / 12;
        const dist = lerp(startOff, len, u);
        const sway = Math.sin(u * Math.PI * 2.2) * 3.0;
        const pt = projectAlongAim(ox, oy + 10, aim.ux, aim.uy, aim.nx, aim.ny, 10 + dist, sway);
        wakePts.push(pt);
        const env = 0.25 + 0.75 * Math.sin(u * Math.PI);
        wakeWs.push((12 * env + 2) * phases.thrustAlpha);
      }
      buf.drawTaperedRibbon('color', wakePts, wakeWs, INK_PALETTE.inkDeep, 0.84 * phases.thrustAlpha);
      buf.drawTaperedRibbon(
        'light',
        wakePts.slice(1, -1),
        wakeWs.slice(1, -1).map((w) => w * 0.36),
        INK_PALETTE.bone,
        0.48 * phases.thrustAlpha,
      );
      // Back-foot brace dust arc behind thrust vector
      buf.strokeEllipseRing(
        'color',
        ox - aim.ux * 8,
        oy + 10 - aim.uy * 6,
        28 + phases.thrustReachFrac * 24,
        12 + phases.thrustReachFrac * 8,
        4,
        INK_PALETTE.inkSlate,
        0.72 * phases.thrustAlpha,
        aim.angle + 1.8,
        aim.angle + 4.4,
      );
    }
  } else if (actorKey === 'player_dan') {
    // Jade Ink Whirlpool & 8-Petal Blooming Lunar Lotus Array + exact target ripples
    const bloomP = easeOutCubic(clamp(p / 0.56, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.44) / 0.56, 0, 1);
    const poolRx = 42 + bloomP * 108;
    const poolRy = poolRx * 0.46;

    buf.fillEllipse('color', ox, oy + 10, poolRx * 0.86, poolRy * 0.86, INK_PALETTE.inkDeep, 0.56 * fade);
    buf.fillEllipse('color', ox, oy + 10, poolRx * 0.68, poolRy * 0.68, INK_PALETTE.jadeDeep, 0.62 * fade);
    buf.strokeEllipseRing('color', ox, oy + 10, poolRx, poolRy, 6, INK_PALETTE.jadeMid, 0.88 * fade);
    buf.strokeEllipseRing('light', ox, oy + 10, poolRx * 0.95, poolRy * 0.95, 3, INK_PALETTE.jadeBright, 0.84 * fade);
    buf.strokeEllipseRing('light', ox, oy + 10, poolRx * 0.54, poolRy * 0.54, 2.5, INK_PALETTE.moonCyan, 0.72 * fade, p * 4.5, p * 4.5 + 3.6);

    for (let arm = 0; arm < 3; arm += 1) {
      const pts: { x: number; y: number }[] = [];
      const ws: number[] = [];
      const baseA = (arm / 3) * Math.PI * 2 + p * 3.8 * sweepSign;
      for (let s = 0; s <= 12; s += 1) {
        const u = s / 12;
        const a = baseA + u * 2.5 * sweepSign;
        const r = lerp(16, poolRx * 0.88, u);
        pts.push({ x: ox + Math.cos(a) * r, y: oy + 10 + Math.sin(a) * r * 0.46 });
        ws.push((7.5 * Math.sin(u * Math.PI) + 1.6) * fade);
      }
      buf.drawTaperedRibbon('color', pts, ws, INK_PALETTE.jadeMid, 0.78 * fade);
      buf.drawTaperedRibbon('light', pts.slice(2), ws.slice(2).map((w) => w * 0.48), INK_PALETTE.jadeBright, 0.72 * fade);
    }

    const lotusR = (28 + bloomP * 82) * (0.9 + 0.1 * Math.sin(p * Math.PI));
    for (let k = 0; k < 8; k += 1) {
      const ang = (k / 8) * Math.PI * 2 + p * 0.85 * sweepSign;
      const tipX = ox + Math.cos(ang) * lotusR;
      const tipY = oy + 10 + Math.sin(ang) * lotusR * 0.46;
      const midX = ox + Math.cos(ang) * (lotusR * 0.52);
      const midY = oy + 10 + Math.sin(ang) * (lotusR * 0.52 * 0.46);
      const leftX = ox + Math.cos(ang - 0.24) * (lotusR * 0.66);
      const leftY = oy + 10 + Math.sin(ang - 0.24) * (lotusR * 0.66 * 0.46);
      const rightX = ox + Math.cos(ang + 0.24) * (lotusR * 0.66);
      const rightY = oy + 10 + Math.sin(ang + 0.24) * (lotusR * 0.66 * 0.46);
      buf.drawPixelLine('color', midX, midY, leftX, leftY, 3, INK_PALETTE.jadeDeep, 0.85 * fade);
      buf.drawPixelLine('color', midX, midY, rightX, rightY, 3, INK_PALETTE.jadeDeep, 0.85 * fade);
      buf.drawPixelLine('light', leftX, leftY, tipX, tipY, 2.5, INK_PALETTE.jadeBright, 0.76 * fade);
      buf.drawPixelLine('light', rightX, rightY, tipX, tipY, 2.5, INK_PALETTE.jadeBright, 0.76 * fade);
    }

    if (p >= 0.22) {
      const trP = easeOutCubic(clamp((p - 0.22) / 0.46, 0, 1));
      const trFade = clamp(1 - (p - 0.26) / 0.74, 0, 1);
      targets.forEach((pt, idx) => {
        const localP = easeOutCubic(clamp((trP - idx * 0.07) / 0.84, 0, 1));
        if (localP <= 0.02) return;
        const rr = 14 + localP * 44;
        buf.strokeEllipseRing('color', pt.x, pt.y + 8, rr, rr * 0.46, 4, INK_PALETTE.jadeMid, 0.86 * trFade);
        buf.strokeEllipseRing('light', pt.x, pt.y + 8, rr * 0.84, rr * 0.39, 2.5, INK_PALETTE.moonCyan, 0.92 * trFade);
      });
    }
  } else if (actorKey === 'wolf') {
    // Shadow-step dark ink paw-prints trailing directly along the 2D pounce vector
    const dashP = clamp((p - 0.06) / 0.32, 0, 1);
    const fade = clamp(1 - Math.max(0, p - 0.34) / 0.62, 0, 1);
    const travel = Math.max(32, aim.distance - 76);
    for (let i = 0; i < 4; i += 1) {
      const frac = i / 4;
      if (frac > dashP) break;
      const lat = i % 2 === 0 ? -7 : 7;
      const pt = projectAlongAim(ox, oy + 10, aim.ux, aim.uy, aim.nx, aim.ny, 14 + travel * frac, lat);
      buf.fillEllipse('color', pt.x, pt.y, 13, 5.5, INK_PALETTE.inkDeep, 0.74 * fade);
      buf.fillDisc('light', pt.x, pt.y, 3.5, INK_PALETTE.greyLight, 0.45 * fade);
    }
  } else if (actorKey === 'boar') {
    // Rotated 360° telegraphed charge corridor with animated chevrons pointing straight at monster!
    const chargeP = clamp(p / 0.42, 0, 1);
    const fade = p < 0.42 ? 1 : clamp(1 - (p - 0.42) / 0.34, 0, 1);
    const laneLen = clamp(aim.distance + 36, 130, 355);
    const laneHalf = 34;
    const sL = projectAlongAim(ox, oy, aim.ux, aim.uy, aim.nx, aim.ny, 16, -laneHalf);
    const eL = projectAlongAim(ox, oy, aim.ux, aim.uy, aim.nx, aim.ny, 16 + laneLen, -laneHalf);
    const sR = projectAlongAim(ox, oy, aim.ux, aim.uy, aim.nx, aim.ny, 16, laneHalf);
    const eR = projectAlongAim(ox, oy, aim.ux, aim.uy, aim.nx, aim.ny, 16 + laneLen, laneHalf);
    buf.drawPixelLine('color', sL.x, sL.y, eL.x, eL.y, 3.5, INK_PALETTE.boneDark, 0.78 * fade);
    buf.drawPixelLine('color', sR.x, sR.y, eR.x, eR.y, 3.5, INK_PALETTE.boneDark, 0.78 * fade);
    for (let d = 42; d < laneLen - 12; d += 46) {
      const p0 = projectAlongAim(ox, oy, aim.ux, aim.uy, aim.nx, aim.ny, d, -laneHalf + 7);
      const p1 = projectAlongAim(ox, oy, aim.ux, aim.uy, aim.nx, aim.ny, d, laneHalf - 7);
      buf.drawPixelLine('color', p0.x, p0.y, p1.x, p1.y, 2.2, INK_PALETTE.amberDark, 0.24 * fade);
    }
    const chevSpan = Math.max(48, laneLen - 34);
    for (let i = 0; i < 4; i += 1) {
      const cd = 32 + ((i * (chevSpan / 4) + chargeP * 210) % chevSpan);
      const tip = projectAlongAim(ox, oy, aim.ux, aim.uy, aim.nx, aim.ny, cd + 10, 0);
      const wingL = projectAlongAim(ox, oy, aim.ux, aim.uy, aim.nx, aim.ny, cd - 12, -16);
      const wingR = projectAlongAim(ox, oy, aim.ux, aim.uy, aim.nx, aim.ny, cd - 12, 16);
      buf.drawPixelLine('light', wingL.x, wingL.y, tip.x, tip.y, 4, INK_PALETTE.amberBright, 0.94 * fade);
      buf.drawPixelLine('light', wingR.x, wingR.y, tip.x, tip.y, 4, INK_PALETTE.amberBright, 0.94 * fade);
    }
  } else if (actorKey === 'treant') {
    // Dark-bark + sage-moss creeping root tendrils snaking straight from treant to monster
    const grow = easeOutCubic(clamp(p / 0.45, 0, 1));
    const fade = p > 0.78 ? clamp(1 - (p - 0.78) / 0.22, 0, 1) : 1;
    const rx = 94 * grow;
    const ry = 46 * grow;
    buf.fillEllipse('color', tx, ty + 10, rx * 0.92, ry * 0.92, INK_PALETTE.inkDeep, 0.48 * fade);
    buf.strokeEllipseRing('color', tx, ty + 10, rx, ry, 6.5, INK_PALETTE.sageDark, 0.94 * fade);
    buf.strokeEllipseRing('light', tx, ty + 10, rx * 0.93, ry * 0.93, 3.5, INK_PALETTE.sageLight, 0.88 * fade);
    buf.strokeEllipseRing('light', tx, ty + 10, rx * 0.62, ry * 0.62, 2.5, INK_PALETTE.bone, 0.56 * fade);
    for (let r = -1; r <= 1; r += 1) {
      const pts: { x: number; y: number }[] = [];
      const ws: number[] = [];
      for (let s = 0; s <= 12; s += 1) {
        const u = (s / 12) * grow;
        const fwd = lerp(22, aim.distance, u);
        const lat = r * 18 * u + Math.sin(u * Math.PI * 3.5 + r * 2.1) * 14;
        pts.push(projectAlongAim(ox, oy + 10, aim.ux, aim.uy, aim.nx, aim.ny, fwd, lat));
        ws.push(lerp(12, 3.5, s / 12));
      }
      buf.drawTaperedRibbon('color', pts, ws, INK_PALETTE.inkDeep, 0.95 * fade);
      buf.drawTaperedRibbon('color', pts, ws.map((w) => w * 0.74), '#3A4A3E', 0.94 * fade);
      buf.drawTaperedRibbon('light', pts, ws.map((w) => w * 0.38), INK_PALETTE.sageLight, 0.62 * fade);
    }
  } else if (actorKey === 'ghost') {
    const mistP = easeOutCubic(clamp(p / 0.65, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.35) / 0.65, 0, 1);
    buf.strokeEllipseRing('color', ox + aim.ux * 8, oy + 10, 26 + mistP * 44, 11 + mistP * 18, 4.5, INK_PALETTE.sageDark, 0.58 * fade);
    buf.strokeEllipseRing('light', ox + aim.ux * 8, oy + 10, 18 + mistP * 32, 8 + mistP * 14, 2.5, INK_PALETTE.sageLight, 0.52 * fade, p * 3, p * 3 + 4.4);
    if (p >= 0.52) {
      const impP = clamp((p - 0.52) / 0.48, 0, 1);
      const r = lerp(74, 14, easeOutCubic(impP));
      buf.strokeEllipseRing('light', tx, ty + 10, r, r * 0.45, 4, INK_PALETTE.sageLight, 0.88 * (1 - impP));
    }
  } else if (actorKey === 'jiangshi') {
    const hop1Fade = clamp(1 - p / 0.48, 0, 1);
    const contactDist = Math.max(24, aim.distance - 66);
    if (hop1Fade > 0.02) {
      buf.strokeEllipseRing('color', ox + aim.ux * 14, oy + 12 + aim.uy * 10, 22 + p * 60, 10 + p * 24, 4.5, INK_PALETTE.boneDark, 0.74 * hop1Fade);
    }
    if (p >= 0.22) {
      const hop2P = clamp((p - 0.22) / 0.5, 0, 1);
      const hop2Fade = clamp(1 - hop2P, 0, 1);
      const midPt = projectAlongAim(ox, oy + 12, aim.ux, aim.uy, aim.nx, aim.ny, contactDist * 0.55, 0);
      const landPt = projectAlongAim(ox, oy + 12, aim.ux, aim.uy, aim.nx, aim.ny, contactDist, 0);
      buf.strokeEllipseRing('color', midPt.x, midPt.y, 18 + hop2P * 50, 8 + hop2P * 20, 4, INK_PALETTE.inkSlate, 0.72 * hop2Fade);
      buf.strokeEllipseRing('light', landPt.x, landPt.y, 16 + hop2P * 58, 8 + hop2P * 24, 3, INK_PALETTE.sageLight, 0.58 * hop2Fade);
    }
  } else if (actorKey === 'shanxiao') {
    const warnP = clamp(p / 0.46, 0, 1);
    const fade = p > 0.84 ? clamp(1 - (p - 0.84) / 0.16, 0, 1) : 1;
    const maxR = 132;
    const cx = cluster.x;
    const cy = cluster.y + 10;
    buf.fillEllipse('color', cx, cy, maxR * 0.95, maxR * 0.54, INK_PALETTE.vermilionDark, 0.26 * fade);
    buf.strokeEllipseRing('color', cx, cy, maxR, maxR * 0.56, 7, INK_PALETTE.vermilionDark, 0.94 * fade);
    buf.strokeEllipseRing('light', cx, cy, maxR, maxR * 0.56, 4, INK_PALETTE.vermilionBright, 0.94 * fade);
    buf.strokeEllipseRing('light', cx, cy, maxR * warnP, maxR * 0.56 * warnP, 4.5, INK_PALETTE.vermilion, 0.82 * fade);
    if (p >= 0.45) {
      const crackA = clamp(1 - (p - 0.45) / 0.55, 0, 1);
      for (let i = 0; i < 10; i += 1) {
        const ang = (i / 10) * Math.PI * 2 + 0.18 + (rng() - 0.5) * 0.14;
        const len = maxR * (0.68 + rng() * 0.34);
        const mx = cx + Math.cos(ang) * len * 0.52;
        const my = cy + Math.sin(ang) * len * 0.28;
        const ex = cx + Math.cos(ang + 0.16) * len;
        const ey = cy + Math.sin(ang + 0.16) * len * 0.54;
        buf.drawPixelLine('color', cx, cy, mx, my, 7, INK_PALETTE.inkDeep, 0.96 * crackA);
        buf.drawPixelLine('light', cx, cy, mx, my, 3, INK_PALETTE.vermilion, 0.88 * crackA);
        buf.drawPixelLine('light', mx, my, ex, ey, 4.5, INK_PALETTE.vermilionBright, 0.95 * crackA);
      }
    }
  } else if (actorKey === 'boss_magistrate') {
    const sealP = clamp(p / 0.54, 0, 1);
    const fade = p > 0.88 ? clamp(1 - (p - 0.88) / 0.12, 0, 1) : 1;
    const cx = cluster.x;
    const cy = cluster.y + 8;
    const r = 118 * easeOutCubic(clamp(sealP * 1.3, 0, 1));
    buf.fillEllipse('color', cx, cy, r * 0.9, r * 0.52, INK_PALETTE.vermilionDark, 0.28 * fade);
    buf.strokeEllipseRing('color', cx, cy, r, r * 0.56, 7, INK_PALETTE.vermilionDark, 0.95 * fade);
    buf.strokeEllipseRing('light', cx, cy, r, r * 0.56, 4, INK_PALETTE.vermilionBright, 0.96 * fade);
    buf.strokeEllipseRing('light', cx, cy, r * 0.74, r * 0.42, 3.5, INK_PALETTE.amberBright, 0.82 * fade);
    for (let k = 0; k < 12; k += 1) {
      const a = p * 3.6 + (k / 12) * Math.PI * 2;
      const x0 = cx + Math.cos(a) * r * 0.76;
      const y0 = cy + Math.sin(a) * r * 0.43;
      const x1 = cx + Math.cos(a) * r * 1.1;
      const y1 = cy + Math.sin(a) * r * 0.62;
      buf.drawPixelLine('light', x0, y0, x1, y1, 3.5, k % 3 === 0 ? INK_PALETTE.amberBright : INK_PALETTE.vermilionBright, 0.92 * fade);
    }
  } else if (actorKey === 'wisp_caster') {
    const castP = easeOutCubic(clamp(p / 0.52, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.45) / 0.55, 0, 1);
    const r = 24 + castP * 56;
    buf.strokeEllipseRing('color', ox + aim.ux * 10, oy + 10, r, r * 0.45, 4.5, INK_PALETTE.jadeDeep, 0.84 * fade);
    buf.strokeEllipseRing('light', ox + aim.ux * 10, oy + 10, r * 0.9, r * 0.41, 2.8, INK_PALETTE.jadeBright, 0.88 * fade, p * 4, p * 4 + 4.8);
    if (p >= 0.44) {
      const impP = easeOutCubic(clamp((p - 0.44) / 0.52, 0, 1));
      const impF = clamp(1 - impP, 0, 1);
      targets.forEach((pt) => {
        const rr = 14 + impP * 44;
        buf.strokeEllipseRing('color', pt.x, pt.y + 8, rr, rr * 0.46, 4, INK_PALETTE.jadeMid, 0.82 * impF);
        buf.strokeEllipseRing('light', pt.x, pt.y + 8, rr * 0.8, rr * 0.37, 2.5, INK_PALETTE.moonCyan, 0.9 * impF);
      });
    }
  } else if (actorKey === 'elite_ghost') {
    const surgeP = easeOutCubic(clamp(p / 0.45, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.42) / 0.58, 0, 1);
    const cx = lerp(ox + aim.ux * 22, cluster.x, surgeP);
    const cy = lerp(oy + 10 + aim.uy * 16, cluster.y + 10, surgeP);
    const r = 34 + surgeP * 90;
    buf.fillEllipse('color', cx, cy, r * 0.86, r * 0.44, INK_PALETTE.vermilionDark, 0.3 * fade);
    buf.strokeEllipseRing('color', cx, cy, r, r * 0.48, 6, INK_PALETTE.vermilion, 0.9 * fade);
    buf.strokeEllipseRing('light', cx, cy, r * 0.78, r * 0.38, 3.2, INK_PALETTE.vermilionBright, 0.92 * fade, p * 5, p * 5 + 4.2);
  } else if (actorKey === 'elite_jiangshi') {
    const slamP = clamp((p - 0.32) / 0.64, 0, 1);
    const fade = p < 0.32 ? 0.75 : clamp(1 - slamP, 0, 1);
    const cx = cluster.x;
    const cy = cluster.y + 10;
    const r = p < 0.32 ? 28 + (p / 0.32) * 72 : 94 + easeOutCubic(slamP) * 46;
    buf.fillEllipse('color', cx, cy, r * 0.9, r * 0.5, INK_PALETTE.vermilionDark, 0.28 * fade);
    buf.strokeEllipseRing('color', cx, cy, r, r * 0.54, 6.5, INK_PALETTE.vermilionDark, 0.92 * fade);
    buf.strokeEllipseRing('light', cx, cy, r * 0.92, r * 0.5, 3.8, INK_PALETTE.vermilionBright, 0.96 * fade);
    buf.strokeEllipseRing('light', cx, cy, r * 0.64, r * 0.35, 2.8, INK_PALETTE.amberBright, 0.84 * fade);
  } else if (actorKey === 'punisher') {
    const chainP = easeOutCubic(clamp(p / 0.42, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.48) / 0.52, 0, 1);
    const maxReach = computePiercingReach({ x: ox, y: oy }, targets, aim, 34);
    const reach = maxReach * chainP;
    const p0 = projectAlongAim(ox, oy + 10, aim.ux, aim.uy, aim.nx, aim.ny, 16, 0);
    const p1 = projectAlongAim(ox, oy + 10, aim.ux, aim.uy, aim.nx, aim.ny, 16 + reach, 0);
    buf.drawPixelLine('color', p0.x, p0.y, p1.x, p1.y, 16 * fade + 3, INK_PALETTE.inkDeep, 0.84 * fade);
    buf.drawPixelLine('light', p0.x, p0.y, p1.x, p1.y, 5 * fade + 1.5, INK_PALETTE.vermilionBright, 0.88 * fade);
  } else if (actorKey === 'white_stranger') {
    const bloomP = easeOutCubic(clamp(p / 0.55, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.42) / 0.58, 0, 1);
    const r = 34 + bloomP * 100;
    buf.fillEllipse('color', ox + aim.ux * 8, oy + 10, r * 0.84, r * 0.42, INK_PALETTE.inkDeep, 0.5 * fade);
    buf.strokeEllipseRing('color', ox + aim.ux * 8, oy + 10, r, r * 0.46, 5, INK_PALETTE.greyLight, 0.84 * fade);
    buf.strokeEllipseRing('light', ox + aim.ux * 8, oy + 10, r * 0.88, r * 0.4, 2.8, INK_PALETTE.moonCyan, 0.88 * fade);
  }
}

/**
 * Renders bespoke, high-impact foreground Dual-Buffer PixelFX aimed straight at the monster in 360° for all 15 actors.
 */
export function renderActorPixelFxFront(buf: PixelFxDualBuffer, strike: PixelFxStrikeInput): void {
  const { actorKey, progress: p, sweepSign, originX: ox, originY: oy, targetX: tx, targetY: ty } = strike;
  const rng = createSeededRng(strike.seed);
  const aim = computeAimFrame(ox, oy, tx, ty);
  const targets = resolveStrikeTargets(strike, aim);
  const cluster = computeClusterCenter(targets, tx, ty);
  const weaponOrigin = computeDirectionalWeaponOrigin(actorKey, ox, oy, aim.ux, aim.uy);

  if (actorKey === 'player_mortal') {
    // 提灯少年 · 引灯焚火（360°定向单体金焰火球 + 沿反方向曳尾双螺旋龙尾 + 8瓣莲焰爆裂 · 严禁朱砂）
    const muzzleX = weaponOrigin.x;
    const muzzleY = weaponOrigin.y;
    const hitX = tx - aim.ux * 6;
    const hitY = ty - 28 - aim.uy * 4;
    const shotAim = computeAimFrame(muzzleX, muzzleY, hitX, hitY);

    // Stage 1 (0% -> 24%): Inward ember vortex pull into lantern mouth
    const pullP = clamp(p / 0.24, 0, 1);
    const pullFade = clamp(1 - pullP, 0, 1);
    if (pullFade > 0.02) {
      const rr = lerp(36, 8, easeOutCubic(pullP));
      buf.strokeEllipseRing('color', muzzleX, muzzleY, rr, rr, 4.5, INK_PALETTE.amberDark, 0.85 * pullFade);
      buf.strokeEllipseRing('light', muzzleX, muzzleY, rr * 0.9, rr * 0.9, 3, INK_PALETTE.amberBright, 0.96 * pullFade);
      for (let k = 0; k < 8; k += 1) {
        const ang = (k / 8) * Math.PI * 2 + pullP * 2.4;
        const d0 = lerp(50, 8, easeOutCubic(pullP));
        const d1 = d0 + 14;
        buf.drawPixelLine(
          'light',
          muzzleX + Math.cos(ang) * d0,
          muzzleY + Math.sin(ang) * d0,
          muzzleX + Math.cos(ang) * d1,
          muzzleY + Math.sin(ang) * d1,
          3.5,
          k % 2 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.amberBright,
          0.95 * pullFade,
        );
      }
      buf.drawPixelCrossSpark(
        muzzleX + shotAim.ux * 4,
        muzzleY + shotAim.uy * 4,
        22 * (1 - Math.abs(pullP - 0.55) * 1.6),
        INK_PALETTE.amberBright,
        INK_PALETTE.boneBright,
        0.98,
      );
    }

    // Stage 2 (14% -> 53%): Blazing Twin-Helix Dragon-Comet Fireball flying strictly along shotAim!
    const flightP = clamp((p - 0.14) / 0.39, 0, 1);
    if (p >= 0.14 && flightP < 1) {
      const t = easeOutQuad(flightP);
      const sway = Math.sin(flightP * Math.PI * 2.2) * 3.5;
      const fx = lerp(muzzleX, hitX, t) + shotAim.nx * sway;
      const fy = lerp(muzzleY, hitY, t) + shotAim.ny * sway;
      const tailScale = clamp(shotAim.distance / 220, 0.55, 1.0);

      for (const hSign of [-1, 1]) {
        const hPts: { x: number; y: number }[] = [];
        const hWs: number[] = [];
        for (let s = 0; s <= 14; s += 1) {
          const frac = s / 14;
          const back = -frac * 126 * tailScale;
          const lat = Math.sin(p * 44 - frac * 10.5) * frac * 13 * hSign;
          hPts.push(projectAlongAim(fx, fy, shotAim.ux, shotAim.uy, shotAim.nx, shotAim.ny, back, lat));
          hWs.push(lerp(14, 2.5, frac));
        }
        buf.drawTaperedRibbon('color', hPts, hWs, INK_PALETTE.amberDark, 0.86);
        buf.drawTaperedRibbon('light', hPts.slice(0, 10), hWs.slice(0, 10).map((w) => w * 0.62), hSign > 0 ? INK_PALETTE.amberBright : INK_PALETTE.amber, 0.94);
      }

      const corePts: { x: number; y: number }[] = [];
      const coreWs: number[] = [];
      for (let s = 0; s <= 10; s += 1) {
        const frac = s / 10;
        const back = -frac * 98 * tailScale;
        const lat = Math.cos(p * 36 - frac * 6) * frac * 3.5;
        corePts.push(projectAlongAim(fx, fy, shotAim.ux, shotAim.uy, shotAim.nx, shotAim.ny, back, lat));
        coreWs.push(lerp(20, 3, frac));
      }
      buf.drawTaperedRibbon('color', corePts, coreWs, INK_PALETTE.amber, 0.96, false);
      buf.drawTaperedRibbon('light', corePts.slice(0, 7), coreWs.slice(0, 7).map((w) => w * 0.56), INK_PALETTE.boneBright, 0.96, false);

      for (let k = 0; k < 14; k += 1) {
        const phase = (p * 5.8 + rng()) % 1;
        const sp = projectAlongAim(
          fx,
          fy,
          shotAim.ux,
          shotAim.uy,
          shotAim.nx,
          shotAim.ny,
          -12 - phase * 112 * tailScale,
          (rng() - 0.5) * 40 * phase,
        );
        buf.fillDisc('light', sp.x, sp.y, 3.2 * (1 - phase * 0.45), k % 3 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.amberBright, 0.95 * (1 - phase));
      }

      const pulse = 1 + 0.14 * Math.sin(p * 52);
      buf.fillDisc('color', fx - shotAim.ux * 2, fy - shotAim.uy * 2, 18.5 * pulse, INK_PALETTE.amberDark, 0.92, false);
      buf.fillDisc('color', fx, fy, 14.5 * pulse, INK_PALETTE.amber, 1.0, false);
      buf.fillDisc('light', fx, fy, 27 * pulse, INK_PALETTE.amber, 0.48);
      buf.fillDisc('light', fx + shotAim.ux * 2, fy + shotAim.uy * 2, 12.5 * pulse, INK_PALETTE.amberBright, 1.0, false);
      buf.fillDisc('light', fx + shotAim.ux * 4, fy + shotAim.uy * 4, 7.5, INK_PALETTE.boneBright, 1.0, false);
      buf.drawPixelCrossSpark(fx + shotAim.ux * 5, fy + shotAim.uy * 5, 19 * pulse, INK_PALETTE.amberBright, INK_PALETTE.boneBright, 0.94);
    }

    // Stage 3 (52% -> 100%): Solid incandescent core + 8-Petal Lotus Ember Detonation!
    if (p >= 0.52) {
      const detP = clamp((p - 0.52) / 0.48, 0, 1);
      const detFade = clamp(1 - detP, 0, 1);
      const r = 18 + easeOutCubic(detP) * 68;

      buf.fillDisc('color', hitX, hitY, r * 0.62, INK_PALETTE.amberDark, 0.58 * detFade);
      buf.strokeEllipseRing('color', hitX, hitY, r, r, 7 * detFade + 2, INK_PALETTE.amber, 0.92 * detFade);
      buf.strokeEllipseRing('light', hitX, hitY, r * 0.96, r * 0.96, 5 * detFade + 1.5, INK_PALETTE.amberBright, 0.98 * detFade);
      buf.strokeEllipseRing('light', hitX, hitY, r * 0.64, r * 0.64, 3 * detFade + 1, INK_PALETTE.boneBright, 0.88 * detFade);
      buf.fillDisc('light', hitX, hitY, r * 0.36, INK_PALETTE.amberBright, 0.85 * detFade, detP > 0.35);
      buf.fillDisc('light', hitX, hitY, r * 0.22, INK_PALETTE.boneBright, 0.96 * detFade, false);

      for (let k = 0; k < 8; k += 1) {
        const ang = (k / 8) * Math.PI * 2 + detP * 0.65;
        const inner = r * 0.24;
        const outer = r * (1.02 + (k % 2) * 0.22);
        const mx = hitX + Math.cos(ang + 0.16) * (inner + outer) * 0.52;
        const my = hitY + Math.sin(ang + 0.16) * (inner + outer) * 0.52;
        buf.drawTaperedRibbon(
          'light',
          [
            { x: hitX + Math.cos(ang) * inner, y: hitY + Math.sin(ang) * inner },
            { x: mx, y: my },
            { x: hitX + Math.cos(ang) * outer, y: hitY + Math.sin(ang) * outer },
          ],
          [8 * detFade + 1, 5 * detFade + 1, 1.5],
          k % 2 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.amberBright,
          0.96 * detFade,
        );
      }
      for (let k = 0; k < 10; k += 1) {
        const ex = hitX + (rng() - 0.5) * 96;
        const ey = hitY + 12 - detP * (65 + rng() * 55);
        buf.fillDisc('light', ex, ey, 3.2, k % 2 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.amberBright, 0.92 * detFade);
      }
      buf.drawPixelCrossSpark(hitX, hitY, 34 * detFade, INK_PALETTE.amberBright, INK_PALETTE.boneBright, detFade);
    }
  } else if (actorKey === 'player_sheng') {
    // 武生（阳面）· 游龙惊鸿（360°箭步直刺：收腰剑尖闪芒 -> 沿aim直刺墨钢穿云枪 -> 3道法向破空音爆环 -> 三连贯星X斩）
    const sx = weaponOrigin.x;
    const sy = weaponOrigin.y;
    const phases = computeShengVfxPhases(p);
    const thrustTarget = { x: tx, y: ty - 34 };
    const thrustAim = computeAimFrame(sx, sy, thrustTarget.x, thrustTarget.y);
    const maxReach = computePiercingReach(
      { x: sx, y: sy },
      targets.map((t) => ({ x: t.x, y: t.y - 34 })),
      thrustAim,
      44,
    );

    // Phase 1 (0% -> 22%): Tight waist-chamber sword-tip flash right at thrust hand
    if (phases.hiltAlpha > 0.02) {
      const fP = clamp(p / 0.22, 0, 1);
      buf.drawPixelCrossSpark(sx, sy, 32 * phases.hiltAlpha + 4, INK_PALETTE.bone, INK_PALETTE.boneBright, phases.hiltAlpha);
      buf.strokeEllipseRing('light', sx, sy, lerp(28, 6, fP), lerp(28, 6, fP), 3, INK_PALETTE.boneBright, 0.9 * phases.hiltAlpha);
    }

    // Phase 2 & 3 (8% -> 100%): Unbroken hilt-rooted linear thrust lance aimed dead-on at monster!
    if (phases.thrustAlpha > 0.02) {
      const reach = maxReach * phases.thrustReachFrac;
      const startOff = reach * phases.tailDetachFrac;
      const beamFade = phases.thrustAlpha;
      const pts: { x: number; y: number }[] = [];
      const inkW: number[] = [];
      const steelW: number[] = [];
      const coreW: number[] = [];
      for (let i = 0; i <= 16; i += 1) {
        const u = i / 16;
        const dist = lerp(startOff, reach, u);
        const jitter = Math.sin(u * Math.PI * 5 + p * 30) * 1.9 * (1 - u);
        pts.push(projectAlongAim(sx, sy, thrustAim.ux, thrustAim.uy, thrustAim.nx, thrustAim.ny, dist, jitter));
        const rootBoost = (1 - u) * 0.42 * (1 - phases.tailDetachFrac);
        const env = clamp(rootBoost + Math.pow(Math.sin(u * Math.PI), 0.72), 0.08, 1.05);
        inkW.push(Math.max(3, (28 * env + 4) * beamFade));
        steelW.push(Math.max(2, (16 * env + 2.5) * beamFade));
        coreW.push(Math.max(1.5, (9.5 * env + 2) * beamFade));
      }
      buf.drawTaperedRibbon('color', pts, inkW, INK_PALETTE.inkDeep, 0.96 * beamFade, false);
      buf.drawTaperedRibbon('color', pts, steelW, INK_PALETTE.greyLight, 0.88 * beamFade, false);
      buf.drawTaperedRibbon('light', pts, coreW, INK_PALETTE.boneBright, 1.0 * beamFade, false);

      // Luminous sword-hilt guard collar anchored straight onto thrust hand
      if (phases.collarAlpha > 0.02) {
        const cPt = projectAlongAim(sx, sy, thrustAim.ux, thrustAim.uy, thrustAim.nx, thrustAim.ny, 5, 0);
        buf.fillDisc('light', cPt.x, cPt.y, 10.5 * phases.collarAlpha + 3, INK_PALETTE.boneBright, 0.9 * phases.collarAlpha, false);
        buf.strokeOrientedRing(
          'light',
          cPt.x + thrustAim.ux * 2,
          cPt.y + thrustAim.uy * 2,
          10,
          18 * phases.collarAlpha + 4,
          thrustAim.angle,
          3,
          INK_PALETTE.bone,
          0.86 * phases.collarAlpha,
          -1.15,
          1.15,
        );
      }

      // 3 razor-sharp perpendicular sonic wind-rings oriented strictly along thrustAim.angle!
      [0.24, 0.56, 0.84].forEach((ratio, idx) => {
        if (phases.thrustReachFrac < ratio * 0.74) return;
        const ringGrow = clamp((phases.thrustReachFrac - ratio * 0.62) * 2.3, 0, 1);
        const rx = 16 + ringGrow * 13;
        const ry = 22 + ringGrow * (32 - idx * 4);
        const rc = projectAlongAim(sx, sy, thrustAim.ux, thrustAim.uy, thrustAim.nx, thrustAim.ny, reach * ratio, 0);
        buf.strokeOrientedRing(
          'color',
          rc.x - thrustAim.ux * 4,
          rc.y - thrustAim.uy * 4,
          rx,
          ry,
          thrustAim.angle,
          5 * beamFade + 1.5,
          INK_PALETTE.inkDeep,
          0.88 * beamFade,
          -1.08,
          1.08,
        );
        buf.strokeOrientedRing(
          'light',
          rc.x,
          rc.y,
          rx,
          ry,
          thrustAim.angle,
          3.5 * beamFade + 1,
          INK_PALETTE.boneBright,
          0.96 * beamFade,
          -1.02,
          1.02,
        );
        buf.strokeOrientedRing(
          'light',
          rc.x - thrustAim.ux * 8,
          rc.y - thrustAim.uy * 8,
          rx * 0.72,
          ry * 0.76,
          thrustAim.angle,
          2.2 * beamFade + 0.8,
          INK_PALETTE.greyLight,
          0.72 * beamFade,
          -0.85,
          0.85,
        );
      });

      // Twin parallel supersonic wind needles flanking the thrust shaft
      for (const side of [-17, 17]) {
        const n0 = projectAlongAim(sx, sy, thrustAim.ux, thrustAim.uy, thrustAim.nx, thrustAim.ny, startOff + 10, side);
        const n1 = projectAlongAim(sx, sy, thrustAim.ux, thrustAim.uy, thrustAim.nx, thrustAim.ny, reach * 0.88, side * 0.45);
        buf.drawPixelLine('light', n0.x, n0.y, n1.x, n1.y, 2.8, INK_PALETTE.bone, 0.74 * beamFade);
      }

      const tipPt = projectAlongAim(sx, sy, thrustAim.ux, thrustAim.uy, thrustAim.nx, thrustAim.ny, reach + 10, 0);
      buf.drawPixelCrossSpark(tipPt.x, tipPt.y, 34 * beamFade, INK_PALETTE.bone, INK_PALETTE.boneBright, beamFade);
    }

    // Stage 3 (22% -> 100%): Triple Staggered X-Cross Star-Cuts locked onto ALL 3 linear piercing targets!
    if (p >= 0.22) {
      targets.forEach((tg, idx) => {
        const cp = clamp((p - 0.22 - idx * 0.07) / 0.54, 0, 1);
        if (cp <= 0 || cp >= 1) return;
        const ca = Math.sin(cp * Math.PI);
        const sz = lerp(18, 40, easeOutCubic(cp));
        buf.drawXSlash(tg.x, tg.y - 34, sz, thrustAim.angle + idx * 0.24, INK_PALETTE.inkDeep, INK_PALETTE.bone, INK_PALETTE.boneBright, ca);
      });
    }
  } else if (actorKey === 'player_dan') {
    // 青衣旦（阴面）· 青莲月斩 · 寒漪水袖阵（360°定向水袖扇扫 + 寒月大斩弧指向目标 · 零朱砂）
    const sweepP = easeOutCubic(clamp(p / 0.64, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.4) / 0.6, 0, 1);
    const startAng = aim.angle - 1.22 * sweepSign;
    const endAng = lerp(aim.angle - 1.22 * sweepSign, aim.angle + 1.34 * sweepSign, sweepP);
    const wristX = weaponOrigin.x;
    const wristY = weaponOrigin.y;
    const rangeScale = clamp(aim.distance / 235, 0.62, 1.05);

    // 1. Twin S-wave ink-jade & moon-ivory water-sleeve ribbons sweeping around aim.angle
    for (let layer = 0; layer < 2; layer += 1) {
      const rad = (layer === 0 ? 268 : 198) * rangeScale;
      const pts: { x: number; y: number }[] = [{ x: wristX, y: wristY }];
      const ws: number[] = [6 * fade + 2];
      for (let i = 0; i <= 28; i += 1) {
        const u = i / 28;
        const ang = lerp(startAng, endAng, u);
        const rEase = u < 0.24 ? lerp(0.18, 1.0, easeOutCubic(u / 0.24)) : 1.0;
        const wave = Math.sin(u * Math.PI * 3.8 + layer * 1.6 + p * 7.2) * 18 * rEase;
        const localR = rad * rEase + wave;
        const arcX = ox + aim.ux * 10 + Math.cos(ang) * localR;
        const arcY = oy - 20 + Math.sin(ang) * localR * 0.78;
        const blend = easeOutCubic(clamp(u / 0.2, 0, 1));
        pts.push({
          x: lerp(wristX + aim.ux * 24 * u, arcX, blend),
          y: lerp(wristY + aim.uy * 20 * u, arcY, blend),
        });
        ws.push((layer === 0 ? 24 : 16) * Math.sin(Math.min(1, u * 0.96 + 0.04) * Math.PI) * fade + 3.0);
      }
      buf.drawTaperedRibbon('color', pts, ws.map((w) => w + 4), INK_PALETTE.inkDeep, 0.94 * fade);
      buf.drawTaperedRibbon('color', pts, ws.map((w) => w * 0.86), layer === 0 ? INK_PALETTE.jadeMid : INK_PALETTE.jadeDeep, 0.95 * fade);
      buf.drawTaperedRibbon('light', pts, ws.map((w) => w * 0.58), layer === 0 ? INK_PALETTE.jadeBright : INK_PALETTE.moonCyan, 0.94 * fade);
      buf.drawTaperedRibbon('light', pts.slice(3), ws.slice(3).map((w) => w * 0.26), INK_PALETTE.boneBright, 0.98 * fade, false);
    }

    // 2. Giant Oriented Scythe-Reap Lunar Crescent Wave advancing directly toward monster!
    const waveP = easeOutCubic(clamp((p - 0.08) / 0.58, 0, 1));
    const waveFade = clamp(1 - Math.max(0, p - 0.36) / 0.62, 0, 1);
    if (waveP > 0.01 && waveFade > 0.02) {
      const cresCenter = projectAlongAim(
        ox,
        oy - 18,
        aim.ux,
        aim.uy,
        aim.nx,
        aim.ny,
        lerp(48, Math.max(60, aim.distance - 28), waveP),
        0,
      );
      const cRx = 122 * rangeScale;
      const cRy = 104 * rangeScale;
      buf.drawOrientedCrescentWave(
        cresCenter.x,
        cresCenter.y,
        cRx,
        cRy,
        aim.angle,
        -1.06 * sweepSign,
        1.06 * sweepSign,
        22 * waveFade + 4,
        INK_PALETTE.jadeMid,
        INK_PALETTE.jadeBright,
        INK_PALETTE.boneBright,
        waveFade,
      );
      buf.drawOrientedCrescentWave(
        cresCenter.x - aim.ux * 30,
        cresCenter.y - aim.uy * 30,
        cRx * 0.76,
        cRy * 0.76,
        aim.angle,
        -0.84 * sweepSign,
        0.84 * sweepSign,
        12 * waveFade + 2.5,
        INK_PALETTE.jadeDeep,
        INK_PALETTE.moonCyan,
        INK_PALETTE.boneBright,
        waveFade * 0.86,
      );
      const tipRelAng = lerp(-0.92 * sweepSign, 0.92 * sweepSign, waveP);
      const tipPt = projectAlongAim(
        cresCenter.x,
        cresCenter.y,
        aim.ux,
        aim.uy,
        aim.nx,
        aim.ny,
        Math.cos(tipRelAng) * cRx,
        Math.sin(tipRelAng) * cRy,
      );
      buf.drawPixelCrossSpark(tipPt.x, tipPt.y, 24 * waveFade + 6, INK_PALETTE.jadeBright, INK_PALETTE.boneBright, waveFade);
    }

    // 3. Triple staggered Cross-Moon Blade X-Slashes locked onto ALL actual targets
    if (p >= 0.22) {
      const tilts = [0.08, -0.34, 0.38];
      targets.forEach((tg, idx) => {
        const cp = clamp((p - (0.22 + idx * 0.05)) / 0.48, 0, 1);
        if (cp <= 0 || cp >= 1) return;
        const ca = clamp(1 - cp * 0.88, 0, 1);
        const sz = lerp(24, 52, easeOutCubic(cp));
        buf.drawXSlash(tg.x, tg.y - 26, sz, aim.angle + (tilts[idx] ?? 0) * sweepSign, INK_PALETTE.inkDeep, INK_PALETTE.jadeBright, INK_PALETTE.boneBright, ca);
        const novaR = lerp(14, 46, easeOutCubic(cp));
        buf.strokeEllipseRing('light', tg.x, tg.y - 26, novaR, novaR * 0.72, 3.8 * ca + 1.2, INK_PALETTE.moonCyan, 0.92 * ca);
      });
    }

    // 4. 18 Swirling Moon-Lotus Petals & 8 Twinkling Star Motes spanning the directional fan
    const petalFade = clamp(1 - Math.max(0, p - 0.32) / 0.68, 0, 1);
    for (let k = 0; k < 18; k += 1) {
      const u = (k + 0.4) / 18;
      const swirl = lerp(startAng, endAng, u) + p * (0.65 + (k % 3) * 0.2) * sweepSign + (rng() - 0.5) * 0.3;
      const dist = (84 + sweepP * (138 + rng() * 110)) * rangeScale;
      const px = ox + aim.ux * 10 + Math.cos(swirl) * dist;
      const py = oy - 22 + Math.sin(swirl) * dist * 0.76 - p * (12 + (k % 4) * 6);
      const pLen = 7.5 + (k % 3) * 2.5;
      const bodyCol = k % 3 === 0 ? INK_PALETTE.bone : k % 3 === 1 ? INK_PALETTE.jadeBright : INK_PALETTE.jadeMid;
      const glowCol = k % 2 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.moonCyan;
      buf.drawLotusPetal(px, py, swirl + p * 4.5, pLen, bodyCol, glowCol, 0.96 * petalFade);
    }
    for (let m = 0; m < 8; m += 1) {
      const mu = (m + 0.5) / 8;
      const mang = lerp(startAng, endAng, mu) + (rng() - 0.5) * 0.22;
      const mdist = (110 + sweepP * (145 + rng() * 75)) * rangeScale;
      const mx = ox + aim.ux * 10 + Math.cos(mang) * mdist;
      const my = oy - 20 + Math.sin(mang) * mdist * 0.76;
      const pulse = 0.55 + 0.45 * Math.sin(p * 18 + m * 2.1);
      buf.drawPixelCrossSpark(mx, my, 9 + (m % 2) * 4, INK_PALETTE.jadeBright, INK_PALETTE.boneBright, petalFade * pulse);
    }
  } else if (actorKey === 'wolf') {
    // 山狼 · 暗影双噬（沿扑咬方向咬合 + 3道沿aim斜切野兽爪弧 · 零朱砂）
    const biteP = clamp((p - 0.22) / 0.36, 0, 1);
    const fade = clamp(1 - Math.max(0, p - 0.42) / 0.52, 0, 1);
    if (biteP > 0 && fade > 0.02) {
      const jawGap = lerp(46, 6, easeOutCubic(biteP));
      const cx = tx - aim.ux * 4;
      const cy = ty - 28;
      for (const jSign of [-1, 1]) {
        const jPts: { x: number; y: number }[] = [];
        const jWs: number[] = [];
        for (let s = 0; s <= 10; s += 1) {
          const u = s / 10;
          const ang = lerp(-1.12, 1.12, u);
          jPts.push({
            x: cx + Math.sin(ang) * 46,
            y: cy + jSign * (jawGap + Math.cos(ang) * 15),
          });
          jWs.push((10 * Math.sin(u * Math.PI) + 2) * fade);
        }
        buf.drawTaperedRibbon('color', jPts, jWs, INK_PALETTE.inkDeep, 0.96 * fade, false);
        buf.drawTaperedRibbon('color', jPts, jWs.map((w) => w * 0.55), INK_PALETTE.inkSlate, 0.9 * fade, false);
        for (const fIdx of [-1.35, -0.46, 0.46, 1.35]) {
          const fx = cx + fIdx * 22;
          const fy0 = cy + jSign * (jawGap + 14 - Math.abs(fIdx) * 3.5);
          const fy1 = fy0 - jSign * (Math.abs(fIdx) > 1 ? 25 : 18);
          const fangPts = [
            { x: fx, y: fy0 },
            { x: fx + (fIdx > 0 ? -3 : 3), y: (fy0 + fy1) * 0.5 },
            { x: fx + (fIdx > 0 ? -5 : 5), y: fy1 },
          ];
          buf.drawTaperedRibbon('color', fangPts, [8.5 * fade, 5 * fade, 1.6], INK_PALETTE.inkDeep, 0.98 * fade, false);
          buf.drawTaperedRibbon('light', fangPts, [4.6 * fade, 2.8 * fade, 1.1], INK_PALETTE.boneBright, 0.98 * fade, false);
        }
      }

      // 3 directional sweeping curved beast claw-arcs oriented along aim
      [-22, 0, 22].forEach((latOff, idx) => {
        const lp = clamp((biteP - idx * 0.08) / 0.72, 0, 1);
        if (lp <= 0) return;
        const pts: { x: number; y: number }[] = [];
        const ws: number[] = [];
        const steps = 10;
        for (let s = 0; s <= steps; s += 1) {
          const u = (s / steps) * easeOutCubic(lp);
          const fwd = lerp(-58, 58, u);
          const lat = lerp(-34 + latOff, 34 + latOff, u) - Math.sin(u * Math.PI) * 20;
          pts.push(projectAlongAim(tx, ty - 26, aim.ux, aim.uy, aim.nx, aim.ny, fwd, lat));
          ws.push((12 * Math.sin((s / steps) * Math.PI) + 1.8) * fade);
        }
        buf.drawTaperedRibbon('color', pts, ws, INK_PALETTE.inkDeep, 0.96 * fade, false);
        buf.drawTaperedRibbon('light', pts, ws.map((w) => w * 0.45), INK_PALETTE.boneBright, 0.98 * fade, false);
      });

      for (let i = 0; i < 12; i += 1) {
        const ang = aim.angle + (rng() - 0.5) * 1.8;
        const dist = 22 + biteP * 82 * rng();
        buf.fillDisc('color', tx + Math.cos(ang) * dist, ty - 28 + Math.sin(ang) * dist, 3.8, INK_PALETTE.inkDeep, 0.9 * fade);
      }
    }
  } else if (actorKey === 'boar') {
    // 野猪 · 踏尘蓄角（360°定向破风音爆锥 + 沿反方向蹄尘 + 法向重撞冲击环 · 零朱砂）
    if (p >= 0.39) {
      const rushP = clamp((p - 0.39) / 0.3, 0, 1);
      const fade = clamp(1 - Math.max(0, p - 0.66) / 0.34, 0, 1);
      const prowDist = lerp(42, Math.max(54, aim.distance - 14), easeOutCubic(rushP));
      const prow = projectAlongAim(ox, oy - 16, aim.ux, aim.uy, aim.nx, aim.ny, prowDist, 0);

      for (const sign of [-1, 1]) {
        const outerPts = [
          projectAlongAim(prow.x, prow.y, aim.ux, aim.uy, aim.nx, aim.ny, -90, sign * 54),
          projectAlongAim(prow.x, prow.y, aim.ux, aim.uy, aim.nx, aim.ny, -30, sign * 26),
          projectAlongAim(prow.x, prow.y, aim.ux, aim.uy, aim.nx, aim.ny, 24, 0),
        ];
        buf.drawTaperedRibbon('color', outerPts, [4 * fade, 11 * fade, 13 * fade], INK_PALETTE.inkDeep, 0.94 * fade, false);
        buf.drawTaperedRibbon('light', outerPts, [2 * fade, 5 * fade, 6.5 * fade], INK_PALETTE.boneBright, 0.98 * fade, false);

        const innerPts = [
          projectAlongAim(prow.x, prow.y, aim.ux, aim.uy, aim.nx, aim.ny, -110, sign * 38),
          projectAlongAim(prow.x, prow.y, aim.ux, aim.uy, aim.nx, aim.ny, -14, 0),
        ];
        buf.drawTaperedRibbon('light', innerPts, [2 * fade, 4.5 * fade], INK_PALETTE.amberBright, 0.88 * fade);
      }

      for (let i = 0; i < 8; i += 1) {
        const backDist = 36 + i * 28;
        if (prowDist - backDist < -8) continue;
        const lat = Math.sin(i * 1.9 + p * 8) * 11;
        const puff = projectAlongAim(prow.x, prow.y + 24, aim.ux, aim.uy, aim.nx, aim.ny, -backDist, lat);
        const puffR = 8.5 + (i % 3) * 4;
        buf.fillDisc('color', puff.x, puff.y + 2, puffR, INK_PALETTE.inkSlate, 0.62 * fade);
        buf.fillDisc('color', puff.x - 1, puff.y - 1, puffR * 0.72, INK_PALETTE.boneDark, 0.76 * fade);
        buf.fillDisc('light', puff.x - 2, puff.y - 3, puffR * 0.38, INK_PALETTE.bone, 0.56 * fade);
      }

      if (p >= 0.63) {
        const impP = clamp((p - 0.63) / 0.37, 0, 1);
        const impFade = clamp(1 - impP, 0, 1);
        const r = 24 + easeOutCubic(impP) * 82;
        buf.strokeOrientedRing('color', tx, ty - 16, r * 0.54, r, aim.angle, 10 * impFade + 2, INK_PALETTE.inkDeep, 0.9 * impFade);
        buf.strokeOrientedRing('light', tx, ty - 16, r * 0.52, r, aim.angle, 5.5 * impFade + 1.5, INK_PALETTE.amberBright, 0.96 * impFade);
        buf.drawPixelCrossSpark(tx - aim.ux * 6, ty - 18 - aim.uy * 6, 34 * impFade, INK_PALETTE.amberBright, INK_PALETTE.boneBright, impFade);
      }
    }
  } else if (actorKey === 'treant') {
    if (p >= 0.38) {
      const eruptP = easeOutCubic(clamp((p - 0.38) / 0.26, 0, 1));
      const fade = clamp(1 - Math.max(0, p - 0.72) / 0.28, 0, 1);
      const spikes = [
        { dx: -66, h: 106, curve: 25 },
        { dx: -38, h: 136, curve: 18 },
        { dx: -12, h: 150, curve: 8 },
        { dx: 16, h: 148, curve: -8 },
        { dx: 42, h: 132, curve: -20 },
        { dx: 68, h: 104, curve: -26 },
      ];
      spikes.forEach((sp, idx) => {
        const curH = sp.h * eruptP;
        const base = { x: tx + sp.dx, y: ty + 14 };
        const mid = { x: tx + sp.dx + sp.curve * 0.25 * eruptP, y: ty + 14 - curH * 0.56 };
        const tip = { x: tx + sp.dx + sp.curve * eruptP, y: ty + 14 - curH };
        buf.drawTaperedRibbon('color', [base, mid, tip], [25, 14.5, 3.8], '#0C1310', 0.99 * fade, false);
        buf.drawTaperedRibbon('color', [base, mid, tip], [16.5, 9.2, 2.4], '#2F3D33', 0.97 * fade, false);
        buf.drawTaperedRibbon('color', [base, mid, tip], [9.2, 5.4, 1.6], INK_PALETTE.sageMid, 0.92 * fade, false);
        buf.drawTaperedRibbon('light', [base, mid, tip], [3.2, 2.0, 1.1], INK_PALETTE.sageLight, 0.72 * fade);
        const barbDir = idx % 2 === 0 ? -1 : 1;
        buf.drawPixelLine('color', mid.x, mid.y, mid.x + barbDir * 15 * eruptP, mid.y - 11 * eruptP, 5.2, '#0C1310', 0.96 * fade, false);
        buf.drawPixelLine('light', mid.x, mid.y, mid.x + barbDir * 12 * eruptP, mid.y - 9 * eruptP, 2, INK_PALETTE.sageLight, 0.78 * fade);
      });

      for (let k = 0; k < 16; k += 1) {
        const ang = (k / 16) * Math.PI * 2 + p * 4;
        const rad = 34 + rng() * 76;
        const lx = tx + Math.cos(ang) * rad;
        const ly = ty - 16 - eruptP * (40 + rng() * 88);
        buf.drawPixelLine('light', lx - 4, ly - 2, lx + 4, ly + 2, 4, k % 3 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.sageLight, 0.92 * fade);
      }
    }
  } else if (actorKey === 'shanxiao') {
    if (p < 0.48) {
      const leapP = clamp(p / 0.48, 0, 1);
      const contact = projectAlongAim(ox, oy, aim.ux, aim.uy, aim.nx, aim.ny, Math.max(0, aim.distance - 72), 0);
      const pts: { x: number; y: number }[] = [];
      const ws: number[] = [];
      for (let s = 0; s <= 10; s += 1) {
        const t = clamp(leapP - s * 0.04, 0, 1);
        const e = easeOutQuad(t);
        pts.push({
          x: lerp(ox, contact.x, e) + aim.ux * 14,
          y: lerp(oy, contact.y, e) - Math.sin(t * Math.PI) * 105 - 76,
        });
        ws.push(lerp(14, 2, s / 10));
      }
      buf.drawTaperedRibbon('light', pts, ws, INK_PALETTE.vermilionBright, 0.94);
      buf.drawPixelCrossSpark(pts[0].x, pts[0].y, 24, INK_PALETTE.vermilionBright, INK_PALETTE.boneBright, 0.98);
    }
    if (p >= 0.45) {
      const burstP = easeOutCubic(clamp((p - 0.45) / 0.5, 0, 1));
      const fade = clamp(1 - burstP, 0, 1);
      const cx = cluster.x;
      const cy = cluster.y;
      const rx = lerp(46, 192, burstP);
      buf.strokeEllipseRing('color', cx, cy + 10, rx, rx * 0.55, 14 * fade + 3, INK_PALETTE.vermilionDark, 0.95 * fade);
      buf.strokeEllipseRing('light', cx, cy + 10, rx, rx * 0.55, 7 * fade + 2, INK_PALETTE.vermilionBright, 0.98 * fade);
      buf.strokeEllipseRing('light', cx, cy + 10, rx * 0.72, rx * 0.4, 4.5 * fade + 1.5, INK_PALETTE.boneBright, 0.92 * fade);
      buf.drawPixelCrossSpark(cx, cy - 6, 42 * fade, INK_PALETTE.vermilionBright, INK_PALETTE.boneBright, fade);
      for (let k = 0; k < 14; k += 1) {
        const ang = (k / 14) * Math.PI * 2 + rng() * 0.35;
        const dist = burstP * (92 + rng() * 76);
        const jumpY = Math.sin(burstP * Math.PI) * (64 + rng() * 54);
        const bx = cx + Math.cos(ang) * dist;
        const by = cy + 8 + Math.sin(ang) * dist * 0.48 - jumpY;
        buf.fillDisc('color', bx, by, 7, INK_PALETTE.inkDeep, 0.96 * fade, false);
        buf.fillDisc('color', bx - 1, by - 1, 4.5, INK_PALETTE.inkSlate, 0.95 * fade, false);
        buf.fillDisc('light', bx - 2, by - 2, 2.5, INK_PALETTE.vermilionBright, 0.78 * fade);
      }
    }
  } else if (actorKey === 'ghost') {
    // 游魂 · 裂魂哭啸（360°法向魂啸声环 + 沿aim双螺旋鬼火 + 命中塌缩 · 零朱砂）
    const rippleP = easeOutCubic(clamp(p / 0.44, 0, 1));
    const rippleFade = clamp(1 - p / 0.46, 0, 1);
    const srcX = weaponOrigin.x;
    const srcY = weaponOrigin.y;
    const dstX = tx;
    const dstY = ty - 28;
    const wailAim = computeAimFrame(srcX, srcY, dstX, dstY);

    if (rippleFade > 0.02) {
      buf.strokeOrientedRing('light', srcX, srcY, 18 + rippleP * 76, 24 + rippleP * 86, wailAim.angle, 4.5, INK_PALETTE.sageLight, 0.9 * rippleFade, -1.35, 1.35);
      buf.strokeOrientedRing('light', srcX, srcY, 12 + rippleP * 48, 16 + rippleP * 56, wailAim.angle, 3, INK_PALETTE.boneBright, 0.78 * rippleFade, -1.2, 1.2);
    }
    const orbP = clamp((p - 0.1) / 0.46, 0, 1);
    if (orbP > 0 && orbP < 1) {
      for (const hSign of [-1, 1]) {
        const pts: { x: number; y: number }[] = [];
        const ws: number[] = [];
        for (let s = 0; s <= 12; s += 1) {
          const tt = clamp(orbP - s * 0.028, 0, 1);
          const fwd = easeOutQuad(tt) * wailAim.distance;
          const lat = Math.sin(tt * Math.PI * 3.5) * 26 * hSign;
          pts.push(projectAlongAim(srcX, srcY, wailAim.ux, wailAim.uy, wailAim.nx, wailAim.ny, fwd, lat));
          ws.push(lerp(15, 2.5, s / 12));
        }
        buf.drawTaperedRibbon('color', pts, ws, INK_PALETTE.sageDark, 0.84);
        buf.drawTaperedRibbon('light', pts, ws.map((w) => w * 0.56), hSign > 0 ? INK_PALETTE.sageLight : INK_PALETTE.boneBright, 0.94);
        const head = pts[0];
        const neck = pts[2] ?? head;
        buf.drawTaperedRibbon('light', [head, neck, pts[5] ?? neck], [16, 10, 3], INK_PALETTE.sageLight, 0.62);
        buf.fillDisc('light', head.x, head.y, 13, INK_PALETTE.sageLight, 0.52);
        buf.fillDisc('light', head.x + wailAim.ux * 2, head.y + wailAim.uy * 2, 6.5, INK_PALETTE.boneBright, 0.98, false);
        for (let w = 1; w <= 3; w += 1) {
          const idx = Math.min(pts.length - 1, w * 3);
          buf.fillDisc('light', pts[idx].x + wailAim.nx * hSign * 6, pts[idx].y + wailAim.ny * hSign * 6, 3.2, INK_PALETTE.sageLight, 0.78);
        }
      }
    }
    if (p >= 0.52) {
      const impP = clamp((p - 0.52) / 0.48, 0, 1);
      const fade = clamp(1 - impP, 0, 1);
      const r = lerp(66, 8, easeOutCubic(impP));
      buf.strokeEllipseRing('light', dstX, dstY, r, r, 5, INK_PALETTE.sageLight, 0.96 * fade);
      buf.strokeEllipseRing('light', dstX, dstY, r * 0.65, r * 0.65, 3, INK_PALETTE.boneBright, 0.82 * fade);
      buf.drawPixelCrossSpark(dstX, dstY, 34 * fade, INK_PALETTE.sageLight, INK_PALETTE.boneBright, fade);
    }
  } else if (actorKey === 'jiangshi') {
    if (p < 0.76) {
      const tp = clamp(p / 0.76, 0, 1);
      const contact = projectAlongAim(ox, oy, aim.ux, aim.uy, aim.nx, aim.ny, Math.max(0, aim.distance - 66), 0);
      const hopU = easeOutQuad(clamp(p / 0.34, 0, 1));
      const hopX = lerp(ox, contact.x, hopU);
      const hopY = lerp(oy, contact.y, hopU);
      const talX = hopX + aim.ux * (14 - tp * 26) + Math.sin(tp * 8.5) * 16;
      const talY = hopY - 76 - Math.sin(tp * Math.PI) * 52;
      const dx = Math.cos(tp * 7.2) * 15;
      const dy = Math.sin(tp * 7.2) * 15;
      buf.drawPixelLine('color', talX - dx, talY - dy, talX + dx, talY + dy, 13, INK_PALETTE.inkDeep, 0.96 * (1 - tp * 0.45), false);
      buf.drawPixelLine('color', talX - dx * 0.84, talY - dy * 0.84, talX + dx * 0.84, talY + dy * 0.84, 9.5, INK_PALETTE.amber, 0.98 * (1 - tp * 0.45), false);
      buf.drawPixelLine('light', talX - dx * 0.6, talY - dy * 0.6, talX + dx * 0.6, talY + dy * 0.6, 3.5, INK_PALETTE.boneBright, 0.95 * (1 - tp * 0.45), false);
    }

    const clawP = clamp((p - 0.28) / 0.36, 0, 1);
    const fade = clamp(1 - Math.max(0, p - 0.46) / 0.54, 0, 1);
    if (clawP > 0 && fade > 0.02) {
      [-20, 20].forEach((offsetLat, idx) => {
        const lp = clamp((clawP - idx * 0.07) / 0.82, 0, 1);
        if (lp <= 0) return;
        const pts: { x: number; y: number }[] = [];
        const ws: number[] = [];
        const steps = 10;
        const base = projectAlongAim(tx, ty, aim.ux, aim.uy, aim.nx, aim.ny, -14, offsetLat);
        for (let s = 0; s <= steps; s += 1) {
          const u = (s / steps) * easeOutCubic(lp);
          const curveFwd = Math.sin(u * Math.PI) * 24;
          pts.push({
            x: base.x + aim.ux * curveFwd,
            y: lerp(base.y - 88, base.y + 18, u) + aim.uy * curveFwd * 0.4,
          });
          ws.push((15 * Math.sin((s / steps) * Math.PI) + 2) * fade);
        }
        buf.drawTaperedRibbon('color', pts, ws, INK_PALETTE.inkDeep, 0.98 * fade, false);
        buf.drawTaperedRibbon('color', pts, ws.map((w) => w * 0.62), INK_PALETTE.sageMid, 0.88 * fade);
        buf.drawTaperedRibbon('light', pts, ws.map((w) => w * 0.38), INK_PALETTE.boneBright, 0.98 * fade, false);
      });

      for (let i = 0; i < 8; i += 1) {
        const ang = (i / 8) * Math.PI * 2 + p * 2.2;
        const dist = 18 + clawP * 54;
        const mx = tx + Math.cos(ang) * dist;
        const my = ty - 6 + Math.sin(ang) * dist * 0.45 - clawP * 24;
        buf.fillDisc('color', mx, my, 10, INK_PALETTE.inkSlate, 0.68 * fade);
        buf.fillDisc('light', mx, my - 2, 4.5, INK_PALETTE.sageLight, 0.48 * fade);
      }
    }
  } else if (actorKey === 'boss_magistrate') {
    // 纸扎判官（Boss）· 360°定向朱墨挥毫 + 5张定向朱符扇阵 + 敕令天柱
    const brushP = easeOutCubic(clamp(p / 0.44, 0, 1));
    const brushFade = clamp(1 - Math.max(0, p - 0.34) / 0.5, 0, 1);
    if (brushFade > 0.02) {
      const aStart = aim.angle - 1.42;
      const aEnd = lerp(aim.angle - 1.42, aim.angle + 1.42, brushP);
      const pts: { x: number; y: number }[] = [];
      const inkWs: number[] = [];
      const vermWs: number[] = [];
      const goldWs: number[] = [];
      const steps = 26;
      const radScale = clamp(aim.distance / 220, 0.65, 1.0);
      for (let s = 0; s <= steps; s += 1) {
        const u = s / steps;
        const ang = lerp(aStart, aEnd, u);
        const rx = (168 + Math.sin(u * Math.PI) * 16) * radScale;
        const ry = (146 + Math.sin(u * Math.PI) * 14) * radScale;
        pts.push({ x: ox + aim.ux * 10 + Math.cos(ang) * rx, y: oy - 24 + Math.sin(ang) * ry });
        const taper = Math.pow(Math.sin(u * Math.PI), 0.72) * (1 - u * 0.25);
        inkWs.push(Math.max(2.5, (28 * taper + 3) * brushFade));
        vermWs.push(Math.max(1.8, (15 * taper + 2) * brushFade));
        goldWs.push(Math.max(1.0, (5.2 * taper + 1) * brushFade));
      }
      buf.drawTaperedRibbon('color', pts, inkWs, INK_PALETTE.inkDeep, 0.96 * brushFade, false);
      buf.drawTaperedRibbon('light', pts, vermWs, INK_PALETTE.vermilionBright, 0.98 * brushFade, false);
      buf.drawTaperedRibbon('light', pts.slice(3, -3), goldWs.slice(3, -3), INK_PALETTE.amberBright, 0.8 * brushFade);
      const tip = pts[pts.length - 1];
      for (let d = 0; d < 10; d += 1) {
        const da = aEnd - d * 0.22;
        const dr = (176 + (rng() - 0.25) * 34) * radScale;
        buf.fillDisc('light', ox + aim.ux * 10 + Math.cos(da) * dr, oy - 24 + Math.sin(da) * dr * 0.86, 4.2, d % 3 === 0 ? INK_PALETTE.amberBright : INK_PALETTE.vermilionBright, 0.94 * brushFade);
      }
      buf.drawPixelCrossSpark(tip.x, tip.y, 26 * brushFade, INK_PALETTE.vermilionBright, INK_PALETTE.boneBright, brushFade);
    }

    const fanP = clamp((p - 0.14) / 0.5, 0, 1);
    if (fanP > 0 && fanP < 1) {
      const fanDist = clamp(aim.distance + 80, 190, 380) * easeOutQuad(fanP);
      for (let i = -2; i <= 2; i += 1) {
        const ang = aim.angle + i * 0.24;
        const px = weaponOrigin.x + Math.cos(ang) * fanDist;
        const py = weaponOrigin.y + Math.sin(ang) * fanDist * 0.86;
        const rot = ang + p * 11;
        const dx = Math.cos(rot) * 15;
        const dy = Math.sin(rot) * 15;
        buf.drawPixelLine('color', px - dx, py - dy, px + dx, py + dy, 15, INK_PALETTE.inkDeep, 0.96, false);
        buf.drawPixelLine('light', px - dx * 0.94, py - dy * 0.94, px + dx * 0.94, py + dy * 0.94, 12.5, INK_PALETTE.amberBright, 0.82, false);
        buf.drawPixelLine('color', px - dx * 0.82, py - dy * 0.82, px + dx * 0.82, py + dy * 0.82, 10, INK_PALETTE.vermilion, 0.98, false);
        buf.drawPixelLine('light', px - dx * 0.55, py - dy * 0.55, px + dx * 0.55, py + dy * 0.55, 3.5, INK_PALETTE.boneBright, 0.96, false);
        buf.fillDisc('light', px, py, 16, INK_PALETTE.vermilionBright, 0.36);
      }
    }

    if (p >= 0.5) {
      const detP = easeOutCubic(clamp((p - 0.5) / 0.48, 0, 1));
      const detFade = clamp(1 - detP, 0, 1);
      const cx = cluster.x;
      const cy = cluster.y;
      const topY = lerp(0, Math.max(0, cy - 48), detP * 0.45);
      const colHalfW = lerp(34, 18, detP);
      buf.drawPixelLine('color', cx, topY, cx, cy + 4, colHalfW * 1.4, INK_PALETTE.vermilionDark, 0.42 * detFade);
      for (const side of [-1, 1]) {
        buf.drawPixelLine('color', cx + side * colHalfW, topY, cx + side * (colHalfW * 0.72), cy + 10, 10 * detFade + 3, INK_PALETTE.inkDeep, 0.92 * detFade);
        buf.drawPixelLine('light', cx + side * colHalfW, topY, cx + side * (colHalfW * 0.72), cy + 10, 5.5 * detFade + 2, INK_PALETTE.vermilionBright, 0.98 * detFade);
        buf.drawPixelLine('light', cx + side * (colHalfW * 0.85), topY, cx + side * (colHalfW * 0.62), cy + 10, 2.5 * detFade + 1, INK_PALETTE.amberBright, 0.9 * detFade);
      }
      const spiralPts: { x: number; y: number }[] = [];
      const spiralWs: number[] = [];
      for (let s = 0; s <= 14; s += 1) {
        const u = s / 14;
        spiralPts.push({
          x: cx + Math.sin(u * Math.PI * 3.5 + p * 16) * (colHalfW * 1.25),
          y: lerp(cy + 8, topY + 12, u),
        });
        spiralWs.push((6.5 * Math.sin(u * Math.PI) + 1.5) * detFade);
      }
      buf.drawTaperedRibbon('light', spiralPts, spiralWs, INK_PALETTE.amberBright, 0.92 * detFade);

      const r1 = 100 + detP * 112;
      buf.strokeEllipseRing('light', cx, cy + 8, r1, r1 * 0.56, 8 * detFade + 2, INK_PALETTE.vermilionBright, 0.98 * detFade);
      buf.strokeEllipseRing('light', cx, cy + 8, r1 * 0.74, r1 * 0.42, 4.5 * detFade + 1.5, INK_PALETTE.amberBright, 0.88 * detFade);
      buf.drawPixelCrossSpark(cx, cy - 28, 44 * detFade, INK_PALETTE.vermilionBright, INK_PALETTE.boneBright, detFade);
      for (let k = 0; k < 14; k += 1) {
        const ex = cx + (rng() - 0.5) * 144;
        const ey = cy + 8 - detP * (78 + rng() * 142);
        buf.fillDisc('light', ex, ey, 3.6, k % 2 === 0 ? INK_PALETTE.amberBright : INK_PALETTE.vermilionBright, 0.94 * detFade);
      }
    }
  } else if (actorKey === 'wisp_caster') {
    // 幽灯咒师 · 幽冥三星灯阵（360°锁定全部真实目标 · 严禁朱砂！）
    const castX = weaponOrigin.x;
    const castY = weaponOrigin.y;
    const arcSigns = [0, -1, 1];
    if (p < 0.28) {
      const cP = clamp(p / 0.28, 0, 1);
      const r = lerp(34, 9, easeOutCubic(cP));
      buf.strokeEllipseRing('light', castX, castY, r, r, 3.5, INK_PALETTE.jadeBright, 0.95);
      buf.drawPixelCrossSpark(castX, castY, 24 * Math.sin(cP * Math.PI), INK_PALETTE.jadeBright, INK_PALETTE.boneBright, 0.96);
    }
    const flyP = clamp((p - 0.14) / 0.42, 0, 1);
    targets.forEach((tg, idx) => {
      const dstX = tg.x;
      const dstY = tg.y - 26;
      const arcLat = (arcSigns[idx] ?? 0) * 42;
      const lp = clamp((flyP - idx * 0.06) / 0.88, 0, 1);
      if (lp > 0 && lp < 1) {
        const u = easeOutQuad(lp);
        const arc = Math.sin(u * Math.PI) * arcLat * 0.55;
        const cx = lerp(castX, dstX, u) + aim.nx * arc;
        const cy = lerp(castY, dstY, u) + aim.ny * arc;
        const trailPts: { x: number; y: number }[] = [];
        const trailWs: number[] = [];
        for (let s = 0; s <= 10; s += 1) {
          const tu = clamp(u - (s / 10) * 0.26, 0, 1);
          const tArc = Math.sin(tu * Math.PI) * arcLat * 0.55 + Math.sin(p * 30 + s) * 2.5;
          trailPts.push({
            x: lerp(castX, dstX, tu) + aim.nx * tArc,
            y: lerp(castY, dstY, tu) + aim.ny * tArc,
          });
          trailWs.push(lerp(13, 2.2, s / 10));
        }
        buf.drawTaperedRibbon('color', trailPts, trailWs, INK_PALETTE.jadeDeep, 0.88);
        buf.drawTaperedRibbon('light', trailPts.slice(0, 8), trailWs.slice(0, 8).map((w) => w * 0.62), INK_PALETTE.jadeBright, 0.94);
        buf.fillDisc('color', cx, cy, 11, INK_PALETTE.jadeMid, 0.94, false);
        buf.fillDisc('light', cx, cy, 16, INK_PALETTE.jadeBright, 0.52);
        buf.fillDisc('light', cx, cy, 6.5, INK_PALETTE.boneBright, 1.0, false);
      }
      if (p >= 0.46 + idx * 0.05) {
        const dp = clamp((p - (0.46 + idx * 0.05)) / 0.44, 0, 1);
        const df = clamp(1 - dp, 0, 1);
        const rr = 14 + easeOutCubic(dp) * 44;
        buf.strokeEllipseRing('color', dstX, dstY, rr, rr, 5 * df + 1.5, INK_PALETTE.jadeMid, 0.9 * df);
        buf.strokeEllipseRing('light', dstX, dstY, rr * 0.82, rr * 0.82, 3 * df + 1, INK_PALETTE.moonCyan, 0.96 * df);
        buf.drawPixelCrossSpark(dstX, dstY, 26 * df, INK_PALETTE.jadeBright, INK_PALETTE.boneBright, df);
      }
    });
  } else if (actorKey === 'elite_ghost') {
    const wailP = easeOutCubic(clamp(p / 0.5, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.42) / 0.58, 0, 1);
    const emitDist = lerp(28, Math.max(34, aim.distance - 36), clamp(p / 0.34, 0, 1));
    const emitPt = projectAlongAim(ox, oy - 26, aim.ux, aim.uy, aim.nx, aim.ny, emitDist, 0);
    for (let ring = 0; ring < 3; ring += 1) {
      const rp = clamp((wailP - ring * 0.12) / 0.76, 0, 1);
      if (rp <= 0.01) continue;
      const rf = (1 - rp) * fade;
      const rx = 20 + rp * 108;
      const ry = 34 + rp * 92;
      const c1 = projectAlongAim(emitPt.x, emitPt.y, aim.ux, aim.uy, aim.nx, aim.ny, rp * 48, 0);
      const c2 = projectAlongAim(emitPt.x, emitPt.y, aim.ux, aim.uy, aim.nx, aim.ny, rp * 52, 0);
      buf.strokeOrientedRing('color', c1.x, c1.y, rx, ry, aim.angle, 7 * rf + 2, INK_PALETTE.inkDeep, 0.9 * rf, -1.1, 1.1);
      buf.strokeOrientedRing('light', c2.x, c2.y, rx, ry, aim.angle, 4 * rf + 1.2, INK_PALETTE.vermilionBright, 0.96 * rf, -1.05, 1.05);
    }
    if (p >= 0.28) {
      const cp = clamp((p - 0.28) / 0.52, 0, 1);
      const cf = Math.sin(cp * Math.PI);
      const tilts = [0.1, -0.35, 0.38];
      targets.forEach((tg, idx) => {
        buf.drawXSlash(tg.x, tg.y - 26, lerp(24, 52, easeOutCubic(cp)), aim.angle + (tilts[idx] ?? 0) * sweepSign, INK_PALETTE.inkDeep, INK_PALETTE.vermilionBright, INK_PALETTE.boneBright, cf);
      });
    }
    for (let k = 0; k < 12; k += 1) {
      const u = (k / 12 + p) % 1;
      const pt = projectAlongAim(
        emitPt.x,
        emitPt.y,
        aim.ux,
        aim.uy,
        aim.nx,
        aim.ny,
        u * (aim.distance * 0.55 + 32),
        Math.sin(k * 2.1 + p * 14) * 48,
      );
      buf.fillDisc('light', pt.x, pt.y, 3.6, k % 3 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.vermilionBright, 0.9 * fade);
    }
  } else if (actorKey === 'elite_jiangshi') {
    const slamP = clamp((p - 0.34) / 0.56, 0, 1);
    const cx = cluster.x;
    const cy = cluster.y - 16;
    if (p < 0.42) {
      const tp = clamp(p / 0.42, 0, 1);
      const e = easeOutQuad(tp);
      for (let k = -1; k <= 1; k += 1) {
        const ang = tp * 6 + k * 0.9;
        const sx = lerp(ox + aim.ux * 20, cx - aim.ux * 22, e) + Math.cos(ang) * 26;
        const sy = lerp(oy - 56, cy - 36, e) - Math.sin(tp * Math.PI) * 34 + k * 14;
        buf.drawTalismanSlip(sx, sy, ang, INK_PALETTE.vermilion, INK_PALETTE.amberBright, 0.96);
      }
    }
    if (slamP > 0) {
      const sf = clamp(1 - slamP, 0, 1);
      const r = 24 + easeOutCubic(slamP) * 120;
      buf.strokeEllipseRing('color', cx, cluster.y + 6, r, r * 0.54, 9 * sf + 2, INK_PALETTE.inkDeep, 0.94 * sf);
      buf.strokeEllipseRing('light', cx, cluster.y + 6, r * 0.96, r * 0.52, 5.5 * sf + 1.5, INK_PALETTE.vermilionBright, 0.98 * sf);
      buf.strokeEllipseRing('light', cx, cluster.y + 6, r * 0.68, r * 0.36, 3.5 * sf + 1, INK_PALETTE.amberBright, 0.9 * sf);
      for (const side of [-24, 24]) {
        buf.drawPixelLine('color', cx + side, cy - 84, cx + side * 1.15, cluster.y + 10, 14 * sf + 3, INK_PALETTE.inkDeep, 0.95 * sf);
        buf.drawPixelLine('light', cx + side, cy - 78, cx + side * 1.15, cluster.y + 8, 6.5 * sf + 1.5, INK_PALETTE.vermilionBright, 0.98 * sf);
        buf.drawPixelLine('light', cx + side, cy - 72, cx + side * 1.15, cluster.y + 4, 2.5 * sf + 1, INK_PALETTE.boneBright, 0.98 * sf);
      }
      buf.drawPixelCrossSpark(cx, cy, 42 * sf, INK_PALETTE.vermilionBright, INK_PALETTE.boneBright, sf);
      for (let k = 0; k < 12; k += 1) {
        const ang = (k / 12) * Math.PI * 2 + 0.25;
        const dist = 24 + easeOutCubic(slamP) * (84 + rng() * 52);
        const rx = cx + Math.cos(ang) * dist;
        const ry = cluster.y + Math.sin(ang) * dist * 0.45 - Math.sin(slamP * Math.PI) * (46 + (k % 3) * 18);
        buf.fillDisc('color', rx, ry, 5.5 * sf + 1.5, INK_PALETTE.inkSlate, 0.94 * sf);
        buf.fillDisc('light', rx, ry, 2.8 * sf + 0.8, INK_PALETTE.vermilionBright, 0.88 * sf);
      }
    }
  } else if (actorKey === 'punisher') {
    // 白无常（惩戒者）· 360°律令断魂链穿刺全部真实目标
    const shootP = easeOutCubic(clamp(p / 0.36, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.44) / 0.56, 0, 1);
    const sx = weaponOrigin.x;
    const sy = weaponOrigin.y;
    const chainAim = computeAimFrame(sx, sy, tx, ty - 26);
    const maxReach = computePiercingReach(
      { x: sx, y: sy },
      targets.map((t) => ({ x: t.x, y: t.y - 26 })),
      chainAim,
      28,
    );
    const reach = maxReach * shootP;
    const chainPts: { x: number; y: number }[] = [];
    const chainWs: number[] = [];
    for (let i = 0; i <= 20; i += 1) {
      const u = i / 20;
      const whip = Math.sin(u * Math.PI * 4 - p * 18) * 11 * (1 - shootP * 0.65);
      chainPts.push(projectAlongAim(sx, sy, chainAim.ux, chainAim.uy, chainAim.nx, chainAim.ny, reach * u, whip));
      chainWs.push((9.5 - u * 2.5) * fade + 2);
    }
    buf.drawTaperedRibbon('color', chainPts, chainWs.map((w) => w + 3.5), INK_PALETTE.inkDeep, 0.96 * fade, false);
    buf.drawTaperedRibbon('color', chainPts, chainWs, INK_PALETTE.greyLight, 0.92 * fade, false);
    for (let i = 2; i < chainPts.length; i += 2) {
      const pt = chainPts[i];
      buf.strokeOrientedRing(
        'light',
        pt.x,
        pt.y,
        7.5,
        4.5,
        chainAim.angle,
        2.8,
        i % 4 === 0 ? INK_PALETTE.vermilionBright : INK_PALETTE.boneBright,
        0.94 * fade,
      );
    }
    const tip = chainPts[chainPts.length - 1];
    buf.drawPixelCrossSpark(tip.x, tip.y, 28 * fade, INK_PALETTE.vermilionBright, INK_PALETTE.boneBright, fade);
    if (p >= 0.24) {
      targets.forEach((tg, idx) => {
        const cp = clamp((p - 0.24 - idx * 0.06) / 0.54, 0, 1);
        if (cp <= 0 || cp >= 1) return;
        const ca = Math.sin(cp * Math.PI);
        const rr = lerp(38, 16, easeOutCubic(cp));
        buf.strokeEllipseRing('color', tg.x, tg.y - 26, rr, rr * 0.72, 6 * ca + 2, INK_PALETTE.inkDeep, 0.92 * ca);
        buf.strokeEllipseRing('light', tg.x, tg.y - 26, rr, rr * 0.72, 3.2 * ca + 1, INK_PALETTE.vermilionBright, 0.96 * ca);
        buf.drawXSlash(tg.x, tg.y - 26, 28 * ca + 8, chainAim.angle + idx * 0.2, INK_PALETTE.inkDeep, INK_PALETTE.vermilionBright, INK_PALETTE.boneBright, ca);
      });
    }
  } else if (actorKey === 'white_stranger') {
    // 白衣异客 · 360°定向素衣纸伞幻影（严禁朱砂）
    const arcP = easeOutCubic(clamp(p / 0.58, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.38) / 0.62, 0, 1);
    const rangeScale = clamp(aim.distance / 235, 0.62, 1.05);
    const cresCenter = projectAlongAim(
      ox,
      oy - 24,
      aim.ux,
      aim.uy,
      aim.nx,
      aim.ny,
      lerp(52, Math.max(66, aim.distance - 20), arcP),
      0,
    );
    buf.drawOrientedCrescentWave(
      cresCenter.x,
      cresCenter.y,
      128 * rangeScale,
      104 * rangeScale,
      aim.angle,
      -1.02 * sweepSign,
      1.02 * sweepSign,
      20 * fade + 3,
      INK_PALETTE.greyLight,
      INK_PALETTE.moonCyan,
      INK_PALETTE.boneBright,
      fade,
    );
    buf.drawOrientedCrescentWave(
      cresCenter.x - aim.ux * 32,
      cresCenter.y - aim.uy * 32,
      92 * rangeScale,
      76 * rangeScale,
      aim.angle,
      -0.8 * sweepSign,
      0.8 * sweepSign,
      12 * fade + 2,
      INK_PALETTE.inkSlate,
      INK_PALETTE.bone,
      INK_PALETTE.boneBright,
      fade * 0.85,
    );
    for (let k = 0; k < 14; k += 1) {
      const u = (k + 0.5) / 14;
      const ang = aim.angle + lerp(-1.1, 1.1, u) * sweepSign + p * 0.55;
      const dist = (74 + arcP * (148 + (k % 3) * 38)) * rangeScale;
      const px = ox + aim.ux * 16 + Math.cos(ang) * dist;
      const py = oy - 22 + Math.sin(ang) * dist * 0.76 - p * 16;
      buf.drawLotusPetal(px, py, ang + Math.PI * 0.5, 11 + (k % 3) * 2.5, INK_PALETTE.bone, INK_PALETTE.moonCyan, 0.94 * fade);
    }
    if (p >= 0.24) {
      const impP = clamp((p - 0.24) / 0.5, 0, 1);
      const impA = Math.sin(impP * Math.PI);
      targets.forEach((tg) => {
        buf.drawPixelCrossSpark(tg.x, tg.y - 26, 32 * impA, INK_PALETTE.moonCyan, INK_PALETTE.boneBright, impA);
      });
    }
  }
}
