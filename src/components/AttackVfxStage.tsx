import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Compass, Crosshair, Flame, Pause, Play, RotateCcw, Volume2, VolumeX } from 'lucide-react';
import type { AsepriteSheetDoc, CelActorSpec } from '../types/assets';
import {
  DIRECTION_SPECS,
  INK_PALETTE,
  type AttackMotionStyle,
  type SpriteDirection,
  type Vec2,
  angleToSpriteDirection,
  clamp,
  computeAimFrame,
  computeAttackBodyMotion,
  computeDirectionalWeaponOrigin,
  computeShengVfxPhases,
  computeStageActorTrajectory,
  easeOutCubic,
  easeOutQuad,
  getOppositeSpriteDirection,
  getStageDummyFormation,
  isVermilionAllowed,
  lerp,
  projectAlongAim,
  sampleInterpolatedFrame,
} from '../utils/vfxMath';
import {
  PixelFxDualBuffer,
  renderActorPixelFxBack,
  renderActorPixelFxFront,
} from '../utils/pixelFxEngine';
import {
  ALL_SFX_KEYS,
  cancelScheduledSfx,
  computeSfxPlaybackRate,
  getActorSfxSchedule,
  getAudioOutputLatencySec,
  preloadSfxBuffers,
  scheduleSfxPreview,
  type SfxPlaybackHandle,
} from '../utils/sfxPlayer';
import {
  buildAttackFrameTimeline,
  computeAdaptiveSpeedState,
  computeScheduledAudioDelaySec,
  computeUnifiedAttackFramePlacement,
  DEFAULT_AUDIO_LOOKAHEAD_SEC,
  sampleAttackTimelineFrame,
  updateSmoothedFps,
  type AdaptiveSpeedState,
  type AttackFrameTimeline,
} from '../utils/frameAudioSync';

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
    skillName: '游龙惊鸿 · 箭步穿云直刺',
    motionStyle: 'sheng',
    duration: 0.62,
    cooldown: 1.18,
    hitTime: 0.17,
    damage: 34,
    multiTarget: true,
    summary: '收腰平剑蓄刺 -> 箭步疾刺透阵（零劈砍纯直刺动作）+ 指向怪物的墨钢穿云枪锋与3道法向破空环（零朱砂）',
    layers: '收腰剑尖闪芒 · 墨影箭步残像 · 指向穿云枪锋 · 3道法向音爆环 · 三连X贯星刺',
  },
  player_dan: {
    skillName: '青莲月斩 · 寒漪水袖阵',
    motionStyle: 'dan',
    duration: 0.86,
    cooldown: 1.42,
    hitTime: 0.27,
    damage: 24,
    multiTarget: true,
    summary: '碧潭旋涡八瓣青莲阵 + 双水袖翻波与寒月大斩弧 + 三重交叉月刃斩与18瓣青莲飞花（参考 pixelfx · 零朱砂）',
    layers: '碧潭青莲旋阵 · 双层青玉水袖 · 寒月大斩弧 · 三重X月刃斩 · 18瓣飞花星芒',
  },
  wolf: {
    skillName: '暗影双噬 · 撕裂扑咬',
    motionStyle: 'enemy',
    duration: 0.64,
    cooldown: 1.25,
    hitTime: 0.24,
    damage: 16,
    multiTarget: false,
    summary: '暗影踏步爪印 + 飞扑上下骨牙疾噬咬合 + 三道弧形裂爪与飞溅墨丝（零朱砂）',
    layers: '飞扑残影 · 骨牙上下咬合 · 三道弧形裂爪 · 飞溅墨滴',
  },
  boar: {
    skillName: '踏尘蓄角 · 破阵撞山',
    motionStyle: 'enemy',
    duration: 0.96,
    cooldown: 1.75,
    hitTime: 0.62,
    damage: 28,
    multiTarget: false,
    summary: '廊道箭纹蓄势预警 -> 双层破风音爆锥蓄力撞击 + 墨边烟尘与重撞冲击环（零朱砂）',
    layers: '冲锋预警廊道 · 双层破风音爆锥 · 墨边蹄尘团 · 撞击音爆环',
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
    hitTime: 0.28,
    damage: 20,
    multiTarget: false,
    summary: '两段僵跃前逼 + 额前黄符飞脱旋转 -> 弯钩双墨爪下劈撕裂与升腾阴气（零朱砂）',
    layers: '两段僵跃尘环 · 飞脱黄符 · 弯钩双墨爪 · 升腾幽墨尸气',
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
  wisp_caster: {
    skillName: '幽冥三星 · 鬼火灯阵',
    motionStyle: 'lantern_fireball',
    duration: 0.92,
    cooldown: 1.56,
    hitTime: 0.46,
    damage: 21,
    multiTarget: true,
    summary: '碧玉灵珠聚能 -> 发射三枚幽青追踪鬼火弧弹 + 落点寒漪爆裂（参考 pixelfx · 零朱砂）',
    layers: '碧玉聚灵圈 · 三星追踪尾迹 · 寒漪爆裂环 · 星芒余烬',
  },
  elite_ghost: {
    skillName: '血符噬魂 · 怨啸双爪',
    motionStyle: 'enemy',
    duration: 0.88,
    cooldown: 1.58,
    hitTime: 0.34,
    damage: 34,
    multiTarget: true,
    summary: '飘袭疾进 + 三重朱砂怨啸音浪 -> 三重交叉撕魂血爪与飞溅鬼火（精英朱砂）',
    layers: '血墨旋涡地阵 · 三重怨啸声波 · 三连X撕魂血爪 · 幽冥怨火',
  },
  elite_jiangshi: {
    skillName: '镇煞朱印 · 铜甲重跃',
    motionStyle: 'enemy',
    duration: 0.96,
    cooldown: 1.72,
    hitTime: 0.42,
    damage: 38,
    multiTarget: true,
    summary: '高跃逼近 + 三张朱金官符旋飞 -> 双臂铜甲重劈与朱墨镇煞震地环（精英朱砂）',
    layers: '三连朱金官符 · 八方镇煞地阵 · 铜甲重劈双煞 · 飞石冲击波',
  },
  punisher: {
    skillName: '律令断魂 · 勾魂赤链',
    motionStyle: 'sheng',
    duration: 0.78,
    cooldown: 1.45,
    hitTime: 0.24,
    damage: 42,
    multiTarget: true,
    summary: '长距玄铁勾魂锁链穿刺三连目标 -> 赤印锁魂环束缚与交叉断魂斩（禁忌惩戒朱砂）',
    layers: '直线封魂影带 · 玄铁赤印锁链 · 三连锁魂赤环 · 断魂X斩',
  },
  white_stranger: {
    skillName: '素衣月华 · 墨扇纸蝶',
    motionStyle: 'dan',
    duration: 0.86,
    cooldown: 1.5,
    hitTime: 0.28,
    damage: 26,
    multiTarget: true,
    summary: '素衣袖起双层月华墨扇弦弧 + 14只飘舞月白纸蝶与寒星印芒（零朱砂）',
    layers: '月华水墨涟漪 · 双层素月扇弧 · 14只纸蝶飞花 · 寒星印芒',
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
  castSfxTriggered: boolean;
  hitSfxTriggered: boolean;
  sweepSign: number;
  originX: number;
  originY: number;
  targetX: number;
  targetY: number;
  targets: Vec2[];
  aimAngle: number;
  aimDir: SpriteDirection;
  timeline: AttackFrameTimeline;
  scheduledSfx: SfxPlaybackHandle[];
  scheduledTimeScale: number;
}

const CANVAS_W = 920;
const CANVAS_H = 408;
const ACTOR_X = 460;
const ACTOR_Y = 250;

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

// Module-level reusable offscreen scratch canvas for pixel-exact silhouette hit-flash masking
let hitFlashScratchCanvas: HTMLCanvasElement | null = null;
let hitFlashScratchCtx: CanvasRenderingContext2D | null = null;

function getHitFlashScratch(w: number, h: number): {
  canvas: HTMLCanvasElement;
  ctx: CanvasRenderingContext2D;
} | null {
  if (typeof document === 'undefined') return null;
  const tw = Math.max(128, Math.ceil(w));
  const th = Math.max(128, Math.ceil(h));
  if (!hitFlashScratchCanvas) {
    hitFlashScratchCanvas = document.createElement('canvas');
    hitFlashScratchCanvas.width = tw;
    hitFlashScratchCanvas.height = th;
    hitFlashScratchCtx = hitFlashScratchCanvas.getContext('2d');
  } else if (hitFlashScratchCanvas.width < tw || hitFlashScratchCanvas.height < th) {
    hitFlashScratchCanvas.width = Math.max(hitFlashScratchCanvas.width, tw);
    hitFlashScratchCanvas.height = Math.max(hitFlashScratchCanvas.height, th);
    hitFlashScratchCtx = hitFlashScratchCanvas.getContext('2d');
  }
  if (!hitFlashScratchCtx) return null;
  hitFlashScratchCtx.clearRect(0, 0, hitFlashScratchCanvas.width, hitFlashScratchCanvas.height);
  return { canvas: hitFlashScratchCanvas, ctx: hitFlashScratchCtx };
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

  const isIdle = action === 'idle';
  const effectiveFps = isIdle ? Math.min(fps, 6) : fps;
  const sample = sampleInterpolatedFrame(elapsedSec, indices.length, effectiveFps, loop);
  const f1 = sheet.frames[indices[sample.currentIndex]];
  const f2 = sheet.frames[indices[sample.nextIndex]];
  if (!f1) return;

  const rawAx = sheet.meta?.anchor?.x;
  const rawAy = sheet.meta?.anchor?.y;
  const fallbackPivotX = rawAx !== undefined ? (rawAx > 1 ? rawAx : rawAx * f1.frame.w) : f1.frame.w * 0.5;
  const fallbackPivotY = rawAy !== undefined ? (rawAy > 1 ? rawAy : rawAy * f1.frame.h) : f1.frame.h * 0.88;

  ctx.save();
  ctx.translate(Math.round(x), Math.round(y));
  ctx.scale(scaleX, scaleY);
  ctx.imageSmoothingEnabled = false;

  const drawSingle = (fr: typeof f1, op: number) => {
    const px = fr.pivot_x !== undefined ? fr.pivot_x : fallbackPivotX;
    const py = fr.pivot_y !== undefined ? fr.pivot_y : fallbackPivotY;
    const dx = Math.round(-px * drawScale);
    const dy = Math.round(-py * drawScale);
    const dw = Math.round(fr.frame.w * drawScale);
    const dh = Math.round(fr.frame.h * drawScale);
    ctx.globalAlpha = clamp(op, 0, 1);
    ctx.drawImage(
      img,
      fr.frame.x,
      fr.frame.y,
      fr.frame.w,
      fr.frame.h,
      dx,
      dy,
      dw,
      dh,
    );
  };

  if (!isIdle && f2 && sample.currentIndex !== sample.nextIndex && sample.blendAlpha > 0.02) {
    drawSingle(f1, alpha * (1 - sample.blendAlpha * 0.65));
    drawSingle(f2, alpha * sample.blendAlpha);
  } else {
    drawSingle(f1, alpha);
  }

  // Pixel-exact silhouette-masked hit flash via offscreen source-atop (zero translucent oval!)
  if (whiteFlash > 0.01) {
    const fw = f1.frame.w;
    const fh = f1.frame.h;
    const scratch = getHitFlashScratch(fw, fh);
    if (scratch) {
      const px = f1.pivot_x !== undefined ? f1.pivot_x : fallbackPivotX;
      const py = f1.pivot_y !== undefined ? f1.pivot_y : fallbackPivotY;
      scratch.ctx.save();
      scratch.ctx.imageSmoothingEnabled = false;
      scratch.ctx.globalCompositeOperation = 'source-over';
      scratch.ctx.globalAlpha = 1;
      scratch.ctx.drawImage(img, f1.frame.x, f1.frame.y, fw, fh, 0, 0, fw, fh);
      scratch.ctx.globalCompositeOperation = 'source-atop';
      scratch.ctx.fillStyle = '#FAF6EA';
      scratch.ctx.fillRect(0, 0, fw, fh);
      scratch.ctx.restore();

      ctx.globalAlpha = clamp(whiteFlash * 0.72 * alpha, 0, 1);
      ctx.drawImage(
        scratch.canvas,
        0,
        0,
        fw,
        fh,
        Math.round(-px * drawScale),
        Math.round(-py * drawScale),
        Math.round(fw * drawScale),
        Math.round(fh * drawScale),
      );
    }
  }

  ctx.restore();
}

function drawTimelineSpriteFrame(
  ctx: CanvasRenderingContext2D,
  sheet: AsepriteSheetDoc | undefined,
  img: HTMLImageElement | undefined,
  timeline: AttackFrameTimeline,
  elapsedSec: number,
  x: number,
  y: number,
  drawScale: number,
  alpha = 1,
  phaseInterpolation = true,
  interpBoost = 1,
  isMoving = false,
  bridgeAction: 'idle' | 'move' = 'idle',
  bridgeElapsedSec = 0,
  bridgeFps = 9,
): void {
  if (!sheet || !img || !img.complete || img.naturalWidth === 0 || !sheet.frames?.length) return;
  const sample = sampleAttackTimelineFrame(timeline, elapsedSec, {
    phaseInterpolation,
    interpBoost,
    isMoving,
  });
  const f1 = sheet.frames[sample.sheetFrameIndex];
  const f2 = sheet.frames[sample.nextSheetFrameIndex];
  if (!f1) return;

  let bridgeFrame = undefined;
  if (sample.idleEntryBlend > 0.02 || sample.idleExitBlend > 0.02) {
    const bridgeIndices = resolveActionFrames(sheet, bridgeAction, timeline.direction);
    if (bridgeIndices.length > 0) {
      const bridgeIdx =
        bridgeAction === 'move'
          ? Math.floor(Math.max(0, bridgeElapsedSec) * Math.max(4, bridgeFps)) % bridgeIndices.length
          : 0;
      bridgeFrame = sheet.frames[bridgeIndices[bridgeIdx]];
    }
  }

  const rawAx = sheet.meta?.anchor?.x;
  const rawAy = sheet.meta?.anchor?.y;
  const fallbackPivotX =
    timeline.reconstructedOrigin?.pivotX ??
    (rawAx !== undefined ? (rawAx > 1 ? rawAx : rawAx * f1.frame.w) : f1.frame.w * 0.5);
  const fallbackPivotY =
    timeline.reconstructedOrigin?.pivotY ??
    (rawAy !== undefined ? (rawAy > 1 ? rawAy : rawAy * f1.frame.h) : f1.frame.h * 0.88);

  const placement = computeUnifiedAttackFramePlacement(
    sample,
    f1,
    f2,
    bridgeFrame,
    drawScale,
    fallbackPivotX,
    fallbackPivotY,
    alpha,
    isMoving,
  );

  ctx.save();
  ctx.translate(x, y);
  // Strict uniform 1:1 scale lock from unified zero-drift placement solver
  ctx.scale(placement.scaleX, placement.scaleY);
  ctx.imageSmoothingEnabled = false;

  for (const layer of placement.layers) {
    if (layer.alpha <= 0.01) continue;
    ctx.globalAlpha = clamp(layer.alpha, 0, 1);
    ctx.drawImage(
      img,
      layer.frame.frame.x,
      layer.frame.frame.y,
      layer.frame.frame.w,
      layer.frame.frame.h,
      layer.dx,
      layer.dy,
      layer.frame.frame.w * drawScale,
      layer.frame.frame.h * drawScale,
    );
  }

  ctx.restore();
}

export const AttackVfxStage: React.FC<AttackVfxStageProps> = ({ actors, sheets, images }) => {
  const [selectedKey, setSelectedKey] = useState<string>('player_mortal');
  const [autoPlay, setAutoPlay] = useState<boolean>(true);
  const [soundEnabled, setSoundEnabled] = useState<boolean>(false);
  const [phaseInterpEnabled, setPhaseInterpEnabled] = useState<boolean>(true);
  const [adaptiveFpsEnabled, setAdaptiveFpsEnabled] = useState<boolean>(true);
  const [movingAttackMode, setMovingAttackMode] = useState<boolean>(false);
  const [timeScale, setTimeScale] = useState<number>(1);
  const [vfxMode, setVfxMode] = useState<'pixelfx' | 'vector'>('pixelfx');
  const [aimAngle, setAimAngle] = useState<number>(0);
  const [aimDistance, setAimDistance] = useState<number | undefined>(undefined);
  const [autoRotateDirs, setAutoRotateDirs] = useState<boolean>(false);
  const [strikeCount, setStrikeCount] = useState<number>(0);
  const [liveAdaptiveHud, setLiveAdaptiveHud] = useState<AdaptiveSpeedState>(() =>
    computeAdaptiveSpeedState(60, 60),
  );

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const selectedKeyRef = useRef<string>(selectedKey);
  const autoPlayRef = useRef<boolean>(autoPlay);
  const soundEnabledRef = useRef<boolean>(soundEnabled);
  const phaseInterpRef = useRef<boolean>(phaseInterpEnabled);
  const adaptiveFpsRef = useRef<boolean>(adaptiveFpsEnabled);
  const movingAttackRef = useRef<boolean>(movingAttackMode);
  const timeScaleRef = useRef<number>(timeScale);
  const vfxModeRef = useRef<'pixelfx' | 'vector'>(vfxMode);
  const aimAngleRef = useRef<number>(aimAngle);
  const aimDistanceRef = useRef<number | undefined>(aimDistance);
  const autoRotateDirsRef = useRef<boolean>(autoRotateDirs);
  const autoDirIdxRef = useRef<number>(0);
  const sheetsRef = useRef(sheets);
  const imagesRef = useRef(images);
  const actorsRef = useRef(actors);

  selectedKeyRef.current = selectedKey;
  autoPlayRef.current = autoPlay;
  soundEnabledRef.current = soundEnabled;
  phaseInterpRef.current = phaseInterpEnabled;
  adaptiveFpsRef.current = adaptiveFpsEnabled;
  movingAttackRef.current = movingAttackMode;
  timeScaleRef.current = timeScale;
  vfxModeRef.current = vfxMode;
  aimAngleRef.current = aimAngle;
  aimDistanceRef.current = aimDistance;
  autoRotateDirsRef.current = autoRotateDirs;
  sheetsRef.current = sheets;
  imagesRef.current = images;
  actorsRef.current = actors;

  const simRef = useRef<{
    simTime: number;
    moveScrollX: number;
    autoCooldown: number;
    nextId: number;
    sweepSign: number;
    smoothedFps: number;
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
    moveScrollX: 0,
    autoCooldown: 0.3,
    nextId: 1,
    sweepSign: 1,
    smoothedFps: 60,
    activeStrike: null,
    dummies: getStageDummyFormation('player_mortal', ACTOR_X, ACTOR_Y, 0).map((pos, idx) => ({
      id: idx + 1,
      baseX: pos.x,
      baseY: pos.y,
      x: pos.x,
      y: pos.y,
      vx: 0,
      vy: 0,
      flash: 0,
      slowTimer: 0,
      hitCount: 0,
    })),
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
  const activeAimDir = angleToSpriteDirection(aimAngle);

  const activeTimelinePreview = useMemo(() => {
    const sched = getActorSfxSchedule(selectedKey);
    return buildAttackFrameTimeline(
      selectedKey,
      sheets[selectedKey],
      activeAimDir,
      activeProfile.duration,
      sched.cast?.triggerFrac ?? null,
      activeProfile.hitTime,
    );
  }, [selectedKey, sheets, activeAimDir, activeProfile.duration, activeProfile.hitTime]);

  const applyDummyFormation = useCallback(
    (actorKey: string, snapToBase: boolean, angleOverride?: number, distOverride?: number | null) => {
      const sim = simRef.current;
      const angle = angleOverride !== undefined ? angleOverride : aimAngleRef.current;
      const dist = distOverride === null ? undefined : distOverride !== undefined ? distOverride : aimDistanceRef.current;
      const formation = getStageDummyFormation(actorKey, ACTOR_X, ACTOR_Y, angle, dist);
      sim.dummies.forEach((d, idx) => {
        const targetPos = formation[idx] ?? formation[0];
        if (!targetPos) return;
        d.baseX = targetPos.x;
        d.baseY = targetPos.y;
        if (snapToBase) {
          d.x = targetPos.x;
          d.y = targetPos.y;
          d.vx = 0;
          d.vy = 0;
          d.flash = 0;
          d.slowTimer = 0;
        }
      });
    },
    [],
  );

  const triggerStrike = useCallback(
    (
      actorKeyOverride?: string,
      angleOverride?: number,
      distOverride?: number | null,
      snapTargets = false,
    ) => {
      const key = actorKeyOverride ?? selectedKeyRef.current;
      const prof = ATTACK_PROFILES[key] ?? ATTACK_PROFILES.player_mortal;
      const usedAngle = angleOverride !== undefined ? angleOverride : aimAngleRef.current;
      applyDummyFormation(key, snapTargets, usedAngle, distOverride);
      const sim = simRef.current;
      if (sim.activeStrike?.scheduledSfx.length) {
        cancelScheduledSfx(sim.activeStrike.scheduledSfx);
      }
      sim.sweepSign *= -1;
      const primaryDummy = sim.dummies[0];
      const tx = primaryDummy ? primaryDummy.baseX : ACTOR_X + Math.cos(usedAngle) * 210;
      const ty = primaryDummy ? primaryDummy.baseY : ACTOR_Y + Math.sin(usedAngle) * 140;
      const aimFrame = computeAimFrame(ACTOR_X, ACTOR_Y, tx, ty);
      const targets = (prof.multiTarget ? sim.dummies : [sim.dummies[0]])
        .filter((d): d is DummyTarget => Boolean(d))
        .map((d) => ({ x: d.baseX, y: d.baseY }));
      const sfxSched = getActorSfxSchedule(key);
      const timeline = buildAttackFrameTimeline(
        key,
        sheetsRef.current[key],
        aimFrame.spriteDir,
        prof.duration,
        sfxSched.cast?.triggerFrac ?? null,
        prof.hitTime,
      );
      const adaptiveNow = computeAdaptiveSpeedState(sim.smoothedFps, 60);
      const initialEffectiveScale =
        timeScaleRef.current * (adaptiveFpsRef.current ? adaptiveNow.speedMultiplier : 1);

      const strike: ActiveStrike = {
        id: sim.nextId++,
        actorKey: key,
        elapsed: 0,
        duration: prof.duration,
        hitTime: timeline.hitTimestampSec,
        hitTriggered: false,
        castSfxTriggered: false,
        hitSfxTriggered: false,
        sweepSign: sim.sweepSign,
        originX: ACTOR_X,
        originY: ACTOR_Y,
        targetX: tx,
        targetY: ty,
        targets,
        aimAngle: aimFrame.angle,
        aimDir: aimFrame.spriteDir,
        timeline,
        scheduledSfx: [],
        scheduledTimeScale: initialEffectiveScale,
      };

      // Immediately evaluate t=0 hardware lookahead so near-start cast cues schedule with zero rAF wait
      if (soundEnabledRef.current && sfxSched.cast && timeline.castTimestampSec !== null) {
        const latency = getAudioOutputLatencySec();
        const look = computeScheduledAudioDelaySec(
          timeline.castTimestampSec,
          0,
          initialEffectiveScale,
          latency,
          DEFAULT_AUDIO_LOOKAHEAD_SEC,
          false,
        );
        if (look.shouldSchedule) {
          strike.castSfxTriggered = true;
          const handle = scheduleSfxPreview(
            sfxSched.cast.key,
            look.delaySec,
            sfxSched.cast.volume,
            computeSfxPlaybackRate(initialEffectiveScale),
          );
          if (handle) strike.scheduledSfx.push(handle);
        }
      }

      sim.activeStrike = strike;
      sim.autoCooldown = prof.cooldown;
      setStrikeCount((c) => c + 1);
    },
    [applyDummyFormation],
  );

  const handleSelectDirection = (dir: SpriteDirection) => {
    const specIdx = DIRECTION_SPECS.findIndex((s) => s.dir === dir);
    const spec = DIRECTION_SPECS[specIdx >= 0 ? specIdx : 0];
    autoDirIdxRef.current = specIdx >= 0 ? specIdx : 0;
    setAutoRotateDirs(false);
    autoRotateDirsRef.current = false;
    setAimAngle(spec.angle);
    aimAngleRef.current = spec.angle;
    setAimDistance(undefined);
    aimDistanceRef.current = undefined;
    simRef.current.floats = [];
    simRef.current.sparks = [];
    triggerStrike(selectedKeyRef.current, spec.angle, null, true);
  };

  const handleCanvasClick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) {
      triggerStrike();
      return;
    }
    const rect = canvas.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) {
      triggerStrike();
      return;
    }
    const cx = ((e.clientX - rect.left) / rect.width) * CANVAS_W;
    const cy = ((e.clientY - rect.top) / rect.height) * CANVAS_H;
    const dx = cx - ACTOR_X;
    const dy = cy - ACTOR_Y;
    const dist = Math.hypot(dx, dy);
    if (dist < 26) {
      triggerStrike();
      return;
    }
    const nextAngle = Math.atan2(dy, dx);
    const nextDist = clamp(dist, 82, 345);
    setAutoRotateDirs(false);
    autoRotateDirsRef.current = false;
    setAimAngle(nextAngle);
    aimAngleRef.current = nextAngle;
    setAimDistance(nextDist);
    aimDistanceRef.current = nextDist;
    simRef.current.floats = [];
    simRef.current.sparks = [];
    triggerStrike(selectedKeyRef.current, nextAngle, nextDist, true);
  };

  const handleSelectActor = (key: string) => {
    setSelectedKey(key);
    selectedKeyRef.current = key;
    const sim = simRef.current;
    if (sim.activeStrike?.scheduledSfx.length) {
      cancelScheduledSfx(sim.activeStrike.scheduledSfx);
    }
    sim.floats = [];
    sim.sparks = [];
    applyDummyFormation(key, true);
    triggerStrike(key);
  };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let rafId = 0;
    let lastTs = performance.now();
    let lastHudUpdateTs = lastTs;
    const pixelFxBuf = new PixelFxDualBuffer(CANVAS_W, CANVAS_H, 3);
    const STAGE_BASE_SCALE = 1.35;

    const spawnHitFeedback = (strike: ActiveStrike, prof: AttackProfile) => {
      const sim = simRef.current;
      const vermilionOk = isVermilionAllowed(strike.actorKey);
      const sparkColor = vermilionOk
        ? INK_PALETTE.vermilionBright
        : strike.actorKey === 'player_mortal'
          ? INK_PALETTE.amberBright
          : strike.actorKey === 'player_dan' || strike.actorKey === 'wisp_caster'
            ? INK_PALETTE.jadeBright
            : strike.actorKey === 'white_stranger'
              ? INK_PALETTE.moonCyan
              : strike.actorKey === 'treant' || strike.actorKey === 'ghost'
                ? INK_PALETTE.sageLight
                : INK_PALETTE.boneBright;

      const hitDummies = prof.multiTarget ? sim.dummies : [sim.dummies[0]];
      const knockStrength =
        strike.actorKey === 'player_dan'
          ? 240
          : strike.actorKey === 'boar' ||
              strike.actorKey === 'shanxiao' ||
              strike.actorKey === 'elite_jiangshi'
            ? 200
            : strike.actorKey === 'elite_ghost' || strike.actorKey === 'punisher'
              ? 165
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
          x: d.x + (idx - 1) * 10,
          y: d.y - 78,
          vy: -48,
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
          : strike.actorKey === 'elite_ghost' ||
              strike.actorKey === 'elite_jiangshi' ||
              strike.actorKey === 'punisher'
            ? 6.8
            : strike.actorKey === 'boar' || strike.actorKey === 'player_sheng'
              ? 5.8
              : strike.actorKey === 'player_mortal' ||
                  strike.actorKey === 'player_dan' ||
                  strike.actorKey === 'white_stranger'
                ? 4.4
                : 3.4;

      // Tactile hitstop freeze-frame + subtle palette-locked arena impact flash
      sim.hitstopTimer =
        strike.actorKey === 'boss_magistrate'
          ? 0.072
          : strike.actorKey === 'shanxiao' || strike.actorKey === 'boar'
            ? 0.062
            : strike.actorKey === 'elite_ghost' ||
                strike.actorKey === 'elite_jiangshi' ||
                strike.actorKey === 'punisher'
              ? 0.06
              : strike.actorKey === 'player_sheng'
                ? 0.052
                : 0.042;
      sim.arenaFlash = 1;
      sim.arenaFlashColor = vermilionOk
        ? 'rgba(200, 64, 42, 0.14)'
        : strike.actorKey === 'player_mortal'
          ? 'rgba(232, 179, 74, 0.14)'
          : strike.actorKey === 'player_dan' || strike.actorKey === 'wisp_caster'
            ? 'rgba(136, 226, 202, 0.14)'
            : strike.actorKey === 'white_stranger'
              ? 'rgba(200, 247, 232, 0.13)'
              : strike.actorKey === 'treant' || strike.actorKey === 'ghost'
                ? 'rgba(138, 192, 174, 0.11)'
                : 'rgba(237, 230, 214, 0.12)';
    };

    const drawArenaFloor = (
      t: number,
      key: string,
      scrollDist: number,
      targetX: number,
      targetY: number,
    ) => {
      const aim = computeAimFrame(ACTOR_X, ACTOR_Y, targetX, targetY);
      const grad = ctx.createRadialGradient(ACTOR_X, ACTOR_Y, 24, ACTOR_X, ACTOR_Y, 520);
      grad.addColorStop(0, '#162228');
      grad.addColorStop(0.55, '#0D1519');
      grad.addColorStop(1, '#070B0E');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, CANVAS_W, CANVAS_H);

      // Subtle ink stone tile grid (scrolls seamlessly opposite aim vector during moving-attack mode)
      const tileOffsetX = (((scrollDist * aim.ux) % 72) + 72) % 72;
      const tileOffsetY = (((scrollDist * aim.uy) % 58) + 58) % 58;
      ctx.save();
      ctx.strokeStyle = 'rgba(138, 154, 148, 0.075)';
      ctx.lineWidth = 1;
      for (let x = 60 - tileOffsetX; x < CANVAS_W; x += 72) {
        if (x < 42 || x > CANVAS_W - 42) continue;
        ctx.beginPath();
        ctx.moveTo(x, 42);
        ctx.lineTo(x, CANVAS_H - 36);
        ctx.stroke();
      }
      for (let y = 76 - tileOffsetY; y < CANVAS_H - 30; y += 58) {
        if (y < 42 || y > CANVAS_H - 30) continue;
        ctx.beginPath();
        ctx.moveTo(42, y);
        ctx.lineTo(CANVAS_W - 42, y);
        ctx.stroke();
      }

      // 360° centered range ring reference around attacker
      const vermilion = isVermilionAllowed(key);
      ctx.strokeStyle = vermilion ? 'rgba(200, 64, 42, 0.16)' : 'rgba(232, 179, 74, 0.14)';
      ctx.setLineDash([6, 8]);
      ctx.beginPath();
      ctx.ellipse(ACTOR_X, ACTOR_Y + 8, 336, 154, 0, 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);

      // Tasteful directional sightline & monster target lock ring (shows exact attacker -> monster vector)
      const aimColor = vermilion
        ? 'rgba(228, 101, 74, 0.32)'
        : key === 'player_dan' || key === 'wisp_caster'
          ? 'rgba(136, 226, 202, 0.3)'
          : 'rgba(232, 179, 74, 0.28)';
      const lineStart = projectAlongAim(ACTOR_X, ACTOR_Y + 6, aim.ux, aim.uy, aim.nx, aim.ny, 28, 0);
      const lineEnd = projectAlongAim(
        ACTOR_X,
        ACTOR_Y + 6,
        aim.ux,
        aim.uy,
        aim.nx,
        aim.ny,
        Math.max(36, aim.distance - 26),
        0,
      );
      ctx.strokeStyle = aimColor;
      ctx.lineWidth = 1.5;
      ctx.setLineDash([5, 6]);
      ctx.beginPath();
      ctx.moveTo(lineStart.x, lineStart.y);
      ctx.lineTo(lineEnd.x, lineEnd.y);
      ctx.stroke();
      ctx.setLineDash([]);

      // Crisp directional arrowhead pointing directly into monster target
      const arrL = projectAlongAim(lineEnd.x, lineEnd.y, aim.ux, aim.uy, aim.nx, aim.ny, -10, -5.5);
      const arrR = projectAlongAim(lineEnd.x, lineEnd.y, aim.ux, aim.uy, aim.nx, aim.ny, -10, 5.5);
      ctx.beginPath();
      ctx.moveTo(arrL.x, arrL.y);
      ctx.lineTo(lineEnd.x, lineEnd.y);
      ctx.lineTo(arrR.x, arrR.y);
      ctx.stroke();

      // Soft ground reticle ring beneath primary monster target
      ctx.strokeStyle = aimColor;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.ellipse(targetX, targetY + 6, 30, 13, 0, 0, Math.PI * 2);
      ctx.stroke();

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
        const spanW = CANVAS_W - 80;
        const spanH = CANVAS_H - 100;
        const rawX = i * 83 + t * (12 + (i % 4) * 4) - scrollDist * aim.ux * (0.45 + (i % 3) * 0.15);
        const rawY = i * 59 - scrollDist * aim.uy * (0.45 + (i % 3) * 0.15);
        const px = (((rawX % spanW) + spanW) % spanW) + 40;
        const py = (((rawY % spanH) + spanH) % spanH) + 50 + Math.sin(t * 1.4 + i) * 8;
        const op = 0.12 + 0.12 * Math.sin(t * 2 + i * 1.3);
        ctx.fillStyle = `rgba(237, 230, 214, ${op})`;
        ctx.beginPath();
        ctx.arc(px, py, 1.5 + (i % 2), 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    };

    const getStrikeClusterCenter = (strike: ActiveStrike): Vec2 => {
      if (!strike.targets.length) return { x: strike.targetX, y: strike.targetY };
      let sx = 0;
      let sy = 0;
      for (const tg of strike.targets) {
        sx += tg.x;
        sy += tg.y;
      }
      return { x: sx / strike.targets.length, y: sy / strike.targets.length };
    };

    const drawAttackVfxBack = (strike: ActiveStrike) => {
      const p = clamp(strike.elapsed / strike.duration, 0, 1);
      const { originX: ox, originY: oy, targetX: tx, targetY: ty } = strike;
      const aim = computeAimFrame(ox, oy, tx, ty);
      const cluster = getStrikeClusterCenter(strike);

      ctx.save();
      if (strike.actorKey === 'player_dan') {
        const bloomP = easeOutCubic(clamp(p / 0.56, 0, 1));
        const fade = clamp(1 - Math.max(0, p - 0.44) / 0.56, 0, 1);
        const rx = 42 + bloomP * 108;
        ctx.save();
        ctx.translate(ox, oy + 10);
        ctx.scale(1, 0.46);
        ctx.rotate(p * 1.1 * strike.sweepSign);
        ctx.globalAlpha = fade;
        ctx.fillStyle = 'rgba(27, 66, 68, 0.42)';
        ctx.beginPath();
        ctx.arc(0, 0, rx * 0.84, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = INK_PALETTE.jadeBright;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(0, 0, rx, 0, Math.PI * 2);
        ctx.stroke();
        ctx.strokeStyle = INK_PALETTE.moonCyan;
        ctx.lineWidth = 2;
        for (let k = 0; k < 8; k += 1) {
          const a = (k / 8) * Math.PI * 2;
          ctx.beginPath();
          ctx.moveTo(Math.cos(a) * rx * 0.42, Math.sin(a) * rx * 0.42);
          ctx.lineTo(Math.cos(a - 0.24) * rx * 0.68, Math.sin(a - 0.24) * rx * 0.68);
          ctx.lineTo(Math.cos(a) * rx * 0.96, Math.sin(a) * rx * 0.96);
          ctx.lineTo(Math.cos(a + 0.24) * rx * 0.68, Math.sin(a + 0.24) * rx * 0.68);
          ctx.closePath();
          ctx.stroke();
        }
        ctx.restore();
      } else if (strike.actorKey === 'boar') {
        const chargeP = clamp(p / 0.5, 0, 1);
        const fade = p < 0.5 ? 1 : clamp(1 - (p - 0.5) / 0.35, 0, 1);
        const laneW = 72;
        const laneLen = clamp(aim.distance + 36, 130, 355);
        ctx.save();
        ctx.translate(ox, oy);
        ctx.rotate(aim.angle);
        ctx.globalAlpha = fade * 0.85;
        ctx.fillStyle = 'rgba(232, 179, 74, 0.12)';
        ctx.fillRect(14, -laneW / 2, laneLen, laneW);
        ctx.strokeStyle = 'rgba(237, 230, 214, 0.45)';
        ctx.lineWidth = 2;
        ctx.strokeRect(14, -laneW / 2, laneLen, laneW);
        const span = Math.max(48, laneLen - 36);
        for (let i = 0; i < 4; i += 1) {
          const cx = 32 + ((i * (span / 4) + chargeP * 210) % span);
          ctx.strokeStyle = `rgba(245, 217, 138, ${0.75 * fade})`;
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.moveTo(cx - 12, -16);
          ctx.lineTo(cx + 8, 0);
          ctx.lineTo(cx - 12, 16);
          ctx.stroke();
        }
        ctx.restore();
      } else if (strike.actorKey === 'treant') {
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

        ctx.strokeStyle = INK_PALETTE.sageMid;
        ctx.lineWidth = 3;
        for (let r = -1; r <= 1; r += 1) {
          const p0 = projectAlongAim(ox, oy + 8, aim.ux, aim.uy, aim.nx, aim.ny, 18, 0);
          const pm = projectAlongAim(
            ox,
            oy + 8,
            aim.ux,
            aim.uy,
            aim.nx,
            aim.ny,
            aim.distance * 0.5,
            r * 30 + Math.sin(p * 12 + r) * 8,
          );
          const p1 = projectAlongAim(
            ox,
            oy + 10,
            aim.ux,
            aim.uy,
            aim.nx,
            aim.ny,
            aim.distance * grow,
            r * 14 * grow,
          );
          ctx.beginPath();
          ctx.moveTo(p0.x, p0.y);
          ctx.quadraticCurveTo(pm.x, pm.y, p1.x, p1.y);
          ctx.stroke();
        }
      } else if (strike.actorKey === 'shanxiao') {
        const cx = cluster.x;
        const cy = cluster.y + 10;
        const warnP = clamp(p / 0.48, 0, 1);
        const fade = p > 0.8 ? clamp(1 - (p - 0.8) / 0.2, 0, 1) : 1;
        const maxR = 132;
        ctx.globalAlpha = fade;
        ctx.fillStyle = 'rgba(200, 64, 42, 0.14)';
        ctx.beginPath();
        ctx.ellipse(cx, cy, maxR, maxR * 0.48, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = INK_PALETTE.vermilionBright;
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.ellipse(cx, cy, maxR, maxR * 0.48, 0, 0, Math.PI * 2);
        ctx.stroke();

        ctx.fillStyle = 'rgba(228, 101, 74, 0.22)';
        ctx.beginPath();
        ctx.ellipse(cx, cy, maxR * warnP, maxR * 0.48 * warnP, 0, 0, Math.PI * 2);
        ctx.fill();

        if (p >= 0.46) {
          const crackAlpha = clamp(1 - (p - 0.46) / 0.54, 0, 1);
          ctx.strokeStyle = `rgba(228, 101, 74, ${crackAlpha * 0.9})`;
          ctx.lineWidth = 3;
          for (let i = 0; i < 8; i += 1) {
            const ang = (i / 8) * Math.PI * 2 + 0.2;
            const len = maxR * (0.65 + (i % 2) * 0.28);
            ctx.beginPath();
            ctx.moveTo(cx, cy);
            ctx.lineTo(cx + Math.cos(ang) * len * 0.55, cy + Math.sin(ang) * len * 0.24);
            ctx.lineTo(cx + Math.cos(ang + 0.12) * len, cy + Math.sin(ang + 0.12) * len * 0.45);
            ctx.stroke();
          }
        }
      } else if (strike.actorKey === 'boss_magistrate') {
        const cx = cluster.x;
        const cy = cluster.y + 8;
        const sealP = clamp(p / 0.56, 0, 1);
        const fade = p > 0.85 ? clamp(1 - (p - 0.85) / 0.15, 0, 1) : 1;
        ctx.save();
        ctx.translate(cx, cy);
        ctx.scale(1, 0.52);
        ctx.rotate(p * 2.2);
        ctx.globalAlpha = fade;
        const r = 98 * easeOutCubic(clamp(sealP * 1.3, 0, 1));
        ctx.fillStyle = 'rgba(124, 30, 16, 0.24)';
        ctx.beginPath();
        ctx.arc(0, 0, r, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = INK_PALETTE.vermilionBright;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.arc(0, 0, r, 0, Math.PI * 2);
        ctx.stroke();
        ctx.strokeStyle = 'rgba(245, 217, 138, 0.6)';
        ctx.lineWidth = 1.6;
        ctx.setLineDash([10, 6]);
        ctx.beginPath();
        ctx.arc(0, 0, r * 0.76, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.restore();

        ctx.save();
        ctx.translate(cx, cy);
        ctx.scale(1, 0.54);
        ctx.globalAlpha = fade;
        ctx.fillStyle = 'rgba(245, 217, 138, 0.35)';
        ctx.font = '700 46px "Noto Serif SC", serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('敕', 0, 0);
        ctx.fillStyle = `rgba(228, 101, 74, ${0.95 * fade})`;
        ctx.font = '700 42px "Noto Serif SC", serif';
        ctx.fillText('敕', 0, 0);
        ctx.restore();
      } else if (strike.actorKey === 'wisp_caster') {
        const fade = clamp(1 - Math.max(0, p - 0.55) / 0.45, 0, 1);
        const r = 34 + easeOutCubic(clamp(p / 0.4, 0, 1)) * 42;
        ctx.save();
        ctx.strokeStyle = `rgba(136, 226, 202, ${0.72 * fade})`;
        ctx.lineWidth = 2.4;
        ctx.beginPath();
        ctx.ellipse(ox + aim.ux * 10, oy + 10, r, r * 0.45, 0, 0, Math.PI * 2);
        ctx.stroke();
        ctx.fillStyle = `rgba(27, 66, 68, ${0.32 * fade})`;
        ctx.fill();
        ctx.restore();
      } else if (strike.actorKey === 'elite_ghost') {
        const fade = clamp(1 - Math.max(0, p - 0.46) / 0.54, 0, 1);
        const r = 46 + easeOutCubic(p) * 92;
        ctx.save();
        ctx.fillStyle = `rgba(124, 30, 16, ${0.22 * fade})`;
        ctx.beginPath();
        ctx.ellipse(cluster.x, cluster.y + 8, r, r * 0.48, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = `rgba(228, 101, 74, ${0.78 * fade})`;
        ctx.lineWidth = 2.5;
        ctx.stroke();
        ctx.restore();
      } else if (strike.actorKey === 'elite_jiangshi') {
        const cx = cluster.x;
        const cy = cluster.y + 6;
        const fade = clamp(1 - Math.max(0, p - 0.52) / 0.48, 0, 1);
        const r = 36 + easeOutCubic(clamp(p / 0.5, 0, 1)) * 86;
        ctx.save();
        ctx.translate(cx, cy);
        ctx.scale(1, 0.52);
        ctx.rotate(p * 1.8);
        ctx.fillStyle = `rgba(124, 30, 16, ${0.24 * fade})`;
        ctx.beginPath();
        ctx.arc(0, 0, r, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = `rgba(228, 101, 74, ${0.88 * fade})`;
        ctx.lineWidth = 3;
        ctx.stroke();
        ctx.strokeStyle = `rgba(245, 217, 138, ${0.72 * fade})`;
        ctx.setLineDash([8, 6]);
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(0, 0, r * 0.72, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.restore();
      } else if (strike.actorKey === 'punisher') {
        const fade = clamp(1 - Math.max(0, p - 0.5) / 0.5, 0, 1);
        strike.targets.forEach((tg) => {
          const r = 24 + easeOutCubic(clamp((p - 0.16) / 0.45, 0, 1)) * 18;
          ctx.save();
          ctx.strokeStyle = `rgba(228, 101, 74, ${0.76 * fade})`;
          ctx.lineWidth = 2.4;
          ctx.beginPath();
          ctx.ellipse(tg.x, tg.y + 8, r, r * 0.45, 0, 0, Math.PI * 2);
          ctx.stroke();
          ctx.restore();
        });
      } else if (strike.actorKey === 'white_stranger') {
        const fade = clamp(1 - Math.max(0, p - 0.44) / 0.56, 0, 1);
        const r = 42 + easeOutCubic(p) * 110;
        ctx.save();
        ctx.fillStyle = `rgba(138, 154, 148, ${0.14 * fade})`;
        ctx.beginPath();
        ctx.ellipse(ox + aim.ux * 16, oy + 10, r, r * 0.46, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = `rgba(200, 247, 232, ${0.76 * fade})`;
        ctx.lineWidth = 2.4;
        ctx.stroke();
        ctx.restore();
      }
      ctx.restore();
    };

    const drawAttackVfxFront = (strike: ActiveStrike) => {
      const p = clamp(strike.elapsed / strike.duration, 0, 1);
      const { originX: ox, originY: oy, targetX: tx, targetY: ty } = strike;
      const aim = computeAimFrame(ox, oy, tx, ty);
      const weaponOrigin = computeDirectionalWeaponOrigin(strike.actorKey, ox, oy, aim.ux, aim.uy);
      const cluster = getStrikeClusterCenter(strike);
      const targets = strike.targets.length > 0 ? strike.targets : [{ x: tx, y: ty }];

      ctx.save();
      if (strike.actorKey === 'player_mortal') {
        const muzzleX = weaponOrigin.x;
        const muzzleY = weaponOrigin.y;
        const hitX = tx - aim.ux * 6;
        const hitY = ty - 28 - aim.uy * 4;
        const shotAim = computeAimFrame(muzzleX, muzzleY, hitX, hitY);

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
          ctx.arc(muzzleX, muzzleY, rRing * 1.15, shotAim.angle - 0.78, shotAim.angle + 0.78);
          ctx.stroke();
        }

        const flightP = clamp((p - 0.08) / 0.47, 0, 1);
        if (p >= 0.08 && flightP < 1) {
          const t = easeOutQuad(flightP);
          const sway = Math.sin(flightP * Math.PI * 2.0) * 3.5;
          const fx = lerp(muzzleX, hitX, t) + shotAim.nx * sway;
          const fy = lerp(muzzleY, hitY, t) + shotAim.ny * sway;
          const tailLen = clamp(shotAim.distance * 0.45, 56, 96);

          ctx.lineCap = 'round';
          ctx.strokeStyle = 'rgba(185, 127, 34, 0.58)';
          ctx.lineWidth = 17;
          ctx.beginPath();
          for (let s = 0; s <= 8; s += 1) {
            const frac = s / 8;
            const pt = projectAlongAim(
              fx,
              fy,
              shotAim.ux,
              shotAim.uy,
              shotAim.nx,
              shotAim.ny,
              -frac * tailLen,
              Math.sin(p * 34 - frac * 6.5) * frac * 7.5,
            );
            if (s === 0) ctx.moveTo(pt.x, pt.y);
            else ctx.lineTo(pt.x, pt.y);
          }
          ctx.stroke();

          ctx.strokeStyle = 'rgba(245, 217, 138, 0.9)';
          ctx.lineWidth = 8.5;
          ctx.beginPath();
          for (let s = 0; s <= 8; s += 1) {
            const frac = s / 8;
            const pt = projectAlongAim(
              fx,
              fy,
              shotAim.ux,
              shotAim.uy,
              shotAim.nx,
              shotAim.ny,
              -frac * (tailLen * 0.78),
              Math.sin(p * 34 - frac * 6.5) * frac * 5.0,
            );
            if (s === 0) ctx.moveTo(pt.x, pt.y);
            else ctx.lineTo(pt.x, pt.y);
          }
          ctx.stroke();

          for (let k = 1; k <= 4; k += 1) {
            const sp = projectAlongAim(
              fx,
              fy,
              shotAim.ux,
              shotAim.uy,
              shotAim.nx,
              shotAim.ny,
              -20 - k * 18,
              Math.sin(p * 26 + k * 2.3) * (6 + k * 3.5),
            );
            ctx.fillStyle = k % 2 === 0 ? INK_PALETTE.boneBright : INK_PALETTE.amberBright;
            ctx.beginPath();
            ctx.arc(sp.x, sp.y, Math.max(1.8, 4.2 - k * 0.6), 0, Math.PI * 2);
            ctx.fill();
          }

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

          ctx.save();
          ctx.translate(fx, fy);
          ctx.rotate(shotAim.angle);
          [-1, 0, 1].forEach((side) => {
            ctx.fillStyle = 'rgba(232, 179, 74, 0.8)';
            ctx.beginPath();
            ctx.moveTo(10, side * 4);
            ctx.lineTo(-2, side * 14);
            ctx.lineTo(-28, side * 10 + Math.sin(p * 40 + side) * 3);
            ctx.lineTo(-8, 0);
            ctx.closePath();
            ctx.fill();
          });
          ctx.fillStyle = INK_PALETTE.amberBright;
          ctx.beginPath();
          ctx.arc(0, 0, 13 * pulse, 0, Math.PI * 2);
          ctx.fill();
          ctx.fillStyle = INK_PALETTE.boneBright;
          ctx.beginPath();
          ctx.arc(2.5, 0, 7.2, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }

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

          ctx.strokeStyle = `rgba(245, 217, 138, ${0.95 * detFade})`;
          ctx.lineWidth = 4.2 * detFade + 1;
          ctx.beginPath();
          ctx.arc(hitX, hitY, r, 0, Math.PI * 2);
          ctx.stroke();

          ctx.strokeStyle = `rgba(250, 246, 234, ${0.78 * detFade})`;
          ctx.lineWidth = 2.2 * detFade + 0.6;
          ctx.beginPath();
          ctx.arc(hitX, hitY, r * 0.62, 0, Math.PI * 2);
          ctx.stroke();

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
        // 360° directional hilt-anchored linear thrust lance (vector parity with PixelFX & Godot)
        const phases = computeShengVfxPhases(p);
        const sx = weaponOrigin.x;
        const sy = weaponOrigin.y;
        const thrustAim = computeAimFrame(sx, sy, tx, ty - 34);
        let maxProj = thrustAim.distance;
        for (const tg of targets) {
          const proj = (tg.x - sx) * thrustAim.ux + (tg.y - 34 - sy) * thrustAim.uy;
          if (proj > maxProj) maxProj = proj;
        }
        const totalReach = clamp(maxProj + 44, 150, 468);

        if (phases.hiltAlpha > 0.02) {
          const gp = clamp(p / 0.22, 0, 1);
          const ga = phases.hiltAlpha;
          ctx.strokeStyle = `rgba(250, 246, 234, ${0.88 * ga})`;
          ctx.lineWidth = 2.4;
          ctx.beginPath();
          ctx.arc(sx, sy, lerp(28, 6, gp), 0, Math.PI * 2);
          ctx.stroke();
        }

        if (phases.thrustAlpha > 0.02) {
          const fade = phases.thrustAlpha;
          const reach = totalReach * phases.thrustReachFrac;
          const startOff = reach * phases.tailDetachFrac;

          ctx.save();
          ctx.translate(sx, sy);
          ctx.rotate(thrustAim.angle);

          ctx.fillStyle = `rgba(14, 20, 24, ${0.9 * fade})`;
          ctx.beginPath();
          ctx.moveTo(startOff, -16 * fade);
          ctx.lineTo(reach + 22, 0);
          ctx.lineTo(startOff, 16 * fade);
          ctx.closePath();
          ctx.fill();

          ctx.fillStyle = `rgba(250, 246, 234, ${0.96 * fade})`;
          ctx.beginPath();
          ctx.moveTo(startOff + 4, -6.8 * fade);
          ctx.lineTo(reach + 16, 0);
          ctx.lineTo(startOff + 4, 6.8 * fade);
          ctx.closePath();
          ctx.fill();

          if (phases.collarAlpha > 0.02) {
            ctx.fillStyle = `rgba(250, 246, 234, ${0.88 * phases.collarAlpha})`;
            ctx.beginPath();
            ctx.arc(4, 0, 9 * phases.collarAlpha + 2, 0, Math.PI * 2);
            ctx.fill();
          }

          // Perpendicular sonic thrust rings
          [0.26, 0.58, 0.84].forEach((ratio) => {
            if (phases.thrustReachFrac < ratio * 0.75) return;
            ctx.strokeStyle = `rgba(250, 246, 234, ${0.9 * fade})`;
            ctx.lineWidth = 3 * fade + 1;
            ctx.beginPath();
            ctx.ellipse(reach * ratio, 0, 14, 34, 0, -1.05, 1.05);
            ctx.stroke();
          });

          // Diamond glint at sword tip
          ctx.translate(reach + 14, 0);
          ctx.fillStyle = `rgba(250, 246, 234, ${fade})`;
          ctx.beginPath();
          ctx.moveTo(0, -22);
          ctx.lineTo(6, -5);
          ctx.lineTo(34, 0);
          ctx.lineTo(6, 5);
          ctx.lineTo(0, 22);
          ctx.lineTo(-6, 5);
          ctx.lineTo(-22, 0);
          ctx.lineTo(-6, -5);
          ctx.closePath();
          ctx.fill();
          ctx.restore();

          // Triple pierce X-cuts locked onto actual targets
          targets.forEach((tg) => {
            const starSize = 15 * fade;
            ctx.strokeStyle = `rgba(250, 246, 234, ${0.92 * fade})`;
            ctx.lineWidth = 2.4;
            ctx.beginPath();
            ctx.moveTo(tg.x - starSize, tg.y - 34 - starSize * 0.75);
            ctx.lineTo(tg.x + starSize, tg.y - 34 + starSize * 0.75);
            ctx.moveTo(tg.x - starSize, tg.y - 34 + starSize * 0.75);
            ctx.lineTo(tg.x + starSize, tg.y - 34 - starSize * 0.75);
            ctx.stroke();
          });
        }
      } else if (strike.actorKey === 'player_dan') {
        const sweepP = easeOutCubic(clamp(p / 0.64, 0, 1));
        const fade = clamp(1 - Math.max(0, p - 0.38) / 0.62, 0, 1);
        const sign = strike.sweepSign;
        const startAng = aim.angle - 1.22 * sign;
        const endAng = lerp(aim.angle - 1.22 * sign, aim.angle + 1.34 * sign, sweepP);
        const rangeScale = clamp(aim.distance / 235, 0.62, 1.05);

        for (let layer = 0; layer < 2; layer += 1) {
          const rad = (layer === 0 ? 268 : 198) * rangeScale;
          ctx.strokeStyle =
            layer === 0
              ? `rgba(136, 226, 202, ${0.88 * fade})`
              : `rgba(70, 150, 138, ${0.72 * fade})`;
          ctx.lineWidth = layer === 0 ? 18 * fade + 4 : 11 * fade + 2;
          ctx.lineCap = 'round';
          ctx.beginPath();
          const steps = 28;
          for (let i = 0; i <= steps; i += 1) {
            const u = i / steps;
            const ang = lerp(startAng, endAng, u);
            const wave = Math.sin(u * Math.PI * 3.8 + layer * 1.6) * 18;
            const ramp = easeOutCubic(clamp(u / 0.2, 0, 1));
            const rx = lerp(weaponOrigin.x, ox + aim.ux * 10 + Math.cos(ang) * (rad + wave), ramp);
            const ry = lerp(weaponOrigin.y, oy - 20 + Math.sin(ang) * (rad * 0.76 + wave * 0.48), ramp);
            if (i === 0) ctx.moveTo(rx, ry);
            else ctx.lineTo(rx, ry);
          }
          ctx.stroke();
        }

        const waveP = easeOutCubic(clamp((p - 0.08) / 0.58, 0, 1));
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
        ctx.save();
        ctx.translate(cresCenter.x, cresCenter.y);
        ctx.rotate(aim.angle);
        ctx.strokeStyle = `rgba(136, 226, 202, ${0.85 * fade})`;
        ctx.lineWidth = 12 * fade + 3;
        ctx.beginPath();
        ctx.ellipse(0, 0, 122 * rangeScale, 104 * rangeScale, 0, -1.04, 1.04);
        ctx.stroke();
        ctx.strokeStyle = `rgba(250, 246, 234, ${0.95 * fade})`;
        ctx.lineWidth = 4.5 * fade + 1.5;
        ctx.beginPath();
        ctx.ellipse(4, 0, 124 * rangeScale, 106 * rangeScale, 0, -0.96, 0.96);
        ctx.stroke();
        ctx.restore();

        if (p >= 0.22) {
          targets.forEach((ct, idx) => {
            const cp = clamp((p - (0.22 + idx * 0.05)) / 0.48, 0, 1);
            if (cp <= 0 || cp >= 1) return;
            const ca = clamp(1 - cp * 0.88, 0, 1);
            const sz = lerp(24, 50, easeOutCubic(cp));
            ctx.strokeStyle = `rgba(200, 247, 232, ${ca})`;
            ctx.lineWidth = 4 * ca + 1;
            ctx.beginPath();
            ctx.moveTo(ct.x - sz * 0.7, ct.y - 26 - sz * 0.55);
            ctx.lineTo(ct.x + sz * 0.7, ct.y - 26 + sz * 0.55);
            ctx.moveTo(ct.x - sz * 0.7, ct.y - 26 + sz * 0.55);
            ctx.lineTo(ct.x + sz * 0.7, ct.y - 26 - sz * 0.55);
            ctx.stroke();
          });
        }
      } else if (strike.actorKey === 'wolf') {
        const biteP = clamp((p - 0.14) / 0.24, 0, 1);
        const biteFade = clamp(1 - Math.max(0, p - 0.34) / 0.26, 0, 1);
        if (biteP > 0 && biteFade > 0) {
          const gap = lerp(34, 4, easeOutCubic(biteP));
          [-1, 1].forEach((dirY) => {
            ctx.fillStyle = `rgba(250, 246, 234, ${0.92 * biteFade})`;
            ctx.strokeStyle = `rgba(14, 20, 24, ${0.9 * biteFade})`;
            ctx.lineWidth = 2;
            for (let tIdx = -1; tIdx <= 1; tIdx += 1) {
              const bx = tx + tIdx * 16;
              const by = ty - 28 + dirY * (gap + Math.abs(tIdx) * 3);
              const tipY = by - dirY * (tIdx === 0 ? 18 : 13);
              ctx.beginPath();
              ctx.moveTo(bx - 5, by);
              ctx.lineTo(bx, tipY);
              ctx.lineTo(bx + 5, by);
              ctx.closePath();
              ctx.fill();
              ctx.stroke();
            }
          });
        }
        const slashP = clamp((p - 0.2) / 0.42, 0, 1);
        const fade = clamp(1 - Math.max(0, p - 0.36) / 0.64, 0, 1);
        if (slashP > 0 && fade > 0) {
          ctx.save();
          ctx.translate(tx, ty - 26);
          ctx.rotate(aim.angle);
          [-22, 0, 22].forEach((offsetY, idx) => {
            const lp = clamp((slashP - idx * 0.08) / 0.75, 0, 1);
            if (lp <= 0) return;
            ctx.strokeStyle = `rgba(14, 20, 24, ${0.9 * fade})`;
            ctx.lineWidth = 10;
            ctx.lineCap = 'round';
            ctx.beginPath();
            ctx.arc(-80, offsetY + 40, 138, -0.75, lerp(-0.75, 0.35, easeOutCubic(lp)));
            ctx.stroke();
            ctx.strokeStyle = `rgba(237, 230, 214, ${0.95 * fade})`;
            ctx.lineWidth = 4.5;
            ctx.stroke();
          });
          ctx.restore();
        }
      } else if (strike.actorKey === 'boar') {
        if (p >= 0.42) {
          const rushP = clamp((p - 0.42) / 0.26, 0, 1);
          const fade = clamp(1 - Math.max(0, p - 0.64) / 0.36, 0, 1);
          const prowDist = lerp(42, Math.max(54, aim.distance - 14), easeOutCubic(rushP));
          const prow = projectAlongAim(ox, oy - 14, aim.ux, aim.uy, aim.nx, aim.ny, prowDist, 0);
          ctx.save();
          ctx.translate(prow.x, prow.y);
          ctx.rotate(aim.angle);
          ctx.strokeStyle = `rgba(237, 230, 214, ${0.92 * fade})`;
          ctx.lineWidth = 6;
          ctx.beginPath();
          ctx.moveTo(-72, -40);
          ctx.lineTo(18, 0);
          ctx.lineTo(-72, 40);
          ctx.stroke();
          ctx.strokeStyle = `rgba(232, 179, 74, ${0.75 * fade})`;
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.moveTo(-98, -26);
          ctx.lineTo(-18, 0);
          ctx.lineTo(-98, 26);
          ctx.stroke();
          ctx.restore();
        }
      } else if (strike.actorKey === 'treant') {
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
        if (p >= 0.46) {
          const burstP = easeOutCubic(clamp((p - 0.46) / 0.48, 0, 1));
          const fade = clamp(1 - burstP, 0, 1);
          const rx = lerp(42, 180, burstP);
          ctx.strokeStyle = `rgba(228, 101, 74, ${0.95 * fade})`;
          ctx.lineWidth = 8 * fade + 2;
          ctx.beginPath();
          ctx.ellipse(cluster.x, cluster.y + 10, rx, rx * 0.48, 0, 0, Math.PI * 2);
          ctx.stroke();
          ctx.strokeStyle = `rgba(250, 246, 234, ${0.8 * fade})`;
          ctx.lineWidth = 3 * fade + 1;
          ctx.beginPath();
          ctx.ellipse(cluster.x, cluster.y + 10, rx * 0.72, rx * 0.34, 0, 0, Math.PI * 2);
          ctx.stroke();
        }
      } else if (strike.actorKey === 'ghost') {
        const wailAim = computeAimFrame(weaponOrigin.x, weaponOrigin.y, tx, ty - 26);
        const rippleP = easeOutCubic(clamp(p / 0.42, 0, 1));
        const rippleFade = clamp(1 - p / 0.45, 0, 1);
        if (rippleFade > 0) {
          ctx.save();
          ctx.translate(weaponOrigin.x, weaponOrigin.y);
          ctx.rotate(wailAim.angle);
          ctx.strokeStyle = `rgba(147, 168, 148, ${0.75 * rippleFade})`;
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.arc(0, 0, 24 + rippleP * 68, -1.25, 1.25);
          ctx.stroke();
          ctx.restore();
        }
        const orbP = clamp((p - 0.1) / 0.52, 0, 1);
        if (orbP > 0 && orbP < 1) {
          const cur = projectAlongAim(
            weaponOrigin.x,
            weaponOrigin.y,
            wailAim.ux,
            wailAim.uy,
            wailAim.nx,
            wailAim.ny,
            easeOutQuad(orbP) * wailAim.distance,
            Math.sin(orbP * Math.PI * 2.5) * 26,
          );
          ctx.strokeStyle = 'rgba(147, 168, 148, 0.55)';
          ctx.lineWidth = 8;
          ctx.lineCap = 'round';
          ctx.beginPath();
          for (let s = 0; s <= 7; s += 1) {
            const tt = clamp(orbP - s * 0.035, 0, 1);
            const pt = projectAlongAim(
              weaponOrigin.x,
              weaponOrigin.y,
              wailAim.ux,
              wailAim.uy,
              wailAim.nx,
              wailAim.ny,
              easeOutQuad(tt) * wailAim.distance,
              Math.sin(tt * Math.PI * 2.5) * 26,
            );
            if (s === 0) ctx.moveTo(pt.x, pt.y);
            else ctx.lineTo(pt.x, pt.y);
          }
          ctx.stroke();
          const g = ctx.createRadialGradient(cur.x, cur.y, 2, cur.x, cur.y, 22);
          g.addColorStop(0, INK_PALETTE.boneBright);
          g.addColorStop(0.45, INK_PALETTE.sageLight);
          g.addColorStop(1, 'rgba(147, 168, 148, 0)');
          ctx.fillStyle = g;
          ctx.beginPath();
          ctx.arc(cur.x, cur.y, 22, 0, Math.PI * 2);
          ctx.fill();
        }
      } else if (strike.actorKey === 'jiangshi') {
        const hopFade = clamp(1 - p / 0.55, 0, 1);
        if (hopFade > 0) {
          ctx.strokeStyle = `rgba(185, 176, 154, ${0.58 * hopFade})`;
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.ellipse(ox + aim.ux * 20, oy + 14 + aim.uy * 12, 24 + p * 60, 11 + p * 24, 0, 0, Math.PI * 2);
          ctx.stroke();
        }
        const talP = clamp((p - 0.06) / 0.65, 0, 1);
        const talFade = clamp(1 - Math.max(0, p - 0.52) / 0.48, 0, 1);
        if (talP > 0 && talFade > 0) {
          const e = easeOutQuad(talP);
          const talX = lerp(ox + aim.ux * 22, tx - aim.ux * 34, e);
          const talY = lerp(oy - 74, ty - 74, e) - Math.sin(talP * Math.PI) * 34;
          ctx.save();
          ctx.translate(talX, talY);
          ctx.rotate(-0.4 + talP * 3.8);
          ctx.globalAlpha = talFade;
          ctx.fillStyle = '#E8B34A';
          ctx.strokeStyle = '#141B20';
          ctx.lineWidth = 1.6;
          ctx.fillRect(-7, -14, 14, 28);
          ctx.strokeRect(-7, -14, 14, 28);
          ctx.restore();
        }
        const clawP = clamp((p - 0.2) / 0.42, 0, 1);
        const fade = clamp(1 - Math.max(0, p - 0.38) / 0.62, 0, 1);
        if (clawP > 0 && fade > 0) {
          [-16, 16].forEach((lat) => {
            const base = projectAlongAim(tx, ty, aim.ux, aim.uy, aim.nx, aim.ny, -14, lat);
            ctx.strokeStyle = `rgba(14, 20, 24, ${0.92 * fade})`;
            ctx.lineWidth = 10;
            ctx.lineCap = 'round';
            ctx.beginPath();
            ctx.moveTo(base.x, base.y - 74);
            ctx.quadraticCurveTo(base.x + aim.ux * 24, base.y - 36, base.x + aim.ux * 14, lerp(base.y - 74, base.y + 8, easeOutCubic(clawP)));
            ctx.stroke();
            ctx.strokeStyle = `rgba(147, 168, 148, ${0.92 * fade})`;
            ctx.lineWidth = 4;
            ctx.stroke();
          });
        }
      } else if (strike.actorKey === 'boss_magistrate') {
        const cx = cluster.x;
        const cy = cluster.y;
        const brushP = easeOutCubic(clamp(p / 0.42, 0, 1));
        const brushFade = clamp(1 - Math.max(0, p - 0.32) / 0.52, 0, 1);
        if (brushFade > 0) {
          const aStart = aim.angle - 1.25;
          const aEnd = lerp(aStart, aim.angle + 1.25, brushP);
          ctx.strokeStyle = `rgba(14, 20, 24, ${0.92 * brushFade})`;
          ctx.lineWidth = 20;
          ctx.lineCap = 'round';
          ctx.beginPath();
          ctx.arc(ox + aim.ux * 10, oy - 22, 156, aStart, aEnd);
          ctx.stroke();
          ctx.strokeStyle = `rgba(200, 64, 42, ${0.95 * brushFade})`;
          ctx.lineWidth = 9;
          ctx.stroke();
        }
        const fanP = clamp((p - 0.16) / 0.54, 0, 1);
        if (fanP > 0 && fanP < 1) {
          const fanDist = clamp(aim.distance + 80, 180, 360) * easeOutQuad(fanP);
          for (let i = -2; i <= 2; i += 1) {
            const ang = aim.angle + i * 0.24;
            const px = weaponOrigin.x + Math.cos(ang) * fanDist;
            const py = weaponOrigin.y + Math.sin(ang) * fanDist * 0.86;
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
        if (p >= 0.52) {
          const detP = easeOutCubic(clamp((p - 0.52) / 0.44, 0, 1));
          const detFade = clamp(1 - detP, 0, 1);
          const pillarH = lerp(220, 35, detP);
          [-26, 26].forEach((sideDx) => {
            ctx.fillStyle = `rgba(228, 101, 74, ${0.46 * detFade})`;
            ctx.fillRect(cx + sideDx - 7, cy - pillarH, 14, pillarH + 6);
            ctx.fillStyle = `rgba(245, 217, 138, ${0.72 * detFade})`;
            ctx.fillRect(cx + sideDx - 2, cy - pillarH, 4, pillarH + 6);
          });
          ctx.strokeStyle = `rgba(228, 101, 74, ${0.95 * detFade})`;
          ctx.lineWidth = 6 * detFade + 2;
          ctx.beginPath();
          ctx.ellipse(cx, cy + 8, 94 + detP * 88, (94 + detP * 88) * 0.5, 0, 0, Math.PI * 2);
          ctx.stroke();
        }
      } else if (strike.actorKey === 'wisp_caster') {
        const castX = weaponOrigin.x;
        const castY = weaponOrigin.y;
        const arcSigns = [0, -1, 1];
        if (p < 0.3) {
          const cp = clamp(p / 0.3, 0, 1);
          const rr = lerp(34, 8, easeOutCubic(cp));
          ctx.strokeStyle = `rgba(136, 226, 202, ${0.92 * Math.sin(cp * Math.PI)})`;
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.arc(castX, castY, rr, 0, Math.PI * 2);
          ctx.stroke();
        }
        const flyP = clamp((p - 0.14) / 0.42, 0, 1);
        targets.forEach((tg, idx) => {
          const dstX = tg.x;
          const dstY = tg.y - 26;
          const arcLat = (arcSigns[idx] ?? 0) * 42;
          const lp = clamp((flyP - idx * 0.06) / 0.88, 0, 1);
          if (lp > 0 && lp < 1) {
            const u = easeOutQuad(lp);
            const px = lerp(castX, dstX, u) + aim.nx * Math.sin(u * Math.PI) * arcLat * 0.55;
            const py = lerp(castY, dstY, u) + aim.ny * Math.sin(u * Math.PI) * arcLat * 0.55;
            const prevU = clamp(u - 0.24, 0, 1);
            const prevX = lerp(castX, dstX, prevU) + aim.nx * Math.sin(prevU * Math.PI) * arcLat * 0.55;
            const prevY = lerp(castY, dstY, prevU) + aim.ny * Math.sin(prevU * Math.PI) * arcLat * 0.55;
            const grad = ctx.createLinearGradient(prevX, prevY, px, py);
            grad.addColorStop(0, 'rgba(27, 66, 68, 0)');
            grad.addColorStop(0.65, 'rgba(136, 226, 202, 0.82)');
            grad.addColorStop(1, 'rgba(250, 246, 234, 0.98)');
            ctx.strokeStyle = grad;
            ctx.lineWidth = 9;
            ctx.lineCap = 'round';
            ctx.beginPath();
            ctx.moveTo(prevX, prevY);
            ctx.lineTo(px, py);
            ctx.stroke();

            ctx.fillStyle = 'rgba(136, 226, 202, 0.45)';
            ctx.beginPath();
            ctx.arc(px, py, 16, 0, Math.PI * 2);
            ctx.fill();
            ctx.fillStyle = INK_PALETTE.boneBright;
            ctx.beginPath();
            ctx.arc(px, py, 7, 0, Math.PI * 2);
            ctx.fill();
          }
          if (p >= 0.46 + idx * 0.05) {
            const dp = clamp((p - (0.46 + idx * 0.05)) / 0.44, 0, 1);
            const df = clamp(1 - dp, 0, 1);
            const rr = 14 + easeOutCubic(dp) * 44;
            ctx.strokeStyle = `rgba(200, 247, 232, ${0.95 * df})`;
            ctx.lineWidth = 4 * df + 1.5;
            ctx.beginPath();
            ctx.arc(dstX, dstY, rr, 0, Math.PI * 2);
            ctx.stroke();
          }
        });
      } else if (strike.actorKey === 'elite_ghost') {
        const wailP = easeOutCubic(clamp(p / 0.52, 0, 1));
        const fade = clamp(1 - Math.max(0, p - 0.42) / 0.58, 0, 1);
        const emitPt = projectAlongAim(ox, oy - 26, aim.ux, aim.uy, aim.nx, aim.ny, lerp(28, Math.max(34, aim.distance - 36), clamp(p / 0.34, 0, 1)), 0);
        for (let ring = 0; ring < 3; ring += 1) {
          const rp = clamp((wailP - ring * 0.12) / 0.76, 0, 1);
          if (rp <= 0.01) continue;
          const rf = (1 - rp) * fade;
          const rc = projectAlongAim(emitPt.x, emitPt.y, aim.ux, aim.uy, aim.nx, aim.ny, rp * 50, 0);
          ctx.save();
          ctx.translate(rc.x, rc.y);
          ctx.rotate(aim.angle);
          ctx.strokeStyle = `rgba(14, 20, 24, ${0.9 * rf})`;
          ctx.lineWidth = 10 * rf + 2;
          ctx.beginPath();
          ctx.ellipse(0, 0, 20 + rp * 108, 34 + rp * 92, 0, -1.1, 1.1);
          ctx.stroke();
          ctx.strokeStyle = `rgba(228, 101, 74, ${0.96 * rf})`;
          ctx.lineWidth = 4.5 * rf + 1.5;
          ctx.stroke();
          ctx.restore();
        }
        if (p >= 0.28) {
          const cp = clamp((p - 0.28) / 0.52, 0, 1);
          const cf = Math.sin(cp * Math.PI);
          const len = lerp(24, 52, easeOutCubic(cp));
          targets.forEach((tg) => {
            for (const dir of [-1, 1]) {
              ctx.strokeStyle = `rgba(14, 20, 24, ${0.94 * cf})`;
              ctx.lineWidth = 9 * cf + 2;
              ctx.lineCap = 'round';
              ctx.beginPath();
              ctx.moveTo(tg.x - len, tg.y - 26 - dir * len * 0.78);
              ctx.lineTo(tg.x + len, tg.y - 26 + dir * len * 0.78);
              ctx.stroke();
              ctx.strokeStyle = `rgba(228, 101, 74, ${0.98 * cf})`;
              ctx.lineWidth = 4 * cf + 1;
              ctx.stroke();
            }
          });
        }
      } else if (strike.actorKey === 'elite_jiangshi') {
        const cx = cluster.x;
        const cy = cluster.y - 16;
        if (p < 0.42) {
          const tp = clamp(p / 0.42, 0, 1);
          const e = easeOutQuad(tp);
          for (let k = -1; k <= 1; k += 1) {
            const ang = tp * 6 + k * 0.9;
            const sx = lerp(ox + aim.ux * 20, cx - aim.ux * 22, e) + Math.cos(ang) * 26;
            const sy = lerp(oy - 56, cy - 36, e) - Math.sin(tp * Math.PI) * 34 + k * 14;
            ctx.save();
            ctx.translate(sx, sy);
            ctx.rotate(ang);
            ctx.fillStyle = INK_PALETTE.vermilion;
            ctx.fillRect(-7, -11, 14, 22);
            ctx.strokeStyle = INK_PALETTE.amberBright;
            ctx.lineWidth = 1.6;
            ctx.strokeRect(-7, -11, 14, 22);
            ctx.restore();
          }
        }
        const slamP = clamp((p - 0.34) / 0.56, 0, 1);
        if (slamP > 0) {
          const sf = clamp(1 - slamP, 0, 1);
          const r = 24 + easeOutCubic(slamP) * 120;
          ctx.strokeStyle = `rgba(228, 101, 74, ${0.96 * sf})`;
          ctx.lineWidth = 6.5 * sf + 2;
          ctx.beginPath();
          ctx.ellipse(cx, cluster.y + 6, r, r * 0.52, 0, 0, Math.PI * 2);
          ctx.stroke();
          [-24, 24].forEach((side) => {
            ctx.strokeStyle = `rgba(14, 20, 24, ${0.95 * sf})`;
            ctx.lineWidth = 14 * sf + 3;
            ctx.lineCap = 'round';
            ctx.beginPath();
            ctx.moveTo(cx + side, cy - 84);
            ctx.lineTo(cx + side * 1.15, cluster.y + 10);
            ctx.stroke();
            ctx.strokeStyle = `rgba(228, 101, 74, ${0.98 * sf})`;
            ctx.lineWidth = 6 * sf + 1.5;
            ctx.stroke();
            ctx.strokeStyle = `rgba(250, 246, 234, ${0.95 * sf})`;
            ctx.lineWidth = 2.4 * sf + 0.8;
            ctx.stroke();
          });
        }
      } else if (strike.actorKey === 'punisher') {
        const shootP = easeOutCubic(clamp(p / 0.36, 0, 1));
        const fade = clamp(1 - Math.max(0, p - 0.44) / 0.56, 0, 1);
        const sx = weaponOrigin.x;
        const sy = weaponOrigin.y;
        const chainAim = computeAimFrame(sx, sy, tx, ty - 26);
        let maxProj = chainAim.distance;
        for (const tg of targets) {
          const proj = (tg.x - sx) * chainAim.ux + (tg.y - 26 - sy) * chainAim.uy;
          if (proj > maxProj) maxProj = proj;
        }
        const reach = clamp(maxProj + 28, 145, 456) * shootP;
        ctx.save();
        ctx.lineCap = 'round';
        ctx.beginPath();
        for (let i = 0; i <= 20; i += 1) {
          const u = i / 20;
          const pt = projectAlongAim(
            sx,
            sy,
            chainAim.ux,
            chainAim.uy,
            chainAim.nx,
            chainAim.ny,
            reach * u,
            Math.sin(u * Math.PI * 4 - p * 18) * 11 * (1 - shootP * 0.65),
          );
          if (i === 0) ctx.moveTo(pt.x, pt.y);
          else ctx.lineTo(pt.x, pt.y);
        }
        ctx.strokeStyle = `rgba(14, 20, 24, ${0.96 * fade})`;
        ctx.lineWidth = 11 * fade + 3;
        ctx.stroke();
        ctx.strokeStyle = `rgba(138, 154, 148, ${0.94 * fade})`;
        ctx.lineWidth = 5.5 * fade + 1.5;
        ctx.stroke();

        for (let i = 2; i <= 20; i += 2) {
          const u = i / 20;
          const pt = projectAlongAim(
            sx,
            sy,
            chainAim.ux,
            chainAim.uy,
            chainAim.nx,
            chainAim.ny,
            reach * u,
            Math.sin(u * Math.PI * 4 - p * 18) * 11 * (1 - shootP * 0.65),
          );
          ctx.strokeStyle = i % 4 === 0 ? `rgba(228, 101, 74, ${0.96 * fade})` : `rgba(250, 246, 234, ${0.92 * fade})`;
          ctx.lineWidth = 2.6;
          ctx.beginPath();
          ctx.ellipse(pt.x, pt.y, 7.5, 4.5, chainAim.angle, 0, Math.PI * 2);
          ctx.stroke();
        }
        if (p >= 0.24) {
          targets.forEach((tg, idx) => {
            const cp = clamp((p - 0.24 - idx * 0.06) / 0.54, 0, 1);
            if (cp <= 0 || cp >= 1) return;
            const ca = Math.sin(cp * Math.PI);
            const rr = lerp(38, 16, easeOutCubic(cp));
            ctx.strokeStyle = `rgba(228, 101, 74, ${0.96 * ca})`;
            ctx.lineWidth = 4 * ca + 1.5;
            ctx.beginPath();
            ctx.ellipse(tg.x, tg.y - 26, rr, rr * 0.72, 0, 0, Math.PI * 2);
            ctx.stroke();
          });
        }
        ctx.restore();
      } else if (strike.actorKey === 'white_stranger') {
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
        ctx.save();
        ctx.translate(cresCenter.x, cresCenter.y);
        ctx.rotate(aim.angle);
        ctx.lineCap = 'round';
        ctx.strokeStyle = `rgba(28, 42, 48, ${0.88 * fade})`;
        ctx.lineWidth = 20 * fade + 3;
        ctx.beginPath();
        ctx.ellipse(0, 0, 128 * rangeScale, 104 * rangeScale, 0, -1.02, 1.02);
        ctx.stroke();
        ctx.strokeStyle = `rgba(200, 247, 232, ${0.95 * fade})`;
        ctx.lineWidth = 9 * fade + 2;
        ctx.beginPath();
        ctx.ellipse(2, 0, 128 * rangeScale, 104 * rangeScale, 0, -0.96, 0.96);
        ctx.stroke();
        ctx.strokeStyle = `rgba(250, 246, 234, ${0.96 * fade})`;
        ctx.lineWidth = 3.5 * fade + 1;
        ctx.beginPath();
        ctx.ellipse(-32, 0, 92 * rangeScale, 76 * rangeScale, 0, -0.8, 0.8);
        ctx.stroke();
        ctx.restore();

        for (let k = 0; k < 12; k += 1) {
          const u = (k + 0.5) / 12;
          const ang = aim.angle + lerp(-1.1, 1.1, u) + p * 0.55;
          const dist = (74 + arcP * (148 + (k % 3) * 36)) * rangeScale;
          const px = ox + aim.ux * 16 + Math.cos(ang) * dist;
          const py = oy - 22 + Math.sin(ang) * dist * 0.76 - p * 16;
          ctx.save();
          ctx.translate(px, py);
          ctx.rotate(ang + Math.PI * 0.5);
          ctx.fillStyle = k % 2 === 0 ? `rgba(250, 246, 234, ${0.92 * fade})` : `rgba(200, 247, 232, ${0.9 * fade})`;
          ctx.beginPath();
          ctx.ellipse(0, 0, 9, 4, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }
      }
      ctx.restore();
    };

    const tick = (now: number) => {
      const unclampedDt = (now - lastTs) / 1000;
      const rawDt = Math.min(0.05, Math.max(0, unclampedDt));
      lastTs = now;
      const sim = simRef.current;

      // Track live smoothed rAF FPS & derive dynamic adaptive speed / interpolation boost
      sim.smoothedFps = updateSmoothedFps(sim.smoothedFps, unclampedDt);
      const adaptiveState = computeAdaptiveSpeedState(sim.smoothedFps, 60);
      if (now - lastHudUpdateTs >= 320) {
        lastHudUpdateTs = now;
        setLiveAdaptiveHud(adaptiveState);
      }

      const effectiveTimeScale =
        timeScaleRef.current * (adaptiveFpsRef.current ? adaptiveState.speedMultiplier : 1);
      const effectiveInterpBoost = adaptiveFpsRef.current ? adaptiveState.interpBoost : 1;

      // Brief tactile hitstop freeze-frame on exact impact for punchy combat feel
      let dt = rawDt * effectiveTimeScale;
      if (sim.hitstopTimer > 0) {
        sim.hitstopTimer = Math.max(0, sim.hitstopTimer - rawDt);
        dt *= 0.12;
      }
      sim.simTime += dt;
      if (movingAttackRef.current) {
        sim.moveScrollX += 118 * dt;
      }
      sim.arenaFlash = Math.max(0, sim.arenaFlash - rawDt * 4.8);

      const curKey = selectedKeyRef.current;
      const curProf = ATTACK_PROFILES[curKey] ?? ATTACK_PROFILES.player_mortal;

      // Auto-combo scheduler (supports 8-direction auto-sweep when enabled)
      if (autoPlayRef.current && !sim.activeStrike) {
        sim.autoCooldown -= dt;
        if (sim.autoCooldown <= 0) {
          if (autoRotateDirsRef.current) {
            autoDirIdxRef.current = (autoDirIdxRef.current + 1) % DIRECTION_SPECS.length;
            const nextSpec = DIRECTION_SPECS[autoDirIdxRef.current];
            aimAngleRef.current = nextSpec.angle;
            aimDistanceRef.current = undefined;
            setAimAngle(nextSpec.angle);
            setAimDistance(undefined);
            triggerStrike(curKey, nextSpec.angle, null, true);
          } else {
            triggerStrike(curKey);
          }
        }
      }

      // Advance active strike & compare exact frame timestamps against Web Audio hardware lookahead
      if (sim.activeStrike) {
        const st = sim.activeStrike;
        st.elapsed += dt;

        // If playback speed (manual or adaptive) shifted significantly mid-strike, re-schedule queued audio
        if (Math.abs(st.scheduledTimeScale - effectiveTimeScale) > 0.025) {
          st.scheduledTimeScale = effectiveTimeScale;
          if (st.scheduledSfx.length > 0) {
            cancelScheduledSfx(st.scheduledSfx);
            st.scheduledSfx = [];
          }
          if (st.timeline.castTimestampSec !== null && st.elapsed < st.timeline.castTimestampSec) {
            st.castSfxTriggered = false;
          }
          if (st.elapsed < st.timeline.hitTimestampSec) {
            st.hitSfxTriggered = false;
          }
        }

        const sfxSchedule = getActorSfxSchedule(st.actorKey);
        const sfxRate = computeSfxPlaybackRate(effectiveTimeScale);
        const outputLatencySec = getAudioOutputLatencySec();
        const hitstopActive = sim.hitstopTimer > 0;

        if (!st.castSfxTriggered && sfxSchedule.cast && st.timeline.castTimestampSec !== null) {
          const castLook = computeScheduledAudioDelaySec(
            st.timeline.castTimestampSec,
            st.elapsed,
            effectiveTimeScale,
            outputLatencySec,
            DEFAULT_AUDIO_LOOKAHEAD_SEC,
            hitstopActive,
          );
          if (castLook.shouldSchedule) {
            st.castSfxTriggered = true;
            if (soundEnabledRef.current) {
              const handle = scheduleSfxPreview(
                sfxSchedule.cast.key,
                castLook.delaySec,
                sfxSchedule.cast.volume,
                sfxRate,
              );
              if (handle) st.scheduledSfx.push(handle);
            }
          }
        }

        if (!st.hitSfxTriggered) {
          const hitLook = computeScheduledAudioDelaySec(
            st.timeline.hitTimestampSec,
            st.elapsed,
            effectiveTimeScale,
            outputLatencySec,
            DEFAULT_AUDIO_LOOKAHEAD_SEC,
            hitstopActive,
          );
          if (hitLook.shouldSchedule) {
            st.hitSfxTriggered = true;
            if (soundEnabledRef.current) {
              const handle = scheduleSfxPreview(
                sfxSchedule.hit.key,
                hitLook.delaySec,
                sfxSchedule.hit.volume,
                sfxRate,
              );
              if (handle) st.scheduledSfx.push(handle);
            }
          }
        }

        if (!st.hitTriggered && st.elapsed >= st.timeline.hitTimestampSec) {
          st.hitTriggered = true;
          spawnHitFeedback(st, curProf);
        }
        if (st.elapsed >= st.duration) {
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

      const primaryDummy = sim.dummies[0];
      const liveTargetX = sim.activeStrike
        ? sim.activeStrike.targetX
        : primaryDummy
          ? primaryDummy.baseX
          : ACTOR_X + Math.cos(aimAngleRef.current) * 210;
      const liveTargetY = sim.activeStrike
        ? sim.activeStrike.targetY
        : primaryDummy
          ? primaryDummy.baseY
          : ACTOR_Y + Math.sin(aimAngleRef.current) * 140;
      const liveAim = computeAimFrame(ACTOR_X, ACTOR_Y, liveTargetX, liveTargetY);

      drawArenaFloor(sim.simTime, curKey, sim.moveScrollX, liveTargetX, liveTargetY);

      // Compute attacker live 2D pose BEFORE VFX so ALL 15 actors stay locked to reconstructed attack origins
      const isMovingNow = movingAttackRef.current;
      const actorSpec = actorsRef.current.find((a) => a.key === curKey);
      const actorSheet = sheetsRef.current[curKey];
      const actorImg = imagesRef.current[curKey];
      let drawX = ACTOR_X;
      let drawY = ACTOR_Y;
      let airborneHeight = 0;
      let action = isMovingNow ? 'move' : 'idle';
      let animElapsed = sim.simTime;
      let loopAnim = true;

      if (sim.activeStrike) {
        const st = sim.activeStrike;
        const p = clamp(st.elapsed / st.duration, 0, 1);
        const remaining = Math.max(0, st.duration - st.elapsed);
        const body = computeAttackBodyMotion(
          remaining,
          st.duration,
          { x: liveAim.ux, y: liveAim.uy },
          curProf.motionStyle,
          isMovingNow,
        );
        const traj = computeStageActorTrajectory(curKey, p, ACTOR_X, ACTOR_Y, st.targetX, st.targetY);
        const isStationary = Math.hypot(traj.x - ACTOR_X, traj.y - ACTOR_Y) < 0.5;
        const offsetWeight = isMovingNow ? (isStationary ? 1.15 : 0.45) : isStationary ? 1.8 : 0.6;
        drawX = traj.x + body.offset.x * offsetWeight;
        drawY = traj.y + body.offset.y * (isMovingNow ? 1.0 : 1.6);
        airborneHeight = traj.airborneHeight;
        action = 'attack';
        animElapsed = st.elapsed;
        loopAnim = false;
      }

      // All 15 actors dynamically track their live grounded draw anchor during active strikes
      const liveOriginX = sim.activeStrike ? drawX : ACTOR_X;
      const liveOriginY = sim.activeStrike ? drawY : ACTOR_Y;

      const strikeFxInput = sim.activeStrike
        ? {
            actorKey: sim.activeStrike.actorKey,
            progress: clamp(sim.activeStrike.elapsed / sim.activeStrike.duration, 0, 1),
            sweepSign: sim.activeStrike.sweepSign,
            originX: liveOriginX,
            originY: liveOriginY,
            targetX: sim.activeStrike.targetX,
            targetY: sim.activeStrike.targetY,
            targets: sim.activeStrike.targets,
            seed: sim.activeStrike.id * 2654435761,
          }
        : null;

      if (sim.activeStrike && strikeFxInput) {
        if (vfxModeRef.current === 'pixelfx') {
          pixelFxBuf.clear();
          renderActorPixelFxBack(pixelFxBuf, strikeFxInput);
          pixelFxBuf.compositeTo(ctx);
          // Keep boss_magistrate seal calligraphy glyph crisp & centered on the actual cluster
          if (sim.activeStrike.actorKey === 'boss_magistrate') {
            const p = strikeFxInput.progress;
            const fade = p > 0.86 ? clamp(1 - (p - 0.86) / 0.14, 0, 1) : 1;
            const bCenter = getStrikeClusterCenter(sim.activeStrike);
            ctx.save();
            ctx.translate(bCenter.x, bCenter.y + 8);
            ctx.scale(1, 0.52);
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.lineWidth = 3.5;
            ctx.strokeStyle = `rgba(245, 217, 138, ${0.55 * fade})`;
            ctx.font = '700 42px "Noto Serif SC", serif';
            ctx.strokeText('敕', 0, 0);
            ctx.fillStyle = `rgba(228, 101, 74, ${0.94 * fade})`;
            ctx.fillText('敕', 0, 0);
            ctx.restore();
          }
        } else {
          drawAttackVfxBack({
            ...sim.activeStrike,
            originX: liveOriginX,
            originY: liveOriginY,
          });
        }
      }

      // Draw target dummies facing back at the attacker (liveAim.oppositeDir)
      const isHero = curKey.startsWith('player_');
      const dummySpriteKey = isHero ? 'jiangshi' : 'player_mortal';
      const dummySpec = actorsRef.current.find((a) => a.key === dummySpriteKey);
      const dummySheet = sheetsRef.current[dummySpriteKey];
      const dummyImg = imagesRef.current[dummySpriteKey];
      const dummyDrawScale = (dummySpec?.scale ?? (isHero ? 1.66 : 0.92)) * STAGE_BASE_SCALE;
      const dummyShadowRatio = clamp((dummySpec?.effective_height_px ?? 86) / 76, 0.72, 1.85);
      const visibleDummies = curProf.multiTarget ? sim.dummies : [sim.dummies[0]];
      const dummyFacingDir = getOppositeSpriteDirection(liveAim.spriteDir);

      visibleDummies.forEach((d) => {
        if (!d) return;
        ctx.fillStyle = 'rgba(4, 7, 9, 0.55)';
        ctx.beginPath();
        ctx.ellipse(d.x, d.y + 6, 26 * dummyShadowRatio, 11 * dummyShadowRatio, 0, 0, Math.PI * 2);
        ctx.fill();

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
          dummyFacingDir,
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

      // Ground shadow under attacker tracking full 2D position & airborne height
      const actorShadowRatio = clamp((actorSpec?.effective_height_px ?? 76) / 76, 0.72, 1.85);
      const shadowScale = airborneHeight > 0 ? clamp(1 - airborneHeight / 175, 0.42, 1) : 1;
      ctx.fillStyle = 'rgba(4, 7, 9, 0.6)';
      ctx.beginPath();
      ctx.ellipse(
        drawX,
        drawY + airborneHeight + 6,
        30 * actorShadowRatio * shadowScale,
        12 * actorShadowRatio * shadowScale,
        0,
        0,
        Math.PI * 2,
      );
      ctx.fill();

      // Afterimage trails trailing strictly behind the live aim direction -(ux, uy)
      const spriteDrawScale = (actorSpec?.scale ?? 1.0) * STAGE_BASE_SCALE;
      const bridgeAction: 'idle' | 'move' = isMovingNow ? 'move' : 'idle';
      const actorFps = actorSpec?.fps ?? 10;
      const showAfterimage =
        sim.activeStrike &&
        (curKey === 'player_sheng' ||
          curKey === 'wolf' ||
          curKey === 'boar' ||
          curKey === 'jiangshi');
      if (showAfterimage && sim.activeStrike) {
        for (let g = 1; g <= 2; g += 1) {
          drawTimelineSpriteFrame(
            ctx,
            actorSheet,
            actorImg,
            sim.activeStrike.timeline,
            Math.max(0, animElapsed - g * 0.04),
            drawX - liveAim.ux * g * 22,
            drawY - liveAim.uy * g * 18,
            spriteDrawScale,
            0.28 / g,
            phaseInterpRef.current,
            effectiveInterpBoost,
            isMovingNow,
            bridgeAction,
            sim.simTime,
            actorFps,
          );
        }
      }

      if (sim.activeStrike && action === 'attack') {
        drawTimelineSpriteFrame(
          ctx,
          actorSheet,
          actorImg,
          sim.activeStrike.timeline,
          animElapsed,
          drawX,
          drawY,
          spriteDrawScale,
          1,
          phaseInterpRef.current,
          effectiveInterpBoost,
          isMovingNow,
          bridgeAction,
          sim.simTime,
          actorFps,
        );
      } else {
        drawSpriteFrame(
          ctx,
          actorSheet,
          actorImg,
          action,
          liveAim.spriteDir,
          animElapsed,
          actorFps,
          loopAnim,
          drawX,
          drawY,
          spriteDrawScale,
          1,
          1,
          1,
          0,
        );
      }

      // Front layered VFX
      if (sim.activeStrike && strikeFxInput) {
        if (vfxModeRef.current === 'pixelfx') {
          pixelFxBuf.clear();
          renderActorPixelFxFront(pixelFxBuf, strikeFxInput);
          pixelFxBuf.compositeTo(ctx);
        } else {
          drawAttackVfxFront({
            ...sim.activeStrike,
            originX: liveOriginX,
            originY: liveOriginY,
          });
        }

        // Elevated crimson-gold imperial '敕' decree stamp hovering crisply above the clustered targets
        if (sim.activeStrike.actorKey === 'boss_magistrate' && strikeFxInput.progress >= 0.48) {
          const detP = easeOutCubic(clamp((strikeFxInput.progress - 0.48) / 0.5, 0, 1));
          const stampFade = clamp(1 - Math.max(0, detP - 0.16) / 0.84, 0, 1);
          const scalePulse = lerp(1.32, 0.98, easeOutCubic(clamp(detP * 2.5, 0, 1)));
          const bCenter = getStrikeClusterCenter(sim.activeStrike);
          const cx = bCenter.x;
          const cy = Math.max(46, bCenter.y - 134 - detP * 10);
          ctx.save();
          ctx.translate(cx, cy);
          ctx.scale(scalePulse, scalePulse);
          ctx.globalAlpha = stampFade * 0.96;

          ctx.fillStyle = 'rgba(12, 10, 14, 0.86)';
          ctx.beginPath();
          ctx.arc(0, 0, 30, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = '#E4654A';
          ctx.lineWidth = 3;
          ctx.stroke();
          ctx.strokeStyle = 'rgba(245, 217, 138, 0.82)';
          ctx.lineWidth = 1.4;
          ctx.beginPath();
          ctx.arc(0, 0, 24, 0, Math.PI * 2);
          ctx.stroke();

          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.font = '700 34px "Noto Serif SC", "Songti SC", "STSong", serif';
          ctx.lineWidth = 3.5;
          ctx.strokeStyle = 'rgba(245, 217, 138, 0.88)';
          ctx.strokeText('敕', 0, 1);
          ctx.fillStyle = '#E4654A';
          ctx.fillText('敕', 0, 1);
          ctx.restore();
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
    return () => {
      cancelAnimationFrame(rafId);
      cancelScheduledSfx();
    };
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

          <button
            type="button"
            onClick={() => {
              const next = !soundEnabled;
              setSoundEnabled(next);
              soundEnabledRef.current = next;
              if (next) {
                preloadSfxBuffers(ALL_SFX_KEYS);
                triggerStrike();
              } else {
                cancelScheduledSfx();
              }
            }}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3.5 py-2 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
              soundEnabled
                ? 'border-[#88E2CA]/55 bg-[#88E2CA]/15 text-[#88E2CA]'
                : 'border-[#24343B] bg-[#0E151A] text-[#B9B09A] hover:text-[#FAF6EA]'
            }`}
          >
            {soundEnabled ? (
              <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <VolumeX className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>{soundEnabled ? '声画联动：开' : '声画联动：关'}</span>
          </button>

          <button
            type="button"
            onClick={() => setPhaseInterpEnabled((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
              phaseInterpEnabled
                ? 'border-[#88E2CA]/45 bg-[#88E2CA]/12 text-[#C8F7E8]'
                : 'border-[#24343B] bg-[#0E151A] text-[#B9B09A] hover:text-[#FAF6EA]'
            }`}
          >
            <span>{phaseInterpEnabled ? '三段动态插值：开' : '三段动态插值：关'}</span>
          </button>

          <button
            type="button"
            onClick={() => setMovingAttackMode((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
              movingAttackMode
                ? 'border-[#88E2CA]/55 bg-[#88E2CA]/16 text-[#C8F7E8]'
                : 'border-[#24343B] bg-[#0E151A] text-[#B9B09A] hover:text-[#FAF6EA]'
            }`}
          >
            <span>{movingAttackMode ? '移动攻击：开' : '移动攻击：关'}</span>
          </button>

          <button
            type="button"
            onClick={() => setAdaptiveFpsEnabled((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
              adaptiveFpsEnabled
                ? 'border-[#E8B34A]/45 bg-[#E8B34A]/12 text-[#F5D98A]'
                : 'border-[#24343B] bg-[#0E151A] text-[#B9B09A] hover:text-[#FAF6EA]'
            }`}
          >
            <span>{adaptiveFpsEnabled ? '帧率调速：开' : '帧率调速：关'}</span>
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

      {/* Directional Targeting Bar: 8-Direction Monster Placement + Auto-Sweep */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-xl border border-[#1B282F] bg-[#0B1115] px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[#EDE6D6]">
            <Crosshair className="h-3.5 w-3.5 text-[#E8B34A]" aria-hidden="true" />
            <span>怪物方位</span>
          </span>
          <div className="flex flex-wrap items-center gap-1">
            {DIRECTION_SPECS.map((spec) => {
              const active = activeAimDir === spec.dir && !autoRotateDirs;
              return (
                <button
                  key={spec.dir}
                  type="button"
                  onClick={() => handleSelectDirection(spec.dir)}
                  className={`px-2.5 py-1 text-xs font-medium rounded-md border transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                    active
                      ? 'border-[#E8B34A] bg-[#E8B34A]/18 text-[#F5D98A]'
                      : 'border-[#1E2B32] bg-[#0E151A] text-[#9AA8A1] hover:border-[#344850] hover:text-[#FAF6EA]'
                  }`}
                >
                  {spec.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => {
              const next = !autoRotateDirs;
              setAutoRotateDirs(next);
              autoRotateDirsRef.current = next;
              if (next) {
                setAutoPlay(true);
                autoPlayRef.current = true;
              }
            }}
            className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
              autoRotateDirs
                ? 'border-[#88E2CA]/55 bg-[#88E2CA]/15 text-[#C8F7E8]'
                : 'border-[#24343B] bg-[#0E151A] text-[#B9B09A] hover:text-[#FAF6EA]'
            }`}
          >
            <Compass className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{autoRotateDirs ? '八向轮演：开' : '八向轮演：关'}</span>
          </button>
          <span className="text-xs text-[#8A9A94]">点击画布任意位置布怪并定向施放</span>
        </div>
      </div>

      {/* Main Live Ink-Wash Combat Stage */}
      <div className="relative overflow-hidden rounded-2xl border border-[#1F2D34] bg-[#080C0F]">
        <canvas
          ref={canvasRef}
          width={CANVAS_W}
          height={CANVAS_H}
          onClick={handleCanvasClick}
          data-testid="attack-vfx-canvas"
          data-actor={selectedKey}
          data-aim-dir={activeAimDir}
          data-aim-deg={Math.round((aimAngle * 180) / Math.PI)}
          data-sync-frames={activeTimelinePreview.frames.length}
          data-cast-frame={
            activeTimelinePreview.castFrameIndex !== null
              ? activeTimelinePreview.castFrameIndex + 1
              : 0
          }
          data-hit-frame={activeTimelinePreview.hitFrameIndex + 1}
          data-hit-ms={Math.round(activeTimelinePreview.hitTimestampSec * 1000)}
          data-phase-interp={phaseInterpEnabled ? 'on' : 'off'}
          data-moving-attack={movingAttackMode ? 'on' : 'off'}
          data-scale-lock="1:1"
          data-origin-drift-px={
            activeTimelinePreview.reconstructedOrigin
              ? Math.hypot(
                  activeTimelinePreview.reconstructedOrigin.entryDriftX,
                  activeTimelinePreview.reconstructedOrigin.entryDriftY,
                ).toFixed(2)
              : '0.00'
          }
          data-strike-blend={Math.round(
            activeTimelinePreview.interpolationProfile.strikeBlendWindow * 100,
          )}
          data-adaptive-fps={adaptiveFpsEnabled ? 'on' : 'off'}
          data-live-fps={Math.round(liveAdaptiveHud.currentFps)}
          data-adaptive-speed={(
            timeScale * (adaptiveFpsEnabled ? liveAdaptiveHud.speedMultiplier : 1)
          ).toFixed(2)}
          className="block w-full h-auto cursor-crosshair select-none"
          aria-label={`${activeActor?.name ?? '角色'}攻击动效实时画布，点击任意位置即可布怪并定向触发攻击`}
        />

        {/* Subtle Unboxed Bottom Telemetry Line (Zero Pills, Zero Dots) */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#1A262C] bg-[#0B1115] px-5 py-3 text-xs text-[#9AA8A1]">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[#EDE6D6] font-medium">分层构成</span>
            <span aria-hidden="true">·</span>
            <span>{activeProfile.layers}</span>
          </div>
          <div className="flex flex-wrap items-center gap-2 font-mono tabular-nums">
            <span>
              帧音对齐 {activeTimelinePreview.frames.length}帧（起手 F
              {(activeTimelinePreview.castFrameIndex ?? 0) + 1} · 命中 F
              {activeTimelinePreview.hitFrameIndex + 1}@
              {Math.round(activeTimelinePreview.hitTimestampSec * 1000)}ms）
            </span>
            <span aria-hidden="true">·</span>
            <span>
              三段插值 预备{Math.round(activeTimelinePreview.interpolationProfile.anticipationBlendWindow * 100)}%/攻击
              {Math.round(activeTimelinePreview.interpolationProfile.strikeBlendWindow * 100)}%/后摇
              {Math.round(activeTimelinePreview.interpolationProfile.recoveryBlendWindow * 100)}%
            </span>
            <span aria-hidden="true">·</span>
            <span>
              起点锚定 1:1（±
              {activeTimelinePreview.reconstructedOrigin
                ? Math.hypot(
                    activeTimelinePreview.reconstructedOrigin.entryDriftX,
                    activeTimelinePreview.reconstructedOrigin.entryDriftY,
                  ).toFixed(2)
                : '0.00'}
              px）
            </span>
            <span aria-hidden="true">·</span>
            <span>
              {Math.round(liveAdaptiveHud.currentFps)}fps · 实速{' '}
              {(timeScale * (adaptiveFpsEnabled ? liveAdaptiveHud.speedMultiplier : 1)).toFixed(2)}×
            </span>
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
                      : actor.category === 'day_elite' || actor.category === 'night_elite'
                        ? '精英'
                        : actor.category === 'npc'
                          ? '奇人'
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
