import type { SystemVfxId } from './systemVfxEngine';

export type DioramaRealm = 'mortal' | 'spectral';
export type DioramaFace = 'sheng' | 'dan';

export interface DioramaEnemy {
  id: number;
  actorKey: string;
  name: string;
  x: number;
  y: number;
  homeX: number;
  homeY: number;
  phase: number;
  facingDir: 's' | 'e' | 'n' | 'w';
  flash: number;
  knockVx: number;
  knockVy: number;
}

export interface DioramaPickup {
  id: number;
  animId: 'xp_gem_small_anim' | 'xp_gem_large_anim' | 'oil_drop_vial_anim' | 'magistrate_chest_anim';
  x: number;
  y: number;
  respawnTimer: number;
}

export interface DioramaEffectBurst {
  id: number;
  kind: 'attack' | 'system';
  actorOrSysId: string;
  x: number;
  y: number;
  targetX: number;
  targetY: number;
  elapsed: number;
  duration: number;
  seed: number;
}

export interface DioramaFloatLabel {
  id: number;
  x: number;
  y: number;
  text: string;
  color: string;
  elapsed: number;
  duration: number;
}

export interface DioramaInput {
  moveX: number;
  moveY: number;
  autoPatrol: boolean;
}

export interface DioramaState {
  time: number;
  realm: DioramaRealm;
  face: DioramaFace;
  playerX: number;
  playerY: number;
  playerDir: 's' | 'se' | 'e' | 'ne' | 'n' | 'nw' | 'w' | 'sw';
  isMoving: boolean;
  attackTimer: number;
  attackDuration: number;
  lanternOil: number;
  xpCount: number;
  nextId: number;
  enemies: DioramaEnemy[];
  pickups: DioramaPickup[];
  effects: DioramaEffectBurst[];
  floats: DioramaFloatLabel[];
}

export const DIORAMA_W = 920;
export const DIORAMA_H = 440;
export const DIORAMA_BOUNDS = { minX: 88, maxX: 832, minY: 138, maxY: 386 };

export function vectorTo8Dir(dx: number, dy: number): DioramaState['playerDir'] {
  if (Math.hypot(dx, dy) < 0.05) return 's';
  const angle = Math.atan2(dy, dx);
  const oct = Math.round(angle / (Math.PI / 4)) & 7;
  switch (oct) {
    case 0:
      return 'e';
    case 1:
      return 'se';
    case 2:
      return 's';
    case 3:
      return 'sw';
    case 4:
      return 'w';
    case 5:
      return 'nw';
    case 6:
      return 'n';
    default:
      return 'ne';
  }
}

export function vectorTo4Dir(dx: number, dy: number): DioramaEnemy['facingDir'] {
  if (Math.abs(dx) >= Math.abs(dy)) {
    return dx >= 0 ? 'e' : 'w';
  }
  return dy >= 0 ? 's' : 'n';
}

export function buildRealmEnemies(realm: DioramaRealm): DioramaEnemy[] {
  if (realm === 'mortal') {
    return [
      { id: 1, actorKey: 'wolf', name: '山狼', x: 670, y: 205, homeX: 670, homeY: 205, phase: 0.4, facingDir: 'w', flash: 0, knockVx: 0, knockVy: 0 },
      { id: 2, actorKey: 'boar', name: '野猪', x: 745, y: 318, homeX: 745, homeY: 318, phase: 1.7, facingDir: 'w', flash: 0, knockVx: 0, knockVy: 0 },
      { id: 3, actorKey: 'treant', name: '树妖', x: 215, y: 332, homeX: 215, homeY: 332, phase: 3.1, facingDir: 'e', flash: 0, knockVx: 0, knockVy: 0 },
      { id: 4, actorKey: 'white_stranger', name: '白衣陌生人', x: 760, y: 165, homeX: 760, homeY: 165, phase: 4.5, facingDir: 's', flash: 0, knockVx: 0, knockVy: 0 },
    ];
  }
  return [
    { id: 11, actorKey: 'ghost', name: '游魂', x: 650, y: 196, homeX: 650, homeY: 196, phase: 0.6, facingDir: 'w', flash: 0, knockVx: 0, knockVy: 0 },
    { id: 12, actorKey: 'jiangshi', name: '行尸', x: 740, y: 314, homeX: 740, homeY: 314, phase: 2.1, facingDir: 'w', flash: 0, knockVx: 0, knockVy: 0 },
    { id: 13, actorKey: 'wisp_caster', name: '幽灯咒师', x: 208, y: 325, homeX: 208, homeY: 325, phase: 3.4, facingDir: 'e', flash: 0, knockVx: 0, knockVy: 0 },
    { id: 14, actorKey: 'boss_magistrate', name: '纸扎判官', x: 755, y: 238, homeX: 755, homeY: 238, phase: 4.8, facingDir: 'w', flash: 0, knockVx: 0, knockVy: 0 },
  ];
}

