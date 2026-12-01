import React, { useEffect, useMemo, useRef, useState } from 'react';
import type {
  AnimatedPickupEntry,
  AnimatedPickupsManifestDoc,
  AnimatedWorldEntry,
  AnimatedWorldManifestDoc,
  ItemsManifestDoc,
  PixelFxManifestDoc,
  WorldAssetEntry,
  WorldManifestDoc,
} from '../types/assets';

interface WorldAssetsBoardProps {
  worldManifest: WorldManifestDoc | null;
  animatedWorldManifest: AnimatedWorldManifestDoc | null;
  animatedPickupsManifest: AnimatedPickupsManifestDoc | null;
  itemsManifest: ItemsManifestDoc | null;
  pixelFxManifest: PixelFxManifestDoc | null;
}

type CategoryKey =
  | 'all'
  | 'animated'
  | 'pixelfx'
  | 'buildings'
  | 'props'
  | 'tiles'
  | 'landmarks'
  | 'upgrades'
  | 'pickups';

const CATEGORIES: { key: CategoryKey; label: string }[] = [
  { key: 'all', label: '全部资源' },
  { key: 'animated', label: '动态环境' },
  { key: 'pixelfx', label: 'PixelFX 图集' },
  { key: 'buildings', label: '安全区建筑' },
  { key: 'props', label: '庭院物件' },
  { key: 'tiles', label: '地表砖瓦' },
  { key: 'landmarks', label: '双界地标' },
  { key: 'upgrades', label: '局内名物' },
  { key: 'pickups', label: '拾取灵材' },
];

const AnimatedEnvCard: React.FC<{ item: AnimatedWorldEntry }> = ({ item }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    let rafId = 0;
    let alive = true;
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.src = `/assets/${item.file}`;

    const startTime = performance.now();
    const tick = (now: number) => {
      if (!alive) return;
      const canvas = canvasRef.current;
      if (canvas && img.complete && img.naturalWidth > 0) {
        const ctx = canvas.getContext('2d');
        if (ctx) {
          const elapsed = (now - startTime) / 1000;
          const fi = Math.floor(elapsed * item.fps) % Math.max(1, item.frames);
          ctx.clearRect(0, 0, canvas.width, canvas.height);
          ctx.imageSmoothingEnabled = false;
          // If 64x64 water tile, draw seamless 2x2 tiled preview so seamless animation is immediately obvious!
          if (item.frame_w === 64 && item.frame_h === 64) {
            const half = canvas.width / 2;
            for (let ty = 0; ty < 2; ty += 1) {
              for (let tx = 0; tx < 2; tx += 1) {
                ctx.drawImage(
                  img,
                  fi * item.frame_w,
                  0,
                  item.frame_w,
                  item.frame_h,
                  tx * half,
                  ty * half,
                  half,
                  half,
                );
              }
            }
          } else {
            const pad = 8;
            const avail = canvas.width - pad * 2;
            const scale = Math.min(avail / item.frame_w, avail / item.frame_h);
            const dw = Math.round(item.frame_w * scale);
            const dh = Math.round(item.frame_h * scale);
            const dx = Math.round((canvas.width - dw) / 2);
            const dy = Math.round((canvas.height - dh) / 2);
            ctx.drawImage(
              img,
              fi * item.frame_w,
              0,
              item.frame_w,
              item.frame_h,
              dx,
              dy,
              dw,
              dh,
            );
          }
        }
      }
      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => {
      alive = false;
      cancelAnimationFrame(rafId);
    };
  }, [item]);

  return (
    <div className="flex flex-col rounded-xl border border-[#24343B] bg-[#0E1418] p-3">
      <div className="flex h-36 items-center justify-center rounded-lg border border-[#1A252B] bg-[#090F13] overflow-hidden">
        <canvas
          ref={canvasRef}
          width={144}
          height={144}
          className="h-32 w-32 [image-rendering:pixelated]"
          aria-label={`${item.name} 4帧循环预览`}
        />
      </div>
      <div className="mt-2.5 flex items-baseline justify-between gap-2">
        <span className="text-sm font-semibold text-[#FAF6EA] truncate">{item.name}</span>
        <span className="text-[11px] font-mono text-[#E8B34A] shrink-0">{item.zone}</span>
      </div>
      <div className="mt-0.5 text-[11px] text-[#8A9A94] line-clamp-2 min-h-[2rem]">
        {item.desc}
      </div>
      <div className="mt-2 flex items-center gap-1.5 text-[11px] font-mono tabular-nums text-[#9AA8A1]">
        <span>
          {item.frame_w}×{item.frame_h} ({item.frames}帧 · {item.fps}fps)
        </span>
      </div>
    </div>
  );
};

