import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { delivery } from '../src/release.mjs';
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
      'p, h1, h2, h3, dt, dd, li, a, label, summary, .prices, .quote, .quote bdi, .quote small, nav',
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
  const history = en ? 'File version history' : '文件历史版本';
  const collaboration = en ? 'Real-time collaboration' : '多人实时协作';
  const candidateOptions = [history, collaboration].join(en ? ', ' : '、');
  const brand = en ? 'Bitbit' : '私屿';
  const productName = en ? 'Bitbit' : '私屿网盘';
  test(`${path} offline bundle and registry have separate availability checks`, async ({ page }) => {
    await page.route(endpoint, (r) => r.fulfill({ json: inventory() }));
    await page.goto(path + '#download');
    const section = page.locator('#server');
    const pkg = delivery(process.env.BITBIT_RELEASE);
    if (!pkg) {
      await expect(section.locator('.actions a, pre, code')).toHaveCount(0);
      return;
    }
    await expect(section.locator('.actions a').first()).toHaveAttribute('href', pkg.archive);
    await expect(section.locator('.actions a').last()).toHaveAttribute('href', pkg.sums);
    await expect(section.locator('pre')).toContainText(`docker load -i ${pkg.base}.tar`);
    const expected = [];
    if (process.env.BITBIT_PUBLIC_IMAGE === pkg.image) expected.push(`docker pull ${pkg.image}`);
    if (process.env.CNB_VERIFIED_VERSION === pkg.version)
      expected.push(`docker pull docker.cnb.cool/dot-me/ca-x/bitbit:${pkg.version}`);
    await expect(section.locator('code').filter({ hasText: 'docker pull' })).toHaveText(expected);
    await page.setViewportSize({ width: 320, height: 568 });
    await page.context().grantPermissions(['clipboard-write', 'clipboard-read']);
    for (const [i, command] of expected.entries()) {
      const row = section.locator('.pull').nth(i);
      if (command.includes('docker.cnb.cool'))
        await expect(row).toContainText(en ? 'CNB (China mirror)' : '国内镜像 CNB');
      await row.getByRole('button').press('Enter');
      await expect(row.getByRole('status')).toHaveText(en ? 'Copied' : '已复制');
      expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(command);
    }
    await layout(page);
  });
  test(`${path} website links exactly match the server-readable feed`, async ({ page }) => {
    const clients = JSON.parse(process.env.BITBIT_CLIENTS || '[]');
    const response = await page.request.get(base + 'clients.json');
    expect(response.ok()).toBeTruthy();
    expect(await response.json()).toEqual({ schema: 1, clients });
    await page.route(endpoint, (r) => r.fulfill({ json: inventory() }));
    await page.goto(path + '#download');
    await expect(page.locator('.client')).toHaveCount(clients.length);
    for (const { platform, version, packages, sums } of clients) {
      const row = page.locator(`[data-platform="${platform}"]`);
      await expect(row).toContainText('v' + version);
      await expect(row.locator('.checksum')).toHaveAttribute('href', sums);
      for (const pkg of packages) {
        await expect(row.getByRole('link', { name: new RegExp(pkg.arch, 'i') })).toHaveAttribute('href', pkg.url);
      }
    }
    await page.locator('.desktop summary').click();
    await expect(page.locator('.desktop details')).toContainText('bitbit-client.exe');
    await page.setViewportSize({ width: 320, height: 568 });
    await layout(page);
  });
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
    await expect(page.locator('footer a[href$="THIRD_PARTY.md"]')).toHaveText(
      en ? 'Third-party sources' : '第三方组件与源码',
    );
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
    await expect(standard).toContainText(en ? 'upload-only by default' : '匿名收件，默认仅上传');
    await expect(plans).toContainText(en ? 'Submissions are private by default' : '收件链接不能编辑文件');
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

    const sharing = plans.locator('.note p').filter({ hasText: groups });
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
  test(`${path} Optional Ultimate features separate file ownership from permission to edit`, async ({ page }) => {
    await page.route(endpoint, (r) => r.fulfill({ json: inventory() }));
    await page.goto(path + '#plans');
    const plans = page.locator('#plans');
    for (const feature of [history, collaboration]) {
      const editions = plans.getByRole('article').filter({ hasText: feature });
      await expect(editions.getByRole('heading')).toHaveText([en ? 'Ultimate' : '旗舰版']);
      await expect(editions).toContainText(en ? /licensed separately/i : '单独授权');
    }
    const preview = plans.locator('.candidate');
    await expect(preview.getByRole('heading')).toHaveText(
      en ? 'Optional features for Ultimate' : '旗舰版可选功能',
    );
    await expect(preview).toContainText(
      en ? 'Check which options your Ultimate plan includes' : '请核对套餐是否包含所需功能',
    );
    await expect(preview.locator('dt')).toHaveText([history, collaboration]);
    const versions = preview.locator('dd').first();
    await expect(versions).toContainText(en ? 'regular files stored locally' : '本地普通文件');
    await expect(versions).toContainText(
      en ? 'Only the owner can download or restore earlier versions' : '只有文件所有者可以下载或恢复旧版本',
    );
    await expect(versions).toContainText(en ? 'not a recycle bin' : '不是回收站');
    await expect(versions).toContainText(
      en ? 'deleting the file also deletes its history' : '删除文件会一并删除历史版本',
    );
    const editing = preview.locator('dd').last();
    await expect(preview).toContainText(
      en ? 'Neither feature is included in Standard or Pro' : '标准版和专业版均不含这两项功能',
    );
    await expect(editing).toContainText(en ? 'limited to the web text editor' : '仅限 Web 文本编辑器');
    await expect(editing).toContainText(en ? 'site’s license includes it' : '站点获授此功能后');
    await expect(editing).toContainText(
      en ? 'any member with edit access to the file' : '有文件编辑权限的普通成员',
    );
    await expect(editing).toContainText(en ? 'No admin role is needed' : '无需管理员身份');
    await expect(editing).toContainText(
      en ? 'Direct grants need no organization' : '直接授权给个人不需要组织',
    );
    await expect(editing).toContainText(
      en
        ? /through an organization or department.*requires the separate sharing option/
        : /通过组织或部门授予编辑权限.*单独获得「组织与部门共享」授权/,
    );
    await expect(preview).toContainText(
      en ? 'Each option must be explicitly included' : '须在授权中逐项列明',
    );
    await expect(preview).toContainText(
      en ? 'Neither requires the other or an organization' : '互不依赖，也无需创建或加入组织',
    );
    await expect(preview).toContainText(en ? 'Existing licenses' : '旧授权不会自动');
    await expect(preview).toContainText(en ? 'renewal' : '续期');
    await expect(preview).not.toContainText(/[¥￥$]/);
    await expect(preview.locator('a, button')).toHaveCount(0);
  });
  test(`${path} Ultimate quotes show each opt-in only for new purchases`, async ({ page }) => {
    await page.route(endpoint, (r) =>
      r.fulfill({
        json: inventory(
          quote('H', 3, [1004], 1200, 900),
          quote('C', 3, [1005], 1200, 900),
          quote('HC', 3, [1004, 1005], 1200, 900),
          quote('Team', 3, [1003, 1005], 1200, 900),
        ),
      }),
    );
    await page.goto(path);
    await checkTerms(page);
    const quotes = page.locator('[data-tier="3"] .quote');
    const added = en ? 'New purchases include: ' : '新购包含：';
    const sharing = en ? 'Organization and department sharing' : '组织与部门共享';
    const team = [sharing, collaboration].join(en ? ', ' : '、');
    await expect(quotes.locator('small').filter({ hasText: added })).toHaveText(
      [history, collaboration, candidateOptions, team].map((name) => added + name),
    );
    const missing = quotes
      .nth(1)
      .locator('small')
      .filter({ hasText: en ? 'Not included:' : '新购不含：' });
    await expect(missing).toContainText(sharing);
    await expect(missing).toContainText(history);
    await expect(quotes.locator('small').filter({ hasText: /AnyDoc|SMB|WebDAV/ })).toHaveCount(0);
    const renewal = en ? 'Renewal: ¥9' : '续费 ¥9';
    await expect(quotes.locator('small').filter({ hasText: renewal })).toHaveText(Array(4).fill(renewal));
    await expect(page.locator('.candidate')).toBeVisible();
    await page.setViewportSize({ width: 320, height: 800 });
    await layout(page);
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
      await expect(pro.first()).toContainText(/AnyDoc.*Markdown/);
      await expect(pro.last()).not.toContainText(/S3|组织|organization|AnyDoc/i);
      await expect(plans.locator('[data-tier="2"]')).not.toContainText(
        /文件历史版本|多人实时协作|version history|real-time collaboration/i,
      );
      await expect(ultimate.locator('strong')).toHaveText(['¥37', '¥42']);
      const both = en
        ? 'Advanced file indexing, Organization and department sharing'
        : '高级文件索引、组织与部门共享';
      const excluded = en ? 'Not included: ' : '新购不含：';
      await expect(ultimate.first()).toContainText(excluded + both + (en ? ', ' : '、') + candidateOptions);
      await expect(ultimate.first()).toContainText(/AnyDoc.*Markdown/);
      await expect(ultimate.last()).toContainText((en ? 'New purchases include: ' : '新购包含：') + both);
      await expect(ultimate.last()).toContainText(excluded + candidateOptions);
      await expect(ultimate.last()).not.toContainText(/SMB|S3|AnyDoc/);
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
    await expect(page.locator('.candidate dt')).toHaveText([history, collaboration]);
    await expect(page.locator('.candidate')).toBeVisible();
    await page.keyboard.press('Tab');
    await expect(page.locator('.skip')).toBeFocused();
    await page.keyboard.press('Enter');
    await page.locator('#claim-coded').focus();
    for (const id of panels) {
      await expect(page.locator('#' + id)).toBeFocused();
      await expect(page.locator('#panel-' + id)).toBeVisible();
      await expect(page.locator('.feature:visible')).toHaveCount(1);
      if (id === 'mermaid') {
        const reading = page.locator('#panel-mermaid');
        await expect(reading).toContainText(
          en ? /Pro and Ultimate.*format plugins/ : /专业版和旗舰版.*格式插件/,
        );
        await expect(reading).toContainText(/AnyDoc.*Markdown/);
        await expect(reading).toContainText(en ? 'locally in your browser' : '浏览器本地');
        await expect(reading).toContainText(en ? 'third parties' : '第三方');
      }
      await layout(page);
      await page.keyboard.press('ArrowRight');
    }
    await page.locator('.primary').first().click();
    await expect(page).toHaveURL(path + '#download');
    await page.locator('.desktop details summary').click();
    await expect(page.locator('.desktop details p').first()).toBeVisible();
    await page.locator('.locale').click();
    await expect(page).toHaveURL(base + (en ? '' : 'en/'));
    await expect(page.locator('.logo')).toHaveText(en ? '私屿' : 'Bitbit');
    await page.close();
  });
}
