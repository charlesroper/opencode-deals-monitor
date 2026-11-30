import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const repoRoot = path.resolve(import.meta.dirname, '..');
const tmpPublic = fs.mkdtempSync(path.join(os.tmpdir(), 'opencode-browser-test-'));

// Build fresh HTML from current src + saved data/ so tests always exercise latest code.
execFileSync('uv', ['run', 'opencode-monitor', '--render-only'], {
  cwd: repoRoot,
  env: { ...process.env, PUBLIC_DIR: tmpPublic },
  stdio: 'pipe',
});

const browsersPath = path.join(os.homedir(), '.config/agent/browsers.json');
const browsers = JSON.parse(fs.readFileSync(browsersPath, 'utf8'));
const { chromium } = await import(pathToFileURL(browsers.playwrightCorePath).href);

const server = http.createServer((req, res) => {
  const urlPath = (req.url || '/').split('?')[0];
  if (urlPath === '/external.html') {
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    res.end('<!doctype html><html lang="en"><body><h1>External page</h1></body></html>');
    return;
  }
  const rel = urlPath === '/' ? 'index.html' : urlPath.replace(/^\/+/, '');
  const fp = path.join(tmpPublic, rel);
  if (!fp.startsWith(tmpPublic) || !fs.existsSync(fp)) {
    res.writeHead(404);
    res.end('Not found');
    return;
  }
  res.writeHead(200, { 'Content-Type': fp.endsWith('.html') ? 'text/html; charset=utf-8' : 'application/octet-stream' });
  fs.createReadStream(fp).pipe(res);
});

await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const port = server.address().port;
const baseUrl = `http://127.0.0.1:${port}/`;
const crossOriginExternalUrl = `http://localhost:${port}/external.html`;

const browser = await chromium.launch({
  executablePath: browsers.engines.chromium.executablePath,
  args: browsers.launchArgs,
});

function disclosureFor(page, headingId) {
  return page.locator('details.tablePanel').filter({ has: page.locator(`#${headingId}`) });
}

async function isNotInGoVisible(page) {
  return page.locator('.modelsTable .tableRow--unavailable').first().evaluate(
    (el) => getComputedStyle(el).display !== 'none',
  );
}

function trackPageErrors(page) {
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  return errors;
}

function assertNear(actual, expected, msg) {
  assert.ok(Math.abs(actual - expected) <= 5, `${msg}: expected ~${expected}, got ${actual}`);
}

