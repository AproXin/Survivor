import React, { useEffect, useMemo, useRef, useState } from 'react';
import type { AsepriteSheetDoc, CelActorSpec } from '../types/assets';
import {
  advanceGaitPhase,
  computeSequenceAlignment,
  extractSheetPixelAnchors,
  sampleGaitInterpolatedFrame,
  type AlignedFrameAnchor,
  type SequenceAlignment,
} from '../utils/spriteAnchor';

export interface SpritePreviewCanvasProps {
  actor: CelActorSpec;
  sheet: AsepriteSheetDoc | null;
  image: HTMLImageElement | null;
  action: string;
  direction: string;
  fps: number;
  interpolate: boolean;
  showPivotGuide?: boolean;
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

interface PlaybackStateRef {
  frameIndices: number[];
  frameDurations: number[];
  alignment: SequenceAlignment;
  action: string;
  fps: number;
  interpolate: boolean;
  showPivotGuide: boolean;
}

export const SpritePreviewCanvas: React.FC<SpritePreviewCanvasProps> = ({
  actor,
  sheet,
  image,
  action,
  direction,
  fps,
  interpolate,
  showPivotGuide = false,
  size = 148,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [tooltipVisible, setTooltipVisible] = useState(false);
  const [tooltipAlign, setTooltipAlign] = useState<'top' | 'bottom'>('top');

  // Continuous normalized phase [0, 1) preserved across direction turns and FPS changes
  const phaseRef = useRef<number>(0);
  const prevActionRef = useRef<string>(action);

  const frameIndices = useMemo(
    () => resolveFramesForTag(sheet, action, direction),
    [sheet, action, direction],
  );

  const pixelAnchors = useMemo(
    () => extractSheetPixelAnchors(image, sheet),
    [image, sheet],
  );

  const alignment = useMemo(
    () => computeSequenceAlignment(frameIndices, pixelAnchors, sheet?.frames ?? [], action),
    [frameIndices, pixelAnchors, sheet, action],
  );

  const frameDurations = useMemo(
    () =>
      frameIndices.map((idx) => {
        const dur = sheet?.frames[idx]?.duration;
        return typeof dur === 'number' && dur > 0 ? dur : 80;
      }),
    [frameIndices, sheet],
  );

  // Reset playback phase only when switching action type (e.g. move -> death), never when turning
  useEffect(() => {
    if (prevActionRef.current !== action) {
      phaseRef.current = 0;
      prevActionRef.current = action;
    }
  }, [action]);

  const playbackRef = useRef<PlaybackStateRef>({
    frameIndices,
    frameDurations,
    alignment,
    action,
    fps,
    interpolate,
    showPivotGuide,
  });

  useEffect(() => {
    playbackRef.current = {
      frameIndices,
      frameDurations,
      alignment,
      action,
      fps,
      interpolate,
      showPivotGuide,
    };
  }, [frameIndices, frameDurations, alignment, action, fps, interpolate, showPivotGuide]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !image || !sheet) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let rafId = 0;
    let lastTs = performance.now();

    const drawAlignedFrame = (
      frameIdx: number,
      aligned: AlignedFrameAnchor | undefined,
      alpha: number,
      extraDx: number,
      extraDy: number,
    ) => {
      const entry = sheet.frames[frameIdx];
      if (!entry || alpha <= 0.005) return;
      const { x, y, w, h } = entry.frame;
      // Uniform padding reserves space for asymmetric props (lanterns, swords, sleeves) across all 8 turns
      const drawScale = Math.min((size - 24) / w, (size - 22) / h);
      const dw = Math.round(w * drawScale);
      const dh = Math.round(h * drawScale);

      const anchorX = aligned?.alignedAnchorX ?? entry.pivot_x ?? w * 0.5;
      const anchorY = aligned?.alignedAnchorY ?? entry.pivot_y ?? (h - 6);

      const pivotCanvasX = size * 0.5;
      const pivotCanvasY = size * 0.8;
      const dx = Math.round(pivotCanvasX - anchorX * drawScale + extraDx);
      const dy = Math.round(pivotCanvasY - anchorY * drawScale + extraDy);

      ctx.save();
      ctx.globalAlpha = Math.max(0, Math.min(1, alpha));
      ctx.imageSmoothingEnabled = false;
      ctx.drawImage(image, x, y, w, h, dx, dy, dw, dh);
      ctx.restore();
    };

    const tick = (now: number) => {
      const dtSec = Math.max(0, (now - lastTs) / 1000);
      lastTs = now;

      const state = playbackRef.current;
      const count = state.frameIndices.length;

      ctx.clearRect(0, 0, size, size);

      if (count > 0) {
        const isWalk = state.action === 'move';
        const isIdle = state.action === 'idle';
        const shouldLoop = state.action !== 'death';
        phaseRef.current = advanceGaitPhase(
          phaseRef.current,
          dtSec,
          count,
          state.fps,
          shouldLoop,
        );

        const sample = sampleGaitInterpolatedFrame(
          phaseRef.current,
          state.frameDurations,
          shouldLoop,
          isWalk,
        );

        const pivotCanvasX = size * 0.5;
        const pivotCanvasY = size * 0.8;

        // Ground ink shadow synced with walk footstep contact
        const shadowRx = size * 0.215 * (state.interpolate && isWalk ? sample.shadowScaleX : 1);
        const shadowRy = size * 0.072;
        const shadowOpacity = 0.56 * (state.interpolate && isWalk ? sample.shadowAlpha : 1);
        ctx.fillStyle = `rgba(6, 9, 11, ${shadowOpacity.toFixed(3)})`;
        ctx.beginPath();
        ctx.ellipse(pivotCanvasX, pivotCanvasY, shadowRx, shadowRy, 0, 0, Math.PI * 2);
        ctx.fill();

        if (state.showPivotGuide) {
          ctx.save();
          ctx.strokeStyle = 'rgba(232, 179, 74, 0.34)';
          ctx.lineWidth = 1;
          ctx.setLineDash([3, 3]);
          ctx.beginPath();
          ctx.moveTo(pivotCanvasX, 12);
          ctx.lineTo(pivotCanvasX, pivotCanvasY + 12);
          ctx.moveTo(pivotCanvasX - 18, pivotCanvasY);
          ctx.lineTo(pivotCanvasX + 18, pivotCanvasY);
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.fillStyle = 'rgba(245, 217, 138, 0.85)';
          ctx.beginPath();
          ctx.arc(pivotCanvasX, pivotCanvasY, 2.5, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }

        const curFrame = state.frameIndices[sample.currentIndex] ?? 0;
        const nextFrame = state.frameIndices[sample.nextIndex] ?? curFrame;
        const curAligned = state.alignment.frames[sample.currentIndex];
        const nextAligned = state.alignment.frames[sample.nextIndex];

        const extraDx = state.interpolate && isWalk ? sample.strideSwayX : 0;
        const extraDy = state.interpolate && isWalk ? sample.subPixelBobY : 0;

        if (state.interpolate && !isIdle && curFrame !== nextFrame) {
          drawAlignedFrame(curFrame, curAligned, sample.currentAlpha, extraDx, extraDy);
          drawAlignedFrame(nextFrame, nextAligned, sample.nextAlpha, extraDx, extraDy);
        } else {
          drawAlignedFrame(curFrame, curAligned, 1, 0, 0);
        }
      }

      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [image, sheet, size]);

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
  const driftSign = alignment.driftCompensationX >= 0 ? '+' : '';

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
        data-direction={direction}
        data-action={action}
        data-anchor-x={alignment.sequenceAnchorX.toFixed(1)}
        data-anchor-y={alignment.groundBaselineY.toFixed(1)}
        data-offset-x={alignment.driftCompensationX.toFixed(1)}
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
            <div className="flex justify-between gap-2">
              <dt className="text-[#8A9A94]">像素轴心对齐</dt>
              <dd className="text-[#F5D98A]">
                X {alignment.sequenceAnchorX.toFixed(1)}px ({driftSign}
                {alignment.driftCompensationX.toFixed(1)}px)
              </dd>
            </div>
            {actor.effective_height_px !== undefined && (
              <div className="flex justify-between gap-2">
                <dt className="text-[#8A9A94]">校准实绘身高</dt>
                <dd className="text-[#F5D98A]">{actor.effective_height_px.toFixed(1)}px</dd>
              </div>
            )}
            <div className="flex justify-between gap-2">
              <dt className="text-[#8A9A94]">步态插值</dt>
              <dd className="text-[#93A894]">
                {interpolate ? '平滑步态跨帧插值' : '整数帧步进'}
              </dd>
            </div>
          </dl>
        </div>
      )}
    </div>
  );
};