const AnimatedPickupCard: React.FC<{ item: AnimatedPickupEntry }> = ({ item }) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    let rafId = 0;
    let alive = true;
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.src = `/assets/${item.file}`;

    const startTime = performance.now();
    const tick = (now: number) => {
      if (!alive) return;
      const canvas = canvasRef.current;
      if (canvas && img.complete && img.naturalWidth > 0) {
        const ctx = canvas.getContext('2d');
        if (ctx) {
          const elapsed = (now - startTime) / 1000;
          const fi = Math.floor(elapsed * item.fps) % Math.max(1, item.frames);
          ctx.clearRect(0, 0, canvas.width, canvas.height);
          ctx.imageSmoothingEnabled = false;
          const dw = 112;
          const dh = 112;
          const dx = Math.round((canvas.width - dw) / 2);
          const dy = Math.round((canvas.height - dh) / 2);
          ctx.drawImage(
            img,
            fi * item.frame_w,
            0,
            item.frame_w,
            item.frame_h,
            dx,
            dy,
            dw,
            dh,
          );
        }
      }
      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => {
      alive = false;
      cancelAnimationFrame(rafId);
    };
  }, [item]);

  return (
    <div className="flex flex-col rounded-xl border border-[#24343B] bg-[#0E1418] p-3">
      <div className="flex h-32 items-center justify-center rounded-lg border border-[#1A252B] bg-[#090F13] overflow-hidden">
        <canvas
          ref={canvasRef}
          width={128}
          height={128}
          className="h-28 w-28 [image-rendering:pixelated]"
          aria-label={`${item.name} 4帧悬浮循环预览`}
        />
      </div>
      <div className="mt-2.5 flex items-baseline justify-between gap-2">
        <span className="text-sm font-semibold text-[#FAF6EA] truncate">{item.name}</span>
        <span
          className={`text-[11px] font-mono shrink-0 ${
            item.allow_vermilion ? 'text-[#E4654A]' : 'text-[#88E2CA]'
          }`}
        >
          {item.allow_vermilion ? 'Boss 朱金' : '零朱砂'}
        </span>
      </div>
      <div className="mt-0.5 text-[11px] text-[#8A9A94] line-clamp-2 min-h-[2rem]">
        {item.desc}
      </div>
      <div className="mt-2 flex items-center gap-1.5 text-[11px] font-mono tabular-nums text-[#9AA8A1]">
        <span>
          {item.frame_w}×{item.frame_h} ({item.frames}帧 · {item.fps}fps)
        </span>
      </div>
    </div>
  );
};

