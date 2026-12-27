import { readPrices } from './prices.mjs';

const english = document.documentElement.lang === 'en';
const t = (zh: string, en: string) => (english ? en : zh);
const status = document.querySelector<HTMLElement>('#store')!;
const checkout = status.textContent;
const retry = document.querySelector<HTMLButtonElement>('#refresh')!;
const editions = document.querySelectorAll<HTMLElement>('.prices[data-tier]');

async function refresh() {
  if (retry.disabled) return;
  retry.disabled = true;
  status.textContent = t('正在向樱桃商店查询价格…', 'Checking CherryStore prices…');
  try {
    const plans = await readPrices(english);
    for (const edition of editions) {
      const available = plans.filter(({ tier }) => tier === Number(edition.dataset.tier));
      edition.replaceChildren();
      if (!available.length) edition.textContent = t('暂未上架', 'Not listed');
      for (const { label, price, days, renew, included, excluded, regular, custom } of available) {
        const line = document.createElement('div');
        line.className = 'quote';
        const name = document.createElement('bdi');
        name.textContent = label;
        const amount = document.createElement('strong');
        amount.textContent = price;
        line.append(name, t('新购 ', 'New: '), amount, ` / ${days} ` + t('天', days === 1 ? 'day' : 'days'));
        const detail = (text: string) => {
          const row = document.createElement('small');
          row.textContent = text;
          line.append(row);
        };
        if (renew !== null) detail(t('续费 ', 'Renewal: ') + renew);
        if (included) detail(t('新购包含：', 'New purchases include: ') + included);
        if (excluded) detail(t('新购不含：', 'Not included: ') + excluded);
        if (regular) detail(t('常规功能：', 'Core features: ') + regular);
        if (custom)
          detail(t('定制套餐，仅含上列付费功能。', 'Custom package. Only the listed paid features apply.'));
        edition.append(line);
      }
    }
    status.textContent = plans.length
      ? checkout
      : t('樱桃商店目前没有在售的付费版本。', 'No paid plans are currently listed on CherryStore.');
    retry.hidden = true;
  } catch {
    for (const edition of editions) edition.textContent = t('价格暂不可用', 'Price unavailable');
    status.textContent = t('无法从樱桃商店获取价格。', 'Could not load prices from CherryStore.');
    retry.hidden = false;
  } finally {
    retry.disabled = false;
  }
}
retry.addEventListener('click', refresh);
void refresh();

// The large view should match the screenshot selected by <picture>, even after a theme change.
const preview = document.querySelector<HTMLAnchorElement>('.window');
const image = preview?.querySelector('img');
if (image && preview) {
  const syncImage = () => {
    if (image.currentSrc) preview.href = image.currentSrc;
  };
  image.addEventListener('load', syncImage);
  syncImage();
}
