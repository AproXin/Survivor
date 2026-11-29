import {
  INK_PALETTE,
  clamp,
  easeOutCubic,
  easeOutQuad,
  isVermilionAllowed,
  lerp,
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
  if (actorKey === 'treant' || actorKey === 'ghost' || actorKey === 'player_dan') {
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
}

/**
 * Renders ground / back-layer PixelFX (moving lantern floor glow, ink wakes, dance ripples, telegraphs, seal arrays).
 */
export function renderActorPixelFxBack(buf: PixelFxDualBuffer, strike: PixelFxStrikeInput): void {
  const { actorKey, progress: p, originX: ox, originY: oy, targetX: tx, targetY: ty } = strike;
  const rng = createSeededRng(strike.seed ^ 0x9e3779b9);

  if (actorKey === 'player_mortal') {
    // Warm golden floor light pool gliding directly underneath the flying fireball + impact ember ring
    const flightP = clamp((p - 0.12) / 0.41, 0, 1);
    if (p >= 0.08 && flightP < 1) {
      const fx = lerp(ox + 54, tx - 8, easeOutQuad(flightP));
      buf.fillEllipse('light', fx, oy + 12, 54, 22, INK_PALETTE.amber, 0.36);
      buf.fillEllipse('light', fx, oy + 12, 26, 11, INK_PALETTE.amberBright, 0.45);
    }
    if (p >= 0.52) {
      const detP = clamp((p - 0.52) / 0.48, 0, 1);
      const fade = clamp(1 - detP, 0, 1);
      const r = 24 + easeOutCubic(detP) * 66;
      buf.fillEllipse('light', tx, ty + 10, r * 0.9, r * 0.42, INK_PALETTE.amber, 0.32 * fade);
      buf.strokeEllipseRing('color', tx, ty + 10, r, r * 0.46, 5, INK_PALETTE.amberDark, 0.85 * fade);
      buf.strokeEllipseRing('light', tx, ty + 10, r * 0.92, r * 0.42, 3, INK_PALETTE.amberBright, 0.92 * fade);
    }
  } else if (actorKey === 'player_sheng') {
    // Boiling ink-brush ground gouge + silver dust wake streaking along the thrust corridor!
    const thrustP = clamp((p - 0.1) / 0.36, 0, 1);
    const fade = p < 0.1 ? 0 : clamp(1 - (p - 0.3) / 0.7, 0, 1);
    if (fade > 0.02) {
      const len = 430 * easeOutCubic(thrustP);
      buf.drawPixelLine('color', ox + 12, oy + 10, ox + 12 + len, oy + 10, 14 * fade + 3, INK_PALETTE.inkDeep, 0.82 * fade);
      buf.drawPixelLine('light', ox + 18, oy + 10, ox + 18 + len * 0.9, oy + 10, 4 * fade + 1.5, INK_PALETTE.bone, 0.55 * fade);
      // Boot kick-up dust arcs behind Wu-Sheng
      buf.strokeEllipseRing('color', ox - 8, oy + 10, 32 + thrustP * 28, 13 + thrustP * 10, 4, INK_PALETTE.inkSlate, 0.72 * fade, 1.8, 4.4);
    }
  } else if (actorKey === 'player_dan') {
    // Calligraphic Ink-Moon water ripple expanding around her lotus steps!
    const ripP = easeOutCubic(clamp(p / 0.72, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.38) / 0.62, 0, 1);
    const r = 34 + ripP * 124;
    buf.strokeEllipseRing('color', ox, oy + 8, r, r * 0.46, 5, INK_PALETTE.sageDark, 0.78 * fade);
    buf.strokeEllipseRing('light', ox, oy + 8, r * 0.94, r * 0.43, 3, INK_PALETTE.sageLight, 0.76 * fade);
    buf.strokeEllipseRing('light', ox, oy + 8, r * 0.62, r * 0.28, 2.5, INK_PALETTE.boneBright, 0.55 * fade, p * 4, p * 4 + 2.6);
  } else if (actorKey === 'wolf') {
    // Shadow-step dark ink paw-trail dashes along lunge line
    const dashP = clamp(p / 0.55, 0, 1);
    const fade = clamp(1 - Math.max(0, p - 0.35) / 0.65, 0, 1);
    for (let i = 0; i < 4; i += 1) {
      const frac = i / 4;
      if (frac > dashP) break;
      const px = lerp(ox + 20, tx - 30, frac);
      const py = oy + 10 + (i % 2 === 0 ? -7 : 7);
      buf.fillEllipse('color', px, py, 14, 6, INK_PALETTE.inkDeep, 0.72 * fade);
      buf.fillDisc('light', px, py, 4, INK_PALETTE.greyLight, 0.45 * fade);
    }
  } else if (actorKey === 'boar') {
    const chargeP = clamp(p / 0.48, 0, 1);
    const fade = p < 0.48 ? 1 : clamp(1 - (p - 0.48) / 0.36, 0, 1);
    const laneLen = 365;
    const laneHalf = 38;
    buf.drawPixelLine('color', ox + 16, oy - laneHalf, ox + 16 + laneLen, oy - laneHalf, 4, INK_PALETTE.boneDark, 0.78 * fade);
    buf.drawPixelLine('color', ox + 16, oy + laneHalf, ox + 16 + laneLen, oy + laneHalf, 4, INK_PALETTE.boneDark, 0.78 * fade);
    for (let x = ox + 22; x < ox + laneLen; x += 10) {
      buf.drawPixelLine('color', x, oy - laneHalf + 4, x, oy + laneHalf - 4, 3, INK_PALETTE.amberDark, 0.26 * fade);
    }
    for (let i = 0; i < 6; i += 1) {
      const cx = ox + 36 + ((i * 58 + chargeP * 260) % (laneLen - 34));
      buf.drawPixelLine('light', cx - 15, oy - 20, cx + 10, oy, 4.5, INK_PALETTE.amberBright, 0.92 * fade);
      buf.drawPixelLine('light', cx - 15, oy + 20, cx + 10, oy, 4.5, INK_PALETTE.amberBright, 0.92 * fade);
    }
  } else if (actorKey === 'treant') {
    // STRICTLY ZERO vermilion: 3 snaking subterranean root-vines + ancient sage rune circle
    const grow = easeOutCubic(clamp(p / 0.45, 0, 1));
    const fade = p > 0.78 ? clamp(1 - (p - 0.78) / 0.22, 0, 1) : 1;
    const rx = 98 * grow;
    const ry = 48 * grow;
    buf.fillEllipse('color', tx, ty + 10, rx * 0.92, ry * 0.92, INK_PALETTE.inkDeep, 0.45 * fade);
    buf.strokeEllipseRing('color', tx, ty + 10, rx, ry, 6, INK_PALETTE.sageDark, 0.92 * fade);
    buf.strokeEllipseRing('light', tx, ty + 10, rx * 0.94, ry * 0.94, 3.5, INK_PALETTE.sageLight, 0.85 * fade);
    buf.strokeEllipseRing('light', tx, ty + 10, rx * 0.64, ry * 0.64, 2.5, INK_PALETTE.bone, 0.52 * fade);
    for (let r = -1; r <= 1; r += 1) {
      const pts: { x: number; y: number }[] = [];
      const ws: number[] = [];
      for (let s = 0; s <= 12; s += 1) {
        const u = (s / 12) * grow;
        pts.push({
          x: lerp(ox + 26, tx, u),
          y: lerp(oy + 10, ty + 10 + r * 18, u) + Math.sin(u * Math.PI * 3.5 + r * 2.1) * 16,
        });
        ws.push(lerp(11, 3.5, s / 12));
      }
      buf.drawTaperedRibbon('color', pts, ws, INK_PALETTE.inkDeep, 0.92 * fade);
      buf.drawTaperedRibbon('color', pts, ws.map((w) => w * 0.72), INK_PALETTE.sageMid, 0.9 * fade);
      buf.drawTaperedRibbon('light', pts, ws.map((w) => w * 0.35), INK_PALETTE.sageLight, 0.55 * fade);
    }
  } else if (actorKey === 'ghost') {
    // Eerie expanding pale-jade ground mist halo
    const mistP = easeOutCubic(clamp(p / 0.65, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.35) / 0.65, 0, 1);
    buf.fillEllipse('light', ox + 10, oy + 8, 36 + mistP * 48, 16 + mistP * 20, INK_PALETTE.sageMid, 0.34 * fade);
    if (p >= 0.54) {
      const impP = clamp((p - 0.54) / 0.46, 0, 1);
      const r = lerp(74, 14, easeOutCubic(impP));
      buf.strokeEllipseRing('light', tx, ty + 10, r, r * 0.45, 4, INK_PALETTE.sageLight, 0.85 * (1 - impP));
    }
  } else if (actorKey === 'jiangshi') {
    // Grave-dust hop shock-ring
    const hopFade = clamp(1 - p / 0.56, 0, 1);
    if (hopFade > 0.02) {
      buf.strokeEllipseRing('color', ox + 16, oy + 12, 26 + p * 74, 12 + p * 30, 5, INK_PALETTE.boneDark, 0.76 * hopFade);
    }
  } else if (actorKey === 'shanxiao') {
    // Elite vermilion pulsing seismic danger-zone + 10 jagged lava-crimson ground fissures
    const warnP = clamp(p / 0.46, 0, 1);
    const fade = p > 0.84 ? clamp(1 - (p - 0.84) / 0.16, 0, 1) : 1;
    const maxR = 148;
    buf.fillEllipse('color', tx, ty + 10, maxR * 0.95, maxR * 0.45, INK_PALETTE.vermilionDark, 0.28 * fade);
    buf.strokeEllipseRing('color', tx, ty + 10, maxR, maxR * 0.48, 7, INK_PALETTE.vermilionDark, 0.94 * fade);
    buf.strokeEllipseRing('light', tx, ty + 10, maxR, maxR * 0.48, 4, INK_PALETTE.vermilionBright, 0.92 * fade);
    buf.strokeEllipseRing('light', tx, ty + 10, maxR * warnP, maxR * 0.48 * warnP, 4.5, INK_PALETTE.vermilion, 0.8 * fade);
    if (p >= 0.45) {
      const crackA = clamp(1 - (p - 0.45) / 0.55, 0, 1);
      for (let i = 0; i < 10; i += 1) {
        const ang = (i / 10) * Math.PI * 2 + 0.18 + (rng() - 0.5) * 0.15;
        const len = maxR * (0.68 + rng() * 0.36);
        const mx = tx + Math.cos(ang) * len * 0.52;
        const my = ty + 10 + Math.sin(ang) * len * 0.24;
        const ex = tx + Math.cos(ang + 0.16) * len;
        const ey = ty + 10 + Math.sin(ang + 0.16) * len * 0.47;
        buf.drawPixelLine('color', tx, ty + 10, mx, my, 7, INK_PALETTE.inkDeep, 0.96 * crackA);
        buf.drawPixelLine('light', tx, ty + 10, mx, my, 3, INK_PALETTE.vermilion, 0.85 * crackA);
        buf.drawPixelLine('light', mx, my, ex, ey, 4.5, INK_PALETTE.vermilionBright, 0.95 * crackA);
      }
    }
  } else if (actorKey === 'boss_magistrate') {
    // Rotating Imperial Vermilion & Gold Bagua/Seal Array under target
    const sealP = clamp(p / 0.54, 0, 1);
    const fade = p > 0.88 ? clamp(1 - (p - 0.88) / 0.12, 0, 1) : 1;
    const r = 110 * easeOutCubic(clamp(sealP * 1.3, 0, 1));
    buf.fillEllipse('light', tx, ty + 8, r * 0.88, r * 0.44, INK_PALETTE.vermilion, 0.28 * fade);
    buf.strokeEllipseRing('color', tx, ty + 8, r, r * 0.5, 7, INK_PALETTE.vermilionDark, 0.95 * fade);
    buf.strokeEllipseRing('light', tx, ty + 8, r, r * 0.5, 4, INK_PALETTE.vermilionBright, 0.95 * fade);
    buf.strokeEllipseRing('light', tx, ty + 8, r * 0.74, r * 0.37, 3.5, INK_PALETTE.amberBright, 0.78 * fade);
    for (let k = 0; k < 12; k += 1) {
      const a = p * 3.8 + (k / 12) * Math.PI * 2;
      const x0 = tx + Math.cos(a) * r * 0.76;
      const y0 = ty + 8 + Math.sin(a) * r * 0.38;
      const x1 = tx + Math.cos(a) * r * 1.12;
      const y1 = ty + 8 + Math.sin(a) * r * 0.56;
      buf.drawPixelLine('light', x0, y0, x1, y1, 3.5, k % 3 === 0 ? INK_PALETTE.amberBright : INK_PALETTE.vermilionBright, 0.92 * fade);
    }
  }
}

/**
 * Renders bespoke, high-impact foreground Dual-Buffer PixelFX for all 10 actors.
 */
export function renderActorPixelFxFront(buf: PixelFxDualBuffer, strike: PixelFxStrikeInput): void {
  const { actorKey, progress: p, sweepSign, originX: ox, originY: oy, targetX: tx, targetY: ty } = strike;
  const rng = createSeededRng(strike.seed);

  if (actorKey === 'player_mortal') {
    // 提灯少年 · 引灯焚火（单体双螺旋金焰火球 + 8瓣莲焰爆裂 · 严禁朱砂）
    const muzzleX = ox + 56;
    const muzzleY = oy - 30;
    const hitX = tx - 8;
    const hitY = ty - 30;

    // Stage 1 (0% -> 24%): Inward ember vortex pull into lantern mouth + double brass-gold rings!
    const pullP = clamp(p / 0.24, 0, 1);
    const pullFade = clamp(1 - pullP, 0, 1);
    if (pullFade > 0.02) {
      const rr = lerp(38, 8, easeOutCubic(pullP));
      buf.strokeEllipseRing('color', muzzleX, muzzleY, rr, rr, 4.5, INK_PALETTE.amberDark, 0.85 * pullFade);
      buf.strokeEllipseRing('light', muzzleX, muzzleY, rr * 0.9, rr * 0.9, 3, INK_PALETTE.amberBright, 0.96 * pullFade);
      for (let k = 0; k < 8; k += 1) {
        const ang = (k / 8) * Math.PI * 2 + pullP * 2.4;
        const d0 = lerp(52, 8, easeOutCubic(pullP));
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
      buf.drawPixelCrossSpark(muzzleX + 4, muzzleY, 22 * (1 - Math.abs(pullP - 0.55) * 1.6), INK_PALETTE.amberBright, INK_PALETTE.boneBright, 0.98);
    }

    // Stage 2 (14% -> 53%): Blazing Twin-Helix Dragon-Comet Fireball!
    const flightP = clamp((p - 0.14) / 0.39, 0, 1);
    if (p >= 0.14 && flightP < 1) {
      const t = easeOutQuad(flightP);
      const fx = lerp(muzzleX, hitX, t);
      const fy = lerp(muzzleY, hitY, t) + Math.sin(flightP * Math.PI * 2.2) * 3.5;

      // Twin counter-winding helical ember ribbons!
      for (const hSign of [-1, 1]) {
        const hPts: { x: number; y: number }[] = [];
        const hWs: number[] = [];
        for (let s = 0; s <= 14; s += 1) {
          const frac = s / 14;
          const bx = fx - frac * 136;
          const by = fy + Math.sin(p * 44 - frac * 10.5) * frac * 15 * hSign;
          hPts.push({ x: bx, y: by });
          hWs.push(lerp(15, 2.5, frac));
        }
        buf.drawTaperedRibbon('color', hPts, hWs, INK_PALETTE.amberDark, 0.85);
        buf.drawTaperedRibbon('light', hPts.slice(0, 10), hWs.slice(0, 10).map((w) => w * 0.62), hSign > 0 ? INK_PALETTE.amberBright : INK_PALETTE.amber, 0.92);
      }

      // Central blazing comet spine
      const corePts: { x: number; y: number }[] = [];
      const coreWs: number[] = [];
      for (let s = 0; s <= 10; s += 1) {
        const frac = s / 10;
        corePts.push({ x: fx - frac * 108, y: fy + Math.cos(p * 36 - frac * 6) * frac * 4 });
        coreWs.push(lerp(22, 3, frac));
      }
      buf.drawTaperedRibbon('color', corePts, coreWs, INK_PALETTE.amber, 0.94);
      buf.drawTaperedRibbon('light', corePts.slice(0, 7), coreWs.slice(0, 7).map((w) => w * 0.56), INK_PALETTE.boneBright, 0.95);

      // 14 deterministic peeling ember sparks
      for (let k = 0; k < 14; k += 1) {
        const phase = (p * 5.8 + rng()) % 1;
        const sx = fx - 12 - phase * 124;
        const sy = fy + (rng() - 0.5) * 42 * phase;
        buf.fillDisc('light', sx, sy, 3.4 * (1 - phase * 0.5), k % 3 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.amberBright, 0.95 * (1 - phase));
      }

      // Layered blazing fireball head + directional muzzle flare
      const pulse = 1 + 0.16 * Math.sin(p * 52);
      buf.fillDisc('color', fx - 2, fy, 20 * pulse, INK_PALETTE.amberDark, 0.88);
      buf.fillDisc('color', fx, fy, 15 * pulse, INK_PALETTE.amber, 0.98);
      buf.fillDisc('light', fx, fy, 30 * pulse, INK_PALETTE.amber, 0.52);
      buf.fillDisc('light', fx + 2, fy, 13 * pulse, INK_PALETTE.amberBright, 0.98);
      buf.fillDisc('light', fx + 4, fy, 7.2, INK_PALETTE.boneBright, 1);
      buf.drawPixelCrossSpark(fx + 5, fy, 19 * pulse, INK_PALETTE.amberBright, INK_PALETTE.boneBright, 0.92);
    }

    // Stage 3 (52% -> 100%): 8-Petal Lotus Ember Detonation + rising lantern sparks!
    if (p >= 0.52) {
      const detP = clamp((p - 0.52) / 0.48, 0, 1);
      const detFade = clamp(1 - detP, 0, 1);
      const r = 18 + easeOutCubic(detP) * 72;

      buf.fillDisc('color', hitX, hitY, r * 0.68, INK_PALETTE.amberDark, 0.56 * detFade);
      buf.strokeEllipseRing('color', hitX, hitY, r, r, 7 * detFade + 2, INK_PALETTE.amber, 0.9 * detFade);
      buf.strokeEllipseRing('light', hitX, hitY, r * 0.96, r * 0.96, 5 * detFade + 1.5, INK_PALETTE.amberBright, 0.98 * detFade);
      buf.strokeEllipseRing('light', hitX, hitY, r * 0.64, r * 0.64, 3 * detFade + 1, INK_PALETTE.boneBright, 0.85 * detFade);
      buf.fillDisc('light', hitX, hitY, r * 0.44, INK_PALETTE.boneBright, 0.92 * detFade);

      // 8 curved lotus flame petals
      for (let k = 0; k < 8; k += 1) {
        const ang = (k / 8) * Math.PI * 2 + detP * 0.65;
        const inner = r * 0.25;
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
      // Rising lantern embers floating upward
      for (let k = 0; k < 10; k += 1) {
        const ex = hitX + (rng() - 0.5) * 96;
        const ey = hitY + 12 - detP * (65 + rng() * 55);
        buf.fillDisc('light', ex, ey, 3.2, k % 2 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.amberBright, 0.9 * detFade);
      }
      buf.drawPixelCrossSpark(hitX, hitY, 34 * detFade, INK_PALETTE.amberBright, INK_PALETTE.boneBright, detFade);
    }
  } else if (actorKey === 'player_sheng') {
    // 武生（阳面）· 游龙惊鸿（居合闪芒 + 墨龙穿云长枪 + 3道破空音爆环 + 三连X贯星斩 · 零朱砂）
    const sx = ox + 30;
    const sy = oy - 26;

    // Stage 1 (0% -> 18%): Iaido Sword-Guard Diamond Flash + inward compression needles
    if (p < 0.22) {
      const fP = clamp(p / 0.22, 0, 1);
      const fA = Math.sin(fP * Math.PI);
      buf.drawPixelCrossSpark(sx - 6, sy + 4, 34 * fA, INK_PALETTE.bone, INK_PALETTE.boneBright, fA);
      buf.strokeEllipseRing('light', sx - 6, sy + 4, lerp(36, 6, fP), lerp(36, 6, fP), 3, INK_PALETTE.boneBright, 0.85 * fA);
    }

    // Stage 2 (10% -> 64%): Boiling Ink-Dragon Piercing Lance + 3 Elliptical Sonic-Boom Air Rings!
    const thrustP = clamp((p - 0.1) / 0.34, 0, 1);
    const fade = p < 0.1 ? 0 : clamp(1 - (p - 0.28) / 0.72, 0, 1);
    if (fade > 0.02) {
      const reach = 445 * easeOutCubic(thrustP);
      const pts: { x: number; y: number }[] = [];
      const inkW: number[] = [];
      const steelW: number[] = [];
      const coreW: number[] = [];
      for (let i = 0; i <= 14; i += 1) {
        const u = i / 14;
        const jitter = Math.sin(u * Math.PI * 5 + p * 30) * 3.5 * (1 - u);
        pts.push({ x: sx + reach * u, y: sy + jitter });
        const env = Math.pow(Math.sin(u * Math.PI), 0.75);
        inkW.push(Math.max(3, (34 * env + 5) * fade));
        steelW.push(Math.max(2, (20 * env + 3) * fade));
        coreW.push(Math.max(1.5, (11 * env + 2) * fade));
      }
      buf.drawTaperedRibbon('color', pts, inkW, INK_PALETTE.inkDeep, 0.96 * fade);
      buf.drawTaperedRibbon('color', pts, steelW, INK_PALETTE.greyLight, 0.82 * fade);
      buf.drawTaperedRibbon('light', pts, coreW, INK_PALETTE.boneBright, 1.0 * fade);

      // 3 staggered elliptical sonic-boom rings punched along the thrust axis!
      [0.24, 0.56, 0.84].forEach((ratio, idx) => {
        if (thrustP < ratio * 0.8) return;
        const ringGrow = clamp((thrustP - ratio * 0.65) * 2.2, 0, 1);
        const rx = 12 + ringGrow * 12;
        const ry = 28 + ringGrow * (34 - idx * 5);
        const rcx = sx + reach * ratio;
        buf.strokeEllipseRing('color', rcx - 3, sy, rx, ry, 5 * fade + 1.5, INK_PALETTE.inkDeep, 0.85 * fade);
        buf.strokeEllipseRing('light', rcx, sy, rx, ry, 3.5 * fade + 1, INK_PALETTE.boneBright, 0.94 * fade);
      });

      // Parallel supersonic wind needles
      for (const dy of [-22, 22]) {
        buf.drawPixelLine('light', sx + 14, sy + dy, sx + reach * 0.82, sy + dy * 0.55, 3, INK_PALETTE.bone, 0.68 * fade);
      }

      // Tip spearhead starburst
      buf.drawPixelCrossSpark(sx + reach + 10, sy, 36 * fade, INK_PALETTE.bone, INK_PALETTE.boneBright, fade);
    }

    // Stage 3 (24% -> 100%): Triple Staggered X-Cross Star-Cuts bursting sequentially across all 3 targets!
    if (p >= 0.24) {
      const cutTargets = [
        { x: tx, y: ty - 24, delay: 0.0 },
        { x: tx + 78, y: ty - 84, delay: 0.08 },
        { x: tx + 78, y: ty + 38, delay: 0.14 },
      ];
      cutTargets.forEach((ct, idx) => {
        const cp = clamp((p - 0.24 - ct.delay) / 0.56, 0, 1);
        if (cp <= 0 || cp >= 1) return;
        const ca = Math.sin(cp * Math.PI);
        const sz = lerp(18, 44, easeOutCubic(cp));
        buf.drawXSlash(ct.x, ct.y, sz, idx * 0.28, INK_PALETTE.inkDeep, INK_PALETTE.bone, INK_PALETTE.boneBright, ca);
      });
    }
  } else if (actorKey === 'player_dan') {
    // 青衣旦（阴面）· 水袖惊鸿（220° 双水袖墨月旋风 + 14瓣青玉飞花 + 双重回风月刃 · 零朱砂）
    const sweepP = easeOutCubic(clamp(p / 0.72, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.36) / 0.64, 0, 1);
    const startAng = -1.96 * sweepSign;
    const endAng = lerp(-1.96 * sweepSign, 1.96 * sweepSign, sweepP);

    // 3-layer billowing calligraphy water-sleeve ribbons (Ink edge + Celadon jade + Luminous Pearl core)
    for (let layer = 0; layer < 2; layer += 1) {
      const rad = layer === 0 ? 324 : 254;
      const pts: { x: number; y: number }[] = [];
      const ws: number[] = [];
      for (let i = 0; i <= 28; i += 1) {
        const u = i / 28;
        const ang = lerp(startAng, endAng, u);
        const wave = Math.sin(u * Math.PI * 3.5 + layer * 1.5 + p * 6) * 24;
        pts.push({
          x: ox + Math.cos(ang) * (rad + wave),
          y: oy - 22 + Math.sin(ang) * (rad * 0.62 + wave * 0.55),
        });
        ws.push((layer === 0 ? 28 : 18) * Math.sin(u * Math.PI) * fade + 3.5);
      }
      buf.drawTaperedRibbon('color', pts, ws, INK_PALETTE.inkDeep, 0.88 * fade);
      buf.drawTaperedRibbon('color', pts, ws.map((w) => w * 0.78), layer === 0 ? INK_PALETTE.bone : INK_PALETTE.sageMid, 0.92 * fade);
      buf.drawTaperedRibbon('light', pts, ws.map((w) => w * 0.44), layer === 0 ? INK_PALETTE.boneBright : INK_PALETTE.sageLight, 0.94 * fade);
    }

    // 14 fluttering pearl & celadon ink-blossom petals spiraling outward along the sleeve arc!
    for (let k = 0; k < 14; k += 1) {
      const u = (k + 0.5) / 14;
      const ang = lerp(startAng, endAng, u) + (rng() - 0.5) * 0.25;
      const dist = 160 + sweepP * (185 + rng() * 65);
      const px = ox + Math.cos(ang) * dist;
      const py = oy - 24 + Math.sin(ang) * dist * 0.62 - sweepP * 24;
      const col = k % 2 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.sageLight;
      buf.drawPixelLine('light', px - 4, py - 2, px + 4, py + 2, 4, col, 0.92 * fade);
    }

    // Double Crescent Gale-Wall sweeping all 3 targets backward + helical wind vortex rings!
    const cresX = lerp(ox + 155, tx + 116, sweepP);
    buf.strokeEllipseRing('color', cresX - 54, oy - 20, 124, 108, 12 * fade + 3, INK_PALETTE.sageDark, 0.85 * fade, -0.78, 0.78);
    buf.strokeEllipseRing('light', cresX - 50, oy - 20, 122, 106, 7 * fade + 2, INK_PALETTE.boneBright, 0.96 * fade, -0.76, 0.76);
    buf.strokeEllipseRing('light', cresX - 78, oy - 20, 96, 84, 4.5 * fade + 1.5, INK_PALETTE.sageLight, 0.86 * fade, -0.68, 0.68);
  } else if (actorKey === 'wolf') {
    // 山狼 · 暗影双噬（上下骨牙咬合 + 3道错位利爪撕裂 + 墨滴飞溅 · 零朱砂）
    const biteP = clamp((p - 0.08) / 0.44, 0, 1);
    const fade = clamp(1 - Math.max(0, p - 0.32) / 0.68, 0, 1);
    if (biteP > 0 && fade > 0.02) {
      // Snapping upper & lower feral fang jaws clamping shut onto target!
      const jawGap = lerp(52, 6, easeOutCubic(biteP));
      for (const jSign of [-1, 1]) {
        const jcy = ty - 28 + jSign * jawGap;
        buf.strokeEllipseRing('color', tx - 8, jcy, 54, 24, 9 * fade + 2, INK_PALETTE.inkDeep, 0.94 * fade, jSign < 0 ? 0.25 : 3.4, jSign < 0 ? 2.9 : 6.0);
        buf.strokeEllipseRing('light', tx - 8, jcy, 52, 22, 4 * fade + 1.5, INK_PALETTE.boneBright, 0.96 * fade, jSign < 0 ? 0.3 : 3.45, jSign < 0 ? 2.85 : 5.95);
        // 4 razor fangs per jaw
        for (let f = -1.5; f <= 1.5; f += 1) {
          const fx = tx - 8 + f * 22;
          buf.drawPixelLine('light', fx, jcy + jSign * 14, fx, jcy - jSign * 8, 4, INK_PALETTE.boneBright, 0.96 * fade);
        }
      }
      // 3 staggered jagged diagonal claw rakes
      [-28, 0, 28].forEach((offsetY, idx) => {
        const lp = clamp((biteP - idx * 0.08) / 0.72, 0, 1);
        if (lp <= 0) return;
        const x0 = tx - 72;
        const y0 = ty - 62 + offsetY;
        const x1 = lerp(x0, tx + 68, easeOutCubic(lp));
        const y1 = lerp(y0, ty + 24 + offsetY, easeOutCubic(lp));
        buf.drawPixelLine('color', x0, y0, x1, y1, 11 * fade + 2, INK_PALETTE.inkDeep, 0.96 * fade);
        buf.drawPixelLine('light', x0, y0, x1, y1, 4.5 * fade + 1.5, INK_PALETTE.boneBright, 0.98 * fade);
      });
      for (let i = 0; i < 10; i += 1) {
        const ang = (rng() - 0.5) * 1.6;
        const dist = 24 + biteP * 84 * rng();
        buf.fillDisc('color', tx + Math.cos(ang) * dist, ty - 28 + Math.sin(ang) * dist, 4, INK_PALETTE.inkDeep, 0.88 * fade);
      }
    }
  } else if (actorKey === 'boar') {
    // 野猪 · 踏尘蓄角（双层破风音爆锥 + 滚滚土尘 + 重撞冲击环 · 零朱砂）
    if (p >= 0.4) {
      const rushP = clamp((p - 0.4) / 0.38, 0, 1);
      const fade = clamp(1 - (p - 0.58) / 0.42, 0, 1);
      const prowX = lerp(ox + 68, tx + 32, easeOutCubic(rushP));
      // Outer & inner V-shaped sonic mach-cones
      for (const sign of [-1, 1]) {
        buf.drawPixelLine('color', prowX - 96, oy - 14 + sign * 62, prowX + 26, oy - 14, 14 * fade + 2, INK_PALETTE.inkDeep, 0.92 * fade);
        buf.drawPixelLine('light', prowX - 94, oy - 14 + sign * 60, prowX + 26, oy - 14, 6 * fade + 1.5, INK_PALETTE.boneBright, 0.98 * fade);
        buf.drawPixelLine('light', prowX - 122, oy - 14 + sign * 44, prowX - 18, oy - 14, 4 * fade + 1, INK_PALETTE.amberBright, 0.88 * fade);
      }
      // Billowing dust plumes trailing behind hooves
      for (let i = 0; i < 10; i += 1) {
        const dx = prowX - 38 - i * 32;
        const dy = oy + 14 + (rng() - 0.5) * 34;
        buf.fillDisc('color', dx, dy, 13 + i * 2.4, INK_PALETTE.boneDark, 0.52 * fade);
      }
      if (p >= 0.58) {
        const impP = clamp((p - 0.58) / 0.42, 0, 1);
        const r = 24 + easeOutCubic(impP) * 78;
        buf.strokeEllipseRing('light', tx, ty - 16, r * 0.55, r, 6 * (1 - impP) + 2, INK_PALETTE.amberBright, 0.92 * (1 - impP));
      }
    }
  } else if (actorKey === 'treant') {
    // 树妖 · 古木沉根（6根向内弯折的苍绿荆棘囚笼 + 14片古林青叶风暴 · 严禁朱砂！）
    if (p >= 0.38) {
      const eruptP = easeOutCubic(clamp((p - 0.38) / 0.26, 0, 1));
      const fade = clamp(1 - Math.max(0, p - 0.72) / 0.28, 0, 1);
      const spikes = [
        { dx: -68, h: 108, curve: 26 },
        { dx: -40, h: 138, curve: 18 },
        { dx: -12, h: 152, curve: 8 },
        { dx: 16, h: 150, curve: -8 },
        { dx: 44, h: 134, curve: -20 },
        { dx: 70, h: 106, curve: -28 },
      ];
      spikes.forEach((sp) => {
        const curH = sp.h * eruptP;
        const base = { x: tx + sp.dx, y: ty + 14 };
        const mid = { x: tx + sp.dx + sp.curve * 0.25 * eruptP, y: ty + 14 - curH * 0.56 };
        const tip = { x: tx + sp.dx + sp.curve * eruptP, y: ty + 14 - curH };
        buf.drawTaperedRibbon('color', [base, mid, tip], [22, 12, 3], INK_PALETTE.inkDeep, 0.96 * fade);
        buf.drawTaperedRibbon('color', [base, mid, tip], [14, 8, 2], INK_PALETTE.sageDark, 0.94 * fade);
        buf.drawTaperedRibbon('light', [base, mid, tip], [5, 3.5, 1.5], INK_PALETTE.sageLight, 0.92 * fade);
      });
      // Swirling 14 ancient sage leaves
      for (let k = 0; k < 14; k += 1) {
        const ang = (k / 14) * Math.PI * 2 + p * 4;
        const rad = 36 + rng() * 76;
        const lx = tx + Math.cos(ang) * rad;
        const ly = ty - 16 - eruptP * (40 + rng() * 88);
        buf.drawPixelLine('light', lx - 4, ly - 2, lx + 4, ly + 2, 4, k % 3 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.sageLight, 0.9 * fade);
      }
    }
  } else if (actorKey === 'shanxiao') {
    // 山魈 · 赤瞳裂地（红眼跃空残影 + 三重朱砂地震冲波 + 14块飞天玄石 · 允许朱砂）
    if (p < 0.48) {
      // Blazing vermilion eye-flare trail following its parabolic leap!
      const leapP = clamp(p / 0.48, 0, 1);
      const pts: { x: number; y: number }[] = [];
      const ws: number[] = [];
      for (let s = 0; s <= 10; s += 1) {
        const t = clamp(leapP - s * 0.04, 0, 1);
        pts.push({
          x: lerp(ox, tx - 72, easeOutQuad(t)) + 16,
          y: oy - Math.sin(t * Math.PI) * 105 - 76,
        });
        ws.push(lerp(14, 2, s / 10));
      }
      buf.drawTaperedRibbon('light', pts, ws, INK_PALETTE.vermilionBright, 0.92);
      buf.drawPixelCrossSpark(pts[0].x, pts[0].y, 24, INK_PALETTE.vermilionBright, INK_PALETTE.boneBright, 0.98);
    }
    if (p >= 0.45) {
      const burstP = easeOutCubic(clamp((p - 0.45) / 0.5, 0, 1));
      const fade = clamp(1 - burstP, 0, 1);
      const rx = lerp(46, 206, burstP);
      buf.strokeEllipseRing('color', tx, ty + 10, rx, rx * 0.48, 14 * fade + 3, INK_PALETTE.vermilionDark, 0.94 * fade);
      buf.strokeEllipseRing('light', tx, ty + 10, rx, rx * 0.48, 7 * fade + 2, INK_PALETTE.vermilionBright, 0.98 * fade);
      buf.strokeEllipseRing('light', tx, ty + 10, rx * 0.72, rx * 0.35, 4.5 * fade + 1.5, INK_PALETTE.boneBright, 0.92 * fade);
      buf.drawPixelCrossSpark(tx, ty - 6, 42 * fade, INK_PALETTE.vermilionBright, INK_PALETTE.boneBright, fade);
      // 14 flying jagged ink-stone boulders
      for (let k = 0; k < 14; k += 1) {
        const ang = (k / 14) * Math.PI * 2 + rng() * 0.35;
        const dist = burstP * (98 + rng() * 82);
        const jumpY = Math.sin(burstP * Math.PI) * (66 + rng() * 58);
        const bx = tx + Math.cos(ang) * dist;
        const by = ty + 8 + Math.sin(ang) * dist * 0.45 - jumpY;
        buf.fillDisc('color', bx, by, 7, INK_PALETTE.inkDeep, 0.96 * fade);
        buf.fillDisc('color', bx - 1, by - 1, 4.5, INK_PALETTE.inkSlate, 0.95 * fade);
        buf.fillDisc('light', bx - 2, by - 2, 2.5, INK_PALETTE.vermilionBright, 0.75 * fade);
      }
    }
  } else if (actorKey === 'ghost') {
    // 游魂 · 裂魂哭啸（双波魂啸声波环 + DNA双螺旋游离鬼火 + 命中幽冥塌缩 · 零朱砂）
    const rippleP = easeOutCubic(clamp(p / 0.44, 0, 1));
    const rippleFade = clamp(1 - p / 0.46, 0, 1);
    if (rippleFade > 0.02) {
      buf.strokeEllipseRing('light', ox + 22, oy - 28, 20 + rippleP * 86, 26 + rippleP * 96, 4.5, INK_PALETTE.sageLight, 0.88 * rippleFade);
      buf.strokeEllipseRing('light', ox + 22, oy - 28, 12 + rippleP * 54, 16 + rippleP * 62, 3, INK_PALETTE.boneBright, 0.75 * rippleFade);
    }
    const orbP = clamp((p - 0.1) / 0.48, 0, 1);
    if (orbP > 0 && orbP < 1) {
      // Twin DNA double-helix homing ghost-fire wisps!
      for (const hSign of [-1, 1]) {
        const pts: { x: number; y: number }[] = [];
        const ws: number[] = [];
        for (let s = 0; s <= 10; s += 1) {
          const tt = clamp(orbP - s * 0.03, 0, 1);
          pts.push({
            x: lerp(ox + 28, tx, easeOutQuad(tt)),
            y: lerp(oy - 28, ty - 28, tt) + Math.sin(tt * Math.PI * 3.5) * 32 * hSign,
          });
          ws.push(lerp(18, 3, s / 10));
        }
        buf.drawTaperedRibbon('color', pts, ws, INK_PALETTE.sageDark, 0.82);
        buf.drawTaperedRibbon('light', pts, ws.map((w) => w * 0.56), hSign > 0 ? INK_PALETTE.sageLight : INK_PALETTE.boneBright, 0.92);
        buf.fillDisc('light', pts[0].x, pts[0].y, 20, INK_PALETTE.sageLight, 0.52);
        buf.fillDisc('light', pts[0].x, pts[0].y, 10, INK_PALETTE.boneBright, 0.98);
      }
    }
    if (p >= 0.54) {
      const impP = clamp((p - 0.54) / 0.46, 0, 1);
      const fade = clamp(1 - impP, 0, 1);
      const r = lerp(68, 8, easeOutCubic(impP));
      buf.strokeEllipseRing('light', tx, ty - 28, r, r, 5, INK_PALETTE.sageLight, 0.95 * fade);
      buf.drawPixelCrossSpark(tx, ty - 28, 32 * fade, INK_PALETTE.sageLight, INK_PALETTE.boneBright, fade);
    }
  } else if (actorKey === 'jiangshi') {
    // 行尸 · 镇尸破符（黄符飞脱 + 刚直双骨爪下劈撕裂 + 幽墨尸气爆散 · 零朱砂）
    // Spinning detached yellow forehead talisman fluttering up!
    if (p < 0.72) {
      const tp = clamp(p / 0.72, 0, 1);
      const talX = ox + 20 + tp * 84 + Math.sin(tp * 9) * 14;
      const talY = oy - 68 - Math.sin(tp * Math.PI) * 46;
      buf.drawTalismanSlip(talX, talY, tp * 7.5, INK_PALETTE.amber, INK_PALETTE.boneBright, 1 - tp * 0.6);
    }
    const clawP = clamp((p - 0.14) / 0.42, 0, 1);
    const fade = clamp(1 - Math.max(0, p - 0.34) / 0.66, 0, 1);
    if (clawP > 0 && fade > 0.02) {
      [-22, 22].forEach((dx) => {
        const endY = lerp(ty - 88, ty + 16, easeOutCubic(clawP));
        buf.drawPixelLine('color', tx - 38 + dx, ty - 88, tx - 4 + dx, endY, 15, INK_PALETTE.inkDeep, 0.96 * fade);
        buf.drawPixelLine('light', tx - 38 + dx, ty - 88, tx - 4 + dx, endY, 6, INK_PALETTE.boneBright, 0.98 * fade);
      });
      // Grave miasma puffs erupting on slam
      for (let i = 0; i < 6; i += 1) {
        const ang = (i / 6) * Math.PI * 2 + rng() * 0.4;
        const dist = clawP * 54;
        buf.fillDisc('color', tx + Math.cos(ang) * dist, ty - 10 + Math.sin(ang) * dist * 0.5, 11, INK_PALETTE.inkSlate, 0.62 * fade);
      }
    }
  } else if (actorKey === 'boss_magistrate') {
    // 纸扎判官（Boss）· 朱笔勾魂 · 敕令天诛（巨幅朱墨挥毫环 + 5张旋转镇魂朱符 + 天落敕令光柱 · 允许朱砂）
    // Phase 1 (0% -> 46%): Grand sweeping vermilion & pitch-ink calligraphy brush arc dripping crimson ink!
    const brushP = easeOutCubic(clamp(p / 0.44, 0, 1));
    const brushFade = clamp(1 - Math.max(0, p - 0.34) / 0.5, 0, 1);
    if (brushFade > 0.02) {
      const aEnd = lerp(-1.35, 1.35, brushP);
      buf.strokeEllipseRing('color', ox + 10, oy - 24, 182, 162, 26 * brushFade + 4, INK_PALETTE.inkDeep, 0.96 * brushFade, -1.35, aEnd);
      buf.strokeEllipseRing('light', ox + 10, oy - 24, 182, 162, 13 * brushFade + 2.5, INK_PALETTE.vermilionBright, 0.98 * brushFade, -1.3, aEnd);
      buf.strokeEllipseRing('light', ox + 10, oy - 24, 166, 148, 4 * brushFade + 1, INK_PALETTE.amberBright, 0.78 * brushFade, -1.2, aEnd);
      // Flying crimson ink droplets flung off the brush tip!
      for (let d = 0; d < 8; d += 1) {
        const da = aEnd - d * 0.24;
        const dr = 186 + (rng() - 0.3) * 34;
        buf.fillDisc('light', ox + 10 + Math.cos(da) * dr, oy - 24 + Math.sin(da) * dr * 0.88, 4.5, INK_PALETTE.vermilionBright, 0.92 * brushFade);
      }
    }

    // Phase 2 (14% -> 62%): 5 Spinning Imperial Paper Talisman Blades fanning outward!
    const fanP = clamp((p - 0.14) / 0.48, 0, 1);
    if (fanP > 0 && fanP < 1) {
      for (let i = -2; i <= 2; i += 1) {
        const ang = i * 0.24;
        const dist = 415 * easeOutQuad(fanP);
        const px = ox + 36 + Math.cos(ang) * dist;
        const py = oy - 24 + Math.sin(ang) * dist * 0.72;
        buf.drawTalismanSlip(px, py, ang + p * 12, INK_PALETTE.vermilion, INK_PALETTE.amberBright, 0.98);
        buf.fillDisc('light', px, py, 16, INK_PALETTE.vermilionBright, 0.48);
      }
    }

    // Phase 3 (50% -> 100%): Heaven-Descending Imperial Seal Sky-Pillar slamming down onto the '敕' seal!
    if (p >= 0.5) {
      const detP = easeOutCubic(clamp((p - 0.5) / 0.48, 0, 1));
      const detFade = clamp(1 - detP, 0, 1);
      const topY = lerp(0, ty - 26, detP * 0.55);
      buf.drawPixelLine('color', tx, topY, tx, ty + 10, 46 * detFade + 8, INK_PALETTE.vermilionDark, 0.88 * detFade);
      buf.drawPixelLine('light', tx, topY, tx, ty + 10, 26 * detFade + 5, INK_PALETTE.vermilionBright, 0.98 * detFade);
      buf.drawPixelLine('light', tx, topY, tx, ty + 10, 10 * detFade + 2.5, INK_PALETTE.boneBright, 1.0 * detFade);
      // Double concentric shockwaves + soaring calligraphy embers
      const r1 = 94 + detP * 114;
      buf.strokeEllipseRing('light', tx, ty + 8, r1, r1 * 0.5, 8 * detFade + 2, INK_PALETTE.vermilionBright, 0.98 * detFade);
      buf.strokeEllipseRing('light', tx, ty + 8, r1 * 0.72, r1 * 0.36, 4.5 * detFade + 1.5, INK_PALETTE.amberBright, 0.88 * detFade);
      buf.drawPixelCrossSpark(tx, ty - 14, 46 * detFade, INK_PALETTE.vermilionBright, INK_PALETTE.boneBright, detFade);
      for (let k = 0; k < 12; k += 1) {
        const ex = tx + (rng() - 0.5) * 140;
        const ey = ty + 8 - detP * (80 + rng() * 140);
        buf.fillDisc('light', ex, ey, 3.6, k % 2 === 0 ? INK_PALETTE.amberBright : INK_PALETTE.vermilionBright, 0.92 * detFade);
      }
    }
  }
}