export const WorldAssetsBoard: React.FC<WorldAssetsBoardProps> = ({
  worldManifest,
  animatedWorldManifest,
  animatedPickupsManifest,
  itemsManifest,
  pixelFxManifest,
}) => {
  const [category, setCategory] = useState<CategoryKey>('all');

  const animatedItems = animatedWorldManifest?.items ?? [];
  const animatedPickups = animatedPickupsManifest?.items ?? [];

  const pixelFxItems: WorldAssetEntry[] = useMemo(
    () =>
      (pixelFxManifest?.effects ?? []).map((fx) => ({
        id: fx.id,
        name: fx.name,
        en: fx.actor,
        size: fx.frame_size,
        file: fx.file,
        res_path: fx.res_path,
        desc: `${fx.frames} 帧双缓冲 PixelFX · ${fx.desc}`,
      })),
    [pixelFxManifest],
  );

  const items = useMemo(() => {
    const groups: Record<Exclude<CategoryKey, 'all' | 'animated'>, WorldAssetEntry[]> = {
      pixelfx: pixelFxItems,
      buildings: worldManifest?.buildings ?? [],
      props: worldManifest?.props ?? [],
      tiles: worldManifest?.tiles ?? [],
      landmarks: worldManifest?.landmarks ?? [],
      upgrades: itemsManifest?.upgrades ?? [],
      pickups: itemsManifest?.pickups ?? [],
    };
    if (category === 'animated') return [];
    if (category === 'all') {
      return [
        ...groups.pixelfx,
        ...groups.buildings,
        ...groups.props,
        ...groups.tiles,
        ...groups.landmarks,
        ...groups.upgrades,
        ...groups.pickups,
      ];
    }
    return groups[category];
  }, [worldManifest, itemsManifest, pixelFxItems, category]);

  const totalCount =
    animatedItems.length +
    animatedPickups.length +
    pixelFxItems.length +
    (worldManifest?.buildings.length ?? 0) +
    (worldManifest?.props.length ?? 0) +
    (worldManifest?.tiles.length ?? 0) +
    (worldManifest?.landmarks.length ?? 0) +
    (itemsManifest?.upgrades.length ?? 0) +
    (itemsManifest?.pickups.length ?? 0);

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#1D2A31] pb-5">
        <div>
          <h2 className="text-xl font-semibold text-[#FAF6EA]">渡墨镇安全区地图、动态环境与道具库</h2>
          <p className="mt-1 text-sm text-[#9AA8A1]">
            含 {animatedItems.length} 套 4 帧动态环境、{animatedPickups.length} 套浮光掉落动画、{pixelFxItems.length} 套双缓冲 PixelFX 与全部精修名物 · 共 {totalCount} 项 Godot 原生资源
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1 rounded-lg bg-[#0E151A] p-1 border border-[#1E2B32]">
          {CATEGORIES.map((cat) => (
            <button
              key={cat.key}
              type="button"
              onClick={() => setCategory(cat.key)}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                category === cat.key
                  ? 'bg-[#E8B34A] text-[#080C0F]'
                  : 'text-[#B9B09A] hover:text-[#FAF6EA]'
              }`}
            >
              {cat.label}
            </button>
          ))}
        </div>
      </div>

      {/* Live 4-Frame Animated Environment Strip Showcase */}
      {(category === 'all' || category === 'animated') && animatedItems.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-baseline justify-between gap-4">
            <h3 className="text-sm font-semibold text-[#F5D98A]">
              动态环境循环图集（4 帧无缝实机预览）
            </h3>
            <span className="text-xs font-mono text-[#8A9A94]">
              水波支持 2×2 四方无缝平铺 · 祖火坛/街灯/鬼市/竹林
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
            {animatedItems.map((item) => (
              <AnimatedEnvCard key={item.id} item={item} />
            ))}
          </div>
        </div>
      )}

      {/* Live 4-Frame Glowing Levitation Pickup Showcase */}
      {(category === 'all' || category === 'animated' || category === 'pickups') &&
        animatedPickups.length > 0 && (
          <div className="space-y-3">
            <div className="flex items-baseline justify-between gap-4">
              <h3 className="text-sm font-semibold text-[#88E2CA]">
                关键掉落物浮光动态图集（4 帧呼吸悬浮实机预览）
              </h3>
              <span className="text-xs font-mono text-[#8A9A94]">
                256×64 透明序列帧 · 精魄 / 灵灯油瓶 / 判官宝箱
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              {animatedPickups.map((item) => (
                <AnimatedPickupCard key={item.id} item={item} />
              ))}
            </div>
          </div>
        )}

      {category !== 'animated' && (
        items.length === 0 ? (
          <div className="rounded-xl border border-[#1E2B32] bg-[#0E1418] p-10 text-center text-sm text-[#8A9A94]">
            正在加载资源清单…
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-4">
            {items.map((item) => {
              const isStrip = item.file.startsWith('vfx/');
              return (
                <div
                  key={`${item.file}-${item.id}`}
                  className={`flex flex-col rounded-xl border border-[#1E2B32] bg-[#0E1418] p-3 ${
                    isStrip ? 'col-span-2' : ''
                  }`}
                >
                  <div className="flex h-28 items-center justify-center rounded-lg bg-[#090F13] border border-[#1A252B] p-2 overflow-hidden">
                    <img
                      src={`/assets/${item.file}`}
                      alt={item.name}
                      referrerPolicy="no-referrer"
                      className="max-h-24 max-w-full object-contain [image-rendering:pixelated]"
                    />
                  </div>
                  <div className="mt-2.5 text-sm font-semibold text-[#FAF6EA] truncate">{item.name}</div>
                  <div className="mt-0.5 text-[11px] text-[#8A9A94] line-clamp-2 min-h-[2rem]">
                    {item.desc}
                  </div>
                  <div className="mt-2 flex items-center gap-1.5 text-[11px] font-mono tabular-nums text-[#9AA8A1]">
                    <span>{isStrip ? '512×64 (8帧)' : `${item.size}px`}</span>
                    <span aria-hidden="true">·</span>
                    <span className="truncate">{item.id}</span>
                  </div>
                </div>
              );
            })}
          </div>
        )
      )}
    </section>
  );
};
