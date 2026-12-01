import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  CheckCircle2,
  Compass,
  Download,
  Flame,
  Pause,
  Play,
  RefreshCw,
  Volume2,
  VolumeX,
} from 'lucide-react';
import type {
  AsepriteSheetDoc,
  CelActorSpec,
  QaAuditManifestDoc,
} from '../types/assets';
import {
  DIORAMA_H,
  DIORAMA_W,
  type DioramaFace,
  type DioramaRealm,
  createInitialDioramaState,
  getActivePlayerActorKey,
  stepDioramaState,
  toggleDioramaFace,
  toggleDioramaRealm,
  triggerDioramaAttack,
} from '../utils/dioramaSim';
import {
  PixelFxDualBuffer,
  renderActorPixelFxBack,
  renderActorPixelFxFront,
} from '../utils/pixelFxEngine';
import { renderSystemPixelFx, type SystemVfxId } from '../utils/systemVfxEngine';
import { ALL_SFX_KEYS, getActorSfxKey, playSfxPreview, preloadSfxBuffers } from '../utils/sfxPlayer';

interface LiveDioramaStageProps {
  actors: CelActorSpec[];
  sheets: Record<string, AsepriteSheetDoc>;
  images: Record<string, HTMLImageElement>;
  qaAuditManifest: QaAuditManifestDoc | null;
}

const SCENE_ASSET_PATHS: Record<string, string> = {
  town_bluestone: '/assets/world/tiles/town_bluestone.png',
  town_avenue: '/assets/world/tiles/town_avenue.png',
  spectral_cracked_stone: '/assets/world/tiles/spectral_cracked_stone.png',
  spectral_paper_ash: '/assets/world/tiles/spectral_paper_ash.png',
  wild_dark_pond_anim: '/assets/world/animated/wild_dark_pond_anim.png',
  spectral_styx_water_anim: '/assets/world/animated/spectral_styx_water_anim.png',
  ancestral_furnace_anim: '/assets/world/animated/ancestral_furnace_anim.png',
  street_lamp_post_anim: '/assets/world/animated/street_lamp_post_anim.png',
  ghost_market_stall_anim: '/assets/world/animated/ghost_market_stall_anim.png',
  bamboo_grove_anim: '/assets/world/animated/bamboo_grove_anim.png',
  oil_shop: '/assets/world/buildings/oil_shop.png',
  north_gate: '/assets/world/buildings/north_gate.png',
  spirit_gate: '/assets/world/landmarks/spirit_gate.png',
  stone_bridge: '/assets/world/landmarks/stone_bridge.png',
  styx_paper_bridge: '/assets/world/landmarks/styx_paper_bridge.png',
  xp_gem_small_anim: '/assets/items/animated/xp_gem_small_anim.png',
  xp_gem_large_anim: '/assets/items/animated/xp_gem_large_anim.png',
  oil_drop_vial_anim: '/assets/items/animated/oil_drop_vial_anim.png',
  magistrate_chest_anim: '/assets/items/animated/magistrate_chest_anim.png',
  portrait_mortal: '/assets/ui/portrait_mortal.png',
  portrait_sheng: '/assets/ui/portrait_sheng.png',
  portrait_dan: '/assets/ui/portrait_dan.png',
  hud_yinyang_compass: '/assets/ui/hud_yinyang_compass.png',
};

function resolveSheetFrames(
  sheet: AsepriteSheetDoc | undefined,
  action: string,
  dir: string,
): number[] {
  if (!sheet?.frames?.length) return [];
  const tags = sheet.meta?.frameTags ?? [];
  const candidates = [
    `${action}_${dir}`,
    `${action}_e`,
    `${action}_s`,
    `move_${dir}`,
    `idle_${dir}`,
    `idle_s`,
  ];
  for (const name of candidates) {
    const found = tags.find((t) => t.name === name);
    if (found) {
      if (Array.isArray(found.frames) && found.frames.length > 0) return found.frames;
      const out: number[] = [];
      for (let i = found.from; i <= found.to; i += 1) {
        if (i >= 0 && i < sheet.frames.length) out.push(i);
      }
      if (out.length > 0) return out;
    }
  }
  return [0];
}

