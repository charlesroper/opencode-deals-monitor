import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const repoRoot = path.resolve(import.meta.dirname, '..');
const skipRender = process.argv.includes('--skip-render');
const tmpPublic = skipRender ? null : fs.mkdtempSync(path.join(os.tmpdir(), 'opencode-browser-test-'));
const serveDir = skipRender ? path.join(repoRoot, 'public') : tmpPublic;

const shotIdx = process.argv.indexOf('--screenshots');
const shotDir = shotIdx >= 0
  ? (process.argv[shotIdx + 1] && !process.argv[shotIdx + 1].startsWith('--')
    ? path.resolve(process.argv[shotIdx + 1])
    : fs.mkdtempSync(path.join(os.tmpdir(), 'opencode-shots-')))
  : null;
if (shotDir) {
  fs.mkdirSync(shotDir, { recursive: true });
}

if (!skipRender) {
  // Build fresh HTML from current src + saved data/ so tests always exercise latest code.
  execFileSync('uv', ['run', 'opencode-monitor', '--render-only'], {
    cwd: repoRoot,
    env: { ...process.env, PUBLIC_DIR: serveDir },
    stdio: 'pipe',
  });
}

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
  const fp = path.join(serveDir, rel);
  if (!fp.startsWith(serveDir) || !fs.existsSync(fp)) {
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
  return page.locator('details.disclosure').filter({ has: page.locator(`#${headingId}`) });
}

async function isNotInGoVisible(page) {
  return page.locator('[aria-labelledby="all-models-heading"] .modelTable-row-isNotInGo').first().evaluate(
    (el) => getComputedStyle(el).display !== 'none',
  );
}

function trackPageErrors(page) {
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (msg) => {
    if (msg.type() === 'error') { errors.push(msg.text()); }
  });
  return errors;
}

async function assertClearsStickyBar(locator, msg) {
  const rect = await locator.evaluate((el) => {
    const r = el.getBoundingClientRect();
    const bar = document.querySelector('.tableControls').getBoundingClientRect();
    return { top: r.top, bottom: r.bottom, barBottom: bar.bottom, vh: window.innerHeight };
  });
  assert.ok(
    rect.top >= rect.barBottom - 1 && rect.bottom <= rect.vh,
    `${msg} must clear sticky .tableControls, got ${JSON.stringify(rect)}`,
  );
}

async function columnEnds(table, headerText) {
  return table.evaluate((t, label) => {
    const idx = Array.from(t.tHead.rows[0].cells).findIndex((c) => c.textContent.trim() === label);
    const rows = t.tBodies[0].rows;
    return {
      first: rows[0].cells[idx].textContent.trim(),
      last: rows[rows.length - 1].cells[idx].textContent.trim(),
    };
  }, headerText);
}

async function assertTableScrollFocusOnTab(page, disclosure) {
  await disclosure.locator('summary').focus();
  await page.keyboard.press('Tab');
  const focus = await disclosure.locator('.tableScroll').evaluate((el) => {
    const cs = getComputedStyle(el);
    return {
      isFocused: document.activeElement === el,
      outlineStyle: cs.outlineStyle,
      outlineWidth: parseFloat(cs.outlineWidth),
      outlineOffset: cs.outlineOffset,
      outlineColor: cs.outlineColor,
      bodyBg: getComputedStyle(document.body).backgroundColor,
    };
  });
  assert.equal(focus.isFocused, true, 'Tab from summary must focus .tableScroll');
  assert.notEqual(focus.outlineStyle, 'none', '.tableScroll must have a visible focus outline');
  assert.ok(focus.outlineWidth >= 2, `expected >= 2px outline, got ${focus.outlineWidth}`);
  assert.equal(focus.outlineOffset, '-2px', '.tableScroll focus outline must be inset inside .disclosure');
  assert.notEqual(focus.outlineColor, focus.bodyBg, '.tableScroll focus outline must contrast with page background');
}

function assertNear(actual, expected, msg) {
  assert.ok(Math.abs(actual - expected) <= 5, `${msg}: expected ~${expected}, got ${actual}`);
}

async function sortAnnouncement(page) {
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(resolve)));
  return page.locator('main [role="status"][aria-live="polite"]').textContent();
}

