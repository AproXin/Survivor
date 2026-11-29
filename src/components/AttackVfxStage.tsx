import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Flame, Pause, Play, RotateCcw } from 'lucide-react';
import type { AsepriteSheetDoc, CelActorSpec } from '../types/assets';
import {
  INK_PALETTE,
  type AttackMotionStyle,
  clamp,
  computeAttackBodyMotion,
  easeOutCubic,
  easeOutQuad,
  isVermilionAllowed,
  lerp,
  sampleInterpolatedFrame,
} from '../utils/vfxMath';
import {
  PixelFxDualBuffer,
  renderActorPixelFxBack,
  renderActorPixelFxFront,
} from '../utils/pixelFxEngine';

interface AttackVfxStageProps {
  actors: CelActorSpec[];
  sheets: Record<string, AsepriteSheetDoc>;
  images: Record<string, HTMLImageElement>;
}

interface AttackProfile {
  skillName: string;
  motionStyle: AttackMotionStyle;
  duration: number;
  cooldown: number;
  hitTime: number;
  damage: number;
  multiTarget: boolean;
  summary: string;
  layers: string;
}

const ATTACK_PROFILES: Record<string, AttackProfile> = {
  player_mortal: {
    skillName: '引灯焚火 · 单体金焰火球',
    motionStyle: 'lantern_fireball',
    duration: 0.84,
    cooldown: 1.4,
    hitTime: 0.44,
    damage: 24,
    multiTarget: false,
    summary: '灯口内旋聚焰 -> 发射双螺旋龙尾单体金焰火球（地面游移灯影 + 8瓣莲焰爆裂，零朱砂）',
    layers: '内旋聚焰涡 · 游移灯影地光 · 双螺旋金焰龙尾 · 8瓣莲焰灼爆 · 缓速铜印',
  },
  player_sheng: {
    skillName: '游龙惊鸿 · 破阵拔剑三穿',
    motionStyle: 'sheng',
    duration: 0.62,
    cooldown: 1.18,
    hitTime: 0.17,
    damage: 34,
    multiTarget: true,
    summary: '沉腰居合闪芒 + 墨影残像疾刺 + 墨龙穿云长枪（3道破空音爆环 + 三连X贯星斩，零朱砂）',
    layers: '居合闪芒 · 墨影残像 · 墨龙穿云枪锋 · 3道破空音爆环 · 三连X贯星斩',
  },
  player_dan: {
    skillName: '水袖惊鸿 · 墨月旋风舞',
    motionStyle: 'dan',
    duration: 0.78,
    cooldown: 1.38,
    hitTime: 0.24,
    damage: 24,
    multiTarget: true,
    summary: '水上墨涟起舞 + 220° 双层水袖长绫挥扫 + 14瓣青玉飞花与双重回风月刃击退（零朱砂）',
    layers: '水上墨涟 · 220° 双层水袖 · 14瓣青玉飞花 · 双重回风月刃 · 强力击退',
  },
  wolf: {
    skillName: '暗影双噬 · 撕裂扑咬',
    motionStyle: 'enemy',
    duration: 0.64,
    cooldown: 1.25,
    hitTime: 0.2,
    damage: 16,
    multiTarget: false,
    summary: '暗影踏步爪印 + 上下骨牙疾噬咬合 + 三道错位裂爪与飞溅墨丝（零朱砂）',
    layers: '影步爪痕 · 骨牙上下咬合 · 三叠裂爪 · 飞溅墨滴',
  },
  boar: {
    skillName: '踏尘蓄角 · 破阵撞山',
    motionStyle: 'enemy',
    duration: 0.96,
    cooldown: 1.75,
    hitTime: 0.48,
    damage: 28,
    multiTarget: false,
    summary: '廊道箭纹蓄势预警 -> 双层破风音爆锥前冲 + 滚滚土尘与重撞冲击环（零朱砂）',
    layers: '冲锋预警廊道 · 双层破风音爆锥 · 滚滚蹄尘 · 重撞冲击环',
  },
  treant: {
    skillName: '古木沉根 · 苍藤破土',
    motionStyle: 'enemy',
    duration: 0.96,
    cooldown: 1.72,
    hitTime: 0.44,
    damage: 22,
    multiTarget: false,
    summary: '三道潜地苍藤根须蔓延 -> 6根内弯荆棘囚笼破土合围 + 14片古林青叶风暴（严禁朱砂）',
    layers: '三路潜地根须 · 青黛阵圈 · 6刺内弯荆棘牢 · 古林青叶风暴',
  },
  shanxiao: {
    skillName: '赤瞳裂地 · 泰山压顶',
    motionStyle: 'enemy',
    duration: 1.02,
    cooldown: 1.88,
    hitTime: 0.48,
    damage: 38,
    multiTarget: true,
    summary: '赤瞳耀光跃空拖尾 + 朱砂裂地预警圈 -> 三重地震冲波与14块飞天玄石（精英朱砂）',
    layers: '赤瞳跃空残光 · 朱砂地缝预警 · 三重地震冲波 · 14块飞天玄石',
  },
  ghost: {
    skillName: '裂魂哭啸 · 幽灯噬魄',
    motionStyle: 'enemy',
    duration: 0.86,
    cooldown: 1.52,
    hitTime: 0.44,
    damage: 19,
    multiTarget: false,
    summary: '双重幽冥魂啸声波 + DNA双螺旋追魂鬼火 -> 命中幽青塌缩爆裂（零朱砂）',
    layers: '双波魂啸声环 · DNA双螺旋鬼火 · 幽冥地雾 · 命中塌缩星芒',
  },
  jiangshi: {
    skillName: '镇尸破符 · 僵跃双煞',
    motionStyle: 'enemy',
    duration: 0.7,
    cooldown: 1.38,
    hitTime: 0.24,
    damage: 20,
    multiTarget: false,
    summary: '僵跃起尘环 + 额前黄符飞脱旋转 -> 刚直双骨爪下劈撕裂与幽墨尸气（零朱砂）',
    layers: '僵跃尘环 · 飞脱黄符 · 刚直双骨爪 · 幽墨尸气爆散',
  },
  boss_magistrate: {
    skillName: '朱笔勾魂 · 敕令天诛',
    motionStyle: 'enemy',
    duration: 1.15,
    cooldown: 1.98,
    hitTime: 0.58,
    damage: 46,
    multiTarget: true,
    summary: '巨幅朱墨挥毫环 + 5张旋转镇魂朱符扇阵 + 旋转「敕」字八卦阵与天落敕令光柱',
    layers: '朱墨挥毫洒滴 · 5连旋转朱符 · 旋转敕字八卦阵 · 敕令天柱镇压',
  },
};

interface DummyTarget {
  id: number;
  baseX: number;
  baseY: number;
  x: number;
  y: number;
  vx: number;
  vy: number;
  flash: number;
  slowTimer: number;
  hitCount: number;
}

interface FloatingNum {
  id: number;
  x: number;
  y: number;
  vy: number;
  text: string;
  color: string;
  life: number;
  maxLife: number;
}

interface HitSpark {
  x: number;
  y: number;
  angle: number;
  speed: number;
  len: number;
  color: string;
  life: number;
  maxLife: number;
}

interface ActiveStrike {
  id: number;
  actorKey: string;
  elapsed: number;
  duration: number;
  hitTime: number;
  hitTriggered: boolean;
  sweepSign: number;
  originX: number;
  originY: number;
  targetX: number;
  targetY: number;
}

const CANVAS_W = 920;
const CANVAS_H = 408;
const ACTOR_X = 265;
const ACTOR_Y = 232;

function resolveActionFrames(sheet: AsepriteSheetDoc | undefined, action: string, dir: string): number[] {
  if (!sheet?.frames?.length) return [];
  const tags = sheet.meta?.frameTags ?? [];
  const exact = `${action}_${dir}`;
  const found =
    tags.find((t) => t.name === exact) ??
    tags.find((t) => t.name === `${action}_e`) ??
    tags.find((t) => t.name.startsWith(`${action}_`)) ??
    tags.find((t) => t.name.startsWith('idle_')) ??
    tags[0];

  if (!found) return [0];
  if (Array.isArray(found.frames) && found.frames.length > 0) {
    return found.frames;
  }
  const indices: number[] = [];
  for (let i = found.from; i <= found.to; i += 1) {
    if (i >= 0 && i < sheet.frames.length) indices.push(i);
  }
  return indices.length > 0 ? indices : [0];
}