export function createInitialDioramaState(): DioramaState {
  return {
    time: 0,
    realm: 'mortal',
    face: 'sheng',
    playerX: 430,
    playerY: 274,
    playerDir: 'e',
    isMoving: false,
    attackTimer: 0,
    attackDuration: 0.65,
    lanternOil: 84,
    xpCount: 12,
    nextId: 100,
    enemies: buildRealmEnemies('mortal'),
    pickups: [
      { id: 1, animId: 'xp_gem_small_anim', x: 320, y: 245, respawnTimer: 0 },
      { id: 2, animId: 'xp_gem_large_anim', x: 560, y: 326, respawnTimer: 0 },
      { id: 3, animId: 'oil_drop_vial_anim', x: 350, y: 344, respawnTimer: 0 },
      { id: 4, animId: 'magistrate_chest_anim', x: 610, y: 202, respawnTimer: 0 },
    ],
    effects: [],
    floats: [],
  };
}

export function getActivePlayerActorKey(state: Pick<DioramaState, 'realm' | 'face'>): string {
  if (state.realm === 'mortal') return 'player_mortal';
  return state.face === 'sheng' ? 'player_sheng' : 'player_dan';
}

export function toggleDioramaRealm(state: DioramaState): {
  state: DioramaState;
  sfxKey: 'flip';
} {
  const nextRealm: DioramaRealm = state.realm === 'mortal' ? 'spectral' : 'mortal';
  const nextId = state.nextId + 1;
  return {
    sfxKey: 'flip',
    state: {
      ...state,
      realm: nextRealm,
      nextId,
      enemies: buildRealmEnemies(nextRealm),
      effects: [
        ...state.effects,
        {
          id: nextId,
          kind: 'system',
          actorOrSysId: 'realm_shift' satisfies SystemVfxId,
          x: state.playerX,
          y: state.playerY,
          targetX: state.playerX,
          targetY: state.playerY,
          elapsed: 0,
          duration: 0.72,
          seed: nextId * 17,
        },
      ],
    },
  };
}

export function toggleDioramaFace(state: DioramaState): {
  state: DioramaState;
  sfxKey: 'opera_xiaoluo' | 'sword';
} {
  const inSpectral = state.realm === 'spectral';
  const nextRealm: DioramaRealm = 'spectral';
  const nextFace: DioramaFace = inSpectral ? (state.face === 'sheng' ? 'dan' : 'sheng') : 'dan';
  const sysId: SystemVfxId = nextFace === 'dan' ? 'flip_yin_dan' : 'flip_yang_sheng';
  const nextId = state.nextId + 1;
  return {
    sfxKey: nextFace === 'dan' ? 'opera_xiaoluo' : 'sword',
    state: {
      ...state,
      realm: nextRealm,
      face: nextFace,
      nextId,
      enemies: inSpectral ? state.enemies : buildRealmEnemies('spectral'),
      effects: [
        ...state.effects,
        {
          id: nextId,
          kind: 'system',
          actorOrSysId: sysId,
          x: state.playerX,
          y: state.playerY,
          targetX: state.playerX,
          targetY: state.playerY,
          elapsed: 0,
          duration: 0.68,
          seed: nextId * 23,
        },
      ],
    },
  };
}

