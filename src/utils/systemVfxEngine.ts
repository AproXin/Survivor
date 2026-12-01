import {
  INK_PALETTE,
  clamp,
  easeOutCubic,
  easeOutQuad,
  lerp,
} from './vfxMath';
import {
  PixelFxDualBuffer,
  createSeededRng,
} from './pixelFxEngine';

export type SystemVfxId =
  | 'flip_yang_sheng'
  | 'flip_yin_dan'
  | 'realm_shift'
  | 'lantern_refill'
  | 'taboo_warning'
  | 'levelup_pickup';

export interface SystemVfxSpec {
  id: SystemVfxId;
  name: string;
  subtitle: string;
  duration: number;
  allowVermilion: boolean;
  summary: string;
  layers: string;
  bakedFile: string;
}

export const SYSTEM_VFX_SPECS: SystemVfxSpec[] = [
  {
    id: 'flip_yang_sheng',
    name: '阳面翻面 · 太极墨闪',
    subtitle: '武生登场切换',
    duration: 0.78,
    allowVermilion: false,
    summary: '黑白太极墨环急速对旋 -> 银白刀锋十字闪芒与飞白墨弧爆发（零朱砂）',
    layers: '太极双鱼墨弧 · 破空银白星芒 · 飞白墨气余波',
    bakedFile: 'vfx/sys_flip_yang_sheng.png',
  },
  {
    id: 'flip_yin_dan',
    name: '阴面翻面 · 青莲月旋',
    subtitle: '青衣旦登场切换',
    duration: 0.84,
    allowVermilion: false,
    summary: '碧潭月镜旋涡盛放 + 8瓣青莲水纹阵与14片飘旋月华花瓣（零朱砂）',
    layers: '碧玉水镜地阵 · 双重月轮弦弧 · 14瓣青莲飞花',
    bakedFile: 'vfx/sys_flip_yin_dan.png',
  },
  {
    id: 'realm_shift',
    name: '双界切换 · 水墨翻卷',
    subtitle: '人间 ↔ 诡界过渡',
    duration: 1.05,
    allowVermilion: false,
    summary: '斜向墨浪卷轴横扫全屏 -> 幽青界缝辉光裂线与漫天飘落纸灰（零朱砂）',
    layers: '水墨卷浪帷幕 · 幽青界缝裂光 · 24缕飘落纸灰',
    bakedFile: 'vfx/sys_realm_shift.png',
  },
  {
    id: 'lantern_refill',
    name: '添油续火 · 祖火庇护',
    subtitle: '灯油回复 / 安全区结界',
    duration: 0.96,
    allowVermilion: false,
    summary: '琥珀暖焰三螺旋盘升 + 同心祖火庇护结界环与金烬星屑（零朱砂）',
    layers: '祖火同心庇护圈 · 三螺旋升腾金焰 · 18点暖灯余烬',
    bakedFile: 'vfx/sys_lantern_refill.png',
  },
  {
    id: 'taboo_warning',
    name: '禁忌触犯 · 判官赤印',
    subtitle: '惩戒倒计时警报',
    duration: 0.92,
    allowVermilion: true,
    summary: '八角朱砂敕令禁印高频脉动 + 四角锁魂赤纹收缩与朱墨惊雷（禁忌朱砂）',
    layers: '八角赤印禁阵 · 四角锁魂边框 · 裂空朱红敕雷',
    bakedFile: 'vfx/sys_taboo_warning.png',
  },
  {
    id: 'levelup_pickup',
    name: '渡魂升阶 · 聚灵光柱',
    subtitle: '升级 / 稀有魂玉拾取',
    duration: 1.0,
    allowVermilion: false,
    summary: '四方魂玉青金灵珠向心聚拢 -> 双螺旋通天光柱冲霄与星冕绽放（零朱砂）',
    layers: '聚灵向心珠阵 · 双螺旋通天光柱 · 升阶星冕光环',
    bakedFile: 'vfx/sys_levelup_pickup.png',
  },
];

export function getSystemVfxSpec(id: SystemVfxId): SystemVfxSpec {
  return SYSTEM_VFX_SPECS.find((s) => s.id === id) ?? SYSTEM_VFX_SPECS[0];
}

export function isSystemVfxVermilionAllowed(id: SystemVfxId): boolean {
  return getSystemVfxSpec(id).allowVermilion;
}

export interface SystemVfxInput {
  id: SystemVfxId;
  progress: number; // 0..1
  cx: number;
  cy: number;
  width: number;
  height: number;
  seed: number;
}