try {
  // 1. JS-disabled baseline
  {
    const context = await browser.newContext({
      viewport: { width: 1280, height: 800 },
      javaScriptEnabled: false,
    });
    const page = await context.newPage();
    const errors = trackPageErrors(page);
    await page.goto(baseUrl, { waitUntil: 'load' });

    assert.equal(
      await page.locator('thead th button').count(),
      0,
      'JS disabled: table headers must not render dead <button> elements',
    );
    assert.equal(
      await page.locator('.toggleStack').count(),
      0,
      'JS disabled: theme and Research search toggles must not render without JS',
    );
    assert.equal(await page.evaluate(() => history.scrollRestoration), 'auto');

    // Disclosures open and close natively (including Recent changes)
    const changesNoJs = disclosureFor(page, 'changes-heading');
    assert.equal(await changesNoJs.evaluate((d) => d.open), false);
    await changesNoJs.locator('summary').click();
    assert.equal(await changesNoJs.evaluate((d) => d.open), true);
    await changesNoJs.locator('summary').click();
    assert.equal(await changesNoJs.evaluate((d) => d.open), false);

    const allDisclosure = disclosureFor(page, 'all-models-heading');
    assert.equal(await allDisclosure.evaluate((d) => d.open), false);
    await allDisclosure.locator('summary').click();
    assert.equal(await allDisclosure.evaluate((d) => d.open), true);

    const requestFill = allDisclosure
      .locator('.requestBars-fill:not(.requestBars-fill--unlimited)')
      .first();
    const requestMetrics = await requestFill.evaluate((el) => {
      const fill = el.getBoundingClientRect();
      const track = el.parentElement.getBoundingClientRect();
      return {
        fillWidth: fill.width,
        fillHeight: fill.height,
        trackWidth: track.width,
        trackRadius: getComputedStyle(el.parentElement).borderRadius,
        trackHidden: el.parentElement.getAttribute('aria-hidden'),
        valueSource: el.getAttribute('style'),
      };
    });
    assert.ok(requestMetrics.fillWidth >= 2, `Request bar fill must be visible, got ${JSON.stringify(requestMetrics)}`);
    assert.ok(requestMetrics.fillWidth <= requestMetrics.trackWidth, `Request bar fill must stay inside track, got ${JSON.stringify(requestMetrics)}`);
    assert.ok(requestMetrics.fillHeight > 0, `Request bar fill must have height, got ${JSON.stringify(requestMetrics)}`);
    assert.notEqual(requestMetrics.trackRadius, '0px', 'Request bar track must be rounded');
    assert.equal(requestMetrics.trackHidden, 'true', 'Request bar track must stay decorative');
    assert.match(requestMetrics.valueSource || '', /--request-value: \d+/, 'Request bar must use a raw CSS value');

    const logScale = await allDisclosure.locator('.modelTable').evaluate((table) => {
      const max = Number.parseFloat(getComputedStyle(table).getPropertyValue('--request-max'));
      const min = Number.parseFloat(getComputedStyle(table).getPropertyValue('--request-min'));
      // Hidden rows (e.g. Not in Go while the Go filter is unchecked) have
      // no rendered width; only measure bars that are actually laid out.
      const deviations = Array.from(
        table.querySelectorAll('.requestBars-fill:not(.requestBars-fill--unlimited)'),
      )
        .filter((fill) => fill.parentElement.clientWidth > 0)
        .map((fill) => {
          const value = Number.parseFloat(fill.style.getPropertyValue('--request-value'));
          const track = fill.parentElement.clientWidth;
          const actual = fill.getBoundingClientRect().width / track;
          const expected = Math.log(1 + value / min) / Math.log(1 + max / min);
          return Math.abs(actual - expected);
        });
      return { min, max, count: deviations.length, worst: Math.max(...deviations) };
    });
    assert.ok(logScale.count > 0 && Number.isFinite(logScale.min) && Number.isFinite(logScale.max), `Request bar scale metadata missing: ${JSON.stringify(logScale)}`);
    assert.ok(logScale.worst < 0.01, `Request bar widths must follow CSS log() scaling: ${JSON.stringify(logScale)}`);

    await allDisclosure.locator('summary').click();
    assert.equal(await allDisclosure.evaluate((d) => d.open), false);

    // Go filter hides Not in Go rows initially, reveals when checked, stays synced after Back
    const filterInput = page.locator('.goFilter-input');
    assert.equal(await filterInput.isChecked(), false);
    assert.equal(await isNotInGoVisible(page), false);

    await filterInput.check();
    assert.equal(await isNotInGoVisible(page), true);

    await page.goto(crossOriginExternalUrl, { waitUntil: 'load' });
    await page.goBack({ waitUntil: 'load' });
    assert.equal(await isNotInGoVisible(page), await filterInput.isChecked());

    assert.deepEqual(errors, [], 'JS-disabled baseline must have no page or console errors');
    await context.close();
  }

  // 2. JS-enabled: button injection, sorting across all tables, persistence across Back + reload, hash precedence, fresh tab
  {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();
    const errors = trackPageErrors(page);

    await page.goto(baseUrl, { waitUntil: 'load' });
    assert.equal(await page.evaluate(() => history.scrollRestoration), 'auto');

    // Enhanced <button type="button"> + inline SVG icon in every sortable th (Links stays plain)
    const headerStats = await page.locator('thead th').evaluateAll((ths) => ({
      total: ths.length,
      sortable: ths.filter((th) => Boolean(th.dataset.sortId)).length,
      buttons: ths.filter((th) => th.querySelector('button[type="button"].modelTable-sort')).length,
      icons: ths.filter((th) => th.querySelector('button svg.modelTable-sortIcon[aria-hidden="true"]')).length,
      linksPlain: ths
        .filter((th) => th.textContent.trim() === 'Links')
        .every((th) => !th.querySelector('button') && !th.hasAttribute('aria-sort') && !th.classList.contains('modelTable-headCell-isSortable')),
      estReqThHasAriaLabel: ths
        .some((th) => th.dataset.sortId === 'estimated-requests' && th.hasAttribute('aria-label')),
      estReqBtnAriaLabel: ths
        .find((th) => th.dataset.sortId === 'estimated-requests')
        ?.querySelector('button')
        ?.getAttribute('aria-label'),
      inactiveHaveAriaSort: ths
        .filter((th) => th.dataset.sortId && th.dataset.sortId !== 'go-monthly')
        .some((th) => th.hasAttribute('aria-sort')),
      goInitialDesc: ths
        .filter((th) => th.dataset.sortId === 'go-monthly')
        .every((th) => th.getAttribute('aria-sort') === 'descending'
          && th.querySelector('button')?.classList.contains('modelTable-sort-isDesc')
          && th.querySelector('svg')?.classList.contains('modelTable-sortIcon-isActive')),
    }));
    assert.ok(headerStats.sortable > 0 && headerStats.sortable < headerStats.total, `Expected sortable and non-sortable headers, got ${JSON.stringify(headerStats)}`);
    assert.equal(headerStats.buttons, headerStats.sortable, 'Every sortable th must get a sort button');
    assert.equal(headerStats.icons, headerStats.sortable, 'Every sort button must get an inline SVG indicator');
    assert.equal(headerStats.linksPlain, true, 'Links header must stay a plain non-sortable th');
    assert.ok(
      await page.locator('.pageFooter a[href="https://arena.ai/leaderboard/code/webdev"]').count() > 0,
      'Footer must credit Arena.ai with its Code Arena link',
    );
    assert.ok(
      await page.locator('.pageFooter a[href="https://epoch.ai/eci"]').count() > 0,
      'Footer must credit Epoch AI with its ECI link',
    );
    assert.ok(
      (await page.locator('.pageFooter').innerText()).includes('CC BY 4.0'),
      'Footer must credit Arena.ai and Epoch AI under CC BY 4.0',
    );
    assert.equal(headerStats.estReqThHasAriaLabel, false, 'JS enhancement must move aria-label off th onto button');
    assert.equal(headerStats.estReqBtnAriaLabel, 'Estimated requests per five hours');
    assert.equal(headerStats.inactiveHaveAriaSort, false, 'Inactive headers must omit aria-sort');
    assert.equal(headerStats.goInitialDesc, true, 'Go monthly must start descending with active state classes');
    assert.equal(
      await sortAnnouncement(page),
      '',
      'Sort live region must stay empty on initial page load',
    );

    const headerIcon = await page.locator('.pageHeader-icon').boundingBox();
    const headerTitle = await page.locator('.pageHeader-title').boundingBox();
    assert.ok(headerIcon && headerTitle && headerIcon.x + headerIcon.width <= headerTitle.x, `Page icon must sit left of the title, got icon=${JSON.stringify(headerIcon)}, title=${JSON.stringify(headerTitle)}`);
    assert.ok(Math.abs((headerIcon.y + headerIcon.height / 2) - (headerTitle.y + headerTitle.height / 2)) <= 1, `Page icon must centre on the title, got icon=${JSON.stringify(headerIcon)}, title=${JSON.stringify(headerTitle)}`);

    // Focus outline (via keyboard Tab) and WCAG 2.2 AA tap target sizes (>= 24x24px)
    const firstDisclosure = disclosureFor(page, 'all-models-heading');
    const disclosureGaps = await page.evaluate(() => {
      const boxes = Array.from(document.querySelectorAll('details.disclosure')).map(
        (el) => el.getBoundingClientRect(),
      );
      return boxes.slice(1).map((box, i) => box.top - boxes[i].bottom);
    });
    assert.ok(
      disclosureGaps.every((gap) => gap <= 13),
      `Disclosure gaps must be about half of 24px, got ${JSON.stringify(disclosureGaps)}`,
    );
    await firstDisclosure.locator('summary').click();
    await page.keyboard.press('Tab'); // .tableScroll
    await page.keyboard.press('Tab'); // first sort button (Model)
    const focusMetrics = await page.evaluate(() => {
      const el = document.activeElement;
      const s = getComputedStyle(el);
      return { tag: el.tagName, cls: el.className, outlineStyle: s.outlineStyle, outlineWidth: parseFloat(s.outlineWidth) };
    });
    assert.equal(focusMetrics.cls, 'modelTable-sort', `Tab from disclosure must reach sort button, got ${JSON.stringify(focusMetrics)}`);
    assert.ok(focusMetrics.outlineStyle === 'solid' && focusMetrics.outlineWidth >= 2, `Sort button must keep :focus-visible outline, got ${JSON.stringify(focusMetrics)}`);
    const goRect = await firstDisclosure.locator('thead button', { hasText: /^Go monthly$/ }).boundingBox();
    assert.ok(goRect && goRect.width >= 24 && goRect.height >= 24, `Go monthly sort button must be >= 24x24, got ${JSON.stringify(goRect)}`);
    const linkRect = await firstDisclosure.locator('.linksCell-link').first().boundingBox();
    assert.ok(linkRect && linkRect.height >= 24, `linksCell-link must be >= 24px tall, got ${JSON.stringify(linkRect)}`);

    const changesDisclosure = disclosureFor(page, 'changes-heading');
    assert.equal(await changesDisclosure.evaluate((d) => d.open), false, 'Recent changes Disclosure starts closed');
    await changesDisclosure.locator('summary').click();
    const permalinkRect = await page.locator('.changesLog-permalink').first().boundingBox();
    assert.ok(permalinkRect && permalinkRect.width >= 24 && permalinkRect.height >= 24, `changesLog-permalink must be >= 24x24, got ${JSON.stringify(permalinkRect)}`);
    const timeRect = await page.locator('.changesLog-time').first().boundingBox();
    const titleRect = await page.locator('.changesLog-entryTitle > span').first().boundingBox();
    assert.ok(timeRect && titleRect && timeRect.y + timeRect.height <= titleRect.y + 1, `changesLog-time must sit visually above entry title: time=${JSON.stringify(timeRect)}, title=${JSON.stringify(titleRect)}`);
    const modelRect = await page.locator('.changesLog-model').first().boundingBox();
    const modelItemsRect = await page.locator('.changesLog-modelItems').first().boundingBox();
    assert.ok(modelRect && modelItemsRect && modelRect.y + modelRect.height <= modelItemsRect.y + 1, `changesLog-modelItems must sit below changesLog-model: model=${JSON.stringify(modelRect)}, items=${JSON.stringify(modelItemsRect)}`);
    assert.ok(modelItemsRect.x > modelRect.x, `changesLog-modelItems must indent under changesLog-model: model=${JSON.stringify(modelRect)}, items=${JSON.stringify(modelItemsRect)}`);
    await changesDisclosure.locator('summary').click();
    const filterRect = await page.locator('.goFilter').boundingBox();
    assert.ok(filterRect && filterRect.height >= 24, `goFilter label must be >= 24px tall, got ${JSON.stringify(filterRect)}`);
    const toggleRect = await firstDisclosure.locator('summary').boundingBox();
    assert.ok(toggleRect && toggleRect.height >= 24, `disclosure summary must be >= 24px tall, got ${JSON.stringify(toggleRect)}`);
    const footerRhythm = await page.evaluate(() => {
      const rect = (el) => {
        const r = el.getBoundingClientRect();
        return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, height: r.height };
      };
      const textLeft = (link) => {
        const textNode = Array.from(link.childNodes).find((n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim());
        const r = document.createRange();
        r.selectNodeContents(textNode);
        return r.getBoundingClientRect().left;
      };
      const metaEl = document.querySelector('.pageFooter-meta');
      const metaLabels = Array.from(document.querySelectorAll('.pageFooter-metaLabel')).map(rect);
      const metaValues = Array.from(document.querySelectorAll('.pageFooter-metaValue')).map(rect);
      const divider = rect(document.querySelector('.pageFooter-divider'));
      const scoresEl = document.querySelector('.pageFooter-scores');
      const scores = rect(scoresEl);
      const circle = rect(document.querySelector('.pageFooter-score'));
      const sourceEl = document.querySelector('.pageFooter-source');
      const source = rect(sourceEl);
      const sourceLinkEl = sourceEl.querySelector('.pageFooter-link');
      const sourceLink = rect(sourceLinkEl);
      const sourceIcon = rect(sourceEl.querySelector('.pageFooter-sourceIcon'));
      const bylineEl = document.querySelector('.pageFooter-byline');
      const byline = rect(bylineEl);
      const bylineLinkEl = bylineEl.querySelector('.pageFooter-link');
      const bylineLink = rect(bylineLinkEl);
      const bylineIcon = rect(document.querySelector('.pageFooter-bylineIcon'));
      const dataLink = metaEl.querySelector('a');
      const dataLinkStyle = getComputedStyle(dataLink);
      return {
        bodyFontSize: getComputedStyle(document.body).fontSize,
        footerFontSizes: [metaEl, document.querySelector('.pageFooter-text'), scoresEl, sourceEl, bylineEl]
          .map((el) => getComputedStyle(el).fontSize),
        dataLinkDecoration: {
          line: dataLinkStyle.textDecorationLine,
          thickness: dataLinkStyle.textDecorationThickness,
          offset: dataLinkStyle.textUnderlineOffset,
          color: dataLinkStyle.color,
          decorationColor: dataLinkStyle.textDecorationColor,
        },
        metaLabels,
        metaValues,
        divider,
        scores,
        lineHeight: parseFloat(getComputedStyle(scoresEl).lineHeight),
        circle,
        source,
        sourceLink,
        sourceIcon,
        sourceTextLeft: textLeft(sourceLinkEl),
        byline,
        bylineLink,
        bylineIcon,
        bylineTextLeft: textLeft(bylineLinkEl),
        circleCenter: circle.top + circle.height / 2,
        scoresCenter: scores.top + scores.height / 2,
        sourceCenter: source.top + source.height / 2,
        sourceIconCenter: sourceIcon.top + sourceIcon.height / 2,
        bylineCenter: byline.top + byline.height / 2,
        bylineIconCenter: bylineIcon.top + bylineIcon.height / 2,
      };
    });
    assert.equal(footerRhythm.bodyFontSize, '16px', `Body text should be 16px, got ${footerRhythm.bodyFontSize}`);
    assert.deepEqual(
      footerRhythm.footerFontSizes,
      ['15px', '15px', '15px', '15px', '15px'],
      `Footer sections must share uniform 15px size, got ${JSON.stringify(footerRhythm.footerFontSizes)}`,
    );
    assert.equal(footerRhythm.dataLinkDecoration.line, 'underline');
    assert.equal(footerRhythm.dataLinkDecoration.thickness, '1px');
    assert.notEqual(
      footerRhythm.dataLinkDecoration.decorationColor,
      footerRhythm.dataLinkDecoration.color,
      'Resting link underline must be subtler than text colour',
    );
    assert.ok(
      Math.abs(footerRhythm.metaValues[0].left - footerRhythm.metaValues[1].left) <= 1,
      `Data and Sources values must align in column 2: ${JSON.stringify(footerRhythm.metaValues)}`,
    );
    assert.ok(footerRhythm.metaValues[0].left > footerRhythm.metaLabels[1].right, 'Meta values must sit right of Sources label');
    assert.ok(footerRhythm.divider.top > footerRhythm.metaValues[1].bottom, 'Divider must sit below top footer block');
    assert.ok(footerRhythm.scores.top > footerRhythm.divider.bottom, 'PageSpeed scores must sit below divider');
    assert.ok(Math.abs(footerRhythm.scores.height - footerRhythm.lineHeight) <= 0.5, `Footer score row must stay one text line high, got ${JSON.stringify(footerRhythm)}`);
    assert.ok(Math.abs(footerRhythm.circleCenter - footerRhythm.scoresCenter) <= 1, `Footer score circles must centre on the score row, got ${JSON.stringify(footerRhythm)}`);
    assert.ok(footerRhythm.source.top > footerRhythm.scores.bottom, `Footer source link must sit below the score row, got ${JSON.stringify(footerRhythm)}`);
    assert.ok(footerRhythm.sourceLink.height >= 24, `Footer source link must be >= 24px tall, got ${JSON.stringify(footerRhythm)}`);
    assert.ok(Math.abs(footerRhythm.sourceIconCenter - footerRhythm.sourceCenter) <= 1, `Footer GitHub icon must centre on the source row, got ${JSON.stringify(footerRhythm)}`);
    assert.ok(footerRhythm.byline.top > footerRhythm.source.bottom, `Footer byline must sit below the source row, got ${JSON.stringify(footerRhythm)}`);
    assert.ok(footerRhythm.bylineLink.height >= 24, `Footer byline link must be >= 24px tall, got ${JSON.stringify(footerRhythm)}`);
    assert.ok(Math.abs(footerRhythm.circle.height - 28) <= 0.5, `Footer score circles must be 1.75rem (28px), got ${JSON.stringify(footerRhythm)}`);
    assert.ok(Math.abs(footerRhythm.bylineIcon.height - 28) <= 0.5, `Footer byline icon must be 1.75rem (28px), got ${JSON.stringify(footerRhythm)}`);
    assert.ok(Math.abs(footerRhythm.bylineIconCenter - footerRhythm.bylineCenter) <= 1, `Footer byline icon must centre on the byline row, got ${JSON.stringify(footerRhythm)}`);
    assert.ok(Math.abs(footerRhythm.bylineIcon.left - footerRhythm.bylineLink.left) <= 1, `Footer byline icon must sit at the start of the link, got ${JSON.stringify(footerRhythm)}`);
    assert.ok(footerRhythm.bylineIcon.right < footerRhythm.bylineLink.right, `Footer byline text must follow the icon, got ${JSON.stringify(footerRhythm)}`);
    assert.ok(
      Math.abs(footerRhythm.sourceTextLeft - footerRhythm.bylineTextLeft) <= 1,
      `Source and byline link text must align horizontally: source=${footerRhythm.sourceTextLeft}, byline=${footerRhythm.bylineTextLeft}`,
    );
    await page.locator('.pageFooter-meta a[href="deals.json"]').hover();
    const hoverDecoration = await page.locator('.pageFooter-meta a[href="deals.json"]').evaluate((el) => {
      const s = getComputedStyle(el);
      return { color: s.color, decorationColor: s.textDecorationColor };
    });
    assert.equal(hoverDecoration.decorationColor, hoverDecoration.color, 'Hovered link underline must brighten to currentColor');
    await firstDisclosure.locator('summary').click();

    // Verify sorting works across all four tables
    for (const headingId of ['new-heading', 'free-heading', 'limited-heading', 'all-models-heading']) {
      const disclosure = disclosureFor(page, headingId);
      await disclosure.locator('summary').click();
      const table = disclosure.locator('table');
      await table.locator('thead button', { hasText: 'Model' }).click();
      assert.equal(
        await table.locator('thead th', { hasText: 'Model' }).getAttribute('aria-sort'),
        'ascending',
        `${headingId}: Model column should sort ascending`,
      );
      assert.equal(
        await sortAnnouncement(page),
        'Sorted by Model, ascending.',
        `${headingId}: live region must announce each table sort even when text matches previous table`,
      );
      await disclosure.locator('summary').click();
    }

    // Open Free models and All tracked models, uncheck Go filter, sort All tracked models by Model
    const newDisclosure = disclosureFor(page, 'new-heading');
    const freeDisclosure = disclosureFor(page, 'free-heading');
    const limitedDisclosure = disclosureFor(page, 'limited-heading');
    const allDisclosure = disclosureFor(page, 'all-models-heading');

    await freeDisclosure.locator('summary').click();
    await allDisclosure.locator('summary').click();

    const filterInput = page.locator('.goFilter-input');
    await filterInput.check();
    assert.equal(await isNotInGoVisible(page), true);

    const modelsTable = allDisclosure.locator('table');
    // Column widths stay aligned top-to-bottom (no size-contained table-row collapse)
    const widthParity = await modelsTable.evaluate((table) => {
      const head = Array.from(table.tHead.rows[0].cells, (c) => Math.round(c.getBoundingClientRect().width));
      const last = Array.from(table.tBodies[0].rows[table.tBodies[0].rows.length - 1].cells, (c) => Math.round(c.getBoundingClientRect().width));
      return { head, last };
    });
    assert.deepEqual(widthParity.head, widthParity.last, 'All tracked models header and last row column widths must match');

    // Numeric Go monthly column (unsorted after Model sort) sorts descending first, then ascending
    await modelsTable.locator('thead button', { hasText: /^Go monthly$/ }).click();
    assert.equal(await modelsTable.locator('thead th', { hasText: /^Go monthly$/ }).getAttribute('aria-sort'), 'descending');
    const descGo = await columnEnds(modelsTable, 'Go monthly');
    assert.equal(descGo.first, '∞', `Go monthly descending must start with Infinity allowance, got ${JSON.stringify(descGo)}`);
    assert.equal(descGo.last, '—', `Go monthly descending must end with empty allowance, got ${JSON.stringify(descGo)}`);

    await modelsTable.locator('thead button', { hasText: /^Go monthly$/ }).click();
    assert.equal(await modelsTable.locator('thead th', { hasText: /^Go monthly$/ }).getAttribute('aria-sort'), 'ascending');
    const ascGo = await columnEnds(modelsTable, 'Go monthly');
    assert.equal(ascGo.first, '—', `Go monthly ascending must start with empty allowance, got ${JSON.stringify(ascGo)}`);
    assert.equal(ascGo.last, '∞', `Go monthly ascending must end with Infinity allowance, got ${JSON.stringify(ascGo)}`);

    // Paired column sorts descending first on raw Go estimate, then toggles ascending.
    await modelsTable.locator('thead button', { hasText: 'Est. req. / 5 hr' }).click();
    assert.equal(
      await modelsTable.locator('thead th', { hasText: 'Est. req. / 5 hr' }).getAttribute('aria-sort'),
      'descending',
    );
    assert.equal(
      await modelsTable.locator('thead th', { hasText: /^Go monthly$/ }).getAttribute('aria-sort'),
      null,
      'Sorting another column must remove aria-sort from previous header',
    );
    assert.equal(
      await sortAnnouncement(page),
      'Sorted by Estimated requests per five hours, descending.',
    );
    const requestSortDesc = await modelsTable.locator('tbody td.modelTable-cell--requests').evaluateAll(
      (cells) => cells.map((cell) => Number.parseFloat(cell.dataset.value)),
    );
    assert.ok(
      requestSortDesc.every((value, index) => index === 0 || requestSortDesc[index - 1] >= value),
      `Estimated requests descending sort must use raw data-values, got ${JSON.stringify(requestSortDesc)}`,
    );
    await modelsTable.locator('thead button', { hasText: 'Est. req. / 5 hr' }).click();
    assert.equal(
      await modelsTable.locator('thead th', { hasText: 'Est. req. / 5 hr' }).getAttribute('aria-sort'),
      'ascending',
    );
    assert.equal(
      await sortAnnouncement(page),
      'Sorted by Estimated requests per five hours, ascending.',
    );
    const requestSort = await modelsTable.locator('tbody td.modelTable-cell--requests').evaluateAll(
      (cells) => cells.map((cell) => Number.parseFloat(cell.dataset.value)),
    );
    assert.ok(
      requestSort.every((value, index) => index === 0 || requestSort[index - 1] <= value),
      `Estimated requests ascending sort must use raw data-values, got ${JSON.stringify(requestSort)}`,
    );

    // Give a few rows real score keys so the numeric sorter has something to order.
    await modelsTable.evaluate((table) => {
      const cells = table.querySelectorAll('tbody td .scoreCell');
      ['10', '90', '50', '70', '30'].forEach((value, index) => {
        if (cells[index]) cells[index].closest('td').dataset.value = value;
      });
    });

    // Pydantic AI registry score sorts numerically; missing scores stay at the bottom descending.
    await modelsTable.locator('thead button', { hasText: /^Pydantic AI$/ }).click();
    assert.equal(
      await modelsTable.locator('thead th', { hasText: /^Pydantic AI$/ }).getAttribute('aria-sort'),
      'descending',
    );
    assert.equal(
      await sortAnnouncement(page),
      'Sorted by Pydantic AI registry score, descending.',
    );
    const pydanticValues = await modelsTable.locator('tbody td .scoreCell').evaluateAll(
      (cells) => cells.map((cell) => Number.parseFloat(cell.closest('td').dataset.value)),
    );
    assert.equal(
      pydanticValues.length,
      await modelsTable.locator('tbody tr').count(),
      'Every row must have a Pydantic AI registry score cell',
    );
    const scoreIcon = await modelsTable.evaluate((table) => {
      let link = table.querySelector('tbody a.scoreCell-link');
      const temporary = !link;
      if (!link) {
        const row = table.tBodies[0] && table.tBodies[0].rows[0];
        if (!row) { return null; }
        link = document.createElement('a');
        link.className = 'scoreCell-link';
        link.href = '#';
        link.textContent = '0.0';
        row.cells[0].appendChild(link);
      }
      const style = getComputedStyle(link, '::before');
      const result = {
        backgroundImage: style.backgroundImage,
        width: style.width,
        height: style.height,
      };
      if (temporary) { link.remove(); }
      return result;
    });
    assert.ok(scoreIcon, 'Pydantic AI icon check needs a table row');
    assert.ok(
      scoreIcon.backgroundImage.includes('data:image/png;base64,'),
      `Pydantic AI score link must render its icon, got ${JSON.stringify(scoreIcon)}`,
    );
    assert.equal(scoreIcon.width, '12px');
    assert.equal(scoreIcon.height, '12px');
    assert.ok(pydanticValues.some(Number.isFinite), 'Pydantic AI sort test needs real score keys');
    assert.ok(
      pydanticValues.every((value, index) => index === 0 || pydanticValues[index - 1] >= value),
      `Pydantic AI descending sort must use raw data-values, got ${JSON.stringify(pydanticValues)}`,
    );

    // Arena column: every row has a link, ratings sort numerically and unscored rows stay last in Go order.
    assert.equal(
      await modelsTable.locator('thead th[data-sort-id="arena-rating"]').getAttribute('data-sort-type'),
      'num',
    );
    assert.equal(
      await modelsTable.locator('thead th[data-sort-id="arena-rating"] button').getAttribute('aria-label'),
      'Arena score',
    );
    const arenaLinks = modelsTable.locator('tbody .arenaCell-link');
    assert.equal(
      await arenaLinks.count(),
      await modelsTable.locator('tbody tr').count(),
      'Every row must have an Arena cell link',
    );
    const arenaLinksInfo = await arenaLinks.evaluateAll((links) => links.map((link) => ({
      href: link.getAttribute('href'),
      text: link.textContent.trim(),
      label: link.getAttribute('aria-label') || '',
    })));
    assert.ok(
      arenaLinksInfo.every((link) => link.label.startsWith('Arena score for ')),
      `Arena links must carry descriptive labels, got ${JSON.stringify(arenaLinksInfo.slice(0, 3))}`,
    );
    assert.ok(
      arenaLinksInfo.every((link) => link.href === 'https://arena.ai/leaderboard/code/webdev'
        || /^https:\/\/arena\.ai\/leaderboard\/code\/webdev\/models\/.+-[a-z0-9]{4}$/.test(link.href)),
      `Arena links must point to a model page or fallback, got ${JSON.stringify(arenaLinksInfo.slice(0, 3))}`,
    );
    const unscoredArenaLinks = arenaLinksInfo.filter((link) => link.text === '—');
    assert.ok(unscoredArenaLinks.length > 0, 'Arena fallback check needs an unscored row');
    assert.ok(
      unscoredArenaLinks.every((link) => link.href === 'https://arena.ai/leaderboard/code/webdev'),
      `Unscored Arena cells must use the leaderboard fallback, got ${JSON.stringify(unscoredArenaLinks.slice(0, 3))}`,
    );
    await modelsTable.evaluate((table) => {
      const cells = table.querySelectorAll('tbody td .arenaCell-link');
      ['10', '90', '50', '70', '30'].forEach((value, index) => {
        if (cells[index]) cells[index].closest('td').dataset.value = value;
      });
    });
    await modelsTable.locator('thead button', { hasText: /^Arena$/ }).click();
    assert.equal(
      await modelsTable.locator('thead th', { hasText: /^Arena$/ }).getAttribute('aria-sort'),
      'descending',
    );
    assert.equal(
      await sortAnnouncement(page),
      'Sorted by Arena score, descending.',
    );
    const arenaRows = await modelsTable.locator('tbody tr').evaluateAll((rows) => {
      const headers = Array.from(rows[0].closest('table').tHead.rows[0].cells);
      const arenaIndex = headers.findIndex((cell) => cell.textContent.trim() === 'Arena');
      const goIndex = headers.findIndex((cell) => cell.textContent.trim() === 'Go monthly');
      return rows.map((row) => ({
        arena: Number.parseFloat(row.cells[arenaIndex].dataset.value),
        go: Number.parseFloat(row.cells[goIndex].dataset.value),
      }));
    });
    assert.ok(arenaRows.some((row) => Number.isFinite(row.arena)), 'Arena sort test needs real rating keys');
    assert.ok(
      arenaRows.every((row, index) => index === 0 || arenaRows[index - 1].arena >= row.arena),
      `Arena descending sort must use raw data-values, got ${JSON.stringify(arenaRows)}`,
    );
    const unscoredArena = arenaRows.filter((row) => row.arena === -Infinity);
    assert.ok(unscoredArena.length > 0, 'Arena sort test needs unscored rows');
    assert.ok(
      unscoredArena.every((row, index) => index === 0 || unscoredArena[index - 1].go >= row.go),
      `Unscored Arena rows must stay in Go order, got ${JSON.stringify(unscoredArena)}`,
    );

    // Epoch ECI column: every row has a link, unscored rows keep epoch_url or fall back to epoch.ai/eci,
    // scores sort numerically and unscored rows stay last in Go order.
    assert.equal(
      await modelsTable.locator('thead th[data-sort-id="epoch-eci"]').getAttribute('data-sort-type'),
      'num',
    );
    assert.equal(
      await modelsTable.locator('thead th[data-sort-id="epoch-eci"] button').getAttribute('aria-label'),
      'Epoch ECI',
    );
    const epochLinks = modelsTable.locator('tbody .epochEciCell-link');
    assert.equal(
      await epochLinks.count(),
      await modelsTable.locator('tbody tr').count(),
      'Every row must have an Epoch ECI cell link',
    );
    const epochLinksInfo = await epochLinks.evaluateAll((links) => links.map((link) => ({
      href: link.getAttribute('href'),
      text: link.textContent.trim(),
      label: link.getAttribute('aria-label') || '',
    })));
    assert.ok(
      epochLinksInfo.every((link) => link.label.startsWith('Epoch ECI for ')),
      `Epoch ECI links must carry descriptive labels, got ${JSON.stringify(epochLinksInfo.slice(0, 3))}`,
    );
    assert.ok(
      epochLinksInfo.every((link) => link.href === 'https://epoch.ai/eci'
        || link.href.startsWith('https://epoch.ai/models/')),
      `Epoch ECI links must point to an Epoch AI model page or index, got ${JSON.stringify(epochLinksInfo.slice(0, 3))}`,
    );
    assert.ok(
      epochLinksInfo.every((link) => link.text === '—' || /^\d+\.\d$/.test(link.text)),
      `Epoch ECI cells must show one decimal place or an em dash, got ${JSON.stringify(epochLinksInfo.slice(0, 3))}`,
    );
    const unscoredEpochLinks = epochLinksInfo.filter((link) => link.text === '—');
    assert.ok(unscoredEpochLinks.length > 0, 'Epoch ECI link check needs an unscored row');
    assert.ok(
      unscoredEpochLinks.some((link) => link.href.startsWith('https://epoch.ai/models/')),
      'Unscored Epoch ECI cells must link to the verified Epoch AI model page when present',
    );
    assert.ok(
      unscoredEpochLinks.some((link) => link.href === 'https://epoch.ai/eci'),
      'Unscored Epoch ECI cells must fall back to epoch.ai/eci when no model page exists',
    );
    assert.equal(
      await modelsTable.locator('tbody .linksCell a[href*="epoch.ai"]').count(),
      0,
      'Epoch chip must be removed from the Links column',
    );
    await modelsTable.evaluate((table) => {
      const cells = table.querySelectorAll('tbody td .epochEciCell-link');
      ['10', '90', '50', '70', '30'].forEach((value, index) => {
        if (cells[index]) cells[index].closest('td').dataset.value = value;
      });
    });
    await modelsTable.locator('thead button', { hasText: /^Epoch ECI$/ }).click();
    assert.equal(
      await modelsTable.locator('thead th', { hasText: /^Epoch ECI$/ }).getAttribute('aria-sort'),
      'descending',
    );
    assert.equal(
      await sortAnnouncement(page),
      'Sorted by Epoch ECI, descending.',
    );
    const epochRows = await modelsTable.locator('tbody tr').evaluateAll((rows) => {
      const headers = Array.from(rows[0].closest('table').tHead.rows[0].cells);
      const epochIndex = headers.findIndex((cell) => cell.textContent.trim() === 'Epoch ECI');
      const goIndex = headers.findIndex((cell) => cell.textContent.trim() === 'Go monthly');
      return rows.map((row) => ({
        epoch: Number.parseFloat(row.cells[epochIndex].dataset.value),
        go: Number.parseFloat(row.cells[goIndex].dataset.value),
      }));
    });
    assert.ok(epochRows.some((row) => Number.isFinite(row.epoch)), 'Epoch ECI sort test needs real score keys');
    assert.ok(
      epochRows.every((row, index) => index === 0 || epochRows[index - 1].epoch >= row.epoch),
      `Epoch ECI descending sort must use raw data-values, got ${JSON.stringify(epochRows)}`,
    );
    const unscoredEpoch = epochRows.filter((row) => row.epoch === -Infinity);
    assert.ok(unscoredEpoch.length > 0, 'Epoch ECI sort test needs unscored rows');
    assert.ok(
      unscoredEpoch.every((row, index) => index === 0 || unscoredEpoch[index - 1].go >= row.go),
      `Unscored Epoch ECI rows must stay in Go order, got ${JSON.stringify(unscoredEpoch)}`,
    );

    // Click Model twice (unsorted -> ascending -> descending) then verify saved descending sort & rows
    await modelsTable.locator('thead button', { hasText: 'Model' }).click();
    assert.equal(await modelsTable.locator('thead th', { hasText: 'Model' }).getAttribute('aria-sort'), 'ascending');
    assert.equal(
      await modelsTable.locator('thead button', { hasText: 'Model' }).evaluate((el) => el.classList.contains('modelTable-sort-isAsc')),
      true,
    );
    await modelsTable.locator('thead button', { hasText: 'Model' }).click();
    assert.equal(await modelsTable.locator('thead th', { hasText: 'Model' }).getAttribute('aria-sort'), 'descending');
    assert.equal(
      await modelsTable.locator('thead button', { hasText: 'Model' }).evaluate((el) => el.classList.contains('modelTable-sort-isDesc') && !el.classList.contains('modelTable-sort-isAsc')),
      true,
    );
    assert.equal(
      await sortAnnouncement(page),
      'Sorted by Model, descending.',
    );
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
    assert.equal(await filterInput.isChecked(), true, 'Go filter stays checked after Back');
    assert.equal(await isNotInGoVisible(page), true, 'Not in Go rows remain visible after Back');
    assert.equal(await newDisclosure.evaluate((d) => d.open), false);
    assert.equal(await freeDisclosure.evaluate((d) => d.open), true, 'Free models Disclosure stays open after Back');
    assert.equal(await limitedDisclosure.evaluate((d) => d.open), false);
    assert.equal(await allDisclosure.evaluate((d) => d.open), true, 'All tracked models Disclosure stays open after Back');
    assert.equal(await modelsTable.locator('thead th', { hasText: 'Model' }).getAttribute('aria-sort'), 'descending', 'Sort state restored after Back');
    assert.equal(await sortAnnouncement(page), '', 'Sort restoration after Back must not trigger live announcement');
    assert.deepEqual(
      await modelsTable.locator('tbody th a').evaluateAll((els) => els.slice(0, 5).map((e) => e.textContent)),
      sortedFirstRows,
      'Sorted row order restored after Back',
    );
    assertNear(await page.evaluate(() => window.scrollY), savedY, 'scrollY after Back');

    // Reload tab also preserves filter, Disclosures, active sort, and scrollY
    await page.reload({ waitUntil: 'load' });
    await page.waitForTimeout(50);
    assert.equal(await filterInput.isChecked(), true, 'Go filter persists across reload');
    assert.equal(await freeDisclosure.evaluate((d) => d.open), true, 'Free models Disclosure persists across reload');
    assert.equal(await allDisclosure.evaluate((d) => d.open), true, 'All tracked models Disclosure persists across reload');
    assert.equal(await modelsTable.locator('thead th', { hasText: 'Model' }).getAttribute('aria-sort'), 'descending', 'Sort state persists across reload');
    assert.equal(await sortAnnouncement(page), '', 'Sort restoration across reload must not trigger live announcement');
    assert.deepEqual(
      await modelsTable.locator('tbody th a').evaluateAll((els) => els.slice(0, 5).map((e) => e.textContent)),
      sortedFirstRows,
      'Sorted row order persists across reload',
    );
    assertNear(await page.evaluate(() => window.scrollY), savedY, 'scrollY after reload');

    // URL fragment (#chg-...) auto-opens Recent changes Disclosure, overrides saved scroll position, and keeps scrollRestoration auto
    const lastEntryId = await page.locator('.changesLog-entry').last().getAttribute('id');
    assert.ok(lastEntryId && lastEntryId.startsWith('chg-'));
    await page.goto(crossOriginExternalUrl, { waitUntil: 'load' });
    await page.goto(`${baseUrl}#${lastEntryId}`, { waitUntil: 'load' });
    await page.waitForTimeout(50);
    assert.equal(await page.evaluate(() => history.scrollRestoration), 'auto');
    assert.equal(
      await disclosureFor(page, 'changes-heading').evaluate((d) => d.open),
      true,
      'URL fragment #chg-... must auto-open Recent changes Disclosure',
    );
    const hashScrollY = await page.evaluate(() => window.scrollY);
    assert.ok(hashScrollY > savedY + 100, `URL fragment must jump past savedY (${savedY}), got ${hashScrollY}`);
    await assertClearsStickyBar(
      page.locator(`#${lastEntryId} .changesLog-entryTitle`),
      'fragment target',
    );

    // Clicking a permalink while Recent changes is closed re-opens it via hashchange
    const firstEntryId = await page.locator('.changesLog-entry').first().getAttribute('id');
    assert.ok(firstEntryId && firstEntryId !== lastEntryId);
    await disclosureFor(page, 'changes-heading').locator('summary').click();
    assert.equal(await disclosureFor(page, 'changes-heading').evaluate((d) => d.open), false);
    await page.evaluate((id) => { window.location.hash = id; }, firstEntryId);
    await page.waitForTimeout(50);
    assert.equal(
      await disclosureFor(page, 'changes-heading').evaluate((d) => d.open),
      true,
      'hashchange to #chg-... must auto-open Recent changes Disclosure',
    );

    // Navigating to #chg-... when Recent changes was already saved open still scrolls into view
    await page.goto(crossOriginExternalUrl, { waitUntil: 'load' });
    await page.goto(`${baseUrl}#${lastEntryId}`, { waitUntil: 'load' });
    await page.waitForTimeout(50);
    await assertClearsStickyBar(
      page.locator(`#${lastEntryId} .changesLog-entryTitle`),
      'fragment target when Disclosure was already saved open',
    );

    // Keyboard focus scrolling back up clears sticky .tableControls (WCAG 2.4.11)
    const fifthRowLink = allDisclosure.locator('tbody tr:nth-child(5) th a');
    await fifthRowLink.focus();
    await assertClearsStickyBar(fifthRowLink, 'focused link');

    // Scrollable table region shows visible inset focus ring on keyboard Tab
    await assertTableScrollFocusOnTab(page, allDisclosure);

    // Simulated bfcache pageshow (persisted: true) resyncs state from sessionStorage
    await page.evaluate(() => {
      document.querySelector('.goFilter-input').checked = false;
      document.querySelectorAll('details.disclosure').forEach((d) => { d.open = false; });
      window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }));
    });
    assert.equal(await filterInput.isChecked(), true, 'pageshow persisted resyncs Go filter');
    assert.equal(await allDisclosure.evaluate((d) => d.open), true, 'pageshow persisted resyncs Disclosures');

    // Paired-column ties compare the raw Go Plus estimate in the same direction
    const tieResult = await modelsTable.evaluate((table) => {
      const headers = Array.from(table.tHead.rows[0].cells);
      const index = headers.findIndex((cell) => cell.textContent.trim() === 'Est. req. / 5 hr');
      const rows = Array.from(table.tBodies[0].rows);
      const first = rows[0];
      const second = rows[1];
      const firstName = first.querySelector('th').textContent.trim();
      const secondName = second.querySelector('th').textContent.trim();
      first.cells[index].dataset.value = '999999999';
      first.cells[index].dataset.tieValue = '20';
      second.cells[index].dataset.value = '999999999';
      second.cells[index].dataset.tieValue = '10';
      sortTable(table, headers[index], 'ascending');
      const names = Array.from(table.tBodies[0].rows, (row) => row.querySelector('th').textContent.trim());
      return { first: names.indexOf(secondName), second: names.indexOf(firstName) };
    });
    assert.ok(
      tieResult.first < tieResult.second,
      `Estimated requests must tie-break on Go Plus, got ${JSON.stringify(tieResult)}`,
    );

    // Fresh tab starts clean
    const freshPage = await context.newPage();
    const freshErrors = trackPageErrors(freshPage);
    await freshPage.goto(baseUrl, { waitUntil: 'load' });
    assert.equal(await freshPage.locator('.goFilter-input').isChecked(), false);
    assert.equal(await freshPage.locator('details.disclosure[open]').count(), 0);
    assert.equal(await freshPage.evaluate(() => window.scrollY), 0);
    assert.deepEqual(freshErrors, []);
    await freshPage.close();

    assert.deepEqual(errors, []);
    await context.close();
  }

  // 3. Saved sort headers from before the monthly-column rename still restore
  {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();
    const errors = trackPageErrors(page);
    await page.addInitScript(() => {
      sessionStorage.setItem('opencode-deals-ui-state', JSON.stringify({
        sorts: { 'all-models-heading': { col: 'Go', dir: 'descending' } },
      }));
    });
    await page.goto(baseUrl, { waitUntil: 'load' });
    const allDisclosure = disclosureFor(page, 'all-models-heading');
    assert.equal(
      await allDisclosure.locator('thead th', { hasText: /^Go monthly$/ }).getAttribute('aria-sort'),
      'descending',
      'Legacy Go sort key must restore as Go monthly',
    );

    const stablePage = await context.newPage();
    const stableErrors = trackPageErrors(stablePage);
    await stablePage.addInitScript(() => {
      sessionStorage.setItem('opencode-deals-ui-state', JSON.stringify({
        sorts: { 'all-models-heading': { col: 'estimated-requests', dir: 'ascending' } },
      }));
    });
    await stablePage.goto(baseUrl, { waitUntil: 'load' });
    const stableAllDisclosure = disclosureFor(stablePage, 'all-models-heading');
    assert.equal(
      await stableAllDisclosure.locator('thead th', { hasText: /^Est\. req\. \/ 5 hr$/ }).getAttribute('aria-sort'),
      'ascending',
      'Stable sort ID must restore independently of header wording',
    );
    const legacyLinksPage = await context.newPage();
    const legacyLinksErrors = trackPageErrors(legacyLinksPage);
    await legacyLinksPage.addInitScript(() => {
      sessionStorage.setItem('opencode-deals-ui-state', JSON.stringify({
        sorts: { 'all-models-heading': { col: 'Links', dir: 'ascending' } },
      }));
    });
    await legacyLinksPage.goto(baseUrl, { waitUntil: 'load' });
    const legacyLinksDisclosure = disclosureFor(legacyLinksPage, 'all-models-heading');
    assert.equal(
      await legacyLinksDisclosure.locator('thead th', { hasText: /^Links$/ }).getAttribute('aria-sort'),
      null,
      'Legacy Links sort state must not apply aria-sort to non-sortable Links header',
    );
    assert.equal(
      await legacyLinksDisclosure.locator('thead th', { hasText: /^Go monthly$/ }).getAttribute('aria-sort'),
      'descending',
      'Legacy Links sort state must leave default Go monthly sort intact',
    );
    assert.deepEqual(errors, [], 'Legacy sort restoration must not log errors');
    assert.deepEqual(stableErrors, [], 'Stable sort restoration must not log errors');
    assert.deepEqual(legacyLinksErrors, [], 'Legacy Links sort ignore must not log errors');
    await legacyLinksPage.close();
    await stablePage.close();
    await context.close();
  }

  // 4. Request bar tracks stay identical across every row and Disclosure
  {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();
    const errors = trackPageErrors(page);
    await page.goto(baseUrl, { waitUntil: 'load' });
    await page.evaluate(() => {
      document.querySelectorAll('details.disclosure').forEach((details) => {
        details.open = true;
      });
    });
    for (const viewport of [{ width: 320, height: 568 }, { width: 1280, height: 800 }]) {
      await page.setViewportSize(viewport);
      await page.evaluate(() => new Promise((resolve) => {
        requestAnimationFrame(() => requestAnimationFrame(resolve));
      }));
      const metrics = await page.evaluate(() => {
        // Hidden rows (Not in Go while the Go filter is unchecked) measure
        // 0px wide; only laid-out tracks count toward the shared width.
        const widths = Array.from(
          document.querySelectorAll('.requestBars-track'),
          (track) => track.getBoundingClientRect().width,
        ).filter((width) => width > 0);
        const th = document.querySelector('th[data-sort-id="estimated-requests"]');
        const center = (element) => {
          const rect = element.getBoundingClientRect();
          return (rect.top + rect.bottom) / 2;
        };
        const misaligned = [];
        for (const row of document.querySelectorAll('.modelTable tbody tr')) {
          const links = Array.from(row.querySelectorAll('.linksCell-link'), center);
          const plans = Array.from(row.querySelectorAll('.requestBars-plan'), center);
          if (!links.length || !plans.length) continue;
          const firstLineOff = Math.abs(links[0] - plans[0]) > 1;
          const stackedLinks = links.length > 1 && Math.abs(links[1] - links[0]) > 1;
          const secondLineOff = stackedLinks
            && plans.length > 1
            && Math.abs(links[1] - plans[1]) > 1;
          if (firstLineOff || secondLineOff) {
            misaligned.push({
              name: row.querySelector('.modelTable-modelLink')?.textContent ?? '',
              links: links.map((value) => +value.toFixed(2)),
              plans: plans.map((value) => +value.toFixed(2)),
            });
          }
        }
        return {
          count: widths.length,
          min: widths.length ? Math.min(...widths) : 0,
          max: widths.length ? Math.max(...widths) : 0,
          header: th ? th.textContent.trim() : '',
          headerLabel: th ? th.getAttribute('aria-label') : '',
          buttonLabel: th?.querySelector('button')?.getAttribute('aria-label') ?? '',
          tables: document.querySelectorAll('table').length,
          misalignedCount: misaligned.length,
          misaligned: misaligned.slice(0, 3),
        };
      });
      assert.ok(metrics.count > 0 && metrics.tables > 1, `Request bar tracks missing: ${JSON.stringify(metrics)}`);
      assert.ok(metrics.max - metrics.min < 0.5, `Request bar tracks vary in width: ${JSON.stringify(metrics)}`);
      assert.ok(Math.abs(metrics.max - 112) < 0.5, `Request bar tracks must be 7rem: ${JSON.stringify(metrics)}`);
      assert.equal(metrics.header, 'Est. req. / 5 hr');
      assert.equal(metrics.headerLabel, null);
      assert.equal(metrics.buttonLabel, 'Estimated requests per five hours');
      assert.equal(
        metrics.misalignedCount,
        0,
        `Wrapped links must line up with request bars: ${JSON.stringify(metrics.misaligned)}`,
      );
    }
    assert.deepEqual(errors, [], 'Request bar track checks must not log errors');
    await context.close();
  }

  // 5. Deep scroll survives an external round trip and reload
  {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await context.newPage();
    const errors = trackPageErrors(page);
    await page.goto(baseUrl, { waitUntil: 'load' });
    for (const summary of await page.locator('details.disclosure > summary').all()) {
      await summary.click();
    }
    await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
    await page.waitForTimeout(200);
    const savedY = await page.evaluate(() => window.scrollY);
    assert.ok(savedY > 3000, `Deep-scroll fixture must scroll past placeholder heights, got ${savedY}`);

    await page.goto(crossOriginExternalUrl, { waitUntil: 'load' });
    await page.goBack({ waitUntil: 'load' });
    await page.waitForTimeout(100);
    assertNear(
      await page.evaluate(() => window.scrollY),
      savedY,
      'deep scrollY after external Back',
    );

    await page.reload({ waitUntil: 'load' });
    await page.waitForTimeout(100);
    assertNear(
      await page.evaluate(() => window.scrollY),
      savedY,
      'deep scrollY after reload',
    );
    assert.deepEqual(errors, [], 'Deep-scroll restoration must not log errors');
    await context.close();
  }

  // 6. Blocked or corrupt sessionStorage degrades silently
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
    assert.equal(await page.locator('.goFilter-input').isChecked(), false);
    assert.deepEqual(errors, [], 'corrupt sessionStorage must not throw');

    const page2 = await context.newPage();
    const errors2 = trackPageErrors(page2);
    await page2.addInitScript(() => {
      Object.defineProperty(window, 'sessionStorage', {
        get() { throw new DOMException('Blocked', 'SecurityError'); },
      });
      Object.defineProperty(window, 'localStorage', {
        get() { throw new DOMException('Blocked', 'SecurityError'); },
      });
    });
    await page2.goto(baseUrl, { waitUntil: 'load' });
    await page2.locator('details.disclosure > summary').first().click();
    await page2.locator('.goFilter-input').check();
    await page2.locator('.themeToggle .segmentedToggle-segment').last().click();
    await page2.locator('.researchSearchToggle .segmentedToggle-segment').last().click();
    assert.deepEqual(errors2, [], 'blocked sessionStorage and localStorage must not throw');

    await context.close();
  }

  // 6b. Verou two-state theme toggle (OS fallback -> override -> reload -> clear back to OS)
  for (const osScheme of ['light', 'dark']) {
    const context = await browser.newContext({
      viewport: { width: 1280, height: 800 },
      colorScheme: osScheme,
    });
    const page = await context.newPage();
    const errors = trackPageErrors(page);
    await page.goto(baseUrl, { waitUntil: 'load' });

    const lightBg = 'rgb(255, 255, 255)';
    const darkBg = 'rgb(20, 20, 20)';
    const osBg = osScheme === 'dark' ? darkBg : lightBg;
    const altScheme = osScheme === 'dark' ? 'light' : 'dark';
    const altBg = altScheme === 'dark' ? darkBg : lightBg;

    const themeSegment = (value) => page.locator(`.themeToggle .segmentedToggle-segment[data-value="${value}"]`);
    assert.equal(
      await page.locator('.toggleStack').evaluate((el) => document.querySelector('header.pageHeader')?.firstElementChild === el),
      true,
      'Toggle stack must sit first inside the header landmark',
    );
    const themeGroup = page.locator('.themeToggle');
    assert.equal(await themeGroup.getAttribute('role'), 'radiogroup');
    assert.equal(await themeGroup.getAttribute('aria-label'), 'Theme');
    const osSegBox = await themeSegment(osScheme).boundingBox();
    assert.ok(osSegBox && osSegBox.width >= 34 && osSegBox.height >= 30, `Theme segment must be >= 34x30, got ${JSON.stringify(osSegBox)}`);
    assert.equal(await themeSegment(osScheme).evaluate((el) => getComputedStyle(el).webkitTapHighlightColor), 'rgba(0, 0, 0, 0)', 'Segment tap highlight must be transparent (the sliding indicator is the tap feedback)');
    assert.equal(await themeSegment(osScheme).getAttribute('aria-checked'), 'true');
    assert.equal(await themeSegment(altScheme).getAttribute('aria-checked'), 'false');
    assert.equal(await page.locator('.themeToggle .segmentedToggle-segment-isSelected').count(), 1);
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme ?? null), null);
    assert.equal(await page.evaluate(() => localStorage.getItem('opencode-deals-theme')), null);
    assert.equal(await page.evaluate(() => getComputedStyle(document.body).backgroundColor), osBg);
    const themeIndicator = page.locator('.themeToggle .segmentedToggle-indicator');
    assert.equal(await themeIndicator.evaluate((el) => el.classList.contains('segmentedToggle-indicator-isSecond')), osScheme === 'dark', 'Indicator must sit under the OS segment on load');
    assert.notEqual(await themeIndicator.evaluate((el) => getComputedStyle(el).transitionDuration), '0s', 'Indicator must transition between segments');
    assert.equal(await page.locator('.toggleStack').evaluate((el) => getComputedStyle(el).animationName), 'toggleStack-in', 'Toggle stack entrance animation must resolve under default motion');

    await themeSegment(altScheme).click();
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme ?? null), altScheme);
    assert.equal(await page.evaluate(() => localStorage.getItem('opencode-deals-theme')), altScheme);
    assert.equal(await themeSegment(altScheme).getAttribute('aria-checked'), 'true');
    assert.equal(await themeSegment(osScheme).getAttribute('aria-checked'), 'false');
    assert.equal(await themeIndicator.evaluate((el) => el.classList.contains('segmentedToggle-indicator-isSecond')), altScheme === 'dark', 'Indicator must slide to the alternate segment');
    assert.equal(await page.evaluate(() => getComputedStyle(document.body).backgroundColor), altBg);

    await page.reload({ waitUntil: 'load' });
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme ?? null), altScheme);
    assert.equal(await themeSegment(altScheme).getAttribute('aria-checked'), 'true');
    assert.equal(await page.evaluate(() => getComputedStyle(document.body).backgroundColor), altBg);

    await themeSegment(osScheme).click();
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme ?? null), null);
    assert.equal(await page.evaluate(() => localStorage.getItem('opencode-deals-theme')), null);
    assert.equal(await themeSegment(osScheme).getAttribute('aria-checked'), 'true');
    assert.equal(await page.evaluate(() => getComputedStyle(document.body).backgroundColor), osBg);

    await themeSegment(osScheme).focus();
    await page.keyboard.press('ArrowRight');
    assert.equal(await themeSegment(altScheme).getAttribute('aria-checked'), 'true', 'ArrowRight must select the next theme segment');
    await page.keyboard.press('ArrowLeft');
    assert.equal(await themeSegment(osScheme).getAttribute('aria-checked'), 'true', 'ArrowLeft must select the previous theme segment');

    assert.deepEqual(errors, [], `${osScheme} OS theme toggle check must not log errors`);
    await context.close();
  }

  // 6b2. Research search toggle (default Brave Ask -> Google AI Mode rewrite -> persistence -> restore)
  {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();
    const errors = trackPageErrors(page);
    await page.goto(baseUrl, { waitUntil: 'load' });

    const researchSegment = (value) => page.locator(`.researchSearchToggle .segmentedToggle-segment[data-value="${value}"]`);
    const researchHrefs = () => page.evaluate(() => Array.from(
      document.querySelectorAll('a[href*="search.brave.com/ask"], a[href*="google.com/search"]'),
      (a) => a.href,
    ));
    const braveClassCount = () => page.locator('.linksCell-link--brave, .modelTable-modelLink--brave, .linkIcon--brave').count();

    assert.equal(
      await page.locator('.toggleStack > *').first().evaluate((el) => el.classList.contains('themeToggle')),
      true,
      'Theme toggle must sit above the Research search toggle in the stack',
    );
    const researchGroup = page.locator('.researchSearchToggle');
    assert.equal(await researchGroup.getAttribute('role'), 'radiogroup');
    assert.equal(await researchGroup.getAttribute('aria-label'), 'Research search');
    assert.equal(await researchSegment('brave').getAttribute('aria-label'), 'Brave Ask');
    assert.equal(await researchSegment('google').getAttribute('aria-label'), 'Google AI Mode');
    assert.equal(await researchSegment('brave').getAttribute('aria-checked'), 'true');
    assert.equal(await researchSegment('google').getAttribute('aria-checked'), 'false');
    assert.equal(await page.evaluate(() => localStorage.getItem('opencode-deals-research-search')), null);

    let hrefs = await researchHrefs();
    assert.ok(hrefs.length > 0, 'Page must contain research links');
    assert.ok(hrefs.every((h) => h.startsWith('https://search.brave.com/ask?q=')), 'Research links must default to Brave Ask');

    await researchSegment('google').click();
    assert.equal(await page.evaluate(() => localStorage.getItem('opencode-deals-research-search')), 'google');
    assert.equal(await researchSegment('google').getAttribute('aria-checked'), 'true');
    hrefs = await researchHrefs();
    assert.ok(hrefs.every((h) => h.startsWith('https://www.google.com/search?udm=50&q=')), `Flipping the toggle must rewrite every research link to Google AI Mode, got ${hrefs.slice(0, 3)}`);
    const firstPrompt = await page.evaluate(() => new URL(document.querySelector('a[href*="google.com/search"]').href).searchParams.get('q'));
    assert.ok(firstPrompt.includes('Summarise OpenCode announcements and changelog'), 'Google AI Mode links must carry the research prompt');
    assert.equal(await braveClassCount(), 0, 'No Brave icon classes must remain after flipping to Google AI Mode');
    assert.ok(await page.locator('.linksCell-link--google').count() > 0, 'Links column must gain Google AI Mode icon class');
    const firstLink = page.locator('.linksCell-link').first();
    assert.equal((await firstLink.textContent()).trim(), 'Google AI Mode');
    assert.ok((await firstLink.getAttribute('aria-label')).startsWith('Google AI Mode research for '), 'Links column aria-label must name Google AI Mode');
    const recentLabels = await page.locator('.changesLog-researchLabel').evaluateAll((els) => els.map((el) => el.textContent.trim()));
    assert.ok(recentLabels.every((t) => t === 'Google AI Mode:'), `Recent changes labels must name Google AI Mode, got ${JSON.stringify(recentLabels)}`);

    await page.reload({ waitUntil: 'load' });
    assert.equal(await researchSegment('google').getAttribute('aria-checked'), 'true', 'Google AI Mode choice must persist across reload');
    hrefs = await researchHrefs();
    assert.ok(hrefs.every((h) => h.startsWith('https://www.google.com/search?udm=50&q=')), 'Research links must stay on Google AI Mode after reload');

    await researchSegment('brave').click();
    assert.equal(await page.evaluate(() => localStorage.getItem('opencode-deals-research-search')), 'brave');
    hrefs = await researchHrefs();
    assert.ok(hrefs.every((h) => h.startsWith('https://search.brave.com/ask?q=')), 'Flipping back must restore Brave Ask links');
    assert.equal((await firstLink.textContent()).trim(), 'Brave Ask');

    await researchSegment('brave').focus();
    await page.keyboard.press('ArrowRight');
    assert.equal(await researchSegment('google').getAttribute('aria-checked'), 'true', 'ArrowRight must select Google AI Mode');
    hrefs = await researchHrefs();
    assert.ok(hrefs.every((h) => h.startsWith('https://www.google.com/search?udm=50&q=')), 'Arrow-key selection must rewrite research links');

    assert.deepEqual(errors, [], 'Research search toggle check must not log errors');
    await context.close();
  }

  // 6b2b. A stored Duck AI choice migrates to Google AI Mode
  {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    await context.addInitScript(() => localStorage.setItem('opencode-deals-research-search', 'duck'));
    const page = await context.newPage();
    const errors = trackPageErrors(page);
    await page.goto(baseUrl, { waitUntil: 'load' });
    const googleSegment = page.locator('.researchSearchToggle .segmentedToggle-segment[data-value="google"]');
    assert.equal(await googleSegment.getAttribute('aria-checked'), 'true', 'Stored Duck AI choice must migrate to Google AI Mode');
    assert.equal(await page.evaluate(() => localStorage.getItem('opencode-deals-research-search')), 'google', 'Migrated choice must be written back as google');
    const hrefs = await page.evaluate(() => Array.from(
      document.querySelectorAll('a[href*="google.com/search"]'),
      (a) => a.href,
    ));
    assert.ok(hrefs.length > 0 && hrefs.every((h) => h.startsWith('https://www.google.com/search?udm=50&q=')), 'Migrated links must open Google AI Mode');
    assert.deepEqual(errors, [], 'Duck-to-Google migration check must not log errors');
    await context.close();
  }

  // 6b3. Toggle animation honours prefers-reduced-motion
  {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, reducedMotion: 'reduce' });
    const page = await context.newPage();
    const errors = trackPageErrors(page);
    await page.goto(baseUrl, { waitUntil: 'load' });
    assert.equal(
      await page.locator('.segmentedToggle-indicator').first().evaluate((el) => getComputedStyle(el).transitionDuration),
      '0s',
      'Indicator transition must be disabled under prefers-reduced-motion',
    );
    assert.equal(
      await page.locator('.toggleStack').evaluate((el) => getComputedStyle(el).animationName),
      'none',
      'Toggle stack entrance animation must be disabled under prefers-reduced-motion',
    );
    assert.deepEqual(errors, [], 'Reduced-motion toggle check must not log errors');
    await context.close();
  }

  // 6c. Sticky table heads and sticky Model column during vertical and horizontal scroll
  {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const page = await context.newPage();
    const errors = trackPageErrors(page);
    await page.goto(baseUrl, { waitUntil: 'load' });
    const allDisclosure = disclosureFor(page, 'all-models-heading');
    await allDisclosure.locator('summary').click();

    assert.equal(
      await page.evaluate(() => getComputedStyle(document.querySelector('.tableControls')).position),
      'sticky',
      '.tableControls must remain sticky at top',
    );
    const stickyMetrics = await allDisclosure.locator('.tableScroll').evaluate((scrollBox) => {
      scrollBox.scrollTop = 250;
      scrollBox.scrollLeft = 400;
      const box = scrollBox.getBoundingClientRect();
      const headModel = scrollBox.querySelector('thead th.modelTable-headCell--first').getBoundingClientRect();
      const headGo = Array.from(scrollBox.querySelectorAll('thead th'))
        .find((th) => th.textContent.trim() === 'Go monthly')
        .getBoundingClientRect();
      const bodyModel = scrollBox.querySelector('tbody th.modelTable-cell--first').getBoundingClientRect();
      const bodyTrend = scrollBox.querySelector('tbody td').getBoundingClientRect();
      return {
        scrollHeight: scrollBox.scrollHeight,
        clientHeight: scrollBox.clientHeight,
        scrollWidth: scrollBox.scrollWidth,
        clientWidth: scrollBox.clientWidth,
        boxTop: box.top,
        boxLeft: box.left,
        headModelTop: headModel.top,
        headModelLeft: headModel.left,
        headGoTop: headGo.top,
        bodyModelLeft: bodyModel.left,
        bodyModelRight: bodyModel.right,
        bodyTrendLeft: bodyTrend.left,
      };
    });
    assert.ok(stickyMetrics.scrollHeight > stickyMetrics.clientHeight, `All tracked models must scroll vertically: ${JSON.stringify(stickyMetrics)}`);
    assert.ok(stickyMetrics.scrollWidth > stickyMetrics.clientWidth, `All tracked models must scroll horizontally: ${JSON.stringify(stickyMetrics)}`);
    assert.ok(Math.abs(stickyMetrics.headModelTop - stickyMetrics.boxTop) <= 1, `Model thead must stick inside tableScroll top: ${JSON.stringify(stickyMetrics)}`);
    assert.ok(Math.abs(stickyMetrics.headGoTop - stickyMetrics.boxTop) <= 1, `Go monthly thead must stick inside tableScroll top: ${JSON.stringify(stickyMetrics)}`);
    assert.ok(Math.abs(stickyMetrics.headModelLeft - stickyMetrics.boxLeft) <= 1, `Model thead must stick to left: ${JSON.stringify(stickyMetrics)}`);
    assert.ok(Math.abs(stickyMetrics.bodyModelLeft - stickyMetrics.boxLeft) <= 1, `Model tbody column must stick to left: ${JSON.stringify(stickyMetrics)}`);
    assert.ok(stickyMetrics.bodyTrendLeft < stickyMetrics.bodyModelRight && stickyMetrics.bodyTrendLeft < stickyMetrics.boxLeft, `Trend column must scroll left behind sticky Model column: ${JSON.stringify(stickyMetrics)}`);

    // Keyboard focus inside scrolled tableScroll clears sticky thead and sticky Model column
    const buriedLink = allDisclosure.locator('tbody tr:nth-child(2) td .linksCell-link').first();
    await buriedLink.focus();
    await page.waitForTimeout(50);
    const focusClearance = await buriedLink.evaluate((el) => {
      const r = el.getBoundingClientRect();
      const head = el.closest('table').tHead.getBoundingClientRect();
      const stickyCol = el.closest('tr').querySelector('th.modelTable-cell--first').getBoundingClientRect();
      return { linkTop: r.top, headBottom: head.bottom, linkLeft: r.left, stickyRight: stickyCol.right };
    });
    assert.ok(focusClearance.linkTop >= focusClearance.headBottom - 1, `Focused cell link must clear sticky thead: ${JSON.stringify(focusClearance)}`);
    assert.ok(focusClearance.linkLeft >= focusClearance.stickyRight - 1, `Focused cell link must clear sticky Model column: ${JSON.stringify(focusClearance)}`);

    await page.setViewportSize({ width: 320, height: 568 });
    const mobileModelCol = await allDisclosure.locator('tbody th.modelTable-cell--first').first().evaluate((th) => {
      const r = th.getBoundingClientRect();
      const link = th.querySelector('.modelTable-modelLink');
      return { width: r.width, whiteSpace: getComputedStyle(th).whiteSpace, linkHeight: link.getBoundingClientRect().height };
    });
    assert.ok(mobileModelCol.width <= 165, `Mobile sticky Model column must cap at <= 10rem (~160px), got ${JSON.stringify(mobileModelCol)}`);
    assert.equal(mobileModelCol.whiteSpace, 'normal', 'Mobile sticky Model column must wrap long names');

    for (const width of [768, 390, 360, 320]) {
      await page.setViewportSize({ width, height: 800 });
      await page.locator('.tableControls').evaluate((el) => el.scrollIntoView({ block: 'start' }));
      const controlsMetrics = await page.evaluate(() => {
        const stack = document.querySelector('.toggleStack').getBoundingClientRect();
        const overlaps = (rect) => !(
          rect.right <= stack.left || rect.left >= stack.right
          || rect.bottom <= stack.top || rect.top >= stack.bottom
        );
        const toggleOverlap = Array.from(document.querySelectorAll('.rowKey-item, .goFilter'))
          .filter((el) => overlaps(el.getBoundingClientRect()))
          .map((el) => el.textContent.trim());
        const wrappedLists = Array.from(document.querySelectorAll('.rowKey-list'))
          .filter((list) => {
            const items = Array.from(list.children);
            return items.length > 1
              && Math.abs(items[0].getBoundingClientRect().top - items[items.length - 1].getBoundingClientRect().top) > 2;
          })
          .map((list) => list.previousElementSibling?.textContent.trim());
        const filterEl = document.querySelector('.goFilter');
        const filterStyle = getComputedStyle(filterEl);
        const filterRect = filterEl.getBoundingClientRect();
        const trendListEl = document.querySelector('.rowKey-group--trend .rowKey-list');
        const trendStyle = getComputedStyle(trendListEl);
        const trendRect = trendListEl.getBoundingClientRect();
        const filterText = Array.from(filterEl.childNodes).find((n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim());
        const range = document.createRange();
        range.selectNodeContents(filterText);
        const filterTextRect = range.getBoundingClientRect();
        const trendText = Array.from(trendListEl.firstElementChild.childNodes).find((n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim());
        const trendRange = document.createRange();
        trendRange.selectNodeContents(trendText);
        const trendTextRect = trendRange.getBoundingClientRect();
        return {
          toggleOverlap,
          wrappedLists,
          filterLineCount: range.getClientRects().length,
          filterFontSize: filterStyle.fontSize,
          trendFontSize: trendStyle.fontSize,
          filterColor: filterStyle.color,
          trendColor: trendStyle.color,
          filterHeight: filterRect.height,
          filterCenterY: filterRect.top + filterRect.height / 2,
          trendCenterY: trendRect.top + trendRect.height / 2,
          filterTextTop: filterTextRect.top,
          trendTextTop: trendTextRect.top,
          scrollWidth: document.documentElement.scrollWidth,
          innerWidth: window.innerWidth,
        };
      });
      assert.deepEqual(controlsMetrics.toggleOverlap, [], `Toggle stack must not overlap tableControls at ${width}px: ${JSON.stringify(controlsMetrics)}`);
      assert.deepEqual(controlsMetrics.wrappedLists, [], `Table key lists must not wrap at ${width}px: ${JSON.stringify(controlsMetrics)}`);
      assert.equal(controlsMetrics.filterLineCount, 1, `Go filter must stay on one line at ${width}px: ${JSON.stringify(controlsMetrics)}`);
      assert.equal(controlsMetrics.filterFontSize, controlsMetrics.trendFontSize, `Go filter font size must match Table key at ${width}px: ${JSON.stringify(controlsMetrics)}`);
      assert.equal(controlsMetrics.filterColor, controlsMetrics.trendColor, `Go filter colour must match Table key items at ${width}px: ${JSON.stringify(controlsMetrics)}`);
      assert.ok(controlsMetrics.filterHeight >= 24, `Go filter must stay >= 24px tall at ${width}px: ${JSON.stringify(controlsMetrics)}`);
      assert.ok(Math.abs(controlsMetrics.filterCenterY - controlsMetrics.trendCenterY) <= 1, `Go filter must align vertically with Trend key row at ${width}px: ${JSON.stringify(controlsMetrics)}`);
      assert.ok(Math.abs(controlsMetrics.filterTextTop - controlsMetrics.trendTextTop) <= 1, `Go filter text baseline must align with Trend key text at ${width}px: ${JSON.stringify(controlsMetrics)}`);
      assert.ok(controlsMetrics.scrollWidth <= controlsMetrics.innerWidth, `Page must not overflow at ${width}px: ${JSON.stringify(controlsMetrics)}`);
    }

    assert.deepEqual(errors, [], 'Sticky table check must not log errors');
    await context.close();
  }

  // 6d. High-DPI (DPR 3) sticky border separation and balanced H1 line break at 390px
  {
    const context = await browser.newContext({
      viewport: { width: 390, height: 844 },
      deviceScaleFactor: 3,
      colorScheme: 'dark',
    });
    const page = await context.newPage();
    const errors = trackPageErrors(page);
    await page.goto(baseUrl, { waitUntil: 'load' });
    await page.evaluate(() => document.fonts.ready);

    const h1Lines = await page.locator('h1').evaluate((h1) => {
      const node = h1.firstChild;
      const text = node?.textContent || '';
      const dealsAt = text.indexOf('Deals');
      if (dealsAt <= 0) { return null; }
      const r1 = document.createRange();
      r1.setStart(node, 0);
      r1.setEnd(node, dealsAt - 1);
      const r2 = document.createRange();
      r2.setStart(node, dealsAt);
      r2.setEnd(node, text.length);
      return {
        textWrap: getComputedStyle(h1).textWrap,
        line1Rects: r1.getClientRects().length,
        line1Top: r1.getBoundingClientRect().top,
        line2Rects: r2.getClientRects().length,
        line2Top: r2.getBoundingClientRect().top,
      };
    });
    assert.ok(h1Lines, 'Expected "Deals" in H1 text');
    assert.equal(h1Lines.textWrap, 'balance');
    assert.equal(h1Lines.line1Rects, 1, `H1 before "Deals" must fit one line at 390px: ${JSON.stringify(h1Lines)}`);
    assert.equal(h1Lines.line2Rects, 1, `H1 from "Deals" onward must fit one line at 390px: ${JSON.stringify(h1Lines)}`);
    assert.ok(h1Lines.line2Top > h1Lines.line1Top + 10, `H1 must wrap before "Deals" at 390px: ${JSON.stringify(h1Lines)}`);

    const allDisclosure = disclosureFor(page, 'all-models-heading');
    await allDisclosure.locator('summary').click();
    const dpr3Metrics = await allDisclosure.locator('.tableScroll').evaluate((scrollBox) => {
      scrollBox.scrollTop = 240;
      scrollBox.scrollLeft = 110;
      const table = scrollBox.querySelector('table');
      const tableStyle = getComputedStyle(table);
      const headCell = table.querySelector('thead th');
      const box = scrollBox.getBoundingClientRect();
      const headRect = headCell.getBoundingClientRect();
      return {
        borderCollapse: tableStyle.borderCollapse,
        borderSpacing: tableStyle.borderSpacing,
        headBoxShadow: getComputedStyle(headCell).boxShadow,
        boxTop: box.top,
        headTop: headRect.top,
      };
    });
    assert.equal(dpr3Metrics.borderCollapse, 'separate', 'Tables must use separate borders to avoid 1px sticky gaps');
    assert.equal(dpr3Metrics.borderSpacing, '0px');
    assert.ok(Math.abs(dpr3Metrics.headTop - dpr3Metrics.boxTop) <= 1, `DPR 3 sticky thead top mismatch: ${JSON.stringify(dpr3Metrics)}`);
    assert.notEqual(dpr3Metrics.headBoxShadow, 'none', 'Sticky thead cells must retain top mask shadow');

    if (shotDir) {
      await allDisclosure.locator('summary').evaluate((el) => el.scrollIntoView({ block: 'start' }));
      await page.evaluate(() => window.scrollBy(0, -210));
      const dpr3Shot = path.join(shotDir, 'dark-390-dpr3-sticky.png');
      await page.screenshot({ path: dpr3Shot, fullPage: false });
      console.log(`SCREENSHOT: ${dpr3Shot}`);
    }

    assert.deepEqual(errors, [], 'DPR 3 check must not log errors');
    await context.close();
  }

  // 7. Light & dark reflow check across required viewports (and optional --screenshots)
  {
    const viewports = [
      { width: 320, height: 568 },
      { width: 390, height: 844 },
      { width: 768, height: 1024 },
      { width: 1280, height: 800 },
    ];
    for (const colorScheme of ['light', 'dark']) {
      const context = await browser.newContext({ colorScheme });
      const page = await context.newPage();
      const errors = trackPageErrors(page);
      for (const vp of viewports) {
        await page.setViewportSize(vp);
        await page.goto(baseUrl, { waitUntil: 'load' });
        await page.evaluate(() => document.fonts.ready);
        const overflow = await page.evaluate(() => ({
          scrollWidth: document.documentElement.scrollWidth,
          innerWidth: window.innerWidth,
        }));
        assert.ok(
          overflow.scrollWidth <= overflow.innerWidth,
          `${colorScheme} ${vp.width}x${vp.height} horizontal overflow: ${JSON.stringify(overflow)}`,
        );
        if (colorScheme === 'light' && vp.width === 390) {
          const secondEntryId = await page.locator('.changesLog-entry').nth(1).getAttribute('id');
          await page.goto(`${baseUrl}#${secondEntryId}`, { waitUntil: 'load' });
          await page.waitForTimeout(50);
          await assertClearsStickyBar(
            page.locator(`#${secondEntryId} .changesLog-entryTitle`),
            'mobile 390px fragment target',
          );

          const mobileAll = disclosureFor(page, 'all-models-heading');
          await mobileAll.locator('summary').click();
          await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
          const mobileRowLink = mobileAll.locator('tbody tr:nth-child(5) th a');
          await mobileRowLink.focus();
          await assertClearsStickyBar(mobileRowLink, 'mobile 390px focused link');
        }
        if (colorScheme === 'dark' && vp.width === 1280) {
          const darkDisclosure = disclosureFor(page, 'all-models-heading');
          await darkDisclosure.locator('summary').click();
          await assertTableScrollFocusOnTab(page, darkDisclosure);
          await darkDisclosure.locator('summary').click();
        }
        if (shotDir && (vp.width === 320 || vp.width === 1280)) {
          const firstDisclosure = page.locator('details.disclosure').first();
          if (!(await firstDisclosure.evaluate((d) => d.open))) {
            await firstDisclosure.locator('summary').click();
          }
          const topShot = path.join(shotDir, `${colorScheme}-${vp.width}.png`);
          await page.screenshot({ path: topShot, fullPage: false });
          console.log(`SCREENSHOT: ${topShot}`);
          await firstDisclosure.locator('summary').click();

          const changesDisclosure = disclosureFor(page, 'changes-heading');
          if (!(await changesDisclosure.evaluate((d) => d.open))) {
            await changesDisclosure.locator('summary').click();
          }
          await page.locator('#changes-heading').evaluate((el) => el.scrollIntoView({ block: 'start' }));
          const changesShot = path.join(shotDir, `${colorScheme}-${vp.width}-changes.png`);
          await page.screenshot({ path: changesShot, fullPage: false });
          console.log(`SCREENSHOT: ${changesShot}`);
          await changesDisclosure.locator('summary').click();

          const allShotDisclosure = disclosureFor(page, 'all-models-heading');
          if (!(await allShotDisclosure.evaluate((d) => d.open))) {
            await allShotDisclosure.locator('summary').click();
          }
          await allShotDisclosure.locator('.tableScroll').evaluate((scrollBox) => {
            scrollBox.scrollIntoView({ block: 'center' });
            scrollBox.scrollTop = 240;
            scrollBox.scrollLeft = 200;
          });
          const tableShot = path.join(shotDir, `${colorScheme}-${vp.width}-scrolled-table.png`);
          await page.screenshot({ path: tableShot, fullPage: false });
          console.log(`SCREENSHOT: ${tableShot}`);
          await allShotDisclosure.locator('summary').click();

          await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
          const footerShot = path.join(shotDir, `${colorScheme}-${vp.width}-footer.png`);
          await page.locator('.pageFooter').screenshot({ path: footerShot });
          console.log(`SCREENSHOT: ${footerShot}`);
        }
      }
      assert.deepEqual(errors, [], `${colorScheme} reflow check must have no page errors`);
      await context.close();
    }
  }

  console.log('browser_ui_check: ALL CHECKS PASSED');
} finally {
  await browser.close();
  server.close();
  if (tmpPublic) {
    fs.rmSync(tmpPublic, { recursive: true, force: true });
  }
}
