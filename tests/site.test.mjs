import test from 'node:test';
import assert from 'node:assert/strict';
import { product, offers, readPrices, endpoint } from '../src/prices.mjs';
import { delivery, latest } from '../src/release.mjs';

const item = (custom = {}, total = 1299, renewTotal = null) => ({
  sku: { enabled: true, product, tier: 2, days: 30, ...custom },
  total,
  renewTotal,
});
const production = (...items) => ({ mode: 'production', items });

test('shows each enabled Bitbit term, sorted per edition; amounts are cents', () => {
  assert.deepEqual(
    offers(production(item({ tier: 3 }, 109900, 0), item({ days: 365 }, 5008, 1004), item())),
    [
      { tier: 2, days: 30, price: '¥12.99', renew: null },
      { tier: 2, days: 365, price: '¥50.08', renew: '¥10.04' },
      { tier: 3, days: 30, price: '¥1,099', renew: '¥0' },
    ],
  );
});
test('unlisted, disabled, unrelated and unknown editions are never quoted', () => {
  assert.deepEqual(offers(production()), []);
  assert.deepEqual(
    offers(
      production(item({ enabled: false }), item({ product: 'other' }), item({ tier: 1 }), item({ tier: 4 })),
    ),
    [],
  );
});
test('non-production, incomplete and invalid prices indicate an error', () => {
  for (const data of [
    null,
    {},
    { mode: 'sandbox', items: [item()] },
    production({}),
    production(item({ enabled: 1 })),
    production(item({ days: 0 })),
    production(item({}, '1')),
    production(item({}, 0, -1)),
    production(item({}, 1.5)),
  ])
    assert.throws(() => offers(data));
});
test('reads a fresh public quote without cookies or referrer; rejects HTTP errors', async (t) => {
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(url, endpoint);
    assert.equal(options.credentials, 'omit');
    assert.equal(options.referrerPolicy, 'no-referrer');
    assert.equal(options.cache, 'no-store');
    return Response.json(production(), { status: 503 });
  });
  await assert.rejects(readPrices());
});
function stable(tag = 'v1.0.0') {
  const asset = (name) => ({ name, state: 'uploaded', size: 200, digest: 'sha256:' + 'a'.repeat(64) });
  return {
    tag_name: tag,
    draft: false,
    prerelease: false,
    assets: [asset(`bitbit-${tag.slice(1)}-linux-amd64.tar.gz`), asset('SHA256SUMS')],
  };
}
test('no download on drafts, previews or no releases', () => {
  assert.equal(
    latest([stable('v4.0.0-beta'), { ...stable(), draft: true }, { ...stable(), prerelease: true }]),
    null,
  );
  assert.equal(delivery(''), null);
  assert.throws(() => delivery('1.0.0/../../'));
});
test('newest stable, pinned origin, both assets must be present with digest', () => {
  const result = latest([stable('v1.9.0'), stable('v1.10.0')]);
  assert.equal(
    result.pkg.archive,
    'https://github.com/ca-x/bitbit-web/releases/download/v1.10.0/bitbit-1.10.0-linux-amd64.tar.gz',
  );
  for (const bad of [{ size: 0 }, { digest: null }, { state: 'new' }]) {
    const r = stable();
    Object.assign(r.assets[0], bad);
    assert.throws(() => latest([r]));
  }
  assert.throws(() => latest([{ ...stable(), assets: [] }]));
});
