import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Pause, Play, RotateCcw, Sparkles, Volume2, VolumeX } from 'lucide-react';
import type {
  AsepriteSheetDoc,
  CelActorSpec,
  PixelFxManifestDoc,
  SfxEntry,
  SfxManifestDoc,
  UiAssetsManifestDoc,
} from '../types/assets';
import { PixelFxDualBuffer } from '../utils/pixelFxEngine';
import {
  SYSTEM_VFX_SPECS,
  type SystemVfxId,
  getSystemVfxSpec,
  renderSystemPixelFx,
} from '../utils/systemVfxEngine';
import {
  ALL_SFX_KEYS,
  computeSfxPlaybackRate,
  getSystemVfxSfxKey,
  playSfxPreview,
  preloadSfxBuffers,
  type SfxKey,
} from '../utils/sfxPlayer';

interface SystemAndHudBoardProps {
  actors: CelActorSpec[];
  sheets: Record<string, AsepriteSheetDoc>;
  images: Record<string, HTMLImageElement>;
  systemVfxManifest: PixelFxManifestDoc | null;
  uiManifest: UiAssetsManifestDoc | null;
  sfxManifest: SfxManifestDoc | null;
}

const CANVAS_W = 920;
const CANVAS_H = 360;

type HudFormMode = 'mortal' | 'sheng' | 'dan';

const HUD_FORM_META: Record<
  HudFormMode,
  { name: string; sub: string; portrait: string; accent: string; realm: string }
> = {
  mortal: {
    name: '提灯少年',
    sub: '凡界 · 渡墨镇白昼',
    portrait: '/assets/ui/portrait_mortal.png',
    accent: '#E8B34A',
    realm: '凡界安全区',
  },
  sheng: {
    name: '武生（阳面）',
    sub: '诡界 · 直线三穿剑气',
    portrait: '/assets/ui/portrait_sheng.png',
    accent: '#EDE6D6',
    realm: '诡界 · 阳面',
  },
  dan: {
    name: '青衣旦（阴面）',
    sub: '诡界 · 寒漪青莲水袖',
    portrait: '/assets/ui/portrait_dan.png',
    accent: '#88E2CA',
    realm: '诡界 · 阴面',
  },
};