export function triggerDioramaAttack(state: DioramaState): {
  state: DioramaState;
  actorKey: string;
} {
  const actorKey = getActivePlayerActorKey(state);
  let targetX = state.playerX + 190;
  let targetY = state.playerY;
  let bestDist = Infinity;
  for (const e of state.enemies) {
    const d = Math.hypot(e.x - state.playerX, e.y - state.playerY);
    if (d < bestDist) {
      bestDist = d;
      targetX = e.x;
      targetY = e.y;
    }
  }

  let nextId = state.nextId + 1;
  const newFloats = [...state.floats];
  const updatedEnemies = state.enemies.map((e) => {
    const dist = Math.hypot(e.x - state.playerX, e.y - state.playerY);
    const hitRange = actorKey === 'player_mortal' ? 320 : 250;
    if (dist <= hitRange) {
      const dx = (e.x - state.playerX) / Math.max(1, dist);
      const dy = (e.y - state.playerY) / Math.max(1, dist);
      const dmg = actorKey === 'player_sheng' ? 34 : actorKey === 'player_dan' ? 24 : 26;
      nextId += 1;
      newFloats.push({
        id: nextId,
        x: e.x,
        y: e.y - 54,
        text: `-${dmg}`,
        color: actorKey === 'player_dan' ? '#88E2CA' : actorKey === 'player_mortal' ? '#F5D98A' : '#FAF6EA',
        elapsed: 0,
        duration: 0.7,
      });
      return {
        ...e,
        flash: 1,
        knockVx: dx * (actorKey === 'player_dan' ? 185 : 120),
        knockVy: dy * 85,
      };
    }
    return e;
  });

  const burstId = nextId + 1;
  const duration = actorKey === 'player_sheng' ? 0.58 : 0.78;
  return {
    actorKey,
    state: {
      ...state,
      nextId: burstId,
      playerDir: vectorTo8Dir(targetX - state.playerX, targetY - state.playerY),
      attackTimer: duration,
      attackDuration: duration,
      enemies: updatedEnemies,
      floats: newFloats,
      effects: [
        ...state.effects,
        {
          id: burstId,
          kind: 'attack',
          actorOrSysId: actorKey,
          x: state.playerX,
          y: state.playerY,
          targetX,
          targetY,
          elapsed: 0,
          duration,
          seed: burstId * 31,
        },
      ],
    },
  };
}