function drawActorOnDiorama(
  ctx: CanvasRenderingContext2D,
  sheet: AsepriteSheetDoc | undefined,
  img: HTMLImageElement | undefined,
  action: string,
  dir: string,
  time: number,
  x: number,
  y: number,
  scale: number,
  flash: number,
): void {
  if (!sheet || !img || !img.complete || img.naturalWidth === 0) return;
  const indices = resolveSheetFrames(sheet, action, dir);
  if (indices.length === 0) return;
  const fps = action === 'attack' ? 12 : action === 'move' ? 10 : 6;
  const fi = indices[Math.floor(time * fps) % indices.length];
  const fr = sheet.frames[fi] ?? sheet.frames[0];
  if (!fr) return;

  const px = fr.pivot_x ?? fr.frame.w * 0.5;
  const py = fr.pivot_y ?? fr.frame.h * 0.88;
  const dw = Math.round(fr.frame.w * scale);
  const dh = Math.round(fr.frame.h * scale);

  // Contact shadow
  ctx.fillStyle = 'rgba(4, 7, 10, 0.52)';
  ctx.beginPath();
  ctx.ellipse(x, y + 4, Math.max(16, dw * 0.24), Math.max(6, dw * 0.09), 0, 0, Math.PI * 2);
  ctx.fill();

  ctx.save();
  ctx.imageSmoothingEnabled = false;
  if (flash > 0.1) {
    ctx.filter = 'brightness(1.85)';
  }
  ctx.drawImage(
    img,
    fr.frame.x,
    fr.frame.y,
    fr.frame.w,
    fr.frame.h,
    Math.round(x - px * scale),
    Math.round(y - py * scale),
    dw,
    dh,
  );
  ctx.restore();
}

