import React, { useEffect, useRef, useState } from 'react';
import type { AsepriteSheetDoc, CelActorSpec } from '../types/assets';
import { SpritePreviewCanvas } from './SpritePreviewCanvas';
import { extractSheetPixelAnchors } from '../utils/spriteAnchor';

interface SpriteSequenceBoardProps {
  actors: CelActorSpec[];
  sheets: Record<string, AsepriteSheetDoc>;
  images: Record<string, HTMLImageElement>;
}

const ACTION_OPTIONS = [
  { id: 'move', label: '行走' },
  { id: 'attack', label: '攻击' },
  { id: 'flip', label: '翻面' },
  { id: 'idle', label: '待机' },
  { id: 'hit', label: '受击' },
  { id: 'death', label: '倒地' },
];

const DIR_LABELS: Record<string, string> = {
  s: '南',
  se: '东南',
  e: '东',
  ne: '东北',
  n: '北',
  nw: '西北',
  w: '西',
  sw: '西南',
};

const LINEUP_ORDER = [
  'wolf',
  'boar',
  'ghost',
  'wisp_caster',
  'jiangshi',
  'white_stranger',
  'elite_ghost',
  'elite_jiangshi',
  'player_mortal',
  'player_sheng',
  'player_dan',
  'punisher',
  'treant',
  'shanxiao',
  'boss_magistrate',
];

const ScaleLineupCanvas: React.FC<{
  actors: CelActorSpec[];
  sheets: Record<string, AsepriteSheetDoc>;
  images: Record<string, HTMLImageElement>;
}> = ({ actors, sheets, images }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const W = 1220;
    const H = 194;
    const baselineY = 148;
    const drawUnitScale = 1.02;

    const ordered = LINEUP_ORDER.map((k) => actors.find((a) => a.key === k)).filter(
      (a): a is CelActorSpec => Boolean(a),
    );

    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = '#090F13';
    ctx.fillRect(0, 0, W, H);

    // Reference height guidelines (50px, 81px Hero baseline, 116px Boss)
    const refLines = [
      { h: 50, label: '50px 轻兽', color: 'rgba(138, 154, 148, 0.18)' },
      { h: 81, label: '81px 主角基准线', color: 'rgba(232, 179, 74, 0.32)' },
      { h: 116, label: '116px Boss', color: 'rgba(228, 101, 74, 0.25)' },
    ];
    ctx.font = '500 10px "JetBrains Mono", monospace';
    refLines.forEach((rl) => {
      const y = baselineY - rl.h * drawUnitScale;
      ctx.strokeStyle = rl.color;
      ctx.setLineDash([5, 6]);
      ctx.beginPath();
      ctx.moveTo(14, y);
      ctx.lineTo(W - 14, y);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = rl.color.replace(/[\d.]+\)$/, '0.78)');
      ctx.textAlign = 'left';
      ctx.fillText(rl.label, 18, y - 4);
    });

    // Shared ground baseline
    ctx.strokeStyle = 'rgba(237, 230, 214, 0.26)';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(14, baselineY);
    ctx.lineTo(W - 14, baselineY);
    ctx.stroke();

    const stepX = (W - 110) / Math.max(1, ordered.length);
    ordered.forEach((actor, i) => {
      const cx = 78 + i * stepX;
      const sheet = sheets[actor.key];
      const img = images[actor.key];
      if (!sheet || !img || !img.complete || img.naturalWidth === 0) return;
      const tags = sheet.meta?.frameTags ?? [];
      const tag =
        tags.find((t) => t.name === 'idle_e') ??
        tags.find((t) => t.name === 'idle_s') ??
        tags.find((t) => t.name === 'idle') ??
        tags[0];
      const frIdx = tag ? tag.from : 0;
      const entry = sheet.frames[frIdx] ?? sheet.frames[0];
      if (!entry) return;

      const s = actor.scale * drawUnitScale;
      const dw = entry.frame.w * s;
      const dh = entry.frame.h * s;
      const pixelAnchors = extractSheetPixelAnchors(img, sheet);
      const measured = pixelAnchors.get(frIdx);
      const px = measured?.hasPixels ? measured.anchorX : (entry.pivot_x ?? entry.frame.w * 0.5);
      const py = measured?.hasPixels ? measured.footY : (entry.pivot_y ?? entry.frame.h - 6);

      // Ground shadow
      ctx.fillStyle = 'rgba(4, 7, 9, 0.6)';
      ctx.beginPath();
      ctx.ellipse(cx, baselineY + 2, Math.min(34, dw * 0.26), 6, 0, 0, Math.PI * 2);
      ctx.fill();

      ctx.save();
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(
        img,
        entry.frame.x,
        entry.frame.y,
        entry.frame.w,
        entry.frame.h,
        cx - px * s,
        baselineY - py * s,
        dw,
        dh,
      );
      ctx.restore();

      const effH = actor.effective_height_px ?? Math.round(actor.size * 0.82 * actor.scale);
      ctx.textAlign = 'center';
      ctx.fillStyle = actor.category === 'hero' ? '#F5D98A' : '#EDE6D6';
      ctx.font = '600 11px sans-serif';
      ctx.fillText(actor.name.replace(/（.*）/, ''), cx, baselineY + 16);
      ctx.fillStyle = '#C8D4CE';
      ctx.font = '600 10px "JetBrains Mono", monospace';
      ctx.fillText(`${Math.round(effH)}px`, cx, baselineY + 29);
      ctx.fillStyle = '#7E8F89';
      ctx.font = '500 9px "JetBrains Mono", monospace';
      ctx.fillText(`×${actor.scale.toFixed(2)}`, cx, baselineY + 40);
    });
  }, [actors, sheets, images]);

  return (
    <div className="overflow-hidden rounded-xl border border-[#1E2B32] bg-[#090F13]">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#182329] px-4 py-2.5 text-xs">
        <span className="font-semibold text-[#FAF6EA]">全单位真实体型比例标尺（15名角色按实绘高度升序）</span>
        <span className="font-mono text-[#8A9A94]">
          山狼 48px · 野猪 55px · 游魂 61px · 三主角 80–82px · 树妖 88px · 精英/无常 80–102px · 判官 116px
        </span>
      </div>
      <canvas ref={canvasRef} width={1220} height={194} className="block w-full h-auto" />
    </div>
  );
};