export function stepDioramaState(
  state: DioramaState,
  input: DioramaInput,
  dtRaw: number,
): { state: DioramaState; pickedUp: DioramaPickup['animId'] | null } {
  const dt = Math.min(0.05, Math.max(0.001, dtRaw));
  const nextTime = state.time + dt;

  let vx = input.moveX;
  let vy = input.moveY;
  const hasManual = Math.hypot(vx, vy) > 0.05;
  if (!hasManual && input.autoPatrol) {
    // Gentle scenic patrol arc through the lantern courtyard
    const targetX = 450 + Math.cos(nextTime * 0.55) * 140;
    const targetY = 278 + Math.sin(nextTime * 1.1) * 52;
    const dx = targetX - state.playerX;
    const dy = targetY - state.playerY;
    const dist = Math.hypot(dx, dy);
    if (dist > 6) {
      vx = dx / dist;
      vy = dy / dist;
    }
  }

  const speed = hasManual ? 175 : 74;
  const mag = Math.hypot(vx, vy);
  const nx = mag > 0.01 ? vx / mag : 0;
  const ny = mag > 0.01 ? vy / mag : 0;

  const playerX = Math.max(
    DIORAMA_BOUNDS.minX,
    Math.min(DIORAMA_BOUNDS.maxX, state.playerX + nx * speed * dt),
  );
  const playerY = Math.max(
    DIORAMA_BOUNDS.minY,
    Math.min(DIORAMA_BOUNDS.maxY, state.playerY + ny * speed * dt),
  );
  const isMoving = mag > 0.05;
  const playerDir = isMoving ? vectorTo8Dir(nx, ny) : state.playerDir;

  // Update enemies with gentle figure-eight patrol + knockback spring
  const enemies = state.enemies.map((e) => {
    const orbitX = e.homeX + Math.cos(nextTime * 0.8 + e.phase) * 26;
    const orbitY = e.homeY + Math.sin(nextTime * 1.15 + e.phase) * 16;
    const nextX = e.x + (orbitX - e.x) * Math.min(1, dt * 2.5) + e.knockVx * dt;
    const nextY = e.y + (orbitY - e.y) * Math.min(1, dt * 2.5) + e.knockVy * dt;
    const damp = Math.exp(-dt * 8.5);
    return {
      ...e,
      x: Math.max(DIORAMA_BOUNDS.minX, Math.min(DIORAMA_BOUNDS.maxX, nextX)),
      y: Math.max(DIORAMA_BOUNDS.minY, Math.min(DIORAMA_BOUNDS.maxY, nextY)),
      facingDir: vectorTo4Dir(playerX - nextX, playerY - nextY),
      flash: Math.max(0, e.flash - dt * 4.2),
      knockVx: e.knockVx * damp,
      knockVy: e.knockVy * damp,
    };
  });

  // Pickups collection & respawn
  let lanternOil = Math.max(18, Math.min(100, state.lanternOil - (state.realm === 'spectral' ? dt * 1.8 : -dt * 1.2)));
  let xpCount = state.xpCount;
  let pickedUp: DioramaPickup['animId'] | null = null;
  let nextId = state.nextId;
  const extraEffects: DioramaEffectBurst[] = [];
  const extraFloats: DioramaFloatLabel[] = [];

  const pickups = state.pickups.map((p) => {
    if (p.respawnTimer > 0) {
      return { ...p, respawnTimer: Math.max(0, p.respawnTimer - dt) };
    }
    if (Math.hypot(p.x - playerX, p.y - playerY) <= 44) {
      pickedUp = p.animId;
      if (p.animId === 'oil_drop_vial_anim') {
        lanternOil = Math.min(100, lanternOil + 24);
        nextId += 1;
        extraEffects.push({
          id: nextId,
          kind: 'system',
          actorOrSysId: 'lantern_refill' satisfies SystemVfxId,
          x: playerX,
          y: playerY,
          targetX: playerX,
          targetY: playerY,
          elapsed: 0,
          duration: 0.72,
          seed: nextId * 19,
        });
        extraFloats.push({
          id: nextId + 1,
          x: p.x,
          y: p.y - 24,
          text: '+24 灯油',
          color: '#F5D98A',
          elapsed: 0,
          duration: 0.8,
        });
        nextId += 1;
      } else {
        const gain = p.animId === 'magistrate_chest_anim' ? 20 : p.animId === 'xp_gem_large_anim' ? 8 : 3;
        xpCount += gain;
        nextId += 1;
        if (p.animId === 'magistrate_chest_anim') {
          extraEffects.push({
            id: nextId,
            kind: 'system',
            actorOrSysId: 'levelup_pickup' satisfies SystemVfxId,
            x: p.x,
            y: p.y,
            targetX: p.x,
            targetY: p.y,
            elapsed: 0,
            duration: 0.76,
            seed: nextId * 29,
          });
          nextId += 1;
        }
        extraFloats.push({
          id: nextId,
          x: p.x,
          y: p.y - 24,
          text: `+${gain} 墨魄`,
          color: p.animId === 'magistrate_chest_anim' ? '#E4654A' : '#88E2CA',
          elapsed: 0,
          duration: 0.75,
        });
      }
      return { ...p, respawnTimer: 5.0 };
    }
    return p;
  });

  const effects = [...state.effects, ...extraEffects]
    .map((fx) => ({ ...fx, elapsed: fx.elapsed + dt }))
    .filter((fx) => fx.elapsed < fx.duration);

  const floats = [...state.floats, ...extraFloats]
    .map((fl) => ({ ...fl, y: fl.y - 34 * dt, elapsed: fl.elapsed + dt }))
    .filter((fl) => fl.elapsed < fl.duration);

  return {
    pickedUp,
    state: {
      ...state,
      time: nextTime,
      playerX,
      playerY,
      playerDir,
      isMoving,
      attackTimer: Math.max(0, state.attackTimer - dt),
      lanternOil,
      xpCount,
      nextId,
      enemies,
      pickups,
      effects,
      floats,
    },
  };
}
