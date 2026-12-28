export const product = '0bba7141-bdc7-46ee-a9c9-2b6a7abe956c';
export const endpoint = `https://store.czyt.eu.org/api/products/${product}`;

function yuan(cents) {
  if (!Number.isSafeInteger(cents) || cents < 1 || cents > 10_000_000_000) throw Error('Invalid amount');
  const fraction = cents % 100;
  return `¥${Math.floor(cents / 100).toLocaleString('en-US')}${fraction ? `.${String(fraction).padStart(2, '0')}` : ''}`;
}

// CherryStore bitbit slots: minimum tier, Chinese and English display names.
// opt_in slots (optional: true) are never defaults. An explicit selection replaces the defaults.
const features = (tier) => [
  { id: 3003, tier: 2, zh: '高级文件索引', en: 'Advanced file indexing', optional: true },
  { id: 1003, tier: 3, zh: '组织与部门共享', en: 'Organization and department sharing', optional: true },
  { id: 1004, tier: 3, zh: '文件历史版本', en: 'File version history', optional: true },
  { id: 1005, tier: 3, zh: '多人实时协作', en: 'Real-time collaboration', optional: true },
  { id: 3004, tier: 3, zh: '组织挂载', en: 'Organization mounts', optional: true },
  { id: 1001, tier: 2, zh: '成员配额', en: 'Member quotas' },
  { id: 1002, tier: 2, zh: '自定义域名、站点标识（0.1.1 起）', en: 'Custom domain and branding (from 0.1.1)' },
  { id: 2001, tier: 2, zh: 'WebDAV', en: 'WebDAV' },
  { id: 2002, tier: 2, zh: 'S3', en: 'S3' },
  {
    id: 3001,
    tier: 2,
    zh: '格式插件（阅读与媒体预览、AnyDoc 文档转 Markdown）',
    en: 'Format plugins (readers, media previews and AnyDoc conversion to Markdown)',
  },
  { id: 2003, tier: 3, zh: 'SMB 3', en: 'SMB 3' },
  { id: 2004, tier: 3, zh: 'NFSv3', en: 'NFSv3' },
  { id: 3002, tier: 2, zh: '个人远程挂载', en: 'Personal remote mounts', optional: tier === 2 },
];

function selection(tier, slots, english) {
  const allowed = features(tier).filter((f) => f.tier <= tier);
  const defaults = allowed.filter((f) => !f.optional);
  const ids = slots ?? defaults.map((f) => f.id);
  if (!Array.isArray(ids) || !ids.length || ids.length > allowed.length) throw Error('Invalid selection');
  if (ids.includes(3004) && (!ids.includes(1003) || !ids.includes(3002))) throw Error('Invalid selection');
  const selected = allowed.filter((f) => ids.includes(f.id));
  // A duplicate, unknown, wrongly typed or out-of-tier ID cannot match a distinct feature.
  if (selected.length !== ids.length) throw Error('Invalid selection');
  const names = (list) => list.map((f) => (english ? f.en : f.zh)).join(english ? ', ' : '、');
  return {
    included: names(selected.filter((f) => f.optional)),
    excluded: names(allowed.filter((f) => f.optional && !selected.includes(f))),
    regular: names(selected.filter((f) => !f.optional)),
    custom: defaults.some((f) => !selected.includes(f)),
  };
}

// Empty production inventory and a failed lookup must never look the same.
export function offers(data, english = false) {
  if (data?.mode !== 'production' || !Array.isArray(data.items)) throw Error('Store unavailable');
  const plans = [];
  const labels = new Set();
  const ids = new Set();
  for (const { sku, total, renewTotal } of data.items) {
    if (!sku || typeof sku.enabled !== 'boolean' || typeof sku.product !== 'string')
      throw Error('Invalid product');
    if (!sku.enabled || sku.product !== product) continue;
    if (!Number.isSafeInteger(sku.tier)) throw Error('Invalid tier');
    if (sku.tier !== 2 && sku.tier !== 3) continue;
    if (!Number.isSafeInteger(sku.days) || sku.days < 1 || sku.days > 3650) throw Error('Invalid term');
    const { label, id } = sku;
    if (
      typeof label !== 'string' ||
      !label.trim() ||
      label.length > 80 ||
      /[\p{Cc}\u2028-\u202e\u2066-\u2069]/u.test(label) ||
      labels.has(`${sku.tier}:${label.trim()}`)
    )
      throw Error('Invalid package label');
    if (typeof id !== 'string' || !id.trim() || ids.has(id)) throw Error('Invalid package ID');
    labels.add(`${sku.tier}:${label.trim()}`);
    ids.add(id);
    plans.push({
      label: label.trim(),
      ...selection(sku.tier, sku.slots, english),
      tier: sku.tier,
      days: sku.days,
      price: yuan(total),
      renew: renewTotal == null ? null : yuan(renewTotal),
    });
  }
  return plans.sort((a, b) => a.tier - b.tier || a.days - b.days);
}

export async function readPrices(english = false) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 8000);
  try {
    const res = await fetch(endpoint, {
      credentials: 'omit',
      referrerPolicy: 'no-referrer',
      cache: 'no-store',
      redirect: 'error',
      signal: controller.signal,
    });
    if (!res.ok) throw Error('Store unavailable');
    return offers(await res.json(), english);
  } finally {
    clearTimeout(timer);
  }
}