function drawSpriteFrame(
  ctx: CanvasRenderingContext2D,
  sheet: AsepriteSheetDoc | undefined,
  img: HTMLImageElement | undefined,
  action: string,
  dir: string,
  elapsedSec: number,
  fps: number,
  loop: boolean,
  x: number,
  y: number,
  drawScale: number,
  scaleX = 1,
  scaleY = 1,
  alpha = 1,
  whiteFlash = 0,
): void {
  if (!sheet || !img || !img.complete || img.naturalWidth === 0) return;
  const indices = resolveActionFrames(sheet, action, dir);
  if (indices.length === 0) return;

  const sample = sampleInterpolatedFrame(elapsedSec, indices.length, fps, loop);
  const f1 = sheet.frames[indices[sample.currentIndex]];
  const f2 = sheet.frames[indices[sample.nextIndex]];
  if (!f1) return;

  const w = f1.frame.w * drawScale;
  const h = f1.frame.h * drawScale;
  const rawAx = sheet.meta?.anchor?.x;
  const rawAy = sheet.meta?.anchor?.y;
  const fallbackPivotX = rawAx !== undefined ? (rawAx > 1 ? rawAx : rawAx * f1.frame.w) : f1.frame.w * 0.5;
  const fallbackPivotY = rawAy !== undefined ? (rawAy > 1 ? rawAy : rawAy * f1.frame.h) : f1.frame.h * 0.88;

  ctx.save();
  ctx.translate(x, y);
  ctx.scale(scaleX, scaleY);
  ctx.imageSmoothingEnabled = false;

  const drawSingle = (fr: typeof f1, op: number) => {
    const px = fr.pivot_x !== undefined ? fr.pivot_x : fallbackPivotX;
    const py = fr.pivot_y !== undefined ? fr.pivot_y : fallbackPivotY;
    ctx.globalAlpha = clamp(op, 0, 1);
    ctx.drawImage(
      img,
      fr.frame.x,
      fr.frame.y,
      fr.frame.w,
      fr.frame.h,
      -px * drawScale,
      -py * drawScale,
      fr.frame.w * drawScale,
      fr.frame.h * drawScale,
    );
  };

  if (f2 && sample.currentIndex !== sample.nextIndex && sample.blendAlpha > 0.02) {
    drawSingle(f1, alpha * (1 - sample.blendAlpha * 0.65));
    drawSingle(f2, alpha * sample.blendAlpha);
  } else {
    drawSingle(f1, alpha);
  }

  if (whiteFlash > 0.01) {
    ctx.globalCompositeOperation = 'lighter';
    ctx.fillStyle = `rgba(250, 246, 234, ${whiteFlash * 0.42})`;
    ctx.beginPath();
    ctx.ellipse(0, -h * 0.36, w * 0.28, h * 0.36, 0, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.restore();
}

export const AttackVfxStage: React.FC<AttackVfxStageProps> = ({ actors, sheets, images }) => {
  const [selectedKey, setSelectedKey] = useState<string>('player_mortal');
  const [autoPlay, setAutoPlay] = useState<boolean>(true);
  const [timeScale, setTimeScale] = useState<number>(1);
  const [vfxMode, setVfxMode] = useState<'pixelfx' | 'vector'>('pixelfx');
  const [strikeCount, setStrikeCount] = useState<number>(0);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const selectedKeyRef = useRef<string>(selectedKey);
  const autoPlayRef = useRef<boolean>(autoPlay);
  const timeScaleRef = useRef<number>(timeScale);
  const vfxModeRef = useRef<'pixelfx' | 'vector'>(vfxMode);
  const sheetsRef = useRef(sheets);
  const imagesRef = useRef(images);
  const actorsRef = useRef(actors);

  selectedKeyRef.current = selectedKey;
  autoPlayRef.current = autoPlay;
  timeScaleRef.current = timeScale;
  vfxModeRef.current = vfxMode;
  sheetsRef.current = sheets;
  imagesRef.current = images;
  actorsRef.current = actors;

  const simRef = useRef<{
    simTime: number;
    autoCooldown: number;
    nextId: number;
    sweepSign: number;
    activeStrike: ActiveStrike | null;
    dummies: DummyTarget[];
    floats: FloatingNum[];
    sparks: HitSpark[];
    shake: number;
    hitstopTimer: number;
    arenaFlash: number;
    arenaFlashColor: string;
  }>({
    simTime: 0,
    autoCooldown: 0.3,
    nextId: 1,
    sweepSign: 1,
    activeStrike: null,
    dummies: [
      { id: 1, baseX: 590, baseY: 232, x: 590, y: 232, vx: 0, vy: 0, flash: 0, slowTimer: 0, hitCount: 0 },
      { id: 2, baseX: 668, baseY: 150, x: 668, y: 150, vx: 0, vy: 0, flash: 0, slowTimer: 0, hitCount: 0 },
      { id: 3, baseX: 668, baseY: 314, x: 668, y: 314, vx: 0, vy: 0, flash: 0, slowTimer: 0, hitCount: 0 },
    ],
    floats: [],
    sparks: [],
    shake: 0,
    hitstopTimer: 0,
    arenaFlash: 0,
    arenaFlashColor: 'rgba(232, 179, 74, 0.14)',
  });

  const activeActor = useMemo(
    () => actors.find((a) => a.key === selectedKey) ?? actors[0] ?? null,
    [actors, selectedKey],
  );

  const activeProfile = ATTACK_PROFILES[selectedKey] ?? ATTACK_PROFILES.player_mortal;

  const triggerStrike = useCallback((actorKeyOverride?: string) => {
    const key = actorKeyOverride ?? selectedKeyRef.current;
    const prof = ATTACK_PROFILES[key] ?? ATTACK_PROFILES.player_mortal;
    const sim = simRef.current;
    sim.sweepSign *= -1;
    const primaryDummy = sim.dummies[0];
    sim.activeStrike = {
      id: sim.nextId++,
      actorKey: key,
      elapsed: 0,
      duration: prof.duration,
      hitTime: prof.hitTime,
      hitTriggered: false,
      sweepSign: sim.sweepSign,
      originX: ACTOR_X,
      originY: ACTOR_Y,
      targetX: primaryDummy ? primaryDummy.baseX : 590,
      targetY: primaryDummy ? primaryDummy.baseY : 248,
    };
    sim.autoCooldown = prof.cooldown;
    setStrikeCount((c) => c + 1);
  }, []);

  const handleSelectActor = (key: string) => {
    setSelectedKey(key);
    selectedKeyRef.current = key;
    const sim = simRef.current;
    sim.floats = [];
    sim.sparks = [];
    sim.dummies.forEach((d) => {
      d.x = d.baseX;
      d.y = d.baseY;
      d.vx = 0;
      d.vy = 0;
      d.flash = 0;
      d.slowTimer = 0;
    });
    triggerStrike(key);
  };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let rafId = 0;
    let lastTs = performance.now();
    const pixelFxBuf = new PixelFxDualBuffer(CANVAS_W, CANVAS_H, 3);
    const STAGE_BASE_SCALE = 1.45;

    const spawnHitFeedback = (strike: ActiveStrike, prof: AttackProfile) => {
      const sim = simRef.current;
      const vermilionOk = isVermilionAllowed(strike.actorKey);
      const sparkColor = vermilionOk
        ? INK_PALETTE.vermilionBright
        : strike.actorKey === 'player_mortal'
          ? INK_PALETTE.amberBright
          : strike.actorKey === 'treant' || strike.actorKey === 'ghost'
            ? INK_PALETTE.sageLight
            : INK_PALETTE.boneBright;

      const hitDummies = prof.multiTarget ? sim.dummies : [sim.dummies[0]];
      const knockStrength =
        strike.actorKey === 'player_dan'
          ? 240
          : strike.actorKey === 'boar' || strike.actorKey === 'shanxiao'
            ? 200
            : 115;

      hitDummies.forEach((d, idx) => {
        if (!d) return;
        d.flash = 1;
        d.hitCount += 1;
        const dx = d.x - strike.originX;
        const dy = d.y - strike.originY;
        const dist = Math.hypot(dx, dy) || 1;
        d.vx += (dx / dist) * knockStrength;
        d.vy += (dy / dist) * (knockStrength * 0.45);
        if (strike.actorKey === 'player_mortal') {
          d.slowTimer = 1.15;
        }
        sim.floats.push({
          id: sim.nextId++,
          x: d.x + (idx - 1) * 8,
          y: d.y - 64,
          vy: -46,
          text: `-${prof.damage}`,
          color: sparkColor,
          life: 0,
          maxLife: 0.78,
        });
        for (let i = 0; i < 8; i += 1) {
          const angle = Math.atan2(dy, dx) + (Math.random() - 0.5) * 1.4;
          sim.sparks.push({
            x: d.x,
            y: d.y - 26,
            angle,
            speed: 90 + Math.random() * 140,
            len: 10 + Math.random() * 14,
            color: i % 3 === 0 ? INK_PALETTE.boneBright : sparkColor,
            life: 0,
            maxLife: 0.24 + Math.random() * 0.16,
          });
        }
      });

      sim.shake =
        strike.actorKey === 'boss_magistrate' || strike.actorKey === 'shanxiao'
          ? 8.5
          : strike.actorKey === 'boar' || strike.actorKey === 'player_sheng'
            ? 5.8
            : strike.actorKey === 'player_mortal' || strike.actorKey === 'player_dan'
              ? 4.4
              : 3.4;

      // Tactile hitstop freeze-frame + subtle palette-locked arena impact flash
      sim.hitstopTimer =
        strike.actorKey === 'boss_magistrate'
          ? 0.072
          : strike.actorKey === 'shanxiao' || strike.actorKey === 'boar'
            ? 0.062
            : strike.actorKey === 'player_sheng'
              ? 0.052
              : 0.042;
      sim.arenaFlash = 1;
      sim.arenaFlashColor = vermilionOk
        ? 'rgba(200, 64, 42, 0.14)'
        : strike.actorKey === 'player_mortal'
          ? 'rgba(232, 179, 74, 0.14)'
          : strike.actorKey === 'player_dan' || strike.actorKey === 'treant' || strike.actorKey === 'ghost'
            ? 'rgba(138, 192, 174, 0.11)'
            : 'rgba(237, 230, 214, 0.12)';
    };

    const drawArenaFloor = (t: number, key: string) => {
      const grad = ctx.createRadialGradient(ACTOR_X + 140, ACTOR_Y, 20, ACTOR_X + 160, ACTOR_Y, 540);
      grad.addColorStop(0, '#162228');
      grad.addColorStop(0.55, '#0D1519');
      grad.addColorStop(1, '#070B0E');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, CANVAS_W, CANVAS_H);

      // Subtle ink stone tile grid in 45° isometric feel
      ctx.save();
      ctx.strokeStyle = 'rgba(138, 154, 148, 0.075)';
      ctx.lineWidth = 1;
      for (let x = 60; x < CANVAS_W; x += 72) {
        ctx.beginPath();
        ctx.moveTo(x, 42);
        ctx.lineTo(x, CANVAS_H - 36);
        ctx.stroke();
      }
      for (let y = 76; y < CANVAS_H - 30; y += 58) {
        ctx.beginPath();
        ctx.moveTo(42, y);
        ctx.lineTo(CANVAS_W - 42, y);
        ctx.stroke();
      }

      // Range ring reference around attacker
      const vermilion = isVermilionAllowed(key);
      ctx.strokeStyle = vermilion ? 'rgba(200, 64, 42, 0.16)' : 'rgba(232, 179, 74, 0.14)';
      ctx.setLineDash([6, 8]);
      ctx.beginPath();
      ctx.ellipse(ACTOR_X, ACTOR_Y + 8, 340, 146, 0, 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);

      // Warm lantern ambient pool beneath attacker
      const amb = ctx.createRadialGradient(ACTOR_X, ACTOR_Y, 8, ACTOR_X, ACTOR_Y, 130);
      amb.addColorStop(
        0,
        vermilion ? 'rgba(200, 64, 42, 0.16)' : 'rgba(232, 179, 74, 0.15)',
      );
      amb.addColorStop(1, 'rgba(0, 0, 0, 0)');
      ctx.fillStyle = amb;
      ctx.beginPath();
      ctx.arc(ACTOR_X, ACTOR_Y, 130, 0, Math.PI * 2);
      ctx.fill();

      // Slow atmospheric dust motes
      for (let i = 0; i < 16; i += 1) {
        const px = ((i * 83 + t * (12 + (i % 4) * 4)) % (CANVAS_W - 80)) + 40;
        const py = 60 + ((i * 59) % (CANVAS_H - 120)) + Math.sin(t * 1.4 + i) * 10;
        const op = 0.12 + 0.12 * Math.sin(t * 2 + i * 1.3);
        ctx.fillStyle = `rgba(237, 230, 214, ${op})`;
        ctx.beginPath();
        ctx.arc(px, py, 1.5 + (i % 2), 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    };

    const drawAttackVfxBack = (strike: ActiveStrike) => {
      const p = clamp(strike.elapsed / strike.duration, 0, 1);
      const { originX: ox, originY: oy, targetX: tx, targetY: ty } = strike;

      ctx.save();
      if (strike.actorKey === 'boar') {
        // Telegraphed ground rush lane with animated forward chevrons (ZERO vermilion)
        const chargeP = clamp(p / 0.5, 0, 1);
        const fade = p < 0.5 ? 1 : clamp(1 - (p - 0.5) / 0.35, 0, 1);
        const laneW = 76;
        const laneLen = 350;
        ctx.globalAlpha = fade * 0.85;
        ctx.fillStyle = 'rgba(232, 179, 74, 0.12)';
        ctx.fillRect(ox + 12, oy - laneW / 2, laneLen, laneW);
        ctx.strokeStyle = 'rgba(237, 230, 214, 0.45)';
        ctx.lineWidth = 2;
        ctx.strokeRect(ox + 12, oy - laneW / 2, laneLen, laneW);

        // Animated forward chevrons
        for (let i = 0; i < 5; i += 1) {
          const cx = ox + 36 + ((i * 68 + chargeP * 210) % (laneLen - 36));
          ctx.strokeStyle = `rgba(245, 217, 138, ${0.75 * fade})`;
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.moveTo(cx - 12, oy - 18);
          ctx.lineTo(cx + 8, oy);
          ctx.lineTo(cx - 12, oy + 18);
          ctx.stroke();
        }
      } else if (strike.actorKey === 'treant') {
        // Sage-green & deep-ink creeping root circle (STRICTLY ZERO vermilion)
        const grow = easeOutCubic(clamp(p / 0.46, 0, 1));
        const fade = p > 0.78 ? clamp(1 - (p - 0.78) / 0.22, 0, 1) : 1;
        const rx = 86 * grow;
        const ry = 42 * grow;
        ctx.globalAlpha = fade;
        ctx.fillStyle = 'rgba(73, 85, 79, 0.24)';
        ctx.beginPath();
        ctx.ellipse(tx, ty + 10, rx, ry, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = INK_PALETTE.sageLight;
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.ellipse(tx, ty + 10, rx, ry, 0, 0, Math.PI * 2);
        ctx.stroke();

        // Creeping dark root tendrils from treant to target
        ctx.strokeStyle = INK_PALETTE.sageMid;
        ctx.lineWidth = 3;
        for (let r = -1; r <= 1; r += 1) {
          ctx.beginPath();
          ctx.moveTo(ox + 20, oy + 8);
          const curX = lerp(ox + 20, tx, grow);
          const curY = lerp(oy + 8, ty + 10 + r * 14, grow);
          ctx.quadraticCurveTo(
            lerp(ox, tx, 0.5),
            oy + r * 34 + Math.sin(p * 12 + r) * 8,
            curX,
            curY,
          );
          ctx.stroke();
        }
      } else if (strike.actorKey === 'shanxiao') {
        // Elite vermilion-rimmed seismic slam telegraph & shrinking drop shadow
        const warnP = clamp(p / 0.48, 0, 1);
        const fade = p > 0.8 ? clamp(1 - (p - 0.8) / 0.2, 0, 1) : 1;
        const maxR = 132;
        ctx.globalAlpha = fade;
        ctx.fillStyle = 'rgba(200, 64, 42, 0.14)';
        ctx.beginPath();
        ctx.ellipse(tx, ty + 10, maxR, maxR * 0.48, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = INK_PALETTE.vermilionBright;
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.ellipse(tx, ty + 10, maxR, maxR * 0.48, 0, 0, Math.PI * 2);
        ctx.stroke();

        // Filling inner shock ring
        ctx.fillStyle = 'rgba(228, 101, 74, 0.22)';
        ctx.beginPath();
        ctx.ellipse(tx, ty + 10, maxR * warnP, maxR * 0.48 * warnP, 0, 0, Math.PI * 2);
        ctx.fill();

        // Cracked radial ground fissures after impact
        if (p >= 0.46) {
          const crackAlpha = clamp(1 - (p - 0.46) / 0.54, 0, 1);
          ctx.strokeStyle = `rgba(228, 101, 74, ${crackAlpha * 0.9})`;
          ctx.lineWidth = 3;
          for (let i = 0; i < 8; i += 1) {
            const ang = (i / 8) * Math.PI * 2 + 0.2;
            const len = maxR * (0.65 + (i % 2) * 0.28);
            ctx.beginPath();
            ctx.moveTo(tx, ty + 10);
            ctx.lineTo(tx + Math.cos(ang) * len * 0.55, ty + 10 + Math.sin(ang) * len * 0.24);
            ctx.lineTo(tx + Math.cos(ang + 0.12) * len, ty + 10 + Math.sin(ang + 0.12) * len * 0.45);
            ctx.stroke();
          }
        }
      } else if (strike.actorKey === 'boss_magistrate') {
        // Rotating vermilion '敕' seal formation under primary target
        const sealP = clamp(p / 0.56, 0, 1);
        const fade = p > 0.85 ? clamp(1 - (p - 0.85) / 0.15, 0, 1) : 1;
        ctx.save();
        ctx.translate(tx, ty + 8);
        ctx.scale(1, 0.52);
        ctx.rotate(p * 2.2);
        ctx.globalAlpha = fade;
        const r = 92 * easeOutCubic(clamp(sealP * 1.3, 0, 1));
        ctx.fillStyle = 'rgba(124, 30, 16, 0.24)';
        ctx.beginPath();
        ctx.arc(0, 0, r, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = INK_PALETTE.vermilionBright;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(0, 0, r, 0, Math.PI * 2);
        ctx.stroke();
        ctx.strokeStyle = 'rgba(245, 217, 138, 0.55)';
        ctx.lineWidth = 1.5;
        ctx.setLineDash([10, 6]);
        ctx.beginPath();
        ctx.arc(0, 0, r * 0.76, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([]);

        // '敕' calligraphy glyph inside seal
        ctx.fillStyle = `rgba(228, 101, 74, ${0.85 * fade})`;
        ctx.font = '700 44px serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('敕', 0, 2);
        ctx.restore();
      }
      ctx.restore();
    };

    const drawAttackVfxFront = (strike: ActiveStrike) => {
      const p = clamp(strike.elapsed / strike.duration, 0, 1);
      const { originX: ox, originY: oy, targetX: tx, targetY: ty } = strike;

      ctx.save();
      if (strike.actorKey === 'player_mortal') {
        // 提灯少年 · 提灯火球: 单体远程暖琥珀火球（灯口聚焰环 -> 单体曳尾火球 -> 单体命中爆裂，严禁朱砂）
        const muzzleX = ox + 52;
        const muzzleY = oy - 28;
        const hitX = tx - 8;
        const hitY = ty - 28;

        // 1) Lantern muzzle cast flare & expanding golden ring (0% -> 28%)
        const castP = clamp(p / 0.28, 0, 1);
        const castFade = clamp(1 - castP, 0, 1);
        if (castFade > 0.01) {
          const rRing = 12 + easeOutCubic(castP) * 28;
          ctx.fillStyle = `rgba(232, 179, 74, ${0.26 * castFade})`;
          ctx.beginPath();
          ctx.arc(muzzleX, muzzleY, rRing * 0.72, 0, Math.PI * 2);
          ctx.fill();

          ctx.strokeStyle = `rgba(245, 217, 138, ${0.9 * castFade})`;
          ctx.lineWidth = 3.2 * castFade + 0.8;
          ctx.beginPath();
          ctx.arc(muzzleX, muzzleY, rRing, 0, Math.PI * 2);
          ctx.stroke();

          ctx.strokeStyle = `rgba(250, 246, 234, ${0.88 * castFade})`;
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(muzzleX, muzzleY, rRing * 1.15, -0.78, 0.78);
          ctx.stroke();
        }

        // 2) Single-target blazing amber fireball flying straight from lantern to target (8% -> 55%)
        const flightP = clamp((p - 0.08) / 0.47, 0, 1);
        if (p >= 0.08 && flightP < 1) {
          const t = easeOutQuad(flightP);
          const fx = lerp(muzzleX, hitX, t);
          const fy = lerp(muzzleY, hitY, t) + Math.sin(flightP * Math.PI * 2.0) * 3.5;

          // Multi-layer undulating calligraphic flame comet tail
          const tailLen = 96;
          ctx.lineCap = 'round';
          // Outer dark-amber ink flame wash
          ctx.strokeStyle = 'rgba(185, 127, 34, 0.58)';
          ctx.lineWidth = 17;
          ctx.beginPath();
          for (let s = 0; s <= 8; s += 1) {
            const frac = s / 8;
            const bx = fx - frac * tailLen;
            const by = fy + Math.sin(p * 34 - frac * 6.5) * frac * 7.5;
            if (s === 0) ctx.moveTo(bx, by);
            else ctx.lineTo(bx, by);
          }
          ctx.stroke();

          // Inner bright-amber hot flame ribbon
          ctx.strokeStyle = 'rgba(245, 217, 138, 0.9)';
          ctx.lineWidth = 8.5;
          ctx.beginPath();
          for (let s = 0; s <= 8; s += 1) {
            const frac = s / 8;
            const bx = fx - frac * (tailLen * 0.78);
            const by = fy + Math.sin(p * 34 - frac * 6.5) * frac * 5.0;
            if (s === 0) ctx.moveTo(bx, by);
            else ctx.lineTo(bx, by);
          }
          ctx.stroke();

          // Peeling golden ember sparks trailing behind the fireball
          for (let k = 1; k <= 4; k += 1) {
            const sx = fx - 20 - k * 21;
            const sy = fy + Math.sin(p * 26 + k * 2.3) * (6 + k * 3.5);
            ctx.fillStyle = k % 2 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.amberBright;
            ctx.beginPath();
            ctx.arc(sx, sy, Math.max(1.8, 4.2 - k * 0.6), 0, Math.PI * 2);
            ctx.fill();
          }

          // Layered blazing fireball core (amber aura -> flame licks -> bright gold -> white-hot center)
          const pulse = 1 + 0.12 * Math.sin(p * 42);
          const aura = ctx.createRadialGradient(fx, fy, 3, fx, fy, 34 * pulse);
          aura.addColorStop(0, INK_PALETTE.boneBright);
          aura.addColorStop(0.32, INK_PALETTE.amberBright);
          aura.addColorStop(0.62, 'rgba(232, 179, 74, 0.55)');
          aura.addColorStop(1, 'rgba(232, 179, 74, 0)');
          ctx.fillStyle = aura;
          ctx.beginPath();
          ctx.arc(fx, fy, 34 * pulse, 0, Math.PI * 2);
          ctx.fill();

          // Flickering flame tongues wrapping backward
          [-1, 0, 1].forEach((side) => {
            ctx.fillStyle = 'rgba(232, 179, 74, 0.8)';
            ctx.beginPath();
            ctx.moveTo(fx + 10, fy + side * 4);
            ctx.lineTo(fx - 2, fy + side * 14);
            ctx.lineTo(fx - 28, fy + side * 10 + Math.sin(p * 40 + side) * 3);
            ctx.lineTo(fx - 8, fy);
            ctx.closePath();
            ctx.fill();
          });

          // Crisp incandescent core
          ctx.fillStyle = INK_PALETTE.amberBright;
          ctx.beginPath();
          ctx.arc(fx, fy, 13 * pulse, 0, Math.PI * 2);
          ctx.fill();

          ctx.fillStyle = INK_PALETTE.boneBright;
          ctx.beginPath();
          ctx.arc(fx + 2.5, fy, 7.2, 0, Math.PI * 2);
          ctx.fill();
        }

        // 3) Single-target fireball detonation burst upon impact (52% -> 100%)
        if (p >= 0.52) {
          const detP = clamp((p - 0.52) / 0.48, 0, 1);
          const detFade = clamp(1 - detP, 0, 1);
          const r = 18 + easeOutCubic(detP) * 56;

          const burstGrad = ctx.createRadialGradient(hitX, hitY, 4, hitX, hitY, r);
          burstGrad.addColorStop(0, `rgba(250, 246, 234, ${0.72 * detFade})`);
          burstGrad.addColorStop(0.45, `rgba(232, 179, 74, ${0.42 * detFade})`);
          burstGrad.addColorStop(1, 'rgba(232, 179, 74, 0)');
          ctx.fillStyle = burstGrad;
          ctx.beginPath();
          ctx.arc(hitX, hitY, r, 0, Math.PI * 2);
          ctx.fill();

          // Expanding golden shock ring
          ctx.strokeStyle = `rgba(245, 217, 138, ${0.95 * detFade})`;
          ctx.lineWidth = 4.2 * detFade + 1;
          ctx.beginPath();
          ctx.arc(hitX, hitY, r, 0, Math.PI * 2);
          ctx.stroke();

          // Inner bone-bright ripple
          ctx.strokeStyle = `rgba(250, 246, 234, ${0.78 * detFade})`;
          ctx.lineWidth = 2.2 * detFade + 0.6;
          ctx.beginPath();
          ctx.arc(hitX, hitY, r * 0.62, 0, Math.PI * 2);
          ctx.stroke();

          // 6 radiating flame rays
          for (let k = 0; k < 6; k += 1) {
            const ang = (k / 6) * Math.PI * 2 + detP * 0.45;
            ctx.strokeStyle = `rgba(245, 217, 138, ${0.9 * detFade})`;
            ctx.lineWidth = 2.8 * detFade + 0.6;
            ctx.beginPath();
            ctx.moveTo(hitX + Math.cos(ang) * (r * 0.32), hitY + Math.sin(ang) * (r * 0.32));
            ctx.lineTo(hitX + Math.cos(ang) * (r * 1.12), hitY + Math.sin(ang) * (r * 1.12));
            ctx.stroke();
          }
        }
      } else if (strike.actorKey === 'player_sheng') {
        // Razor tapered ink-sword thrust ribbon + bone core + diamond tip glint + triple pierce sparks
        const thrustP = clamp((p - 0.1) / 0.45, 0, 1);
        const fade = p < 0.1 ? 0 : clamp(1 - (p - 0.28) / 0.72, 0, 1);
        if (fade > 0) {
          const reach = 420 * easeOutCubic(thrustP);
          const sx = ox + 28;
          const sy = oy - 24;
          const ex = sx + reach;

          // Deep ink outer tapered ribbon
          ctx.fillStyle = `rgba(14, 20, 24, ${0.88 * fade})`;
          ctx.beginPath();
          ctx.moveTo(sx, sy - 16);
          ctx.lineTo(ex + 22, sy);
          ctx.lineTo(sx, sy + 16);
          ctx.closePath();
          ctx.fill();

          // Bone-bright sword core
          ctx.fillStyle = `rgba(250, 246, 234, ${0.95 * fade})`;
          ctx.beginPath();
          ctx.moveTo(sx + 10, sy - 6.5);
          ctx.lineTo(ex + 16, sy);
          ctx.lineTo(sx + 10, sy + 6.5);
          ctx.closePath();
          ctx.fill();

          // Diamond glint at sword tip
          ctx.save();
          ctx.translate(ex + 14, sy);
          ctx.fillStyle = `rgba(250, 246, 234, ${fade})`;
          ctx.beginPath();
          ctx.moveTo(0, -24);
          ctx.lineTo(6, -5);
          ctx.lineTo(36, 0);
          ctx.lineTo(6, 5);
          ctx.lineTo(0, 24);
          ctx.lineTo(-6, 5);
          ctx.lineTo(-24, 0);
          ctx.lineTo(-6, -5);
          ctx.closePath();
          ctx.fill();
          ctx.restore();

          // Triple pierce cross-sparks (✦)
          [0.45, 0.72, 0.94].forEach((ratio, idx) => {
            const px = sx + reach * ratio;
            const py = sy + (idx - 1) * 14;
            const starSize = 14 * fade;
            ctx.strokeStyle = `rgba(237, 230, 214, ${0.85 * fade})`;
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.moveTo(px - starSize, py);
            ctx.lineTo(px + starSize, py);
            ctx.moveTo(px, py - starSize);
            ctx.lineTo(px, py + starSize);
            ctx.stroke();
          });
        }
      } else if (strike.actorKey === 'player_dan') {
        // Alternating twin S-curve water-sleeve silk ribbons across 220° + knockback shock crescents
        const sweepP = easeOutCubic(clamp(p / 0.7, 0, 1));
        const fade = clamp(1 - Math.max(0, p - 0.35) / 0.65, 0, 1);
        const sign = strike.sweepSign;
        const startAng = -1.9 * sign;
        const endAng = lerp(-1.9 * sign, 1.9 * sign, sweepP);

        // Outer translucent silk ribbon
        for (let layer = 0; layer < 2; layer += 1) {
          const rad = layer === 0 ? 310 : 250;
          ctx.strokeStyle =
            layer === 0
              ? `rgba(237, 230, 214, ${0.82 * fade})`
              : `rgba(147, 168, 148, ${0.58 * fade})`;
          ctx.lineWidth = layer === 0 ? 18 * fade + 4 : 10 * fade + 2;
          ctx.lineCap = 'round';
          ctx.beginPath();
          const steps = 28;
          for (let i = 0; i <= steps; i += 1) {
            const u = i / steps;
            const ang = lerp(startAng, endAng, u);
            const wave = Math.sin(u * Math.PI * 3 + layer) * 22;
            const rx = ox + Math.cos(ang) * (rad + wave);
            const ry = oy - 16 + Math.sin(ang) * (rad * 0.62 + wave * 0.6);
            if (i === 0) ctx.moveTo(rx, ry);
            else ctx.lineTo(rx, ry);
          }
          ctx.stroke();
        }

        // Ink brush tip accent & twin knockback shock crescents
        const tipX = ox + Math.cos(endAng) * 316;
        const tipY = oy - 16 + Math.sin(endAng) * 195;
        ctx.strokeStyle = `rgba(14, 20, 24, ${0.9 * fade})`;
        ctx.lineWidth = 6;
        ctx.beginPath();
        ctx.arc(ox, oy - 16, 326, Math.min(startAng, endAng), Math.max(startAng, endAng));
        ctx.stroke();

        // Shock crescent pushing forward
        const crescentX = lerp(ox + 160, tx + 90, sweepP);
        ctx.strokeStyle = `rgba(250, 246, 234, ${0.75 * fade})`;
        ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.arc(crescentX - 50, oy - 14, 110, -0.7, 0.7);
        ctx.stroke();
        ctx.fillStyle = `rgba(250, 246, 234, ${0.6 * fade})`;
        ctx.beginPath();
        ctx.arc(tipX, tipY, 5, 0, Math.PI * 2);
        ctx.fill();
      } else if (strike.actorKey === 'wolf') {
        // Triple curved bone-ink crescent claw slashes (zero vermilion)
        const slashP = clamp((p - 0.1) / 0.45, 0, 1);
        const fade = clamp(1 - Math.max(0, p - 0.3) / 0.7, 0, 1);
        if (slashP > 0 && fade > 0) {
          [-26, 0, 26].forEach((offsetY, idx) => {
            const delay = idx * 0.08;
            const lp = clamp((slashP - delay) / 0.75, 0, 1);
            if (lp <= 0) return;
            const cx = tx - 30;
            const cy = ty - 24 + offsetY;
            ctx.strokeStyle = `rgba(14, 20, 24, ${0.9 * fade})`;
            ctx.lineWidth = 10;
            ctx.lineCap = 'round';
            ctx.beginPath();
            ctx.arc(cx - 80, cy + 40, 145, -0.75, lerp(-0.75, 0.35, easeOutCubic(lp)));
            ctx.stroke();

            ctx.strokeStyle = `rgba(237, 230, 214, ${0.95 * fade})`;
            ctx.lineWidth = 4.5;
            ctx.beginPath();
            ctx.arc(cx - 80, cy + 40, 145, -0.72, lerp(-0.72, 0.33, easeOutCubic(lp)));
            ctx.stroke();
          });
        }
      } else if (strike.actorKey === 'boar') {
        // Burst ramming wind-prow cone & hoof dust once charge releases
        if (p >= 0.42) {
          const rushP = clamp((p - 0.42) / 0.36, 0, 1);
          const fade = clamp(1 - (p - 0.56) / 0.44, 0, 1);
          const prowX = lerp(ox + 60, tx + 24, easeOutCubic(rushP));
          ctx.strokeStyle = `rgba(237, 230, 214, ${0.9 * fade})`;
          ctx.lineWidth = 6;
          ctx.beginPath();
          ctx.moveTo(prowX - 74, oy - 54);
          ctx.lineTo(prowX + 18, oy - 12);
          ctx.lineTo(prowX - 74, oy + 30);
          ctx.stroke();

          ctx.strokeStyle = `rgba(232, 179, 74, ${0.7 * fade})`;
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.moveTo(prowX - 102, oy - 40);
          ctx.lineTo(prowX - 20, oy - 12);
          ctx.lineTo(prowX - 102, oy + 16);
          ctx.stroke();

          // Hoof dust puffs
          for (let i = 0; i < 6; i += 1) {
            const dx = prowX - 45 - i * 34;
            const dy = oy + 18 + Math.sin(i * 2.1) * 14;
            ctx.fillStyle = `rgba(185, 176, 154, ${0.26 * fade})`;
            ctx.beginPath();
            ctx.arc(dx, dy, 12 + i * 3, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      } else if (strike.actorKey === 'treant') {
        // Erupting sage & deep-ink thorny vine spikes (ZERO vermilion!)
        if (p >= 0.4) {
          const eruptP = easeOutCubic(clamp((p - 0.4) / 0.25, 0, 1));
          const fade = clamp(1 - Math.max(0, p - 0.72) / 0.28, 0, 1);
          const spikes = [
            { dx: -44, h: 86, tilt: -0.22 },
            { dx: -16, h: 118, tilt: -0.08 },
            { dx: 14, h: 126, tilt: 0.09 },
            { dx: 44, h: 92, tilt: 0.24 },
          ];
          spikes.forEach((sp) => {
            const curH = sp.h * eruptP;
            ctx.save();
            ctx.translate(tx + sp.dx, ty + 14);
            ctx.rotate(sp.tilt);
            ctx.fillStyle = `rgba(20, 32, 28, ${0.95 * fade})`;
            ctx.beginPath();
            ctx.moveTo(-12, 0);
            ctx.lineTo(0, -curH);
            ctx.lineTo(12, 0);
            ctx.closePath();
            ctx.fill();

            ctx.strokeStyle = `rgba(147, 168, 148, ${0.9 * fade})`;
            ctx.lineWidth = 2.5;
            ctx.beginPath();
            ctx.moveTo(-7, -8);
            ctx.lineTo(0, -curH);
            ctx.lineTo(7, -8);
            ctx.stroke();
            ctx.restore();
          });
        }
      } else if (strike.actorKey === 'shanxiao') {
        // Heavy vermilion-rimmed seismic slam shockwave burst
        if (p >= 0.46) {
          const burstP = easeOutCubic(clamp((p - 0.46) / 0.48, 0, 1));
          const fade = clamp(1 - burstP, 0, 1);
          const rx = lerp(42, 178, burstP);
          ctx.strokeStyle = `rgba(228, 101, 74, ${0.95 * fade})`;
          ctx.lineWidth = 8 * fade + 2;
          ctx.beginPath();
          ctx.ellipse(tx, ty + 10, rx, rx * 0.48, 0, 0, Math.PI * 2);
          ctx.stroke();

          ctx.strokeStyle = `rgba(250, 246, 234, ${0.8 * fade})`;
          ctx.lineWidth = 3 * fade + 1;
          ctx.beginPath();
          ctx.ellipse(tx, ty + 10, rx * 0.72, rx * 0.34, 0, 0, Math.PI * 2);
          ctx.stroke();
        }
      } else if (strike.actorKey === 'ghost') {
        // Eerie sage-bone spirit-wail ripple + curving soul-fire wisp orb (zero vermilion)
        const rippleP = easeOutCubic(clamp(p / 0.42, 0, 1));
        const rippleFade = clamp(1 - p / 0.45, 0, 1);
        if (rippleFade > 0) {
          ctx.strokeStyle = `rgba(147, 168, 148, ${0.75 * rippleFade})`;
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.arc(ox + 18, oy - 24, 24 + rippleP * 70, 0, Math.PI * 2);
          ctx.stroke();
        }

        const orbP = clamp((p - 0.1) / 0.52, 0, 1);
        if (orbP > 0 && orbP < 1) {
          const px = lerp(ox + 26, tx, easeOutQuad(orbP));
          const py = lerp(oy - 24, ty - 24, orbP) + Math.sin(orbP * Math.PI * 2.5) * 28;
          ctx.strokeStyle = 'rgba(147, 168, 148, 0.55)';
          ctx.lineWidth = 8;
          ctx.lineCap = 'round';
          ctx.beginPath();
          for (let s = 0; s <= 7; s += 1) {
            const tt = clamp(orbP - s * 0.035, 0, 1);
            const sx = lerp(ox + 26, tx, easeOutQuad(tt));
            const sy = lerp(oy - 24, ty - 24, tt) + Math.sin(tt * Math.PI * 2.5) * 28;
            if (s === 0) ctx.moveTo(sx, sy);
            else ctx.lineTo(sx, sy);
          }
          ctx.stroke();

          const g = ctx.createRadialGradient(px, py, 2, px, py, 22);
          g.addColorStop(0, INK_PALETTE.boneBright);
          g.addColorStop(0.45, INK_PALETTE.sageLight);
          g.addColorStop(1, 'rgba(147, 168, 148, 0)');
          ctx.fillStyle = g;
          ctx.beginPath();
          ctx.arc(px, py, 22, 0, Math.PI * 2);
          ctx.fill();

          // Orbiting mini-wisps
          for (let m = 0; m < 2; m += 1) {
            const ang = orbP * 14 + m * Math.PI;
            ctx.fillStyle = INK_PALETTE.bone;
            ctx.beginPath();
            ctx.arc(px + Math.cos(ang) * 18, py + Math.sin(ang) * 12, 3.5, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      } else if (strike.actorKey === 'jiangshi') {
        // Hopping dust ring + stiff twin downward ink-claw arcs (zero vermilion)
        const hopFade = clamp(1 - p / 0.5, 0, 1);
        if (hopFade > 0) {
          ctx.strokeStyle = `rgba(185, 176, 154, ${0.55 * hopFade})`;
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.ellipse(ox + 20, oy + 16, 26 + p * 60, 12 + p * 26, 0, 0, Math.PI * 2);
          ctx.stroke();
        }
        const clawP = clamp((p - 0.14) / 0.42, 0, 1);
        const fade = clamp(1 - Math.max(0, p - 0.34) / 0.66, 0, 1);
        if (clawP > 0 && fade > 0) {
          [-16, 16].forEach((dx) => {
            ctx.strokeStyle = `rgba(14, 20, 24, ${0.9 * fade})`;
            ctx.lineWidth = 11;
            ctx.lineCap = 'round';
            ctx.beginPath();
            ctx.moveTo(tx - 34 + dx, ty - 74);
            ctx.lineTo(tx - 6 + dx, lerp(ty - 74, ty + 6, easeOutCubic(clawP)));
            ctx.stroke();

            ctx.strokeStyle = `rgba(237, 230, 214, ${0.9 * fade})`;
            ctx.lineWidth = 4;
            ctx.beginPath();
            ctx.moveTo(tx - 34 + dx, ty - 74);
            ctx.lineTo(tx - 6 + dx, lerp(ty - 74, ty + 6, easeOutCubic(clawP)));
            ctx.stroke();
          });
        }
      } else if (strike.actorKey === 'boss_magistrate') {
        // Sweeping vermilion-and-black calligraphy brush arc + fan of 5 talisman orbs + falling brush detonation
        const brushP = easeOutCubic(clamp(p / 0.42, 0, 1));
        const brushFade = clamp(1 - Math.max(0, p - 0.32) / 0.52, 0, 1);
        if (brushFade > 0) {
          ctx.strokeStyle = `rgba(14, 20, 24, ${0.92 * brushFade})`;
          ctx.lineWidth = 22;
          ctx.lineCap = 'round';
          ctx.beginPath();
          ctx.arc(ox + 10, oy - 22, 165, -1.25, lerp(-1.25, 1.25, brushP));
          ctx.stroke();

          ctx.strokeStyle = `rgba(200, 64, 42, ${0.95 * brushFade})`;
          ctx.lineWidth = 10;
          ctx.beginPath();
          ctx.arc(ox + 10, oy - 22, 165, -1.2, lerp(-1.2, 1.2, brushP));
          ctx.stroke();
        }

        // Fan of 5 talisman ink-vermilion orbs
        const fanP = clamp((p - 0.16) / 0.54, 0, 1);
        if (fanP > 0 && fanP < 1) {
          for (let i = -2; i <= 2; i += 1) {
            const ang = i * 0.24;
            const dist = 390 * easeOutQuad(fanP);
            const px = ox + 36 + Math.cos(ang) * dist;
            const py = oy - 24 + Math.sin(ang) * dist * 0.72;
            ctx.save();
            ctx.translate(px, py);
            ctx.rotate(ang + fanP * 6);
            ctx.fillStyle = INK_PALETTE.vermilion;
            ctx.fillRect(-7, -11, 14, 22);
            ctx.strokeStyle = INK_PALETTE.amberBright;
            ctx.lineWidth = 1.5;
            ctx.strokeRect(-7, -11, 14, 22);
            ctx.restore();
          }
        }

        // Falling calligraphy stroke detonation on the '敕' seal
        if (p >= 0.52) {
          const detP = easeOutCubic(clamp((p - 0.52) / 0.44, 0, 1));
          const detFade = clamp(1 - detP, 0, 1);
          const pillarH = lerp(240, 20, detP);
          ctx.fillStyle = `rgba(228, 101, 74, ${0.55 * detFade})`;
          ctx.fillRect(tx - 16, ty - pillarH, 32, pillarH + 10);
          ctx.fillStyle = `rgba(250, 246, 234, ${0.8 * detFade})`;
          ctx.fillRect(tx - 5, ty - pillarH, 10, pillarH + 10);

          ctx.strokeStyle = `rgba(228, 101, 74, ${0.95 * detFade})`;
          ctx.lineWidth = 6 * detFade + 2;
          ctx.beginPath();
          ctx.ellipse(tx, ty + 8, 92 + detP * 90, (92 + detP * 90) * 0.5, 0, 0, Math.PI * 2);
          ctx.stroke();
        }
      }
      ctx.restore();
    };

    const tick = (now: number) => {
      const rawDt = Math.min(0.05, Math.max(0, (now - lastTs) / 1000));
      lastTs = now;
      const sim = simRef.current;

      // Brief tactile hitstop freeze-frame on exact impact for punchy combat feel
      let dt = rawDt * timeScaleRef.current;
      if (sim.hitstopTimer > 0) {
        sim.hitstopTimer = Math.max(0, sim.hitstopTimer - rawDt);
        dt *= 0.12;
      }
      sim.simTime += dt;
      sim.arenaFlash = Math.max(0, sim.arenaFlash - rawDt * 4.8);

      const curKey = selectedKeyRef.current;
      const curProf = ATTACK_PROFILES[curKey] ?? ATTACK_PROFILES.player_mortal;

      // Auto-combo scheduler
      if (autoPlayRef.current && !sim.activeStrike) {
        sim.autoCooldown -= dt;
        if (sim.autoCooldown <= 0) {
          triggerStrike(curKey);
        }
      }

      // Advance active strike
      if (sim.activeStrike) {
        sim.activeStrike.elapsed += dt;
        if (!sim.activeStrike.hitTriggered && sim.activeStrike.elapsed >= sim.activeStrike.hitTime) {
          sim.activeStrike.hitTriggered = true;
          spawnHitFeedback(sim.activeStrike, curProf);
        }
        if (sim.activeStrike.elapsed >= sim.activeStrike.duration) {
          sim.activeStrike = null;
          sim.autoCooldown = Math.max(0.35, curProf.cooldown - curProf.duration);
        }
      }

      // Update dummies spring-back & timers
      sim.dummies.forEach((d) => {
        d.x += d.vx * dt;
        d.y += d.vy * dt;
        d.vx *= Math.exp(-8.5 * dt);
        d.vy *= Math.exp(-8.5 * dt);
        d.x = lerp(d.x, d.baseX, clamp(dt * 4.5, 0, 1));
        d.y = lerp(d.y, d.baseY, clamp(dt * 4.5, 0, 1));
        d.flash = Math.max(0, d.flash - dt * 3.8);
        d.slowTimer = Math.max(0, d.slowTimer - dt);
      });

      // Update floating numbers & sparks
      sim.floats = sim.floats.filter((f) => {
        f.life += dt;
        f.y += f.vy * dt;
        f.vy *= Math.exp(-2.8 * dt);
        return f.life < f.maxLife;
      });
      sim.sparks = sim.sparks.filter((s) => {
        s.life += dt;
        s.x += Math.cos(s.angle) * s.speed * dt;
        s.y += Math.sin(s.angle) * s.speed * dt;
        s.speed *= Math.exp(-5 * dt);
        return s.life < s.maxLife;
      });
      sim.shake = Math.max(0, sim.shake - rawDt * 24);

      // Begin frame render
      ctx.save();
      if (sim.shake > 0.1) {
        ctx.translate(
          (Math.random() - 0.5) * sim.shake * 2,
          (Math.random() - 0.5) * sim.shake * 1.4,
        );
      }

      drawArenaFloor(sim.simTime, curKey);

      const strikeFxInput = sim.activeStrike
        ? {
            actorKey: sim.activeStrike.actorKey,
            progress: clamp(sim.activeStrike.elapsed / sim.activeStrike.duration, 0, 1),
            sweepSign: sim.activeStrike.sweepSign,
            originX: sim.activeStrike.originX,
            originY: sim.activeStrike.originY,
            targetX: sim.activeStrike.targetX,
            targetY: sim.activeStrike.targetY,
            seed: sim.activeStrike.id * 2654435761,
          }
        : null;

      if (sim.activeStrike && strikeFxInput) {
        if (vfxModeRef.current === 'pixelfx') {
          pixelFxBuf.clear();
          renderActorPixelFxBack(pixelFxBuf, strikeFxInput);
          pixelFxBuf.compositeTo(ctx);
          // Keep boss_magistrate seal calligraphy glyph crisp over the pixel array
          if (sim.activeStrike.actorKey === 'boss_magistrate') {
            const p = strikeFxInput.progress;
            const fade = p > 0.86 ? clamp(1 - (p - 0.86) / 0.14, 0, 1) : 1;
            ctx.save();
            ctx.translate(sim.activeStrike.targetX, sim.activeStrike.targetY + 8);
            ctx.scale(1, 0.5);
            ctx.fillStyle = `rgba(228, 101, 74, ${0.82 * fade})`;
            ctx.font = '700 40px "Noto Serif SC", serif';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText('敕', 0, 0);
            ctx.restore();
          }
        } else {
          drawAttackVfxBack(sim.activeStrike);
        }
      }

      // Draw target dummies (heroes hit jiangshi; enemies/boss hit player_mortal)
      const isHero = curKey.startsWith('player_');
      const dummySpriteKey = isHero ? 'jiangshi' : 'player_mortal';
      const dummySpec = actorsRef.current.find((a) => a.key === dummySpriteKey);
      const dummySheet = sheetsRef.current[dummySpriteKey];
      const dummyImg = imagesRef.current[dummySpriteKey];
      const dummyDrawScale = (dummySpec?.scale ?? (isHero ? 1.38 : 1.0)) * STAGE_BASE_SCALE;
      const dummyShadowRatio = clamp((dummySpec?.effective_height_px ?? 78) / 80, 0.65, 1.45);
      const visibleDummies = curProf.multiTarget ? sim.dummies : [sim.dummies[0]];

      visibleDummies.forEach((d) => {
        if (!d) return;
        // Ground shadow scaled to calibrated unit height
        ctx.fillStyle = 'rgba(4, 7, 9, 0.55)';
        ctx.beginPath();
        ctx.ellipse(d.x, d.y + 6, 26 * dummyShadowRatio, 11 * dummyShadowRatio, 0, 0, Math.PI * 2);
        ctx.fill();

        // Lantern slow seal ring if hit by player_mortal
        if (d.slowTimer > 0) {
          ctx.save();
          ctx.translate(d.x, d.y + 8);
          ctx.scale(1, 0.45);
          ctx.rotate(sim.simTime * 2.6);
          ctx.strokeStyle = `rgba(232, 179, 74, ${clamp(d.slowTimer, 0, 1) * 0.85})`;
          ctx.lineWidth = 3;
          ctx.setLineDash([8, 6]);
          ctx.beginPath();
          ctx.arc(0, 0, 38, 0, Math.PI * 2);
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.restore();
        }

        const dummyAction = d.flash > 0.25 ? 'hit' : 'idle';
        drawSpriteFrame(
          ctx,
          dummySheet,
          dummyImg,
          dummyAction,
          'w',
          sim.simTime,
          8,
          true,
          d.x,
          d.y,
          dummyDrawScale,
          1,
          1,
          0.95,
          d.flash,
        );
      });

      // Compute attacker body motion (lunge + squash/stretch + boar/shanxiao special trajectory)
      const actorSpec = actorsRef.current.find((a) => a.key === curKey);
      const actorSheet = sheetsRef.current[curKey];
      const actorImg = imagesRef.current[curKey];
      let drawX = ACTOR_X;
      let drawY = ACTOR_Y;
      let sx = 1;
      let sy = 1;
      let action = 'idle';
      let animElapsed = sim.simTime;
      let loopAnim = true;

      if (sim.activeStrike) {
        const st = sim.activeStrike;
        const p = clamp(st.elapsed / st.duration, 0, 1);
        const remaining = Math.max(0, st.duration - st.elapsed);
        const body = computeAttackBodyMotion(remaining, st.duration, { x: 1, y: 0 }, curProf.motionStyle);
        drawX += body.offset.x * 2.2;
        drawY += body.offset.y * 2.2;
        sx = body.scale.x;
        sy = body.scale.y;
        action = 'attack';
        animElapsed = st.elapsed;
        loopAnim = false;

        if (curKey === 'boar' && p >= 0.42) {
          const rushP = clamp((p - 0.42) / 0.36, 0, 1);
          const retP = clamp((p - 0.78) / 0.22, 0, 1);
          const surge = p < 0.78 ? easeOutCubic(rushP) : 1 - easeOutQuad(retP);
          drawX = lerp(ACTOR_X, st.targetX - 88, surge);
        } else if (curKey === 'shanxiao') {
          const jumpP = clamp(p / 0.48, 0, 1);
          const backP = clamp((p - 0.65) / 0.35, 0, 1);
          const arc = p < 0.48 ? Math.sin(jumpP * Math.PI) : 0;
          const posT = p < 0.48 ? easeOutQuad(jumpP) : 1 - easeOutQuad(backP);
          drawX = lerp(ACTOR_X, st.targetX - 72, posT);
          drawY = ACTOR_Y - arc * 105;
        }
      }

      // Ground shadow under attacker scaled to calibrated unit height
      const actorShadowRatio = clamp((actorSpec?.effective_height_px ?? 80) / 80, 0.62, 1.5);
      const shadowScale = curKey === 'shanxiao' && drawY < ACTOR_Y ? clamp(1 - (ACTOR_Y - drawY) / 160, 0.45, 1) : 1;
      ctx.fillStyle = 'rgba(4, 7, 9, 0.6)';
      ctx.beginPath();
      ctx.ellipse(
        drawX,
        ACTOR_Y + 6,
        30 * actorShadowRatio * shadowScale,
        12 * actorShadowRatio * shadowScale,
        0,
        0,
        Math.PI * 2,
      );
      ctx.fill();

      // Afterimage trails for fast lunge actors (calibrated 1:1 in-game proportion)
      const spriteDrawScale = (actorSpec?.scale ?? 1.0) * STAGE_BASE_SCALE;
      if (sim.activeStrike && (curKey === 'player_sheng' || curKey === 'wolf' || curKey === 'boar')) {
        for (let g = 1; g <= 2; g += 1) {
          drawSpriteFrame(
            ctx,
            actorSheet,
            actorImg,
            action,
            'e',
            Math.max(0, animElapsed - g * 0.04),
            actorSpec?.fps ?? 10,
            loopAnim,
            drawX - g * 24,
            drawY,
            spriteDrawScale,
            sx,
            sy,
            0.28 / g,
            0,
          );
        }
      }

      drawSpriteFrame(
        ctx,
        actorSheet,
        actorImg,
        action,
        'e',
        animElapsed,
        actorSpec?.fps ?? 10,
        loopAnim,
        drawX,
        drawY,
        spriteDrawScale,
        sx,
        sy,
        1,
        0,
      );

      // Front layered VFX
      if (sim.activeStrike && strikeFxInput) {
        if (vfxModeRef.current === 'pixelfx') {
          pixelFxBuf.clear();
          renderActorPixelFxFront(pixelFxBuf, strikeFxInput);
          pixelFxBuf.compositeTo(ctx);
        } else {
          drawAttackVfxFront(sim.activeStrike);
        }
      }

      // Hit sparks
      sim.sparks.forEach((s) => {
        const a = clamp(1 - s.life / s.maxLife, 0, 1);
        ctx.strokeStyle = s.color;
        ctx.globalAlpha = a;
        ctx.lineWidth = 2.4;
        ctx.beginPath();
        ctx.moveTo(s.x, s.y);
        ctx.lineTo(s.x - Math.cos(s.angle) * s.len, s.y - Math.sin(s.angle) * s.len);
        ctx.stroke();
      });
      ctx.globalAlpha = 1;

      // Floating damage numerals
      sim.floats.forEach((f) => {
        const a = clamp(1 - f.life / f.maxLife, 0, 1);
        ctx.save();
        ctx.globalAlpha = a;
        ctx.font = '700 20px "JetBrains Mono", monospace';
        ctx.textAlign = 'center';
        ctx.fillStyle = '#06090B';
        ctx.fillText(f.text, f.x + 1.5, f.y + 1.5);
        ctx.fillStyle = f.color;
        ctx.fillText(f.text, f.x, f.y);
        ctx.restore();
      });

      // Subtle palette-locked impact lighting flash on exact strike contact
      if (sim.arenaFlash > 0.02) {
        ctx.save();
        ctx.globalAlpha = sim.arenaFlash;
        ctx.fillStyle = sim.arenaFlashColor;
        ctx.fillRect(0, 0, CANVAS_W, CANVAS_H);
        ctx.restore();
      }

      ctx.restore();
      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [triggerStrike]);

  const vermilionAllowed = isVermilionAllowed(selectedKey);

  return (
    <section className="space-y-4">
      {/* Compact Header & Playback Controls */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-baseline gap-3">
            <h1 className="text-2xl font-bold tracking-tight text-[#FAF6EA]">
              {activeActor ? `${activeActor.name} · ${activeProfile.skillName}` : '全角色攻击动效台'}
            </h1>
            <span className="text-xs font-mono text-[#9AA8A1]">
              {vermilionAllowed ? '朱砂点睛允许（Boss / 精英）' : '零朱砂锁盘'}
            </span>
          </div>
          <p className="mt-1 text-sm text-[#9AA8A1]">{activeProfile.summary}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => triggerStrike()}
            className="inline-flex items-center gap-2 rounded-lg bg-[#E8B34A] px-4 py-2 text-sm font-semibold text-[#080C0F] transition-colors hover:bg-[#F5D98A] whitespace-nowrap shrink-0 cursor-pointer"
          >
            <Flame className="h-4 w-4" aria-hidden="true" />
            <span>释放攻击</span>
          </button>

          <button
            type="button"
            onClick={() => setAutoPlay((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3.5 py-2 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
              autoPlay
                ? 'border-[#E8B34A]/50 bg-[#E8B34A]/15 text-[#F5D98A]'
                : 'border-[#24343B] bg-[#0E151A] text-[#B9B09A] hover:text-[#FAF6EA]'
            }`}
          >
            {autoPlay ? <Pause className="h-3.5 w-3.5" aria-hidden="true" /> : <Play className="h-3.5 w-3.5" aria-hidden="true" />}
            <span>{autoPlay ? '自动连击：开' : '自动连击：关'}</span>
          </button>

          <div className="flex items-center rounded-lg border border-[#1E2B32] bg-[#0E151A] p-0.5">
            {([
              { id: 'pixelfx', label: 'PixelFX 双缓冲' },
              { id: 'vector', label: '水墨矢量' },
            ] as const).map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => setVfxMode(m.id)}
                className={`px-2.5 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  vfxMode === m.id
                    ? 'bg-[#23333B] text-[#F5D98A]'
                    : 'text-[#8A9A94] hover:text-[#EDE6D6]'
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>

          <div className="flex items-center rounded-lg border border-[#1E2B32] bg-[#0E151A] p-0.5">
            {[0.25, 0.5, 1].map((spd) => (
              <button
                key={spd}
                type="button"
                onClick={() => setTimeScale(spd)}
                className={`px-2.5 py-1.5 text-xs font-mono tabular-nums rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  timeScale === spd
                    ? 'bg-[#23333B] text-[#FAF6EA]'
                    : 'text-[#8A9A94] hover:text-[#EDE6D6]'
                }`}
              >
                {spd}×
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => triggerStrike()}
            title="重播当前招式"
            aria-label="重播当前招式"
            className="inline-flex items-center justify-center rounded-lg border border-[#1E2B32] bg-[#0E151A] p-2 text-[#B9B09A] transition-colors hover:border-[#344850] hover:text-[#FAF6EA] cursor-pointer"
          >
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* Main Live Ink-Wash Combat Stage */}
      <div className="relative overflow-hidden rounded-2xl border border-[#1F2D34] bg-[#080C0F]">
        <canvas
          ref={canvasRef}
          width={CANVAS_W}
          height={CANVAS_H}
          onClick={() => triggerStrike()}
          className="block w-full h-auto cursor-crosshair select-none"
          aria-label={`${activeActor?.name ?? '角色'}攻击动效实时画布，点击即可触发攻击`}
        />

        {/* Subtle Unboxed Bottom Telemetry Line (Zero Pills, Zero Dots) */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#1A262C] bg-[#0B1115] px-5 py-3 text-xs text-[#9AA8A1]">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[#EDE6D6] font-medium">分层构成</span>
            <span aria-hidden="true">·</span>
            <span>{activeProfile.layers}</span>
          </div>
          <div className="flex items-center gap-2 font-mono tabular-nums">
            {activeActor?.effective_height_px ? (
              <>
                <span>
                  比例 {activeActor.scale.toFixed(2)}×（有效高 {Math.round(activeActor.effective_height_px)}px）
                </span>
                <span aria-hidden="true">·</span>
              </>
            ) : null}
            <span>时序 {Math.round(activeProfile.duration * 1000)}ms</span>
            <span aria-hidden="true">·</span>
            <span>伤害 {activeProfile.damage}</span>
            <span aria-hidden="true">·</span>
            <span>已演练 {strikeCount} 次</span>
          </div>
        </div>
      </div>

      {/* 10-Character Roster Selector */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
        {actors.map((actor) => {
          const isSelected = actor.key === selectedKey;
          const prof = ATTACK_PROFILES[actor.key];
          return (
            <button
              key={actor.key}
              type="button"
              onClick={() => handleSelectActor(actor.key)}
              className={`group flex flex-col items-start rounded-xl border px-3.5 py-2.5 text-left transition-colors cursor-pointer ${
                isSelected
                  ? 'border-[#E8B34A] bg-[#162126]'
                  : 'border-[#1C282F] bg-[#0E1418] hover:border-[#31444D] hover:bg-[#121B20]'
              }`}
            >
              <div className="flex w-full items-center justify-between gap-2">
                <span
                  className={`text-sm font-semibold truncate ${
                    isSelected ? 'text-[#F5D98A]' : 'text-[#FAF6EA]'
                  }`}
                >
                  {actor.name}
                </span>
                <span
                  className={`text-[10px] font-mono shrink-0 ${
                    isVermilionAllowed(actor.key) ? 'text-[#E4654A]' : 'text-[#8A9A94]'
                  }`}
                >
                  {actor.category === 'hero'
                    ? '主角'
                    : actor.category === 'boss'
                      ? 'Boss'
                      : actor.category === 'day_elite'
                        ? '精英'
                        : actor.category === 'night_enemy'
                          ? '夜妖'
                          : '昼兽'}
                </span>
              </div>
              <span className="mt-0.5 text-xs text-[#8A9A94] truncate w-full">
                {prof?.skillName ?? actor.role}
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
};