export const SystemAndHudBoard: React.FC<SystemAndHudBoardProps> = ({
  sheets,
  images,
  systemVfxManifest,
  uiManifest,
  sfxManifest,
}) => {
  const [selectedId, setSelectedId] = useState<SystemVfxId>('flip_yang_sheng');
  const [autoPlay, setAutoPlay] = useState<boolean>(true);
  const [soundEnabled, setSoundEnabled] = useState<boolean>(false);
  const [timeScale, setTimeScale] = useState<number>(1);
  const [playCount, setPlayCount] = useState<number>(0);

  // Phase 3 SFX Audition Panel state
  const [sfxCategory, setSfxCategory] = useState<'all' | 'combat' | 'system' | 'elite'>('all');
  const [playingSfxKey, setPlayingSfxKey] = useState<string | null>(null);
  const playingTimerRef = useRef<number | null>(null);

  // Interactive Phase 4 HUD Sandbox state
  const [hudForm, setHudForm] = useState<HudFormMode>('sheng');
  const [lanternOil, setLanternOil] = useState<number>(78);
  const [bossHp, setBossHp] = useState<number>(64);
  const [tabooActive, setTabooActive] = useState<boolean>(false);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const pixelBufRef = useRef<PixelFxDualBuffer | null>(null);
  const soundEnabledRef = useRef<boolean>(soundEnabled);
  soundEnabledRef.current = soundEnabled;

  const stateRef = useRef({
    selectedId: 'flip_yang_sheng' as SystemVfxId,
    autoPlay: true,
    timeScale: 1,
    elapsed: 0,
    cooldown: 0,
    seed: 101,
    active: true,
    sfxTriggered: false,
  });

  useEffect(() => {
    stateRef.current.selectedId = selectedId;
    stateRef.current.elapsed = 0;
    stateRef.current.cooldown = 0;
    stateRef.current.active = true;
    stateRef.current.sfxTriggered = false;
    stateRef.current.seed += 37;
    setPlayCount((c) => c + 1);
  }, [selectedId]);

  useEffect(() => {
    stateRef.current.autoPlay = autoPlay;
  }, [autoPlay]);

  useEffect(() => {
    stateRef.current.timeScale = timeScale;
  }, [timeScale]);

  useEffect(() => {
    return () => {
      if (playingTimerRef.current !== null) {
        window.clearTimeout(playingTimerRef.current);
      }
    };
  }, []);

  const triggerSystemVfx = useCallback(() => {
    stateRef.current.elapsed = 0;
    stateRef.current.cooldown = 0;
    stateRef.current.active = true;
    stateRef.current.sfxTriggered = false;
    stateRef.current.seed += 53;
    setPlayCount((c) => c + 1);
  }, []);

  const handleAuditionSfx = useCallback((item: SfxEntry) => {
    playSfxPreview(item.key as SfxKey, 0.85);
    setPlayingSfxKey(item.key);
    if (playingTimerRef.current !== null) {
      window.clearTimeout(playingTimerRef.current);
    }
    playingTimerRef.current = window.setTimeout(() => {
      setPlayingSfxKey((cur) => (cur === item.key ? null : cur));
    }, Math.max(360, item.duration_ms));
  }, []);

  const filteredSfxItems = useMemo(() => {
    const all = sfxManifest?.items ?? [];
    if (sfxCategory === 'all') return all;
    return all.filter((item) => item.category === sfxCategory);
  }, [sfxManifest, sfxCategory]);

  useEffect(() => {
    let rafId = 0;
    let lastTime = performance.now();

    const tick = (now: number) => {
      const rawDt = Math.min(0.05, Math.max(0.001, (now - lastTime) / 1000));
      lastTime = now;

      const st = stateRef.current;
      const spec = getSystemVfxSpec(st.selectedId);
      const dt = rawDt * st.timeScale;

      if (st.active) {
        st.elapsed += dt;
        if (!st.sfxTriggered && st.elapsed >= spec.duration * 0.06) {
          st.sfxTriggered = true;
          if (soundEnabledRef.current) {
            playSfxPreview(
              getSystemVfxSfxKey(st.selectedId),
              0.76,
              computeSfxPlaybackRate(st.timeScale),
            );
          }
        }
        if (st.elapsed >= spec.duration) {
          st.active = false;
          st.cooldown = 0.55;
        }
      } else if (st.autoPlay) {
        st.cooldown -= dt;
        if (st.cooldown <= 0) {
          st.elapsed = 0;
          st.active = true;
          st.sfxTriggered = false;
          st.seed += 29;
        }
      }

      const canvas = canvasRef.current;
      if (canvas) {
        const ctx = canvas.getContext('2d');
        if (ctx) {
          if (!pixelBufRef.current) {
            pixelBufRef.current = new PixelFxDualBuffer(CANVAS_W, CANVAS_H, 3);
          }
          const buf = pixelBufRef.current;

          // Subtle ink-night architectural stage background
          const grad = ctx.createLinearGradient(0, 0, 0, CANVAS_H);
          grad.addColorStop(0, '#070B0E');
          grad.addColorStop(0.55, '#0D151B');
          grad.addColorStop(1, '#091014');
          ctx.fillStyle = grad;
          ctx.fillRect(0, 0, CANVAS_W, CANVAS_H);

          // Ground horizon & ink stone grid lines
          const floorY = 238;
          ctx.strokeStyle = 'rgba(138, 154, 148, 0.12)';
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.moveTo(0, floorY);
          ctx.lineTo(CANVAS_W, floorY);
          ctx.stroke();

          for (let gx = 80; gx < CANVAS_W; gx += 92) {
            ctx.beginPath();
            ctx.moveTo(gx, floorY);
            ctx.lineTo(gx + (gx - CANVAS_W / 2) * 0.35, CANVAS_H);
            ctx.stroke();
          }

          // Center spotlight character sprite matching the selected system mechanism
          const actorKey =
            st.selectedId === 'flip_yang_sheng'
              ? 'player_sheng'
              : st.selectedId === 'flip_yin_dan'
                ? 'player_dan'
                : st.selectedId === 'taboo_warning'
                  ? 'boss_magistrate'
                  : 'player_mortal';
          const img = images[actorKey];
          const sheet = sheets[actorKey];
          const cx = CANVAS_W * 0.5;
          const cy = 228;

          // Floor contact shadow
          ctx.fillStyle = 'rgba(4, 7, 10, 0.65)';
          ctx.beginPath();
          ctx.ellipse(cx, cy + 12, 42, 14, 0, 0, Math.PI * 2);
          ctx.fill();

          if (img && img.complete && img.naturalWidth > 0 && sheet?.frames?.length) {
            const idleIdx = Math.floor((now / 180) % 4);
            const fr = sheet.frames[idleIdx] ?? sheet.frames[0];
            const scale = actorKey === 'boss_magistrate' ? 1.85 : 1.7;
            const dw = Math.round(fr.frame.w * scale);
            const dh = Math.round(fr.frame.h * scale);
            ctx.save();
            ctx.imageSmoothingEnabled = false;
            ctx.drawImage(
              img,
              fr.frame.x,
              fr.frame.y,
              fr.frame.w,
              fr.frame.h,
              Math.round(cx - dw / 2),
              Math.round(cy + 14 - dh),
              dw,
              dh,
            );
            ctx.restore();
          }

          // Render Dual-Buffer System PixelFX
          if (st.active) {
            buf.clear();
            renderSystemPixelFx(buf, {
              id: st.selectedId,
              progress: st.elapsed / Math.max(0.01, spec.duration),
              cx,
              cy,
              width: CANVAS_W,
              height: CANVAS_H,
              seed: st.seed,
            });
            buf.compositeTo(ctx);
          }

          // Subtle stage watermark label
          ctx.fillStyle = 'rgba(237, 230, 214, 0.7)';
          ctx.font = '12px ui-monospace, SFMono-Regular, Menlo, monospace';
          ctx.fillText(`SYSTEM PIXELFX · ${spec.name}`, 20, 28);
        }
      }

      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [images, sheets]);

  const activeSpec = getSystemVfxSpec(selectedId);
  const hudMeta = HUD_FORM_META[hudForm];

  return (
    <section className="space-y-8">
      {/* Phase 3: Interactive 6-System PixelFX Stage */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-baseline gap-3">
              <h1 className="text-2xl font-bold tracking-tight text-[#FAF6EA]">
                {activeSpec.name}
              </h1>
              <span className="text-xs font-mono text-[#9AA8A1]">
                {activeSpec.allowVermilion ? '禁忌朱砂预警允许' : '零朱砂锁盘'}
              </span>
            </div>
            <p className="mt-1 text-sm text-[#9AA8A1]">{activeSpec.summary}</p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={triggerSystemVfx}
              className="inline-flex items-center gap-2 rounded-lg bg-[#E8B34A] px-4 py-2 text-sm font-semibold text-[#080C0F] transition-colors hover:bg-[#F5D98A] whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              <span>触发机制特效</span>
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
              <span>{autoPlay ? '自动循环：开' : '自动循环：关'}</span>
            </button>

            <button
              type="button"
              onClick={() => {
                const next = !soundEnabled;
                setSoundEnabled(next);
                soundEnabledRef.current = next;
                if (next) {
                  preloadSfxBuffers(ALL_SFX_KEYS);
                  triggerSystemVfx();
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

            <div className="flex items-center rounded-lg border border-[#1E2B32] bg-[#0E151A] p-0.5">
              {[0.5, 1].map((spd) => (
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
              onClick={triggerSystemVfx}
              title="重播机制特效"
              aria-label="重播机制特效"
              className="inline-flex items-center justify-center rounded-lg border border-[#1E2B32] bg-[#0E151A] p-2 text-[#B9B09A] transition-colors hover:border-[#344850] hover:text-[#FAF6EA] cursor-pointer"
            >
              <RotateCcw className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>

        <div className="overflow-hidden rounded-2xl border border-[#1F2D34] bg-[#080C0F]">
          <canvas
            ref={canvasRef}
            width={CANVAS_W}
            height={CANVAS_H}
            onClick={triggerSystemVfx}
            className="block w-full h-auto cursor-crosshair select-none"
            aria-label={`${activeSpec.name} 系统机制 PixelFX 实时演示画布`}
          />
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#1A262C] bg-[#0B1115] px-5 py-3 text-xs text-[#9AA8A1]">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[#EDE6D6] font-medium">层次构成</span>
              <span aria-hidden="true">·</span>
              <span>{activeSpec.layers}</span>
            </div>
            <div className="flex items-center gap-2 font-mono tabular-nums">
              <span>时序 {Math.round(activeSpec.duration * 1000)}ms</span>
              <span aria-hidden="true">·</span>
              <span>已演练 {playCount} 次</span>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
          {SYSTEM_VFX_SPECS.map((spec) => {
            const active = spec.id === selectedId;
            return (
              <button
                key={spec.id}
                type="button"
                onClick={() => setSelectedId(spec.id)}
                className={`flex flex-col items-start rounded-xl border px-3.5 py-2.5 text-left transition-colors cursor-pointer ${
                  active
                    ? 'border-[#E8B34A] bg-[#162126]'
                    : 'border-[#1C282F] bg-[#0E1418] hover:border-[#31444D] hover:bg-[#121B20]'
                }`}
              >
                <span className={`text-sm font-semibold truncate w-full ${active ? 'text-[#F5D98A]' : 'text-[#FAF6EA]'}`}>
                  {spec.name.split(' · ')[0]}
                </span>
                <span className="mt-0.5 text-xs text-[#8A9A94] truncate w-full">
                  {spec.subtitle}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Phase 4: Interactive Ink-Night HUD Mockup + Portraits & Pixel UI Kit */}
      <div className="space-y-5 border-t border-[#1D2A31] pt-7">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="text-xl font-semibold text-[#FAF6EA]">
              墨夜实机 HUD 套件与主角头像立绘
            </h2>
            <p className="mt-1 text-sm text-[#9AA8A1]">
              4 枚 64×64 八角水墨角色头像 + 5 套 Godot 原生像素 HUD 切图（提灯油槽 · 阴阳罗盘 · 判官血条 · 名物卡框 · 禁忌赤印）
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {(['mortal', 'sheng', 'dan'] as HudFormMode[]).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setHudForm(mode)}
                className={`px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors cursor-pointer ${
                  hudForm === mode
                    ? 'border-[#E8B34A] bg-[#E8B34A]/15 text-[#F5D98A]'
                    : 'border-[#1E2B32] bg-[#0E1418] text-[#B9B09A] hover:text-[#FAF6EA]'
                }`}
              >
                {HUD_FORM_META[mode].name}
              </button>
            ))}
            <button
              type="button"
              onClick={() => setTabooActive((v) => !v)}
              className={`px-3 py-1.5 text-xs font-medium rounded-lg border transition-colors cursor-pointer ${
                tabooActive
                  ? 'border-[#C8402A] bg-[#C8402A]/20 text-[#E4654A]'
                  : 'border-[#1E2B32] bg-[#0E1418] text-[#B9B09A] hover:text-[#FAF6EA]'
              }`}
            >
              {tabooActive ? '禁忌警报：触发中' : '模拟禁忌警报'}
            </button>
          </div>
        </div>

        {/* Live In-Game HUD Composition Sandbox */}
        <div className="rounded-2xl border border-[#223139] bg-[#0A1014] p-5 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-6">
            {/* Top-Left Player Portrait + Lantern Oil Gauge + Yin-Yang Compass */}
            <div className="flex items-center gap-4">
              <img
                src={hudMeta.portrait}
                alt={hudMeta.name}
                className="h-16 w-16 shrink-0 [image-rendering:pixelated]"
              />
              <div className="space-y-1.5">
                <div className="flex items-baseline gap-2.5">
                  <span className="text-base font-bold text-[#FAF6EA]">{hudMeta.name}</span>
                  <span className="text-xs font-mono text-[#9AA8A1]">{hudMeta.sub}</span>
                </div>
                {/* Pixel Lantern Oil Gauge with live fill */}
                <div className="relative h-10 w-60 select-none">
                  <div
                    className="absolute top-[14px] left-[48px] h-[12px] transition-all duration-150"
                    style={{
                      width: `${Math.round((lanternOil / 100) * 180)}px`,
                      background:
                        lanternOil < 25
                          ? 'linear-gradient(90deg, #9B2E1E, #E4654A)'
                          : 'linear-gradient(90deg, #B97F22, #F5D98A)',
                    }}
                  />
                  <img
                    src="/assets/ui/hud_lantern_gauge.png"
                    alt="提灯油槽框架"
                    className="relative z-10 h-10 w-60 [image-rendering:pixelated]"
                  />
                </div>
              </div>

              <button
                type="button"
                onClick={() => setHudForm((cur) => (cur === 'sheng' ? 'dan' : 'sheng'))}
                title="点击切换武生阳面 ↔ 青衣旦阴面"
                className="ml-2 transition-transform hover:scale-105 cursor-pointer"
              >
                <img
                  src="/assets/ui/hud_yinyang_compass.png"
                  alt="阴阳双面罗盘"
                  className={`h-14 w-14 [image-rendering:pixelated] transition-transform duration-300 ${
                    hudForm === 'dan' ? 'rotate-180' : 'rotate-0'
                  }`}
                />
              </button>
            </div>

            {/* Top-Right Taboo Seal & Boss Health Bar */}
            <div className="flex items-center gap-4">
              <div className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-[#E4654A]">纸扎判官 · 敕令镇魂</span>
                  <span className="font-mono tabular-nums text-[#9AA8A1]">{bossHp}%</span>
                </div>
                <div className="relative h-9 w-[280px] select-none">
                  <div
                    className="absolute top-[11px] left-[15px] h-[14px] transition-all duration-150"
                    style={{
                      width: `${Math.round((bossHp / 100) * 250)}px`,
                      background: 'linear-gradient(90deg, #7C1E10, #C8402A, #E4654A)',
                    }}
                  />
                  <img
                    src="/assets/ui/hud_boss_bar.png"
                    alt="判官朱墨血条"
                    className="relative z-10 h-9 w-[280px] [image-rendering:pixelated]"
                  />
                </div>
              </div>
              <img
                src="/assets/ui/hud_taboo_seal.png"
                alt="禁忌赤印徽章"
                className={`h-14 w-14 [image-rendering:pixelated] transition-opacity ${
                  tabooActive ? 'opacity-100 animate-pulse' : 'opacity-45'
                }`}
              />
            </div>
          </div>

          {/* Interactive Sliders for Oil & Boss HP */}
          <div className="flex flex-wrap items-center gap-6 border-t border-[#18232A] pt-4 text-xs text-[#9AA8A1]">
            <label className="flex items-center gap-2.5">
              <span>灯油余量</span>
              <input
                type="range"
                min={5}
                max={100}
                value={lanternOil}
                onChange={(e) => setLanternOil(Number(e.target.value))}
                className="w-32 accent-[#E8B34A]"
              />
              <span className="font-mono tabular-nums text-[#F5D98A] w-8">{lanternOil}%</span>
            </label>
            <label className="flex items-center gap-2.5">
              <span>判官血量</span>
              <input
                type="range"
                min={5}
                max={100}
                value={bossHp}
                onChange={(e) => setBossHp(Number(e.target.value))}
                className="w-32 accent-[#C8402A]"
              />
              <span className="font-mono tabular-nums text-[#E4654A] w-8">{bossHp}%</span>
            </label>
            <span className="ml-auto font-mono text-[#8A9A94]">
              当前境界：{hudMeta.realm} · 点击太极罗盘可实时翻面
            </span>
          </div>
        </div>

        {/* Raw Asset Cards: 4 Portraits + 5 HUD Slices + 6 Baked System VFX Strips */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4">
          {(uiManifest?.portraits ?? []).map((item) => (
            <div key={item.id} className="flex flex-col rounded-xl border border-[#1E2B32] bg-[#0E1418] p-3">
              <div className="flex h-28 items-center justify-center rounded-lg border border-[#1A252B] bg-[#090F13]">
                <img
                  src={`/assets/${item.file}`}
                  alt={item.name}
                  className="h-24 w-24 object-contain [image-rendering:pixelated]"
                />
              </div>
              <div className="mt-2.5 text-sm font-semibold text-[#FAF6EA] truncate">{item.name}</div>
              <div className="mt-0.5 text-[11px] text-[#8A9A94] line-clamp-2 min-h-[2rem]">{item.desc}</div>
              <div className="mt-2 text-[11px] font-mono tabular-nums text-[#9AA8A1]">
                {item.width}×{item.height}px · {item.id}
              </div>
            </div>
          ))}
          {(uiManifest?.hud_slices ?? []).map((item) => (
            <div key={item.id} className="flex flex-col rounded-xl border border-[#1E2B32] bg-[#0E1418] p-3">
              <div className="flex h-28 items-center justify-center rounded-lg border border-[#1A252B] bg-[#090F13] p-2">
                <img
                  src={`/assets/${item.file}`}
                  alt={item.name}
                  className="max-h-24 max-w-full object-contain [image-rendering:pixelated]"
                />
              </div>
              <div className="mt-2.5 text-sm font-semibold text-[#FAF6EA] truncate">{item.name}</div>
              <div className="mt-0.5 text-[11px] text-[#8A9A94] line-clamp-2 min-h-[2rem]">{item.desc}</div>
              <div className="mt-2 text-[11px] font-mono tabular-nums text-[#9AA8A1]">
                {item.width}×{item.height}px · {item.id}
              </div>
            </div>
          ))}
        </div>

        {/* Baked 6 System VFX Godot PNG Strips */}
        {(systemVfxManifest?.effects?.length ?? 0) > 0 && (
          <div className="space-y-3 pt-2">
            <h3 className="text-sm font-semibold text-[#F5D98A]">
              核心机制 PixelFX 烘焙图集（Godot 8 帧透明序列）
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {systemVfxManifest!.effects.map((fx) => (
                <div key={fx.id} className="flex flex-col rounded-xl border border-[#1E2B32] bg-[#0E1418] p-3">
                  <div className="flex h-20 items-center justify-center rounded-lg border border-[#1A252B] bg-[#090F13] p-2 overflow-hidden">
                    <img
                      src={`/assets/${fx.file}`}
                      alt={fx.name}
                      className="max-h-16 max-w-full object-contain [image-rendering:pixelated]"
                    />
                  </div>
                  <div className="mt-2 flex items-baseline justify-between gap-2">
                    <span className="text-sm font-semibold text-[#FAF6EA] truncate">{fx.name}</span>
                    <span className="text-[11px] font-mono text-[#9AA8A1] shrink-0">512×64 (8帧)</span>
                  </div>
                  <div className="mt-0.5 text-[11px] text-[#8A9A94] truncate">{fx.desc}</div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Phase 3: 16-Pack Chinese Opera & Ink-Night WAV SFX Audition Board */}
      {(sfxManifest?.items?.length ?? 0) > 0 && (
        <div className="space-y-5 border-t border-[#1D2A31] pt-7">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <h2 className="text-xl font-semibold text-[#FAF6EA]">
                戏曲水墨音效库（{sfxManifest!.items.length} 组 Godot 原生 WAV 实机试听）
              </h2>
              <p className="mt-1 text-sm text-[#9AA8A1]">
                44.1kHz 16-bit 单声道 PCM 定制合成（小锣 · 惊堂木 · 勾魂铁链 · 引灯焚火 · 青衣水袖 · 阴界风铃），点击卡片即可实机试听
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-1 rounded-lg bg-[#0E151A] p-1 border border-[#1E2B32]">
              {([
                { key: 'all', label: `全部 (${sfxManifest!.items.length})` },
                { key: 'combat', label: '战斗招式' },
                { key: 'system', label: '机关系统' },
                { key: 'elite', label: '精英判官' },
              ] as const).map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  onClick={() => setSfxCategory(tab.key)}
                  className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                    sfxCategory === tab.key
                      ? 'bg-[#E8B34A] text-[#080C0F]'
                      : 'text-[#B9B09A] hover:text-[#FAF6EA]'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            {filteredSfxItems.map((item) => {
              const isPlaying = playingSfxKey === item.key;
              const barColor =
                item.category === 'elite'
                  ? isPlaying
                    ? '#F28B72'
                    : '#C8402A'
                  : item.category === 'system'
                    ? isPlaying
                      ? '#B8F7E6'
                      : '#5EBBA4'
                    : isPlaying
                      ? '#FAF6EA'
                      : '#E8B34A';
              const catLabel =
                item.category === 'elite'
                  ? '精英判官'
                  : item.category === 'system'
                    ? '机关系统'
                    : '战斗招式';
              return (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => handleAuditionSfx(item)}
                  className={`group flex flex-col rounded-xl border p-3.5 text-left transition-colors cursor-pointer ${
                    isPlaying
                      ? 'border-[#E8B34A] bg-[#162126]'
                      : 'border-[#1E2B32] bg-[#0E1418] hover:border-[#344850] hover:bg-[#121B20]'
                  }`}
                >
                  <div className="flex w-full items-center justify-between gap-2">
                    <span
                      className={`text-sm font-semibold truncate ${
                        isPlaying ? 'text-[#F5D98A]' : 'text-[#FAF6EA]'
                      }`}
                    >
                      {item.name}
                    </span>
                    <span className="inline-flex items-center gap-1 text-[11px] font-mono text-[#9AA8A1] shrink-0">
                      <Volume2
                        className={`h-3.5 w-3.5 ${
                          isPlaying ? 'text-[#E8B34A]' : 'text-[#6F827B] group-hover:text-[#EDE6D6]'
                        }`}
                        aria-hidden="true"
                      />
                      <span>{item.duration_ms}ms</span>
                    </span>
                  </div>

                  {/* 24-bar real amplitude waveform envelope */}
                  <div
                    aria-hidden="true"
                    className="mt-3 flex h-10 w-full items-end gap-[2px] rounded-md border border-[#18232A] bg-[#090F13] px-2 py-1.5"
                  >
                    {item.waveform.map((amp, idx) => (
                      <span
                        key={idx}
                        className="flex-1 rounded-xs transition-all duration-150"
                        style={{
                          height: `${Math.max(10, Math.round(amp * 100))}%`,
                          backgroundColor: barColor,
                          opacity: isPlaying ? 0.98 : 0.72,
                        }}
                      />
                    ))}
                  </div>

                  <div className="mt-2.5 text-[11px] text-[#8A9A94] line-clamp-2 min-h-[2rem]">
                    {item.desc}
                  </div>

                  <div className="mt-2 flex w-full items-center justify-between gap-2 text-[10px] font-mono text-[#7C8E87]">
                    <span className="truncate">{item.id}.wav</span>
                    <span className="shrink-0">{catLabel}</span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
};