export const LiveDioramaStage: React.FC<LiveDioramaStageProps> = ({
  actors,
  sheets,
  images,
  qaAuditManifest,
}) => {
  const [realm, setRealm] = useState<DioramaRealm>('mortal');
  const [face, setFace] = useState<DioramaFace>('sheng');
  const [autoPatrol, setAutoPatrol] = useState<boolean>(true);
  const [soundEnabled, setSoundEnabled] = useState<boolean>(false);
  const [oilPct, setOilPct] = useState<number>(84);
  const [xpCount, setXpCount] = useState<number>(12);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const simRef = useRef(createInitialDioramaState());
  const keysRef = useRef<Set<string>>(new Set());
  const autoPatrolRef = useRef<boolean>(autoPatrol);
  const soundEnabledRef = useRef<boolean>(soundEnabled);
  const sceneImagesRef = useRef<Record<string, HTMLImageElement>>({});
  const pixelBufRef = useRef<PixelFxDualBuffer | null>(null);
  const actorMapRef = useRef<Record<string, CelActorSpec>>({});

  autoPatrolRef.current = autoPatrol;
  soundEnabledRef.current = soundEnabled;
  actorMapRef.current = Object.fromEntries(actors.map((a) => [a.key, a]));

  // Preload diorama scene textures
  useEffect(() => {
    const loaded: Record<string, HTMLImageElement> = {};
    Object.entries(SCENE_ASSET_PATHS).forEach(([key, src]) => {
      const img = new Image();
      img.crossOrigin = 'anonymous';
      img.src = src;
      loaded[key] = img;
    });
    sceneImagesRef.current = loaded;
  }, []);

  const handleFlipRealm = useCallback(() => {
    const res = toggleDioramaRealm(simRef.current);
    simRef.current = res.state;
    setRealm(res.state.realm);
    if (soundEnabledRef.current) {
      playSfxPreview(res.sfxKey);
    }
  }, []);

  const handleToggleFace = useCallback(() => {
    const res = toggleDioramaFace(simRef.current);
    simRef.current = res.state;
    setRealm(res.state.realm);
    setFace(res.state.face);
    if (soundEnabledRef.current) {
      playSfxPreview(res.sfxKey);
    }
  }, []);

  const handleAttack = useCallback(() => {
    const res = triggerDioramaAttack(simRef.current);
    simRef.current = res.state;
    if (soundEnabledRef.current) {
      playSfxPreview(getActorSfxKey(res.actorKey));
    }
  }, []);

  // Keyboard bindings for interactive walk / flip / face / attack
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA')) return;
      const k = e.key.toLowerCase();
      if (['w', 'a', 's', 'd', 'arrowup', 'arrowdown', 'arrowleft', 'arrowright'].includes(k)) {
        keysRef.current.add(k);
        if (k.startsWith('arrow')) e.preventDefault();
      } else if (e.code === 'Space') {
        e.preventDefault();
        handleFlipRealm();
      } else if (k === 'q') {
        handleToggleFace();
      } else if (k === 'j') {
        handleAttack();
      }
    };
    const onKeyUp = (e: KeyboardEvent) => {
      keysRef.current.delete(e.key.toLowerCase());
    };
    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      window.removeEventListener('keyup', onKeyUp);
    };
  }, [handleAttack, handleFlipRealm, handleToggleFace]);

  // 60fps real-time diorama simulation + Y-sorted rendering
  useEffect(() => {
    let rafId = 0;
    let lastTs = performance.now();
    let lastOil = Math.round(simRef.current.lanternOil);
    let lastXp = simRef.current.xpCount;

    const tick = (now: number) => {
      const dt = Math.min(0.05, Math.max(0.001, (now - lastTs) / 1000));
      lastTs = now;

      const keys = keysRef.current;
      let mx = 0;
      let my = 0;
      if (keys.has('a') || keys.has('arrowleft')) mx -= 1;
      if (keys.has('d') || keys.has('arrowright')) mx += 1;
      if (keys.has('w') || keys.has('arrowup')) my -= 1;
      if (keys.has('s') || keys.has('arrowdown')) my += 1;

      const stepped = stepDioramaState(
        simRef.current,
        { moveX: mx, moveY: my, autoPatrol: autoPatrolRef.current },
        dt,
      );
      simRef.current = stepped.state;
      if (stepped.pickedUp && soundEnabledRef.current) {
        playSfxPreview(
          stepped.pickedUp === 'oil_drop_vial_anim'
            ? 'oil_refill'
            : stepped.pickedUp === 'magistrate_chest_anim'
              ? 'level'
              : 'xp',
        );
      }

      const nextOil = Math.round(stepped.state.lanternOil);
      if (nextOil !== lastOil) {
        lastOil = nextOil;
        setOilPct(nextOil);
      }
      if (stepped.state.xpCount !== lastXp) {
        lastXp = stepped.state.xpCount;
        setXpCount(lastXp);
      }

      const canvas = canvasRef.current;
      if (canvas) {
        const ctx = canvas.getContext('2d');
        if (ctx) {
          const st = simRef.current;
          const tex = sceneImagesRef.current;
          const isMortal = st.realm === 'mortal';

          // 1) Seamless tiled ground (64×64 native tiles)
          const groundTex = isMortal ? tex.town_bluestone : tex.spectral_cracked_stone;
          const pathTex = isMortal ? tex.town_avenue : tex.spectral_paper_ash;
          ctx.fillStyle = isMortal ? '#0C1216' : '#070B0E';
          ctx.fillRect(0, 0, DIORAMA_W, DIORAMA_H);
          ctx.imageSmoothingEnabled = false;

          if (groundTex?.complete && groundTex.naturalWidth > 0) {
            for (let ty = 64; ty < DIORAMA_H; ty += 64) {
              for (let tx = 0; tx < DIORAMA_W; tx += 64) {
                ctx.drawImage(groundTex, tx, ty, 64, 64);
              }
            }
          }
          // Central lantern avenue strip
          if (pathTex?.complete && pathTex.naturalWidth > 0) {
            for (let tx = 0; tx < DIORAMA_W; tx += 64) {
              ctx.drawImage(pathTex, tx, 232, 64, 64);
            }
          }

          // 2) Animated 4-frame canal water band along northern bank
          const waterTex = isMortal ? tex.wild_dark_pond_anim : tex.spectral_styx_water_anim;
          if (waterTex?.complete && waterTex.naturalWidth > 0) {
            const wfi = Math.floor(st.time * 5) % 4;
            for (let tx = 0; tx < DIORAMA_W; tx += 64) {
              ctx.drawImage(waterTex, wfi * 64, 0, 64, 64, tx, 0, 64, 64);
              ctx.drawImage(waterTex, wfi * 64, 0, 64, 64, tx, 56, 64, 42);
            }
          }

          // Stone / Paper Bridge spanning canal
          const bridgeTex = isMortal ? tex.stone_bridge : tex.styx_paper_bridge;
          if (bridgeTex?.complete && bridgeTex.naturalWidth > 0) {
            ctx.drawImage(bridgeTex, Math.round(DIORAMA_W * 0.5 - 64), 16, 128, 96);
          }

          // Subtle ink atmosphere tint so sprites & glowing FX pop crisply
          ctx.fillStyle = isMortal ? 'rgba(9, 14, 18, 0.34)' : 'rgba(6, 11, 14, 0.44)';
          ctx.fillRect(0, 0, DIORAMA_W, DIORAMA_H);

          // 3) Animated 4-frame glowing levitation pickups
          st.pickups.forEach((p) => {
            if (p.respawnTimer > 0) return;
            const pImg = tex[p.animId];
            if (pImg?.complete && pImg.naturalWidth > 0) {
              const pfi = Math.floor((st.time + p.id * 0.25) * 7) % 4;
              ctx.drawImage(pImg, pfi * 64, 0, 64, 64, Math.round(p.x - 24), Math.round(p.y - 34), 48, 48);
            }
          });

          // 4) Dual-Buffer PixelFX Back Layer
          if (!pixelBufRef.current) {
            pixelBufRef.current = new PixelFxDualBuffer(DIORAMA_W, DIORAMA_H, 3);
          }
          const buf = pixelBufRef.current;
          if (st.effects.length > 0) {
            buf.clear();
            st.effects.forEach((fx) => {
              const prog = Math.min(1, fx.elapsed / Math.max(0.01, fx.duration));
              if (fx.kind === 'attack') {
                renderActorPixelFxBack(buf, {
                  actorKey: fx.actorOrSysId,
                  progress: prog,
                  originX: fx.x,
                  originY: fx.y,
                  targetX: fx.targetX,
                  targetY: fx.targetY,
                  sweepSign: 1,
                  seed: fx.seed,
                });
              }
            });
            buf.compositeTo(ctx);
          }

          // 5) Y-sorted World Props, Buildings, Enemies & Player
          type RenderItem = { y: number; draw: () => void };
          const drawList: RenderItem[] = [];

          // Realm-aware landmarks & animated environment strips
          if (isMortal) {
            drawList.push({
              y: 168,
              draw: () => {
                if (tex.oil_shop?.complete && tex.oil_shop.naturalWidth > 0) {
                  ctx.drawImage(tex.oil_shop, 52, 46, 144, 144);
                }
              },
            });
            drawList.push({
              y: 166,
              draw: () => {
                if (tex.north_gate?.complete && tex.north_gate.naturalWidth > 0) {
                  ctx.drawImage(tex.north_gate, 718, 44, 148, 148);
                }
              },
            });
            // Central 4-frame animated Ancestral Furnace
            drawList.push({
              y: 222,
              draw: () => {
                const fImg = tex.ancestral_furnace_anim;
                if (fImg?.complete && fImg.naturalWidth > 0) {
                  const ffi = Math.floor(st.time * 6) % 4;
                  const glow = ctx.createRadialGradient(460, 194, 8, 460, 194, 96);
                  glow.addColorStop(0, 'rgba(232, 179, 74, 0.28)');
                  glow.addColorStop(1, 'rgba(232, 179, 74, 0)');
                  ctx.fillStyle = glow;
                  ctx.beginPath();
                  ctx.arc(460, 194, 96, 0, Math.PI * 2);
                  ctx.fill();
                  ctx.drawImage(fImg, ffi * 192, 0, 192, 192, 460 - 68, 222 - 122, 136, 136);
                }
              },
            });
            // Two 4-frame animated Street Lamp Posts
            [248, 662].forEach((lx, idx) => {
              drawList.push({
                y: 212,
                draw: () => {
                  const lImg = tex.street_lamp_post_anim;
                  if (lImg?.complete && lImg.naturalWidth > 0) {
                    const lfi = Math.floor((st.time + idx * 0.3) * 6) % 4;
                    ctx.drawImage(lImg, lfi * 96, 0, 96, 96, lx - 38, 212 - 82, 76, 76);
                  }
                },
              });
            });
          } else {
            // Spectral Realm: Ghost Market Stall + Spirit Gate + Swaying Bamboo Groves
            drawList.push({
              y: 176,
              draw: () => {
                const gImg = tex.ghost_market_stall_anim;
                if (gImg?.complete && gImg.naturalWidth > 0) {
                  const gfi = Math.floor(st.time * 6) % 4;
                  ctx.drawImage(gImg, gfi * 160, 0, 160, 160, 68, 176 - 128, 136, 136);
                }
              },
            });
            drawList.push({
              y: 170,
              draw: () => {
                if (tex.spirit_gate?.complete && tex.spirit_gate.naturalWidth > 0) {
                  ctx.drawImage(tex.spirit_gate, 720, 48, 144, 144);
                }
              },
            });
            [
              { x: 266, y: 196 },
              { x: 650, y: 196 },
            ].forEach((b, idx) => {
              drawList.push({
                y: b.y,
                draw: () => {
                  const bImg = tex.bamboo_grove_anim;
                  if (bImg?.complete && bImg.naturalWidth > 0) {
                    const bfi = Math.floor((st.time + idx * 0.4) * 5) % 4;
                    ctx.drawImage(bImg, bfi * 144, 0, 144, 144, b.x - 56, b.y - 108, 112, 112);
                  }
                },
              });
            });
          }

          // Enemies
          st.enemies.forEach((en) => {
            const spec = actorMapRef.current[en.actorKey];
            const sc = (spec?.scale ?? 1.2) * 0.92;
            drawList.push({
              y: en.y,
              draw: () => {
                drawActorOnDiorama(
                  ctx,
                  sheets[en.actorKey],
                  images[en.actorKey],
                  'move',
                  en.facingDir,
                  st.time + en.phase,
                  en.x,
                  en.y,
                  sc,
                  en.flash,
                );
              },
            });
          });

          // Player
          const playerKey = getActivePlayerActorKey(st);
          const playerAction = st.attackTimer > 0 ? 'attack' : st.isMoving ? 'move' : 'idle';
          drawList.push({
            y: st.playerY,
            draw: () => {
              // Warm lantern or spectral aura under player
              const aura = ctx.createRadialGradient(
                st.playerX,
                st.playerY - 12,
                6,
                st.playerX,
                st.playerY - 12,
                isMortal ? 112 : 98,
              );
              aura.addColorStop(
                0,
                isMortal
                  ? 'rgba(232, 179, 74, 0.24)'
                  : st.face === 'dan'
                    ? 'rgba(136, 226, 202, 0.22)'
                    : 'rgba(237, 230, 214, 0.18)',
              );
              aura.addColorStop(1, 'rgba(0, 0, 0, 0)');
              ctx.fillStyle = aura;
              ctx.beginPath();
              ctx.arc(st.playerX, st.playerY - 12, 112, 0, Math.PI * 2);
              ctx.fill();

              drawActorOnDiorama(
                ctx,
                sheets[playerKey],
                images[playerKey],
                playerAction,
                st.playerDir,
                st.attackTimer > 0 ? st.attackDuration - st.attackTimer : st.time,
                st.playerX,
                st.playerY,
                1.12,
                0,
              );
            },
          });

          drawList.sort((a, b) => a.y - b.y);
          drawList.forEach((item) => item.draw());

          // 6) Dual-Buffer PixelFX Front Layer + System VFX
          if (st.effects.length > 0) {
            buf.clear();
            st.effects.forEach((fx) => {
              const prog = Math.min(1, fx.elapsed / Math.max(0.01, fx.duration));
              if (fx.kind === 'attack') {
                const followPlayer = fx.actorOrSysId === 'player_sheng' || fx.actorOrSysId === 'player_dan';
                renderActorPixelFxFront(buf, {
                  actorKey: fx.actorOrSysId,
                  progress: prog,
                  originX: followPlayer ? st.playerX : fx.x,
                  originY: followPlayer ? st.playerY : fx.y,
                  targetX: fx.targetX,
                  targetY: fx.targetY,
                  sweepSign: 1,
                  seed: fx.seed,
                });
              } else {
                renderSystemPixelFx(buf, {
                  id: fx.actorOrSysId as SystemVfxId,
                  progress: prog,
                  cx: fx.x,
                  cy: fx.y - 16,
                  width: DIORAMA_W,
                  height: DIORAMA_H,
                  seed: fx.seed,
                });
              }
            });
            buf.compositeTo(ctx);
          }

          // 7) Floating Damage / Pickup Labels
          st.floats.forEach((fl) => {
            const alpha = Math.max(0, 1 - fl.elapsed / Math.max(0.01, fl.duration));
            ctx.save();
            ctx.globalAlpha = alpha;
            ctx.font = '700 13px ui-monospace, SFMono-Regular, Menlo, monospace';
            ctx.textAlign = 'center';
            ctx.fillStyle = '#080C0F';
            ctx.fillText(fl.text, fl.x + 1, fl.y + 1);
            ctx.fillStyle = fl.color;
            ctx.fillText(fl.text, fl.x, fl.y);
            ctx.restore();
          });

          // 8) Minimal In-Canvas Pixel Portrait + Oil Gauge + Realm Watermark
          const portKey = isMortal
            ? 'portrait_mortal'
            : st.face === 'sheng'
              ? 'portrait_sheng'
              : 'portrait_dan';
          const portImg = tex[portKey];
          ctx.fillStyle = 'rgba(8, 12, 15, 0.78)';
          ctx.fillRect(14, 14, 212, 58);
          ctx.strokeStyle = isMortal ? 'rgba(232, 179, 74, 0.5)' : 'rgba(136, 226, 202, 0.5)';
          ctx.lineWidth = 1;
          ctx.strokeRect(14, 14, 212, 58);
          if (portImg?.complete && portImg.naturalWidth > 0) {
            ctx.drawImage(portImg, 20, 19, 48, 48);
          }
          ctx.fillStyle = '#FAF6EA';
          ctx.font = '600 12px "Noto Serif SC", serif';
          ctx.fillText(
            isMortal ? '提灯少年 · 凡界渡墨镇' : st.face === 'sheng' ? '武生阳面 · 诡界' : '青衣旦阴面 · 诡界',
            76,
            34,
          );
          ctx.fillStyle = '#18242B';
          ctx.fillRect(76, 44, 136, 8);
          ctx.fillStyle = st.lanternOil < 28 ? '#E4654A' : '#E8B34A';
          ctx.fillRect(76, 44, Math.round((st.lanternOil / 100) * 136), 8);
          ctx.fillStyle = '#9AA8A1';
          ctx.font = '10px ui-monospace, SFMono-Regular, Menlo, monospace';
          ctx.fillText(`灯油 ${Math.round(st.lanternOil)}% · 墨魄 ${st.xpCount}`, 76, 64);

          // Yin-Yang Compass top-right inside canvas
          const compImg = tex.hud_yinyang_compass;
          if (compImg?.complete && compImg.naturalWidth > 0) {
            ctx.save();
            ctx.translate(DIORAMA_W - 38, 38);
            if (!isMortal && st.face === 'dan') {
              ctx.rotate(Math.PI);
            }
            ctx.drawImage(compImg, -22, -22, 44, 44);
            ctx.restore();
          }
        }
      }

      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [images, sheets]);

  return (
    <section className="space-y-8">
      {/* Phase 4A: Interactive Dual-Realm Ink-Night Scene Composition & Playable Preview */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-baseline gap-3">
              <h1 className="text-2xl font-bold tracking-tight text-[#FAF6EA]">
                双界同址异化 · 实机合景预演
              </h1>
              <span className="text-xs font-mono text-[#88E2CA]">
                {realm === 'mortal'
                  ? '当前：凡界渡墨镇（祖火坛 / 街灯 / 白昼山妖）'
                  : face === 'sheng'
                    ? '当前：诡界阳面 · 武生（冥河 / 鬼市 / 纸扎判官）'
                    : '当前：诡界阴面 · 青衣旦（冥河 / 鬼市 / 纸扎判官）'}
              </span>
            </div>
            <p className="mt-1 text-sm text-[#9AA8A1]">
              集成无缝砖瓦、4 帧动态环境、4 帧浮光掉落、Y 轴遮挡排序、双缓冲 PixelFX、像素头像 HUD 与 16 组原声 WAV 的全要素同屏验证台
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleAttack}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#E8B34A] px-3.5 py-2 text-xs font-semibold text-[#080C0F] transition-colors hover:bg-[#F5D98A] whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Flame className="h-3.5 w-3.5" aria-hidden="true" />
              <span>释放招式 [J]</span>
            </button>

            <button
              type="button"
              onClick={handleFlipRealm}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E8B34A]/50 bg-[#E8B34A]/15 px-3.5 py-2 text-xs font-medium text-[#F5D98A] transition-colors hover:bg-[#E8B34A]/25 whitespace-nowrap shrink-0 cursor-pointer"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{realm === 'mortal' ? '翻入诡界 [Space]' : '重返凡界 [Space]'}</span>
            </button>

            <button
              type="button"
              onClick={handleToggleFace}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#24343B] bg-[#0E151A] px-3.5 py-2 text-xs font-medium text-[#EDE6D6] transition-colors hover:border-[#88E2CA]/55 hover:text-[#88E2CA] whitespace-nowrap shrink-0 cursor-pointer"
            >
              <Compass className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{realm === 'mortal' || face === 'sheng' ? '切青衣旦 [Q]' : '切武生 [Q]'}</span>
            </button>

            <button
              type="button"
              onClick={() => setAutoPatrol((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                autoPatrol
                  ? 'border-[#E8B34A]/40 bg-[#141E24] text-[#F5D98A]'
                  : 'border-[#24343B] bg-[#0E151A] text-[#B9B09A] hover:text-[#FAF6EA]'
              }`}
            >
              {autoPatrol ? <Pause className="h-3.5 w-3.5" aria-hidden="true" /> : <Play className="h-3.5 w-3.5" aria-hidden="true" />}
              <span>{autoPatrol ? '自动巡游：开' : '自动巡游：关'}</span>
            </button>

            <button
              type="button"
              onClick={() => {
                const next = !soundEnabled;
                setSoundEnabled(next);
                soundEnabledRef.current = next;
                if (next) {
                  preloadSfxBuffers(ALL_SFX_KEYS);
                  playSfxPreview('night_bell');
                }
              }}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-medium transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                soundEnabled
                  ? 'border-[#88E2CA]/55 bg-[#88E2CA]/15 text-[#88E2CA]'
                  : 'border-[#24343B] bg-[#0E151A] text-[#B9B09A] hover:text-[#FAF6EA]'
              }`}
            >
              {soundEnabled ? <Volume2 className="h-3.5 w-3.5" aria-hidden="true" /> : <VolumeX className="h-3.5 w-3.5" aria-hidden="true" />}
              <span>{soundEnabled ? '声画联动：开' : '声画联动：关'}</span>
            </button>
          </div>
        </div>

        <div className="overflow-hidden rounded-2xl border border-[#1F2D34] bg-[#080C0F]">
          <canvas
            ref={canvasRef}
            width={DIORAMA_W}
            height={DIORAMA_H}
            onClick={handleAttack}
            className="block w-full h-auto cursor-crosshair select-none [image-rendering:pixelated]"
            aria-label="墨夜点灯人双界实机合景互动预览画布"
          />
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#1A262C] bg-[#0B1115] px-5 py-3 text-xs text-[#9AA8A1]">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[#EDE6D6] font-medium">操作说明</span>
              <span aria-hidden="true">·</span>
              <span>WASD / 方向键自由走位拾取浮光墨魄与灯油 · 点击画布或按 J 释放招式 · Space 双界翻卷 · Q 生旦变脸</span>
            </div>
            <div className="flex items-center gap-2 font-mono tabular-nums">
              <span>灯油 {oilPct}%</span>
              <span aria-hidden="true">·</span>
              <span>已拾取墨魄 {xpCount}</span>
            </div>
          </div>
        </div>
      </div>

      {/* Phase 4B: Full-Asset QA Integrity & Godot 4.7.2 Wiring Readiness Report */}
      {qaAuditManifest && (
        <div className="space-y-5 border-t border-[#1D2A31] pt-7">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-baseline gap-3">
                <h2 className="text-xl font-semibold text-[#FAF6EA]">
                  全量资产 QA 巡检与 Godot {qaAuditManifest.godot_target} 实机接线验收
                </h2>
                <span className="text-xs font-mono text-[#88E2CA]">
                  {qaAuditManifest.categories_passed}/{qaAuditManifest.categories_total} 项全部通过 · 已核验 {qaAuditManifest.total_assets} 项原生资产
                </span>
              </div>
              <p className="mt-1 text-sm text-[#9AA8A1]">
                自动核验全部 PNG 规格尺寸、透明通道、零朱砂锁盘纪律、44.1kHz PCM16 WAV 头与 Godot 运行时脚本绑定
              </p>
            </div>
            <a
              href="/downloads/ink-night-godot-4.7.2-complete.zip"
              download
              className="inline-flex items-center gap-2 rounded-lg bg-[#E8B34A] px-4 py-2 text-xs font-semibold text-[#080C0F] transition-colors hover:bg-[#F5D98A] whitespace-nowrap shrink-0"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>下载全量验收工程包（ZIP）</span>
            </a>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {qaAuditManifest.categories.map((cat) => (
              <div
                key={cat.id}
                className="flex flex-col rounded-xl border border-[#1E2B32] bg-[#0E1418] p-4"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h3 className="text-sm font-semibold text-[#FAF6EA] truncate">{cat.name}</h3>
                    <div className="mt-1 flex items-baseline gap-1.5 font-mono tabular-nums">
                      <span className="text-lg font-bold text-[#F5D98A]">{cat.count}</span>
                      <span className="text-xs text-[#9AA8A1]">{cat.unit}</span>
                    </div>
                  </div>
                  <CheckCircle2
                    className={`h-5 w-5 shrink-0 ${cat.passed ? 'text-[#88E2CA]' : 'text-[#E4654A]'}`}
                    aria-label={cat.passed ? '巡检通过' : '存在异常'}
                  />
                </div>
                <p className="mt-2.5 text-xs leading-relaxed text-[#8A9A94]">{cat.detail}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
};
