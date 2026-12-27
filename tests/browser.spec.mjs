import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { endpoint, product } from '../src/prices.mjs';

const base = '/bitbit-web/';
const inventory = (...items) => ({ mode: 'production', items });
const panels = ['claim-coded', 'sync', 'mermaid', 'mounts'];
const options = { reducedMotion: 'reduce' };
test.use(options);
async function layout(page) {
  const errors = await page.evaluate(() => {
    const issues = [];
    if (document.documentElement.scrollWidth > innerWidth) issues.push('page');
    for (const el of document.querySelectorAll('p, h1,h2,h3, a, label, summary, .prices, nav')) {
      const r = el.getBoundingClientRect();
      if (!r.width) continue;
      if (r.left < -1 || r.right > innerWidth + 1 || el.scrollWidth > el.clientWidth + 1)
        issues.push(el.innerText);
      if (el.matches('a,summary,label') && r.height < 44) issues.push('small target: ' + el.innerText);
    }
    return issues;
  });
  expect(errors).toEqual([]);
}
for (const lang of ['', 'en/']) {
  const en = !!lang;
  const path = base + lang;
  for (const colorScheme of ['light', 'dark']) {
    test(`${path} ${colorScheme}: screenshots, accessibility, reflow`, async ({ page }) => {
      const failures = [];
      page.on('pageerror', (err) => failures.push(err.message));
      page.on('response', (res) => {
        if (!res.ok()) failures.push(res.url());
      });
      await page.route(endpoint, (r) => r.fulfill({ json: inventory() }));
      await page.emulateMedia({ colorScheme });
      await page.goto(path);
      await expect(page.locator('.prices[data-tier]')).toHaveText(
        en ? ['Not listed', 'Not listed'] : ['暂未上架', '暂未上架'],
      );
      await expect(page.locator('link[rel=canonical]')).toHaveAttribute(
        'href',
        'https://ca-x.github.io' + path,
      );
      await page.evaluate(async () => {
        await document.fonts.ready;
        for (const img of document.images) {
          img.loading = 'eager';
          await img.decode();
        }
      });
      for (const width of [320, 390, 640, 690, 768, 820, 940, 1024, 1440]) {
        await page.setViewportSize({ width, height: 880 });
        await layout(page);
        if (width === 390 || width === 1440) {
          const { violations } = await new AxeBuilder({ page }).analyze();
          expect(violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([]);
        }
      }
      expect(failures).toEqual([]);
      await page.addStyleTag({ content: 'html {font-size:200%!important}' });
      await page.setViewportSize({ width: 1280, height: 1024 });
      await layout(page);
    });
  }
  test(`${path} failed and successful store quotes`, async ({ page }) => {
    let calls = 0;
    await page.route(endpoint, (route) => {
      expect(route.request().headers().referer).toBeUndefined();
      expect(route.request().headers().cookie).toBeUndefined();
      const sku = { enabled: true, days: 30, tier: 2, product };
      if (++calls === 1) return route.fulfill({ status: 503 });
      return route.fulfill({
        json: inventory({ sku, total: 2599, renewTotal: 2100 }, { sku: { ...sku, days: 365 }, total: 8890 }),
      });
    });
    await page.goto(path);
    const pro = page.locator('[data-tier="2"]');
    await expect(pro).toHaveText(en ? 'Price unavailable' : '价格暂不可用');
    await page.locator('#refresh').click();
    await expect(pro.locator('strong')).toHaveText(['¥25.99', '¥88.90']);
    await expect(pro.locator('small')).toContainText('¥21');
    await expect(page.locator('[data-tier="3"]')).toHaveText(en ? 'Not listed' : '暂未上架');
    await expect(page.locator('#refresh')).toBeHidden();
    expect(calls).toBe(2);
  });
  test(`${path} keyboard, tour and install with JS disabled`, async ({ browser, baseURL }) => {
    const page = await browser.newPage({
      baseURL,
      javaScriptEnabled: false,
      ...options,
      viewport: { width: 320, height: 800 },
    });
    await page.goto(path);
    await page.keyboard.press('Tab');
    await expect(page.locator('.skip')).toBeFocused();
    await page.keyboard.press('Enter');
    await page.locator('#claim-coded').focus();
    for (const id of panels) {
      await expect(page.locator('#' + id)).toBeFocused();
      await expect(page.locator('#panel-' + id)).toBeVisible();
      await expect(page.locator('.feature:visible')).toHaveCount(1);
      await layout(page);
      await page.keyboard.press('ArrowRight');
    }
    await page.locator('.primary').first().click();
    await expect(page).toHaveURL(path + '#download');
    await page.locator('details summary').nth(1).click();
    await expect(page.locator('details').nth(1).locator('p')).toBeVisible();
    await page.locator('.locale').click();
    await expect(page).toHaveURL(base + (en ? '' : 'en/'));
    await page.close();
  });
}
