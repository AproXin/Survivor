import React, { useEffect, useState } from 'react';
import { Download } from 'lucide-react';
import type {
  AnimatedPickupsManifestDoc,
  AnimatedWorldManifestDoc,
  AsepriteSheetDoc,
  CelActorSpec,
  ItemsManifestDoc,
  PixelFxManifestDoc,
  QaAuditManifestDoc,
  SfxManifestDoc,
  UiAssetsManifestDoc,
  WorldManifestDoc,
} from './types/assets';
import { AttackVfxStage } from './components/AttackVfxStage';
import { SpriteSequenceBoard } from './components/SpriteSequenceBoard';
import { WorldAssetsBoard } from './components/WorldAssetsBoard';
import { SystemAndHudBoard } from './components/SystemAndHudBoard';
import { LiveDioramaStage } from './components/LiveDioramaStage';

type WorkbenchTab = 'vfx' | 'sprites' | 'world' | 'system' | 'diorama';

const NAV_TABS: { id: WorkbenchTab; label: string }[] = [
  { id: 'vfx', label: '攻击动效' },
  { id: 'sprites', label: '多向序列帧' },
  { id: 'world', label: '地图与道具' },
  { id: 'system', label: '机制与界面' },
  { id: 'diorama', label: '实机合景' },
];

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(`无法加载贴图：${src}`));
    img.src = src;
  });
}

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<WorkbenchTab>('vfx');
  const [actors, setActors] = useState<CelActorSpec[]>([]);
  const [sheets, setSheets] = useState<Record<string, AsepriteSheetDoc>>({});
  const [images, setImages] = useState<Record<string, HTMLImageElement>>({});
  const [worldManifest, setWorldManifest] = useState<WorldManifestDoc | null>(null);
  const [animatedWorldManifest, setAnimatedWorldManifest] = useState<AnimatedWorldManifestDoc | null>(null);
  const [animatedPickupsManifest, setAnimatedPickupsManifest] = useState<AnimatedPickupsManifestDoc | null>(null);
  const [itemsManifest, setItemsManifest] = useState<ItemsManifestDoc | null>(null);
  const [pixelFxManifest, setPixelFxManifest] = useState<PixelFxManifestDoc | null>(null);
  const [systemVfxManifest, setSystemVfxManifest] = useState<PixelFxManifestDoc | null>(null);
  const [uiManifest, setUiManifest] = useState<UiAssetsManifestDoc | null>(null);
  const [sfxManifest, setSfxManifest] = useState<SfxManifestDoc | null>(null);
  const [qaAuditManifest, setQaAuditManifest] = useState<QaAuditManifestDoc | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function bootstrap() {
      try {
        setLoading(true);
        setError(null);

        const [
          celRes,
          worldRes,
          animWorldRes,
          animPickupsRes,
          itemsRes,
          pixelFxRes,
          sysVfxRes,
          uiRes,
          sfxRes,
          qaRes,
        ] = await Promise.all([
          fetch('/assets/sprites/cel_manifest.json'),
          fetch('/assets/world/world_manifest.json'),
          fetch('/assets/world/animated_world_manifest.json'),
          fetch('/assets/items/animated_pickups_manifest.json'),
          fetch('/assets/items/items_manifest.json'),
          fetch('/assets/vfx/pixelfx_manifest.json'),
          fetch('/assets/vfx/system_vfx_manifest.json'),
          fetch('/assets/ui/ui_manifest.json'),
          fetch('/assets/audio/sfx_manifest.json'),
          fetch('/assets/qa_audit_manifest.json'),
        ]);

        if (!celRes.ok) throw new Error(`角色图集清单读取失败 (${celRes.status})`);
        if (!worldRes.ok) throw new Error(`地图清单读取失败 (${worldRes.status})`);
        if (!itemsRes.ok) throw new Error(`道具清单读取失败 (${itemsRes.status})`);

        const celJson = (await celRes.json()) as { actors?: CelActorSpec[] };
        const worldJson = (await worldRes.json()) as WorldManifestDoc;
        const animWorldJson = animWorldRes.ok
          ? ((await animWorldRes.json()) as AnimatedWorldManifestDoc)
          : null;
        const animPickupsJson = animPickupsRes.ok
          ? ((await animPickupsRes.json()) as AnimatedPickupsManifestDoc)
          : null;
        const itemsJson = (await itemsRes.json()) as ItemsManifestDoc;
        const pixelFxJson = pixelFxRes.ok ? ((await pixelFxRes.json()) as PixelFxManifestDoc) : null;
        const sysVfxJson = sysVfxRes.ok ? ((await sysVfxRes.json()) as PixelFxManifestDoc) : null;
        const uiJson = uiRes.ok ? ((await uiRes.json()) as UiAssetsManifestDoc) : null;
        const sfxJson = sfxRes.ok ? ((await sfxRes.json()) as SfxManifestDoc) : null;
        const qaJson = qaRes.ok ? ((await qaRes.json()) as QaAuditManifestDoc) : null;
        const actorList = celJson.actors ?? [];

        const sheetEntries = await Promise.all(
          actorList.map(async (actor) => {
            const [sheetRes, img] = await Promise.all([
              fetch(`/assets/sprites/${actor.json_file}`),
              loadImage(`/assets/sprites/${actor.file}`),
            ]);
            if (!sheetRes.ok) {
              throw new Error(`帧配置加载失败：${actor.json_file}`);
            }
            const sheetDoc = (await sheetRes.json()) as AsepriteSheetDoc;
            return { key: actor.key, sheetDoc, img };
          }),
        );

        if (cancelled) return;

        const nextSheets: Record<string, AsepriteSheetDoc> = {};
        const nextImages: Record<string, HTMLImageElement> = {};
        sheetEntries.forEach(({ key, sheetDoc, img }) => {
          nextSheets[key] = sheetDoc;
          nextImages[key] = img;
        });

        setActors(actorList);
        setSheets(nextSheets);
        setImages(nextImages);
        setWorldManifest(worldJson);
        setAnimatedWorldManifest(animWorldJson);
        setAnimatedPickupsManifest(animPickupsJson);
        setItemsManifest(itemsJson);
        setPixelFxManifest(pixelFxJson);
        setSystemVfxManifest(sysVfxJson);
        setUiManifest(uiJson);
        setSfxManifest(sfxJson);
        setQaAuditManifest(qaJson);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : '资源加载失败');
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    bootstrap();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="min-h-screen bg-[#080C0F] text-[#EDE6D6]">
      {/* Strict 3-Zone Top Bar */}
      <header className="sticky top-0 z-30 border-b border-[#1A262C] bg-[#080C0F]/92 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-8 px-6">
          {/* Zone 1: Wordmark */}
          <div className="flex items-baseline gap-3 whitespace-nowrap shrink-0">
            <span className="font-serif text-lg font-bold tracking-wide text-[#FAF6EA]">
              墨夜点灯人
            </span>
            <span className="hidden sm:inline text-xs font-mono text-[#8A9A94]">
              Godot 4.7.2 美术与动效工作台
            </span>
          </div>

          {/* Zone 2: Navigation */}
          <nav aria-label="主功能区" className="flex items-center gap-6">
            {NAV_TABS.map((tab) => {
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`relative py-5 text-sm font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                    active ? 'text-[#F5D98A]' : 'text-[#9AA8A1] hover:text-[#FAF6EA]'
                  }`}
                >
                  {tab.label}
                  {active && (
                    <span
                      aria-hidden="true"
                      className="absolute inset-x-0 bottom-0 h-0.5 bg-[#E8B34A]"
                    />
                  )}
                </button>
              );
            })}
          </nav>

          {/* Zone 3: Single Primary CTA */}
          <a
            href="/downloads/ink-night-godot-4.7.2-complete.zip"
            download
            className="inline-flex items-center gap-2 rounded-lg border border-[#E8B34A]/55 bg-[#E8B34A]/14 px-3.5 py-2 text-xs font-semibold text-[#F5D98A] transition-colors hover:bg-[#E8B34A] hover:text-[#080C0F] whitespace-nowrap shrink-0"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            <span>下载 Godot 工程包</span>
          </a>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-5">
        {loading ? (
          <div className="flex min-h-[420px] flex-col items-center justify-center rounded-2xl border border-[#1B272E] bg-[#0D1317] text-sm text-[#9AA8A1]">
            正在加载 15 套角色图集、动态环境与渡墨镇资源清单…
          </div>
        ) : error ? (
          <div className="rounded-2xl border border-[#7C1E10] bg-[#1A0D0C] p-6 text-sm text-[#FAF6EA]">
            <p className="font-semibold text-[#E4654A]">资源加载异常</p>
            <p className="mt-1 text-[#EDE6D6]">{error}</p>
          </div>
        ) : activeTab === 'vfx' ? (
          <AttackVfxStage actors={actors} sheets={sheets} images={images} />
        ) : activeTab === 'sprites' ? (
          <SpriteSequenceBoard actors={actors} sheets={sheets} images={images} />
        ) : activeTab === 'world' ? (
          <WorldAssetsBoard
            worldManifest={worldManifest}
            animatedWorldManifest={animatedWorldManifest}
            animatedPickupsManifest={animatedPickupsManifest}
            itemsManifest={itemsManifest}
            pixelFxManifest={pixelFxManifest}
          />
        ) : activeTab === 'system' ? (
          <SystemAndHudBoard
            actors={actors}
            sheets={sheets}
            images={images}
            systemVfxManifest={systemVfxManifest}
            uiManifest={uiManifest}
            sfxManifest={sfxManifest}
          />
        ) : (
          <LiveDioramaStage
            actors={actors}
            sheets={sheets}
            images={images}
            qaAuditManifest={qaAuditManifest}
          />
        )}
      </main>
    </div>
  );
};

export default App;
