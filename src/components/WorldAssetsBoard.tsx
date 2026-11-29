import React, { useMemo, useState } from 'react';
import type {
  ItemsManifestDoc,
  PixelFxManifestDoc,
  WorldAssetEntry,
  WorldManifestDoc,
} from '../types/assets';

interface WorldAssetsBoardProps {
  worldManifest: WorldManifestDoc | null;
  itemsManifest: ItemsManifestDoc | null;
  pixelFxManifest: PixelFxManifestDoc | null;
}

type CategoryKey =
  | 'all'
  | 'pixelfx'
  | 'buildings'
  | 'props'
  | 'tiles'
  | 'landmarks'
  | 'upgrades'
  | 'pickups';

const CATEGORIES: { key: CategoryKey; label: string }[] = [
  { key: 'all', label: '全部资源' },
  { key: 'pixelfx', label: 'PixelFX 动效图集' },
  { key: 'buildings', label: '安全区建筑' },
  { key: 'props', label: '庭院物件' },
  { key: 'tiles', label: '地表砖瓦' },
  { key: 'landmarks', label: '双界地标' },
  { key: 'upgrades', label: '局内名物' },
  { key: 'pickups', label: '拾取与灵材' },
];

export const WorldAssetsBoard: React.FC<WorldAssetsBoardProps> = ({
  worldManifest,
  itemsManifest,
  pixelFxManifest,
}) => {
  const [category, setCategory] = useState<CategoryKey>('all');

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
    const groups: Record<Exclude<CategoryKey, 'all'>, WorldAssetEntry[]> = {
      pixelfx: pixelFxItems,
      buildings: worldManifest?.buildings ?? [],
      props: worldManifest?.props ?? [],
      tiles: worldManifest?.tiles ?? [],
      landmarks: worldManifest?.landmarks ?? [],
      upgrades: itemsManifest?.upgrades ?? [],
      pickups: itemsManifest?.pickups ?? [],
    };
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
          <h2 className="text-xl font-semibold text-[#FAF6EA]">渡墨镇安全区地图、道具与 PixelFX 图集库</h2>
          <p className="mt-1 text-sm text-[#9AA8A1]">
            含 10 套参考 patch-gg/pixelfx 双缓冲架构烘焙的 8 帧透明动效图集、渡墨镇建筑地标与全部局内名物 · 共 {totalCount} 项 Godot 原生资源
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

      {items.length === 0 ? (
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
      )}
    </section>
  );
};
