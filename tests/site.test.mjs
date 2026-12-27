import test from 'node:test';
import assert from 'node:assert/strict';
import { product, offers, readPrices, endpoint } from '../src/prices.mjs';
import { delivery, latest } from '../src/release.mjs';

const item = (custom = {}, total = 1299, renewTotal = null) => ({
  sku: { id: 'test', label: 'Test', enabled: true, product, tier: 2, days: 30, ...custom },
  total,
  renewTotal,
});
const production = (...items) => ({ mode: 'production', items });

test('shows each enabled Bitbit term, sorted per edition; amounts are cents', () => {
  const plans = offers(
    production(
      item({ id: 'a', label: 'A', tier: 3 }, 109900, 1),
      item({ id: 'b', label: 'B', days: 365 }, 5008, 1004),
      item(),
    ),
  );
  assert.deepEqual(
    plans.map(({ tier, days, price, renew }) => ({ tier, days, price, renew })),
    [
      { tier: 2, days: 30, price: '¥12.99', renew: null },
      { tier: 2, days: 365, price: '¥50.08', renew: '¥10.04' },
      { tier: 3, days: 30, price: '¥1,099', renew: '¥0.01' },
    ],
  );
});
for (const en of [false, true]) {
  test(`${en ? 'en' : 'zh'}: same-term packages use the exact new-purchase selection`, () => {
    const index = en ? 'Advanced file indexing' : '高级文件索引';
    const sharing = en ? 'Organization and department sharing' : '组织与部门共享';
    const both = [index, sharing].join(en ? ', ' : '、');
    const plans = offers(
      production(
        item(),
        item({ id: 'b', label: 'B', slots: [3003, 2001] }, 1901),
        item({ id: 'c', label: 'C', tier: 3, slots: null }),
        item({ id: 'd', label: 'D', tier: 3, slots: [1003] }, 2101),
        item({ id: 'e', label: 'E', tier: 3, slots: [1003, 3003] }, 2201),
        item({ id: 'f', label: 'F', tier: 3, slots: [3003] }, 2301),
      ),
      en,
    );
    assert.deepEqual(
      plans.map((p) => [p.label, p.price, p.included, p.excluded, p.custom]),
      [
        ['Test', '¥12.99', '', index, false],
        ['B', '¥19.01', index, '', true],
        ['C', '¥12.99', '', both, false],
        ['D', '¥21.01', sharing, index, true],
        ['E', '¥22.01', both, '', true],
        ['F', '¥23.01', index, sharing, true],
      ],
    );
    assert.equal(plans[1].regular, 'WebDAV');
    assert.equal(plans[3].regular, '');
    assert.doesNotMatch(plans[0].regular, /SMB/);
    assert.match(plans[2].regular, /SMB 3/);
    const [full] = offers(production(item({ slots: [1001, 1002, 2001, 2002, 3001, 3003] })), en);
    assert.equal(full.custom, false);
    assert.equal(full.included, index);
  });
}
test('a malformed or ambiguous paid package invalidates the entire quote', () => {
  for (const slots of [
    [],
    {},
    '3003',
    ['3003'],
    [null],
    [3003, 3003],
    [1003],
    [2003],
    [2004],
    [3002],
    [9999],
    [3003.1],
  ]) {
    assert.throws(() => offers(production(item(), item({ id: 'b', label: 'B', slots }))), /selection/);
  }
  for (const bad of [
    { label: '' },
    { label: 42 },
    { label: 'a\nb' },
    { label: 'x\u202e' },
    { id: '' },
    { days: 3651 },
  ])
    assert.throws(() => offers(production(item(bad))));
  assert.throws(() => offers(production(item(), item({ id: 'b' }))));
  assert.throws(() => offers(production(item(), item({ label: 'B' }))));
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
    production(item({}, 0)),
    production(item({}, 100, -1)),
    production(item({}, 100, 0)),
    production(item({}, 100, '100')),
    production(item({}, 10_000_000_001)),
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