const TURN_SEQUENCE = ['s', 'se', 'e', 'ne', 'n', 'nw', 'w', 'sw'] as const;

export const SpriteSequenceBoard: React.FC<SpriteSequenceBoardProps> = ({
  actors,
  sheets,
  images,
}) => {
  const [action, setAction] = useState<string>('move');
  const [direction, setDirection] = useState<string>('e');
  const [fps, setFps] = useState<number>(12);
  const [interpolate, setInterpolate] = useState<boolean>(true);
  const [autoTurn, setAutoTurn] = useState<boolean>(false);
  const [showPivotGuide, setShowPivotGuide] = useState<boolean>(false);

  useEffect(() => {
    if (!autoTurn) return;
    const timer = window.setInterval(() => {
      setDirection((prev) => {
        const idx = TURN_SEQUENCE.indexOf(prev as (typeof TURN_SEQUENCE)[number]);
        return TURN_SEQUENCE[(idx + 1) % TURN_SEQUENCE.length];
      });
    }, 820);
    return () => window.clearInterval(timer);
  }, [autoTurn]);

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#1D2A31] pb-4">
        <div>
          <h2 className="text-xl font-semibold text-[#FAF6EA]">全角色体型比例与多向序列帧检视器</h2>
          <p className="mt-1 text-sm text-[#9AA8A1]">
            基于像素重心与足底偏移实时对齐旋转轴心，消除 8 向转向位移漂移；步态插值按帧时长加权平滑过渡 · 悬停查看锚点数据
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1 rounded-lg bg-[#0E151A] p-1 border border-[#1E2B32]">
            {ACTION_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setAction(opt.id)}
                className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  action === opt.id
                    ? 'bg-[#E8B34A] text-[#080C0F]'
                    : 'text-[#B9B09A] hover:text-[#FAF6EA]'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-1 rounded-lg bg-[#0E151A] p-1 border border-[#1E2B32]">
            {TURN_SEQUENCE.map((dir) => (
              <button
                key={dir}
                type="button"
                onClick={() => {
                  setAutoTurn(false);
                  setDirection(dir);
                }}
                className={`px-2 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  direction === dir
                    ? 'bg-[#25363E] text-[#FAF6EA]'
                    : 'text-[#8A9A94] hover:text-[#EDE6D6]'
                }`}
              >
                {DIR_LABELS[dir]}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => setAutoTurn((v) => !v)}
            className={`px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
              autoTurn
                ? 'border-[#E8B34A]/60 bg-[#E8B34A]/15 text-[#F5D98A]'
                : 'border-[#25343B] bg-[#0E151A] text-[#9AA8A1] hover:text-[#EDE6D6]'
            }`}
          >
            {autoTurn ? '自动转向：开' : '自动转向：关'}
          </button>

          <button
            type="button"
            onClick={() => setShowPivotGuide((v) => !v)}
            className={`px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
              showPivotGuide
                ? 'border-[#E8B34A]/60 bg-[#E8B34A]/15 text-[#F5D98A]'
                : 'border-[#25343B] bg-[#0E151A] text-[#9AA8A1] hover:text-[#EDE6D6]'
            }`}
          >
            {showPivotGuide ? '轴心基准：开' : '轴心基准：关'}
          </button>

          <label className="flex items-center gap-2 text-xs text-[#B9B09A] whitespace-nowrap">
            <span>帧率</span>
            <input
              type="range"
              min={6}
              max={24}
              value={fps}
              onChange={(e) => setFps(Number(e.target.value))}
              className="w-24 accent-[#E8B34A]"
            />
            <span className="font-mono tabular-nums text-[#F5D98A] w-11">{fps} FPS</span>
          </label>

          <button
            type="button"
            onClick={() => setInterpolate((v) => !v)}
            className={`px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
              interpolate
                ? 'border-[#E8B34A]/60 bg-[#E8B34A]/15 text-[#F5D98A]'
                : 'border-[#25343B] bg-[#0E151A] text-[#9AA8A1]'
            }`}
          >
            {interpolate ? '步态插值：开' : '步态插值：关'}
          </button>
        </div>
      </div>

      {/* True Relative Unit Scale Lineup */}
      <ScaleLineupCanvas actors={actors} sheets={sheets} images={images} />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {actors.map((actor) => {
          const validDir = actor.directions.includes(direction)
            ? direction
            : actor.directions.includes('e')
              ? 'e'
              : actor.directions[0] ?? 's';
          return (
            <div
              key={actor.key}
              className="flex flex-col items-center rounded-xl border border-[#1E2B32] bg-[#0E1418] p-4"
            >
              <SpritePreviewCanvas
                actor={actor}
                sheet={sheets[actor.key] ?? null}
                image={images[actor.key] ?? null}
                action={action}
                direction={validDir}
                fps={fps}
                interpolate={interpolate}
                showPivotGuide={showPivotGuide}
                size={152}
              />
              <div className="mt-3 w-full">
                <div className="text-sm font-semibold text-[#FAF6EA] truncate">{actor.name}</div>
                <div className="mt-1 text-xs text-[#8A9A94] truncate">{actor.role}</div>
                <div className="mt-2 flex items-center gap-1.5 text-[11px] font-mono tabular-nums text-[#9AA8A1]">
                  <span>×{actor.scale.toFixed(2)}</span>
                  <span aria-hidden="true">·</span>
                  <span>{Math.round(actor.effective_height_px ?? actor.size * actor.scale)}px</span>
                  <span aria-hidden="true">·</span>
                  <span>{actor.direction_count} 向</span>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
};