try {
  // 1. JS-disabled baseline
  {
    const context = await browser.newContext({
      viewport: { width: 1280, height: 800 },
      javaScriptEnabled: false,
    });
    const page = await context.newPage();
    await page.goto(baseUrl, { waitUntil: 'load' });

    assert.equal(
      await page.locator('thead th button').count(),
      0,
      'JS disabled: table headers must not render dead <button> elements',
    );
    assert.equal(await page.evaluate(() => history.scrollRestoration), 'auto');

    // Disclosures open and close natively
    const allDisclosure = disclosureFor(page, 'all-models-heading');
    assert.equal(await allDisclosure.evaluate((d) => d.open), false);
    await allDisclosure.locator('summary').click();
    assert.equal(await allDisclosure.evaluate((d) => d.open), true);
    await allDisclosure.locator('summary').click();
    assert.equal(await allDisclosure.evaluate((d) => d.open), false);

    // Go filter hides Not in Go rows initially, reveals on uncheck, stays synced after Back
    const filterInput = page.locator('.rowFilter-input');
    assert.equal(await filterInput.isChecked(), true);
    assert.equal(await isNotInGoVisible(page), false);

    await filterInput.uncheck();
    assert.equal(await isNotInGoVisible(page), true);

    await page.goto(crossOriginExternalUrl, { waitUntil: 'load' });
    await page.goBack({ waitUntil: 'load' });
    assert.equal(await isNotInGoVisible(page), !(await filterInput.isChecked()));

    await context.close();
  }

  // 2. JS-enabled: button injection, sorting across all tables, persistence across Back + reload, hash precedence, fresh tab
  {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();
    const errors = trackPageErrors(page);

    await page.goto(baseUrl, { waitUntil: 'load' });
    assert.equal(await page.evaluate(() => history.scrollRestoration), 'auto');

    // Enhanced <button type="button"> in every th
    const thCount = await page.locator('thead th').count();
    const btnCount = await page.locator('thead th button[type="button"]').count();
    assert.ok(thCount > 0 && thCount === btnCount, 'JS enabled: every thead th should get a sort button');

    // Verify sorting works across all four tables
    for (const headingId of ['new-heading', 'free-heading', 'limited-heading', 'all-models-heading']) {
      const panel = disclosureFor(page, headingId);
      await panel.locator('summary').click();
      const table = panel.locator('table');
      await table.locator('thead button', { hasText: 'Model' }).click();
      assert.equal(
        await table.locator('thead th', { hasText: 'Model' }).getAttribute('aria-sort'),
        'ascending',
        `${headingId}: Model column should sort ascending`,
      );
      await panel.locator('summary').click();
    }

    // Open Free models and All tracked models, uncheck Go filter, sort All tracked models by Model
    const newDisclosure = disclosureFor(page, 'new-heading');
    const freeDisclosure = disclosureFor(page, 'free-heading');
    const limitedDisclosure = disclosureFor(page, 'limited-heading');
    const allDisclosure = disclosureFor(page, 'all-models-heading');

    await freeDisclosure.locator('summary').click();
    await allDisclosure.locator('summary').click();

    const filterInput = page.locator('.rowFilter-input');
    await filterInput.uncheck();
    assert.equal(await isNotInGoVisible(page), true);

    const modelsTable = allDisclosure.locator('table');
    // Re-click Model once (was ascending -> descending) then verify saved descending sort & rows
    await modelsTable.locator('thead button', { hasText: 'Model' }).click();
    assert.equal(await modelsTable.locator('thead th', { hasText: 'Model' }).getAttribute('aria-sort'), 'descending');
    const sortedFirstRows = await modelsTable.locator('tbody th a').evaluateAll((els) => els.slice(0, 5).map((e) => e.textContent));

    await page.evaluate(() => window.scrollTo(0, 900));
    await page.waitForTimeout(150);
    const savedY = await page.evaluate(() => window.scrollY);
    assert.ok(savedY >= 800, `expected scrollY >= 800, got ${savedY}`);

    // Navigate cross-origin and return via Back
    await page.goto(crossOriginExternalUrl, { waitUntil: 'load' });
    await page.goBack({ waitUntil: 'load' });
    await page.waitForTimeout(50);

    assert.equal(await page.evaluate(() => history.scrollRestoration), 'manual');
    assert.equal(await filterInput.isChecked(), false, 'Go filter stays unchecked after Back');
    assert.equal(await isNotInGoVisible(page), true, 'Not in Go rows remain visible after Back');
    assert.equal(await newDisclosure.evaluate((d) => d.open), false);
    assert.equal(await freeDisclosure.evaluate((d) => d.open), true, 'Free models Disclosure stays open after Back');
    assert.equal(await limitedDisclosure.evaluate((d) => d.open), false);
    assert.equal(await allDisclosure.evaluate((d) => d.open), true, 'All tracked models Disclosure stays open after Back');
    assert.equal(await modelsTable.locator('thead th', { hasText: 'Model' }).getAttribute('aria-sort'), 'descending', 'Sort state restored after Back');
    assert.deepEqual(
      await modelsTable.locator('tbody th a').evaluateAll((els) => els.slice(0, 5).map((e) => e.textContent)),
      sortedFirstRows,
      'Sorted row order restored after Back',
    );
    assertNear(await page.evaluate(() => window.scrollY), savedY, 'scrollY after Back');

    // Reload tab also preserves filter, Disclosures, active sort, and scrollY
    await page.reload({ waitUntil: 'load' });
    await page.waitForTimeout(50);
    assert.equal(await filterInput.isChecked(), false, 'Go filter persists across reload');
    assert.equal(await freeDisclosure.evaluate((d) => d.open), true, 'Free models Disclosure persists across reload');
    assert.equal(await allDisclosure.evaluate((d) => d.open), true, 'All tracked models Disclosure persists across reload');
    assert.equal(await modelsTable.locator('thead th', { hasText: 'Model' }).getAttribute('aria-sort'), 'descending', 'Sort state persists across reload');
    assert.deepEqual(
      await modelsTable.locator('tbody th a').evaluateAll((els) => els.slice(0, 5).map((e) => e.textContent)),
      sortedFirstRows,
      'Sorted row order persists across reload',
    );
    assertNear(await page.evaluate(() => window.scrollY), savedY, 'scrollY after reload');

    // URL fragment (#chg-...) overrides saved scroll position and keeps scrollRestoration auto
    const lastEntryId = await page.locator('.changesLog-entry').last().getAttribute('id');
    assert.ok(lastEntryId && lastEntryId.startsWith('chg-'));
    await page.goto(crossOriginExternalUrl, { waitUntil: 'load' });
    await page.goto(`${baseUrl}#${lastEntryId}`, { waitUntil: 'load' });
    await page.waitForTimeout(50);
    assert.equal(await page.evaluate(() => history.scrollRestoration), 'auto');
    const targetRect = await page.locator(`#${lastEntryId}`).evaluate((el) => {
      const r = el.getBoundingClientRect();
      return { top: r.top, bottom: r.bottom, vh: window.innerHeight };
    });
    const hashScrollY = await page.evaluate(() => window.scrollY);
    assert.ok(hashScrollY > savedY + 100, `URL fragment must jump past savedY (${savedY}), got ${hashScrollY}`);
    assert.ok(targetRect.top >= 0 && targetRect.bottom <= targetRect.vh, `fragment target must be visible in viewport, got ${JSON.stringify(targetRect)}`);

    // Simulated bfcache pageshow (persisted: true) resyncs state from sessionStorage
    await page.evaluate(() => {
      document.querySelector('.rowFilter-input').checked = true;
      document.querySelectorAll('details.tablePanel').forEach((d) => { d.open = false; });
      window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }));
    });
    assert.equal(await filterInput.isChecked(), false, 'pageshow persisted resyncs Go filter');
    assert.equal(await allDisclosure.evaluate((d) => d.open), true, 'pageshow persisted resyncs Disclosures');

    // Fresh tab starts clean
    const freshPage = await context.newPage();
    await freshPage.goto(baseUrl, { waitUntil: 'load' });
    assert.equal(await freshPage.locator('.rowFilter-input').isChecked(), true);
    assert.equal(await freshPage.locator('details.tablePanel[open]').count(), 0);
    assert.equal(await freshPage.evaluate(() => window.scrollY), 0);
    await freshPage.close();

    assert.deepEqual(errors, []);
    await context.close();
  }

  // 3. Blocked or corrupt sessionStorage degrades silently
  {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();
    const errors = trackPageErrors(page);

    await page.addInitScript(() => {
      try {
        sessionStorage.setItem('opencode-deals-ui-state', '{corrupt-json');
      } catch {}
    });
    await page.goto(baseUrl, { waitUntil: 'load' });
    assert.equal(await page.locator('.rowFilter-input').isChecked(), true);
    assert.deepEqual(errors, [], 'corrupt sessionStorage must not throw');

    const page2 = await context.newPage();
    const errors2 = trackPageErrors(page2);
    await page2.addInitScript(() => {
      Object.defineProperty(window, 'sessionStorage', {
        get() { throw new DOMException('Blocked', 'SecurityError'); },
      });
    });
    await page2.goto(baseUrl, { waitUntil: 'load' });
    await page2.locator('details.tablePanel > summary').first().click();
    await page2.locator('.rowFilter-input').uncheck();
    assert.deepEqual(errors2, [], 'blocked sessionStorage must not throw');

    await context.close();
  }

  console.log('browser_ui_check: ALL CHECKS PASSED');
} finally {
  await browser.close();
  server.close();
  fs.rmSync(tmpPublic, { recursive: true, force: true });
}
