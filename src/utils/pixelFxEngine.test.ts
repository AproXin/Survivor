import test from 'node:test';
import assert from 'node:assert/strict';
import {
  bayerPass,
  createSeededRng,
  getActorPixelFxPalette,
} from './pixelFxEngine';

test('createSeededRng is strictly deterministic for identical seeds', () => {
  const a = createSeededRng(4207);
  const b = createSeededRng(4207);
  for (let i = 0; i < 12; i += 1) {
    assert.equal(a(), b());
  }
});

test('bayerPass respects full transparency and full opacity extremes', () => {
  for (let y = 0; y < 4; y += 1) {
    for (let x = 0; x < 4; x += 1) {
      assert.equal(bayerPass(x, y, 0), false);
      assert.equal(bayerPass(x, y, 1), true);
    }
  }
  let halfCount = 0;
  for (let y = 0; y < 4; y += 1) {
    for (let x = 0; x < 4; x += 1) {
      if (bayerPass(x, y, 0.5)) halfCount += 1;
    }
  }
  assert.equal(halfCount, 8, '50% alpha must illuminate exactly 8/16 Bayer cells');
});

test('getActorPixelFxPalette strictly bans vermilion on heroes and normal enemies', () => {
  const banned = [
    'player_mortal',
    'player_sheng',
    'player_dan',
    'wolf',
    'boar',
    'treant',
    'ghost',
    'jiangshi',
  ];
  for (const key of banned) {
    const pal = getActorPixelFxPalette(key);
    assert.equal(pal.usesVermilion, false, `${key} must not use vermilion`);
    assert.ok(!pal.primary.toLowerCase().includes('c8402a'));
    assert.ok(!pal.glow.toLowerCase().includes('e4654a'));
  }
  assert.equal(getActorPixelFxPalette('shanxiao').usesVermilion, true);
  assert.equal(getActorPixelFxPalette('boss_magistrate').usesVermilion, true);
});

test('player_dan uses luminous zero-vermilion jade-moon palette', () => {
  const pal = getActorPixelFxPalette('player_dan');
  assert.equal(pal.usesVermilion, false);
  assert.equal(pal.primary, '#1B4244');
  assert.equal(pal.secondary, '#46968A');
  assert.equal(pal.glow, '#88E2CA');
  assert.equal(pal.core, '#FAF6EA');
});
