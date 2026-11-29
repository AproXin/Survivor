export interface CelActorSpec {
  key: string;
  name: string;
  role: string;
  category: 'hero' | 'day_enemy' | 'day_elite' | 'night_enemy' | 'boss';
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

export interface AsepriteSheetDoc {
  frames: AsepriteFrameEntry[];
  meta?: {
    frameTags?: AsepriteTagEntry[];
    anchor?: { x: number; y: number };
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
