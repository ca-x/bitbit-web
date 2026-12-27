import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { endpoint, product } from '../src/prices.mjs';

const base = '/bitbit-web/';
const inventory = (...items) => ({ mode: 'production', items });
const quote = (id, tier, slots, total, renewTotal) => ({
  sku: { id, label: `测试套餐 · Test ${id}`, product, tier, days: 30, enabled: true, slots },
  total,
  renewTotal,
});
const panels = ['claim-coded', 'sync', 'mermaid', 'mounts'];
const options = { reducedMotion: 'reduce' };
test.use(options);
async function layout(page) {
  const errors = await page.evaluate(() => {
    const issues = [];
    if (document.documentElement.scrollWidth > innerWidth) issues.push('page');
    for (const el of document.querySelectorAll(
      'p, h1, h2, h3, li, a, label, summary, .prices, .quote, .quote bdi, .quote small, nav',
    )) {
      const r = el.getBoundingClientRect();
      if (!r.width) continue;
      if (r.left < -1 || r.right > innerWidth + 1 || el.scrollWidth > el.clientWidth + 1)
        issues.push(el.innerText);
      if (el.matches('a,summary,label') && r.height < 44) issues.push('small target: ' + el.innerText);
    }
    return issues;
  });
  expect(errors, `layout at ${page.viewportSize().width}px`).toEqual([]);
}
for (const lang of ['', 'en/']) {
  const en = !!lang;
  const path = base + lang;
  const purchaseTerms = en
    ? 'New purchases include the features of the selected package. Renewals extend your existing license without adding features.'
    : '新购功能以具体套餐为准。续期只延长原授权，不增加功能。';
  const checkTerms = (page) => expect(page.getByText(purchaseTerms, { exact: true })).toBeVisible();
  const brand = en ? 'Bitbit' : '私屿';
  const productName = en ? 'Bitbit' : '私屿网盘';
  test(`${path} localized identity and link previews`, async ({ page }) => {
    await page.route(endpoint, (r) => r.fulfill({ json: inventory() }));
    await page.goto(path);
    await expect(page.locator('html')).toHaveAttribute('lang', en ? 'en' : 'zh-CN');
    const logo = page.getByRole('link', { name: brand, exact: true });
    await expect(logo).toHaveAttribute('href', path);
    await expect(logo.locator('img')).toHaveAttribute('src', base + 'mark.webp');
    await expect(page.locator('link[rel=icon]')).toHaveAttribute('href', base + 'bitbit-small.png');
    await expect(page.locator('link[rel=apple-touch-icon]')).toHaveAttribute('href', base + 'bitbit.png');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(productName);
    await expect(page.locator('footer a[href$="license.txt"]')).toContainText(brand);
    await expect(page.locator('#download')).toContainText('bitbit-client');

    const title = await page.title();
    const description = await page.locator('meta[name=description]').getAttribute('content');
    expect(title).toMatch(en ? /^Bitbit .*Self-hosted/ : /^私屿网盘.*自托管/);
    expect(description).toContain(productName);
    expect(description).toContain('Linux');
    await expect(page.locator('meta[property="og:site_name"]')).toHaveAttribute('content', productName);
    await expect(page.locator('meta[property="og:title"]')).toHaveAttribute('content', title);
    await expect(page.locator('meta[property="og:description"]')).toHaveAttribute('content', description);
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute(
      'content',
      'https://ca-x.github.io' + base + (en ? 'images/english-dark.webp' : 'images/files.webp'),
    );
    await expect(page.locator('meta[property="og:image:alt"]')).toHaveAttribute(
      'content',
      await page.locator('.window img').getAttribute('alt'),
    );
  });
  test(`${path} basic search and optional file indexing`, async ({ page }) => {
    await page.route(endpoint, (r) => r.fulfill({ json: inventory() }));
    await page.goto(path);
    const plans = page.locator('#plans');
    const standard = plans.getByRole('article').filter({
      has: page.getByRole('heading', { name: en ? 'Standard' : '标准版', exact: true }),
    });
    await expect(standard).toContainText(
      en ? 'Basic search by file name and path' : '基础搜索（文件名和路径）',
    );
    const feature = en ? 'Advanced file indexing' : '高级文件索引';
    await expect(standard).not.toContainText(feature);
    const indexing = plans.locator('p').filter({ hasText: feature });
    await expect(indexing).toContainText(
      en ? 'separate option for Pro and Ultimate' : '专业版和旗舰版的独立可选功能',
    );
    await expect(indexing).toContainText(en ? 'included in your license' : '以实际授权为准');
    await expect(indexing).toContainText(
      en ? 'only speeds up local file name and path searches' : '仅加速本地文件名与路径搜索',
    );
    await expect(indexing).not.toContainText(
      /OCR|正文|全文|full[ -]?text|file content|计价|price|pricing|[¥￥$]/i,
    );
  });
  test(`${path} organization and department sharing is gated on Ultimate`, async ({ page }) => {
    await page.route(endpoint, (r) => r.fulfill({ json: inventory() }));
    await page.goto(path);
    const plans = page.locator('#plans');
    const groups = en ? /organization|department/i : /组织|部门/;
    const editions = plans.getByRole('article').filter({ hasText: groups });
    await expect(editions.getByRole('heading')).toHaveText([en ? 'Ultimate' : '旗舰版']);
    await expect(editions).toContainText(
      en ? 'File sharing by organization or department (if licensed)' : '按组织或部门共享文件（需相应授权）',
    );

    const sharing = plans.locator('p').filter({ hasText: groups });
    await expect(sharing).toContainText(en ? 'Ultimate license that includes' : '仅当旗舰版获得相应授权');
    await expect(sharing).toContainText(
      en ? 'administrator must manually create an organization' : '管理员手动创建组织后',
    );
    await expect(sharing).toContainText(
      en
        ? 'Members can then grant read-only or edit access to files'
        : '成员才能向组织或部门授予文件的只读或可编辑权限',
    );
    await expect(sharing).toContainText(
      en
        ? 'Users who have not joined an organization do not see the organization sharing option'
        : '未加入组织的用户看不到组织分享选项',
    );
    await expect(sharing).toContainText(
      en ? 'Administrators can still manage organizations' : '管理员仍可管理组织',
    );
    await expect(sharing).toContainText(en ? 'permissions can overlap' : '授权可以重叠');
    await expect(sharing).toContainText(
      en ? 'does not revoke separate grants' : '移出部门不影响独立授予的权限',
    );
  });
  test(`${path} paid license binding is distinct from Standard subdomain support`, async ({ page }) => {
    await page.route(endpoint, (r) => r.fulfill({ json: inventory() }));
    await page.goto(path);
    const plans = page.locator('#plans');
    const standard = plans.getByRole('article').filter({
      has: page.getByRole('heading', { name: en ? 'Standard' : '标准版', exact: true }),
    });
    await expect(standard).toContainText(en ? 'Subdomains of heiyu.space' : '支持 heiyu.space 下的子域名');
    await expect(plans).toContainText(
      en
        ? 'Paid licenses require a specific hostname or IPv4 address. Wildcards are not supported.'
        : '付费授权须绑定具体主机名或 IPv4 地址，不支持通配符。',
    );
    await expect(plans).not.toContainText('*.');
  });
  for (const colorScheme of ['light', 'dark']) {
    test(`${path} ${colorScheme}: screenshots, accessibility, reflow`, async ({ page }, info) => {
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
      await expect(page.locator('#plans .quote')).toHaveCount(0);
      await expect(page.locator('#plans')).not.toContainText('¥');
      await expect(page.locator('#store')).toHaveText(
        en ? 'No paid plans are currently listed on CherryStore.' : '樱桃商店目前没有在售的付费版本。',
      );
      await checkTerms(page);
      await expect(page.locator('link[rel=canonical]')).toHaveAttribute(
        'href',
        'https://ca-x.github.io' + path,
      );
      const mismatches = await page.evaluate(async () => {
        await document.fonts.ready;
        for (const img of document.images) {
          img.loading = 'eager';
          await img.decode();
        }
        return [...document.querySelectorAll('main img')]
          .filter(
            (img) =>
              img.naturalWidth !== Number(img.getAttribute('width')) ||
              img.naturalHeight !== Number(img.getAttribute('height')),
          )
          .map((img) => img.currentSrc);
      });
      expect(mismatches).toEqual([]);
      const dark = colorScheme === 'dark';
      const shot = en ? 'english-dark' : dark ? 'kumo-dark' : 'files';
      const preview = await page.locator('.window img').evaluate((img) => img.currentSrc);
      expect(preview).toBe(new URL(`${base}images/${shot}.webp`, page.url()).href);
      await expect(page.locator('.window')).toHaveJSProperty('href', preview);
      const phone = await page.locator('.phone img').evaluate((img) => img.currentSrc);
      expect(phone).toMatch(dark ? /\/phone-dark-files\.webp$/ : /\/phone\.webp$/);
      for (const width of [320, 390, 640, 690, 768, 820, 940, 1024, 1440]) {
        await page.setViewportSize({ width, height: 880 });
        await layout(page);
        if (width === 390 || width === 1440) {
          await page.locator('#plans').screenshot({
            path: info.outputPath(`empty-${en ? 'en' : 'zh'}-${colorScheme}-${width}.png`),
          });
          const { violations } = await new AxeBuilder({ page }).analyze();
          expect(violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([]);
        }
      }
      expect(failures).toEqual([]);
      await page.addStyleTag({ content: 'html {font-size:200%!important}' });
      for (const width of [320, 390, 690, 768, 820, 1280]) {
        await page.setViewportSize({ width, height: 1024 });
        await layout(page);
      }
    });
    test(`${path} ${colorScheme}: same-term package prices and new grants`, async ({ page }, info) => {
      await page.route(endpoint, (route) =>
        route.fulfill({
          json: inventory(
            quote('A', 2, null, 2599, 2100),
            quote('B', 2, [2001, 3003], 3100, 2499),
            quote('C', 3, undefined, 3700, 3499),
            quote('D', 3, [1003, 3003, 2004], 4200, 3599),
          ),
        }),
      );
      await page.emulateMedia({ colorScheme });
      await page.goto(path);
      const plans = page.locator('#plans');
      await expect(page.locator('#store')).toHaveText(
        en ? 'Final prices are set at CherryStore checkout.' : '价格以樱桃商店结算页为准。',
      );
      await checkTerms(page);
      const pro = plans.locator('[data-tier="2"] .quote');
      const ultimate = plans.locator('[data-tier="3"] .quote');
      await expect(pro.locator('bdi')).toHaveText(['测试套餐 · Test A', '测试套餐 · Test B']);
      await expect(pro.locator('strong')).toHaveText(['¥25.99', '¥31']);
      await expect(pro.first()).toContainText(
        en ? 'Not included: Advanced file indexing' : '新购不含：高级文件索引',
      );
      await expect(pro.last()).toContainText(
        en ? 'New purchases include: Advanced file indexing' : '新购包含：高级文件索引',
      );
      await expect(pro.last()).toContainText(en ? 'Renewal: ¥24.99' : '续费 ¥24.99');
      await expect(pro.last()).toContainText(en ? 'Custom package' : '定制套餐');
      await expect(pro.last()).toContainText('WebDAV');
      await expect(pro.last()).not.toContainText(/S3|组织|organization/i);
      await expect(ultimate.locator('strong')).toHaveText(['¥37', '¥42']);
      const both = en
        ? 'Advanced file indexing, Organization and department sharing'
        : '高级文件索引、组织与部门共享';
      await expect(ultimate.first()).toContainText((en ? 'Not included: ' : '新购不含：') + both);
      await expect(ultimate.last()).toContainText((en ? 'New purchases include: ' : '新购包含：') + both);
      await expect(ultimate.last()).not.toContainText(/SMB|S3/);
      await expect(plans.locator('[data-tier] + ul:visible')).toHaveCount(0);
      await page.evaluate(() => document.fonts.ready);
      for (const width of [320, 390, 820, 1440]) {
        await page.setViewportSize({ width, height: 900 });
        await layout(page);
        if (width === 320 || width === 1440) {
          const { violations } = await new AxeBuilder({ page }).analyze();
          expect(violations.map((v) => v.id)).toEqual([]);
          await plans.screenshot({
            path: info.outputPath(`mock-${en ? 'en' : 'zh'}-${colorScheme}-${width}.png`),
          });
        }
      }
      await page.setViewportSize({ width: 320, height: 900 });
      await page.addStyleTag({ content: 'html {font-size:200%!important}' });
      await layout(page);
    });
  }
  test(`${path} failed and successful store quotes`, async ({ page }) => {
    let calls = 0;
    await page.route(endpoint, (route) => {
      expect(route.request().headers().referer).toBeUndefined();
      expect(route.request().headers().cookie).toBeUndefined();
      const sku = { id: 'a', label: 'A', enabled: true, days: 30, tier: 2, product };
      if (++calls === 1) return route.fulfill({ status: 503 });
      return route.fulfill({
        json: inventory(
          { sku, total: 2599, renewTotal: 2100 },
          { sku: { ...sku, id: 'b', label: 'B', days: 365 }, total: 8890 },
        ),
      });
    });
    await page.goto(path);
    const pro = page.locator('[data-tier="2"]');
    await expect(pro).toHaveText(en ? 'Price unavailable' : '价格暂不可用');
    await checkTerms(page);
    await page.locator('#refresh').click();
    await expect(pro.locator('strong')).toHaveText(['¥25.99', '¥88.90']);
    await expect(pro.locator('small').filter({ hasText: '¥21' })).toHaveCount(1);
    await expect(page.locator('[data-tier="3"]')).toHaveText(en ? 'Not listed' : '暂未上架');
    await expect(page.locator('#refresh')).toBeHidden();
    expect(calls).toBe(2);
  });
  test(`${path} rejects invalid slots without leaking partial prices and treats labels as text`, async ({
    page,
  }) => {
    const malicious = '<img src=x onerror="window.injected=true">';
    const safe = quote('A', 3, [1003], 1000, 800);
    safe.sku.label = malicious;
    let invalid = true;
    await page.route(endpoint, (route) =>
      route.fulfill({ json: invalid ? inventory(safe, quote('B', 2, [1003], 2000, 1900)) : inventory(safe) }),
    );
    await page.goto(path);
    await expect(page.locator('#refresh')).toBeVisible();
    await expect(page.locator('.prices[data-tier]')).toHaveText(
      Array(2).fill(en ? 'Price unavailable' : '价格暂不可用'),
    );
    await expect(page.locator('#plans')).not.toContainText('¥');
    invalid = false;
    await page.locator('#refresh').click();
    await expect(page.locator('.quote bdi')).toHaveText(malicious);
    await expect(page.locator('.quote img')).toHaveCount(0);
    expect(await page.evaluate(() => window.injected)).toBeUndefined();
    await page.setViewportSize({ width: 320, height: 900 });
    await layout(page);
  });
  test(`${path} keyboard, tour and install with JS disabled`, async ({ browser, baseURL }) => {
    const page = await browser.newPage({
      baseURL,
      javaScriptEnabled: false,
      ...options,
      viewport: { width: 320, height: 800 },
    });
    await page.goto(path);
    await checkTerms(page);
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
    await expect(page.locator('.logo')).toHaveText(en ? '私屿' : 'Bitbit');
    await page.close();
  });
}
