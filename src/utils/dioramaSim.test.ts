import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  createInitialDioramaState,
  getActivePlayerActorKey,
  stepDioramaState,
  toggleDioramaFace,
  toggleDioramaRealm,
  triggerDioramaAttack,
} from './dioramaSim';

describe('Phase 4: Dual-Realm Live Diorama Simulation', () => {
  it('toggles between mortal town ecology and spectral night ecology cleanly', () => {
    const init = createInitialDioramaState();
    assert.equal(init.realm, 'mortal');
    assert.equal(getActivePlayerActorKey(init), 'player_mortal');
    assert.ok(init.enemies.some((e) => e.actorKey === 'wolf'));

    const flipped = toggleDioramaRealm(init);
    assert.equal(flipped.sfxKey, 'flip');
    assert.equal(flipped.state.realm, 'spectral');
    assert.equal(getActivePlayerActorKey(flipped.state), 'player_sheng');
    assert.ok(flipped.state.enemies.some((e) => e.actorKey === 'boss_magistrate'));
    assert.equal(flipped.state.effects[0]?.actorOrSysId, 'realm_shift');
  });

  it('switches between Yang Sheng and Yin Dan faces with matching SFX & system VFX', () => {
    const init = createInitialDioramaState();
    const toDan = toggleDioramaFace(init);
    assert.equal(toDan.state.realm, 'spectral');
    assert.equal(toDan.state.face, 'dan');
    assert.equal(toDan.sfxKey, 'opera_xiaoluo');
    assert.equal(toDan.state.effects[0]?.actorOrSysId, 'flip_yin_dan');

    const toSheng = toggleDioramaFace(toDan.state);
    assert.equal(toSheng.state.face, 'sheng');
    assert.equal(toSheng.sfxKey, 'sword');
    assert.equal(toSheng.state.effects.at(-1)?.actorOrSysId, 'flip_yang_sheng');
  });

  it('triggers player attacks with knockback and spawns floating damage labels', () => {
    const init = createInitialDioramaState();
    const res = triggerDioramaAttack(init);
    assert.equal(res.actorKey, 'player_mortal');
    assert.ok(res.state.attackTimer > 0);
    assert.equal(res.state.effects.length, 1);
    assert.ok(res.state.floats.length >= 1, 'Expected at least one enemy within mortal attack range');
  });

  it('collects nearby oil vials and refills lantern oil deterministically', () => {
    const base = createInitialDioramaState();
    const nearOil = { ...base, playerX: 352, playerY: 342, lanternOil: 50 };
    const stepped = stepDioramaState(nearOil, { moveX: 0, moveY: 0, autoPatrol: false }, 0.016);
    assert.equal(stepped.pickedUp, 'oil_drop_vial_anim');
    assert.ok(stepped.state.lanternOil > 70);
    assert.ok(stepped.state.effects.some((fx) => fx.actorOrSysId === 'lantern_refill'));
  });
});
