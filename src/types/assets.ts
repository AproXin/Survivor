export interface CelActorSpec {
  key: string;
  name: string;
  role: string;
  category: 'hero' | 'day_enemy' | 'day_elite' | 'night_enemy' | 'night_elite' | 'boss' | 'npc';
  size: number;
  scale: number;
  offset_y: number;
  fps: number;
  directions: string[];
  direction_count: number;
  cel_path: string;
  aseprite_json: string;
  qa_json: string;
  file: string;
  json_file: string;
  allow_vermilion: boolean;
  effective_height_px?: number;
}

export interface AsepriteFrameEntry {
  filename: string;
  frame: { x: number; y: number; w: number; h: number };
  duration: number;
  pivot_x?: number;
  pivot_y?: number;
}

export interface AsepriteTagEntry {
  name: string;
  from: number;
  to: number;
  direction?: string;
  frames?: number[];
}

export interface AttackOriginEntry {
  pivot_x: number;
  pivot_y: number;
  idle_ref_x: number;
  idle_ref_y: number;
  entry_drift_x: number;
  entry_drift_y: number;
}

export interface AsepriteSheetDoc {
  frames: AsepriteFrameEntry[];
  meta?: {
    frameTags?: AsepriteTagEntry[];
    anchor?: { x: number; y: number };
    attack_origin?: Record<string, AttackOriginEntry>;
  };
}

export interface WorldAssetEntry {
  id: string;
  name: string;
  en: string;
  zone?: string;
  category?: string;
  size: number;
  file: string;
  res_path: string;
  desc: string;
}

export interface WorldManifestDoc {
  version: string;
  safe_zone_bounds: { x: number; y: number; w: number; h: number };
  tiles: WorldAssetEntry[];
  buildings: WorldAssetEntry[];
  props: WorldAssetEntry[];
  landmarks: WorldAssetEntry[];
}

export interface AnimatedWorldEntry {
  id: string;
  name: string;
  zone: string;
  file: string;
  res_path: string;
  frame_w: number;
  frame_h: number;
  frames: number;
  fps: number;
  desc: string;
}

export interface AnimatedWorldManifestDoc {
  version: string;
  items: AnimatedWorldEntry[];
}

export interface ItemsManifestDoc {
  version: string;
  upgrades: WorldAssetEntry[];
  pickups: WorldAssetEntry[];
}

export interface PixelFxAssetEntry {
  id: string;
  actor: string;
  name: string;
  file: string;
  res_path: string;
  frame_size: number;
  frames: number;
  fps: number;
  allow_vermilion: boolean;
  desc: string;
}

export interface PixelFxManifestDoc {
  version: string;
  inspired_by: string;
  effects: PixelFxAssetEntry[];
}

export interface UiAssetEntry {
  id: string;
  name: string;
  kind: 'portrait' | 'hud';
  file: string;
  res_path: string;
  width: number;
  height: number;
  desc: string;
}

export interface UiAssetsManifestDoc {
  version: string;
  portraits: UiAssetEntry[];
  hud_slices: UiAssetEntry[];
}

export interface AnimatedPickupEntry {
  id: string;
  source_id: string;
  name: string;
  file: string;
  res_path: string;
  frame_w: number;
  frame_h: number;
  frames: number;
  fps: number;
  allow_vermilion: boolean;
  desc: string;
}

export interface AnimatedPickupsManifestDoc {
  version: string;
  items: AnimatedPickupEntry[];
}

export interface SfxEntry {
  key: string;
  id: string;
  name: string;
  category: 'combat' | 'system' | 'elite';
  file: string;
  res_path: string;
  duration_ms: number;
  sample_rate: number;
  waveform: number[];
  desc: string;
}

export interface SfxManifestDoc {
  version: string;
  format: string;
  items: SfxEntry[];
}

export interface QaAuditCategory {
  id: string;
  name: string;
  count: number;
  unit: string;
  detail: string;
  passed: boolean;
  issues: string[];
}

export interface QaAuditManifestDoc {
  version: string;
  godot_target: string;
  generated_at: string;
  all_passed: boolean;
  total_assets: number;
  categories_passed: number;
  categories_total: number;
  categories: QaAuditCategory[];
}


