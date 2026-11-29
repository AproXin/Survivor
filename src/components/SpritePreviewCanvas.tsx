import React, { useEffect, useMemo, useRef, useState } from 'react';
import type { AsepriteSheetDoc, CelActorSpec } from '../types/assets';
import { sampleInterpolatedFrame } from '../utils/vfxMath';

export interface SpritePreviewCanvasProps {
  actor: CelActorSpec;
  sheet: AsepriteSheetDoc | null;
  image: HTMLImageElement | null;
  action: string;
  direction: string;
  fps: number;
  interpolate: boolean;
  size?: number;
}

function resolveFramesForTag(
  sheet: AsepriteSheetDoc | null,
  action: string,
  direction: string,
): number[] {
  if (!sheet || !sheet.frames?.length) return [];
  const tags = sheet.meta?.frameTags ?? [];
  const dirTag = `${action}_${direction}`;
  const candidates = [dirTag, action, `move_${direction}`, 'move', 'idle'];
  for (const name of candidates) {
    const found = tags.find((t) => t.name === name);
    if (found) {
      if (found.frames && found.frames.length > 0) {
        return found.frames;
      }
      const seq: number[] = [];
      for (let i = found.from; i <= Math.min(found.to, sheet.frames.length - 1); i++) {
        seq.push(i);
      }
      if (seq.length > 0) return seq;
    }
  }
  return sheet.frames.slice(0, Math.min(6, sheet.frames.length)).map((_, i) => i);
}

export const SpritePreviewCanvas: React.FC<SpritePreviewCanvasProps> = ({
  actor,
  sheet,
  image,
  action,
  direction,
  fps,
  interpolate,
  size = 148,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [tooltipVisible, setTooltipVisible] = useState(false);
  const [tooltipAlign, setTooltipAlign] = useState<'top' | 'bottom'>('top');

  const frameIndices = useMemo(
    () => resolveFramesForTag(sheet, action, direction),
    [sheet, action, direction],
  );

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !image || !sheet || frameIndices.length === 0) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let rafId = 0;
    let startTs = performance.now();

    const drawFrameAt = (frameIdx: number, alpha: number) => {
      const entry = sheet.frames[frameIdx];
      if (!entry) return;
      const { x, y, w, h } = entry.frame;
      const drawScale = Math.min((size - 20) / w, (size - 20) / h);
      const dw = w * drawScale;
      const dh = h * drawScale;
      const pivotX = entry.pivot_x ?? w * 0.5;
      const pivotY = entry.pivot_y ?? (h - 6);
      const dx = size * 0.5 - pivotX * drawScale;
      const dy = size * 0.8 - pivotY * drawScale;
      ctx.save();
      ctx.globalAlpha = alpha;
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(image, x, y, w, h, dx, dy, dw, dh);
      ctx.restore();
    };

    const tick = (now: number) => {
      const elapsedSec = (now - startTs) / 1000;
      const sample = sampleInterpolatedFrame(elapsedSec, frameIndices.length, fps, true);

      ctx.clearRect(0, 0, size, size);
      // Ground ink shadow
      ctx.fillStyle = 'rgba(6, 9, 11, 0.55)';
      ctx.beginPath();
      ctx.ellipse(size * 0.5, size * 0.78, size * 0.22, size * 0.075, 0, 0, Math.PI * 2);
      ctx.fill();

      const curFrame = frameIndices[sample.currentIndex] ?? 0;
      const nextFrame = frameIndices[sample.nextIndex] ?? curFrame;

      if (interpolate && curFrame !== nextFrame) {
        drawFrameAt(curFrame, 1 - sample.blendAlpha);
        drawFrameAt(nextFrame, sample.blendAlpha);
      } else {
        drawFrameAt(curFrame, 1);
      }

      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [image, sheet, frameIndices, fps, interpolate, size]);

  const handleOpenTooltip = () => {
    if (containerRef.current) {
      const rect = containerRef.current.getBoundingClientRect();
      setTooltipAlign(rect.top < 220 ? 'bottom' : 'top');
    }
    setTooltipVisible(true);
  };

  const totalFrames = sheet?.frames.length ?? 0;
  const activeCount = frameIndices.length;
  const frameDurationMs = fps > 0 ? Math.round(1000 / fps) : 0;
  const loopDurationMs = frameDurationMs * activeCount;

  return (
    <div
      ref={containerRef}
      tabIndex={0}
      role="img"
      aria-label={`${actor.name} ${action}_${direction} 序列帧预览`}
      onMouseEnter={handleOpenTooltip}
      onMouseLeave={() => setTooltipVisible(false)}
      onFocus={handleOpenTooltip}
      onBlur={() => setTooltipVisible(false)}
      className="relative flex items-center justify-center rounded-lg bg-[#0A1014] border border-[#233138] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#E8B34A] transition-colors"
      style={{ width: size, height: size }}
    >
      <canvas
        ref={canvasRef}
        width={size}
        height={size}
        data-testid={`sprite-canvas-${actor.key}`}
        className="block"
      />
      {tooltipVisible && (
        <div
          role="tooltip"
          className={`pointer-events-none absolute left-1/2 -translate-x-1/2 z-30 w-64 rounded-lg border border-[#32434A] bg-[#0B1116]/95 p-3 text-xs text-[#EDE6D6] shadow-xl ${
            tooltipAlign === 'top' ? 'bottom-full mb-2' : 'top-full mt-2'
          }`}
        >
          <div className="font-semibold text-[#FAF6EA] mb-1.5">{actor.name}</div>
          <dl className="space-y-1 font-mono text-[11px] tabular-nums text-[#B9B09A]">
            <div className="flex justify-between gap-2">
              <dt className="text-[#8A9A94]">源文件</dt>
              <dd className="truncate text-[#EDE6D6]">{actor.file}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#8A9A94]">Godot 路径</dt>
              <dd className="truncate text-[#EDE6D6]">{actor.cel_path}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#8A9A94]">当前 / 总帧数</dt>
              <dd className="text-[#F5D98A]">
                {activeCount} / {totalFrames} 帧
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#8A9A94]">单帧 / 循环时长</dt>
              <dd className="text-[#EDE6D6]">
                {frameDurationMs}ms / {loopDurationMs}ms
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#8A9A94]">画幅 / 比例 / 方向</dt>
              <dd className="text-[#EDE6D6]">
                {actor.size}px × {actor.scale.toFixed(2)} · {actor.direction_count}向
              </dd>
            </div>
            {actor.effective_height_px !== undefined && (
              <div className="flex justify-between gap-2">
                <dt className="text-[#8A9A94]">校准实绘身高</dt>
                <dd className="text-[#F5D98A]">{actor.effective_height_px.toFixed(1)}px</dd>
              </div>
            )}
            <div className="flex justify-between gap-2">
              <dt className="text-[#8A9A94]">播放插值</dt>
              <dd className="text-[#93A894]">
                {interpolate ? 'rAF 线性跨帧插值' : '整数帧步进'}
              </dd>
            </div>
          </dl>
        </div>
      )}
    </div>
  );
};
