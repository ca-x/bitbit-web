export const product = '0bba7141-bdc7-46ee-a9c9-2b6a7abe956c';
export const endpoint = `https://store.czyt.eu.org/api/products/${product}`;

function yuan(cents) {
  if (!Number.isSafeInteger(cents) || cents < 0) throw Error('Invalid amount');
  const fraction = cents % 100;
  return `¥${Math.floor(cents / 100).toLocaleString('en-US')}${fraction ? `.${String(fraction).padStart(2, '0')}` : ''}`;
}

// Empty production inventory and a failed lookup must never look the same.
export function offers(data) {
  if (data?.mode !== 'production' || !Array.isArray(data.items)) throw Error('Store unavailable');
  const plans = [];
  for (const { sku, total, renewTotal } of data.items) {
    if (!sku || typeof sku.enabled !== 'boolean' || typeof sku.product !== 'string')
      throw Error('Invalid product');
    if (!sku.enabled || sku.product !== product) continue;
    if (!Number.isSafeInteger(sku.tier)) throw Error('Invalid tier');
    if (sku.tier !== 2 && sku.tier !== 3) continue;
    if (!Number.isSafeInteger(sku.days) || sku.days < 1) throw Error('Invalid term');
    plans.push({
      tier: sku.tier,
      days: sku.days,
      price: yuan(total),
      renew: renewTotal == null ? null : yuan(renewTotal),
    });
  }
  return plans.sort((a, b) => a.tier - b.tier || a.days - b.days);
}

export async function readPrices() {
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
    return offers(await res.json());
  } finally {
    clearTimeout(timer);
  }
}