/**
 * Renders the 6 core non-attack gameplay System PixelFX using the shared patch-gg/pixelfx
 * Dual-Buffer (Color + Additive Light + 4x4 Bayer Dither) engine.
 */
export function renderSystemPixelFx(buf: PixelFxDualBuffer, input: SystemVfxInput): void {
  const { id, cx, cy, width, height } = input;
  const p = clamp(input.progress, 0, 1);
  const rng = createSeededRng(input.seed ^ 0x517cc1b7);

  if (id === 'flip_yang_sheng') {
    const spinP = easeOutCubic(clamp(p / 0.65, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.36) / 0.64, 0, 1);
    const r = 34 + spinP * 116;

    // Ground Taiji ink disc & double yin-yang counter-spinning ribbons
    buf.fillEllipse('color', cx, cy + 16, r * 0.85, r * 0.42, INK_PALETTE.inkDeep, 0.56 * fade);
    buf.strokeEllipseRing('color', cx, cy + 16, r, r * 0.48, 6, INK_PALETTE.greyLight, 0.88 * fade);
    buf.strokeEllipseRing('light', cx, cy + 16, r * 0.92, r * 0.44, 3, INK_PALETTE.boneBright, 0.94 * fade);

    for (let arm = 0; arm < 2; arm += 1) {
      const pts: { x: number; y: number }[] = [];
      const ws: number[] = [];
      const a0 = arm * Math.PI + p * 7.2;
      for (let s = 0; s <= 18; s += 1) {
        const u = s / 18;
        const ang = a0 + u * Math.PI * 1.35;
        const rad = lerp(22, 112 * spinP + 20, u);
        pts.push({ x: cx + Math.cos(ang) * rad, y: cy - 18 + Math.sin(ang) * rad * 0.68 });
        ws.push((20 * Math.sin(u * Math.PI) + 2.5) * fade);
      }
      if (arm === 0) {
        buf.drawTaperedRibbon('color', pts, ws.map((w) => w + 4), INK_PALETTE.inkDeep, 0.96 * fade, false);
        buf.drawTaperedRibbon('light', pts, ws.map((w) => w * 0.62), INK_PALETTE.boneBright, 0.98 * fade, false);
      } else {
        buf.drawTaperedRibbon('color', pts, ws, INK_PALETTE.inkSlate, 0.92 * fade);
        buf.drawTaperedRibbon('light', pts, ws.map((w) => w * 0.45), INK_PALETTE.greyLight, 0.84 * fade);
      }
    }

    // Center sword-sheen horizontal + vertical cross flash
    const flashA = Math.sin(clamp(p / 0.55, 0, 1) * Math.PI);
    if (flashA > 0.04) {
      buf.drawPixelLine('light', cx - 150 * flashA, cy - 22, cx + 150 * flashA, cy - 22, 5.5 * flashA + 1.5, INK_PALETTE.boneBright, 0.98 * flashA, false);
      buf.drawPixelCrossSpark(cx, cy - 22, 56 * flashA, INK_PALETTE.bone, INK_PALETTE.boneBright, flashA);
    }
    for (let k = 0; k < 14; k += 1) {
      const ang = (k / 14) * Math.PI * 2 + p * 1.4;
      const dist = 42 + spinP * (96 + rng() * 68);
      buf.fillDisc('light', cx + Math.cos(ang) * dist, cy - 16 + Math.sin(ang) * dist * 0.62, 3.2, INK_PALETTE.boneBright, 0.9 * fade);
    }
  } else if (id === 'flip_yin_dan') {
    const bloomP = easeOutCubic(clamp(p / 0.62, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.38) / 0.62, 0, 1);
    const r = 36 + bloomP * 118;

    buf.fillEllipse('color', cx, cy + 16, r * 0.84, r * 0.42, INK_PALETTE.jadeDeep, 0.62 * fade);
    buf.strokeEllipseRing('color', cx, cy + 16, r, r * 0.48, 6, INK_PALETTE.jadeMid, 0.9 * fade);
    buf.strokeEllipseRing('light', cx, cy + 16, r * 0.92, r * 0.44, 3, INK_PALETTE.jadeBright, 0.94 * fade);

    // 8-petal celadon lotus ring on ground
    for (let k = 0; k < 8; k += 1) {
      const ang = (k / 8) * Math.PI * 2 - p * 1.2;
      const tipX = cx + Math.cos(ang) * r * 0.95;
      const tipY = cy + 16 + Math.sin(ang) * r * 0.46;
      const lx = cx + Math.cos(ang - 0.24) * r * 0.56;
      const ly = cy + 16 + Math.sin(ang - 0.24) * r * 0.27;
      const rx = cx + Math.cos(ang + 0.24) * r * 0.56;
      const ry = cy + 16 + Math.sin(ang + 0.24) * r * 0.27;
      buf.drawPixelLine('light', lx, ly, tipX, tipY, 2.8, INK_PALETTE.moonCyan, 0.85 * fade);
      buf.drawPixelLine('light', rx, ry, tipX, tipY, 2.8, INK_PALETTE.moonCyan, 0.85 * fade);
    }

    // Twin ascending lunar crescent waves framing Qingyi Dan
    buf.drawCrescentWave(cx, cy - 22, 92 * bloomP + 26, 76 * bloomP + 22, -1.2 + p * 2.2, 1.2 + p * 2.2, 18 * fade + 3, INK_PALETTE.jadeMid, INK_PALETTE.jadeBright, INK_PALETTE.boneBright, fade);
    buf.drawCrescentWave(cx, cy - 22, 68 * bloomP + 18, 56 * bloomP + 16, Math.PI - 1.0 - p * 2.2, Math.PI + 1.0 - p * 2.2, 13 * fade + 2, INK_PALETTE.jadeDeep, INK_PALETTE.moonCyan, INK_PALETTE.boneBright, fade * 0.9);

    for (let k = 0; k < 14; k += 1) {
      const ang = (k / 14) * Math.PI * 2 + p * 2.6;
      const dist = 48 + bloomP * (104 + (k % 3) * 28);
      const px = cx + Math.cos(ang) * dist;
      const py = cy - 12 + Math.sin(ang) * dist * 0.54 - p * 34;
      buf.drawLotusPetal(px, py, ang + Math.PI * 0.5, 11 + (k % 3) * 2.5, INK_PALETTE.jadeBright, INK_PALETTE.moonCyan, 0.95 * fade);
    }
    buf.drawPixelCrossSpark(cx, cy - 24, 34 * fade, INK_PALETTE.moonCyan, INK_PALETTE.boneBright, fade);
  } else if (id === 'realm_shift') {
    // Diagonal sweeping ink-wash curtain + glowing cyan realm seam + 24 drifting paper-ash embers
    const sweep = easeOutQuad(clamp(p / 0.88, 0, 1));
    const fade = p > 0.78 ? clamp(1 - (p - 0.78) / 0.22, 0, 1) : 1;
    const frontX = lerp(-80, width + 120, sweep);

    // Richer trailing ink-wash veil behind the sweeping wave (8 layered mist bands + soft wisps)
    for (let band = 0; band < 8; band += 1) {
      const bx = frontX - band * 38;
      const alpha = Math.pow(1 - band / 8, 1.15) * 0.78 * fade;
      const waveOff = Math.sin(p * 7 + band * 1.2) * 14;
      buf.drawPixelLine('color', bx + 62 + waveOff, 0, bx - 54 - waveOff, height, 44, band % 2 === 0 ? INK_PALETTE.inkDeep : INK_PALETTE.inkSlate, alpha);
    }

    // Crisp luminous cyan-jade rift front line with organic wave distortion
    const riftPts: { x: number; y: number }[] = [];
    const riftWs: number[] = [];
    for (let s = 0; s <= 18; s += 1) {
      const u = s / 18;
      const y = u * height;
      const x = frontX + 62 - u * 116 + Math.sin(u * Math.PI * 4 + p * 12) * 16;
      riftPts.push({ x, y });
      riftWs.push(16 * Math.sin(u * Math.PI) + 5);
    }
    buf.drawTaperedRibbon('color', riftPts, riftWs.map((w) => w + 9), INK_PALETTE.jadeDeep, 0.92 * fade);
    buf.drawTaperedRibbon('light', riftPts, riftWs.map((w) => w * 0.72), INK_PALETTE.jadeBright, 0.96 * fade);
    buf.drawTaperedRibbon('light', riftPts, riftWs.map((w) => w * 0.36), INK_PALETTE.boneBright, 0.98 * fade, false);

    // 30 drifting ghostly white paper-ash flakes carried across the realm boundary
    for (let k = 0; k < 30; k += 1) {
      const fx = frontX - 24 - rng() * 270 + Math.sin(p * 8 + k) * 24;
      const fy = (rng() * height + p * 72) % height;
      const size = 2.6 + (k % 3) * 1.4;
      buf.fillDisc('color', fx, fy, size, INK_PALETTE.bone, 0.86 * fade);
      if (k % 3 === 0) {
        buf.fillDisc('light', fx, fy, size * 0.85, INK_PALETTE.moonCyan, 0.88 * fade);
      }
    }
  } else if (id === 'lantern_refill') {
    const riseP = easeOutCubic(clamp(p / 0.72, 0, 1));
    const fade = clamp(1 - Math.max(0, p - 0.44) / 0.56, 0, 1);
    const r = 34 + riseP * 114;

    // Warm ancestral hearth concentric blessing rings
    buf.fillEllipse('light', cx, cy + 16, r * 0.84, r * 0.42, INK_PALETTE.amber, 0.28 * fade);
    buf.strokeEllipseRing('color', cx, cy + 16, r, r * 0.48, 6, INK_PALETTE.amberDark, 0.9 * fade);
    buf.strokeEllipseRing('light', cx, cy + 16, r * 0.92, r * 0.44, 3.5, INK_PALETTE.amberBright, 0.96 * fade);
    buf.strokeEllipseRing('light', cx, cy + 16, r * 0.56, r * 0.27, 2.5, INK_PALETTE.boneBright, 0.88 * fade);

    // 3 helical ascending warm-gold lantern flame ribbons
    for (let strand = 0; strand < 3; strand += 1) {
      const pts: { x: number; y: number }[] = [];
      const ws: number[] = [];
      const phase = (strand / 3) * Math.PI * 2 + p * 6.5;
      for (let s = 0; s <= 14; s += 1) {
        const u = s / 14;
        const rad = lerp(52, 14, u);
        pts.push({
          x: cx + Math.cos(phase + u * 4.2) * rad,
          y: lerp(cy + 18, cy - 118 * riseP - 20, u),
        });
        ws.push((11 * Math.sin(u * Math.PI) + 2) * fade);
      }
      buf.drawTaperedRibbon('color', pts, ws, INK_PALETTE.amberDark, 0.86 * fade);
      buf.drawTaperedRibbon('light', pts, ws.map((w) => w * 0.62), INK_PALETTE.amberBright, 0.96 * fade);
      buf.drawTaperedRibbon('light', pts.slice(2, -2), ws.slice(2, -2).map((w) => w * 0.3), INK_PALETTE.boneBright, 0.96 * fade, false);
    }

    // 18 rising hearth embers + central lantern heart flare
    for (let k = 0; k < 18; k += 1) {
      const ex = cx + (rng() - 0.5) * 144;
      const ey = cy + 16 - riseP * (55 + rng() * 110);
      buf.fillDisc('light', ex, ey, 3.2, k % 2 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.amberBright, 0.92 * fade);
    }
    buf.drawPixelCrossSpark(cx, cy - 28, 34 * fade, INK_PALETTE.amberBright, INK_PALETTE.boneBright, fade);
  } else if (id === 'taboo_warning') {
    // Crimson judgment seal warning (vermilion explicitly allowed for taboo danger!)
    const pulse = 0.72 + 0.28 * Math.sin(p * Math.PI * 5);
    const grow = easeOutCubic(clamp(p / 0.35, 0, 1));
    const fade = p > 0.78 ? clamp(1 - (p - 0.78) / 0.22, 0, 1) : 1;
    const r = 86 * grow + 24;

    buf.fillEllipse('color', cx, cy - 10, r * 0.88, r * 0.88, INK_PALETTE.vermilionDark, 0.24 * fade * pulse);
    buf.strokeEllipseRing('color', cx, cy - 10, r, r, 7, INK_PALETTE.inkDeep, 0.94 * fade);
    buf.strokeEllipseRing('light', cx, cy - 10, r, r, 4, INK_PALETTE.vermilionBright, 0.98 * fade * pulse);
    buf.strokeEllipseRing('light', cx, cy - 10, r * 0.72, r * 0.72, 2.8, INK_PALETTE.amberBright, 0.86 * fade);

    // Octagonal taboo seal lines
    for (let k = 0; k < 8; k += 1) {
      const a0 = (k / 8) * Math.PI * 2 + p * 0.9;
      const a1 = ((k + 3) / 8) * Math.PI * 2 + p * 0.9;
      buf.drawPixelLine(
        'light',
        cx + Math.cos(a0) * r * 0.94,
        cy - 10 + Math.sin(a0) * r * 0.94,
        cx + Math.cos(a1) * r * 0.94,
        cy - 10 + Math.sin(a1) * r * 0.94,
        2.6,
        k % 2 === 0 ? INK_PALETTE.vermilionBright : INK_PALETTE.vermilion,
        0.82 * fade * pulse,
      );
    }

    // Converging danger corner brackets framing the viewport warning
    const inset = lerp(52, 24, grow);
    const arm = 44;
    const corners = [
      { x: inset, y: inset, sx: 1, sy: 1 },
      { x: width - inset, y: inset, sx: -1, sy: 1 },
      { x: inset, y: height - inset, sx: 1, sy: -1 },
      { x: width - inset, y: height - inset, sx: -1, sy: -1 },
    ];
    corners.forEach((c) => {
      buf.drawPixelLine('light', c.x, c.y, c.x + c.sx * arm, c.y, 4.5, INK_PALETTE.vermilionBright, 0.94 * fade * pulse);
      buf.drawPixelLine('light', c.x, c.y, c.x, c.y + c.sy * arm, 4.5, INK_PALETTE.vermilionBright, 0.94 * fade * pulse);
    });
    buf.drawPixelCrossSpark(cx, cy - 10, 42 * pulse * fade, INK_PALETTE.vermilionBright, INK_PALETTE.boneBright, fade);
  } else if (id === 'levelup_pickup') {
    // Stage 1: Inward soul-bead convergence -> Stage 2: Twin-helix jade+gold sky-pillar ascension!
    const gatherP = clamp(p / 0.36, 0, 1);
    const burstP = clamp((p - 0.3) / 0.7, 0, 1);
    const burstFade = clamp(1 - burstP, 0, 1);

    if (gatherP < 1) {
      const gf = 1 - gatherP * 0.4;
      for (let k = 0; k < 10; k += 1) {
        const ang = (k / 10) * Math.PI * 2 + gatherP * 3.8;
        const dist = lerp(148, 8, easeOutCubic(gatherP));
        const px = cx + Math.cos(ang) * dist;
        const py = cy - 16 + Math.sin(ang) * dist * 0.56;
        buf.fillDisc('light', px, py, 5.5, k % 2 === 0 ? INK_PALETTE.jadeBright : INK_PALETTE.amberBright, 0.95 * gf);
        buf.fillDisc('light', px, py, 2.5, INK_PALETTE.boneBright, 1.0 * gf, false);
      }
    }

    if (burstP > 0) {
      // Sculpted twin-flank translucent sky-pillars framing the hero cleanly so face & silhouette stay 100% legible!
      const flankW = lerp(18, 4.5, easeOutQuad(burstP));
      const topY = lerp(cy - 34, 8, easeOutCubic(clamp(burstP * 1.8, 0, 1)));
      const flankGap = lerp(34, 42, easeOutQuad(burstP));
      for (const side of [-1, 1]) {
        const fx = cx + side * flankGap;
        buf.drawPixelLine('color', fx, topY, fx, cy + 16, flankW * 1.45, INK_PALETTE.jadeDeep, 0.48 * burstFade);
        buf.drawPixelLine('light', fx, topY, fx, cy + 16, flankW, INK_PALETTE.jadeBright, 0.86 * burstFade);
        buf.drawPixelLine('light', fx, topY, fx, cy + 16, flankW * 0.42, INK_PALETTE.boneBright, 0.96 * burstFade, false);
      }
      // Subtle translucent overhead crown ray (above hero's head, never covering face)
      buf.drawPixelLine('light', cx, topY, cx, cy - 68, flankW * 0.9, INK_PALETTE.amberBright, 0.62 * burstFade);

      // Twin ascending jade & amber double-helix ribbons weaving cleanly around the hero
      for (const sgn of [-1, 1]) {
        const pts: { x: number; y: number }[] = [];
        const ws: number[] = [];
        for (let s = 0; s <= 16; s += 1) {
          const u = s / 16;
          pts.push({
            x: cx + Math.sin(u * Math.PI * 3.2 + p * 13) * (46 * (1 - u * 0.35)) * sgn,
            y: lerp(cy + 16, topY, u),
          });
          ws.push((9.5 * Math.sin(u * Math.PI) + 1.8) * burstFade);
        }
        buf.drawTaperedRibbon('light', pts, ws, sgn > 0 ? INK_PALETTE.amberBright : INK_PALETTE.moonCyan, 0.95 * burstFade);
      }

      const r = 30 + easeOutCubic(burstP) * 134;
      buf.strokeEllipseRing('color', cx, cy + 16, r, r * 0.46, 6 * burstFade + 1.5, INK_PALETTE.jadeMid, 0.88 * burstFade);
      buf.strokeEllipseRing('light', cx, cy + 16, r * 0.92, r * 0.42, 3.5 * burstFade + 1, INK_PALETTE.amberBright, 0.96 * burstFade);
      // Ascending crown starburst hovering cleanly above hero head
      buf.drawPixelCrossSpark(cx, cy - 72, 42 * burstFade, INK_PALETTE.amberBright, INK_PALETTE.boneBright, burstFade);
    }
  }
}
