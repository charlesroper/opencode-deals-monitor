#!/usr/bin/env node
// Build the status page, serve it with compression, and fail unless Lighthouse
// scores 100 in the deterministic categories. --strict also gates performance,
// which varies with host CPU speed.
import { execFileSync, spawn } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import zlib from 'node:zlib';

const strict = process.argv.includes('--strict');
const repoRoot = path.resolve(import.meta.dirname, '..');
const publicDir = fs.mkdtempSync(path.join(os.tmpdir(), 'opencode-lighthouse-'));
const reportPath = path.join(publicDir, 'lighthouse.json');
const browsers = JSON.parse(
  fs.readFileSync(path.join(os.homedir(), '.config/agent/browsers.json'), 'utf8'),
);

const contentTypes = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json',
  '.xml': 'application/xml',
  '.txt': 'text/plain; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.woff2': 'font/woff2',
};

const server = http.createServer((req, res) => {
  const rel = (req.url || '/').split('?')[0].replace(/^\/+/, '') || 'index.html';
  const file = path.join(publicDir, rel);
  if (!file.startsWith(publicDir) || !fs.existsSync(file)) {
    res.writeHead(404);
    res.end('Not found');
    return;
  }
  const body = fs.readFileSync(file);
  const type = contentTypes[path.extname(file)] || 'application/octet-stream';
  const gzip = /text|json|xml|svg/.test(type) && /\bgzip\b/.test(req.headers['accept-encoding'] || '');
  res.writeHead(200, {
    'Content-Type': type,
    'Content-Encoding': gzip ? 'gzip' : 'identity',
    'Cache-Control': 'public, max-age=31536000, immutable',
  });
  res.end(gzip ? zlib.gzipSync(body) : body);
});

function run(command, args, options) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, options);
    child.on('error', reject);
    child.on('exit', (code) => {
      if (code === 0) {
        resolve();
      } else {
        reject(new Error(`${command} exited with code ${code}`));
      }
    });
  });
}

await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const origin = `http://127.0.0.1:${server.address().port}`;

try {
  execFileSync('uv', ['run', 'opencode-monitor', '--render-only'], {
    cwd: repoRoot,
    env: { ...process.env, PUBLIC_DIR: publicDir, PUBLIC_BASE_URL: origin },
    stdio: 'pipe',
  });

  await run(
    'npx',
    [
      '--yes',
      'lighthouse@13',
      `${origin}/`,
      '--preset=desktop',
      '--output=json',
      `--output-path=${reportPath}`,
      '--only-categories=performance,accessibility,best-practices,seo',
      `--chrome-flags=${['--headless', ...(browsers.launchArgs ?? [])].join(' ')}`,
      '--quiet',
    ],
    {
      cwd: repoRoot,
      env: { ...process.env, CHROME_PATH: browsers.engines.chromium.executablePath },
      stdio: 'inherit',
    },
  );

  const report = JSON.parse(fs.readFileSync(reportPath, 'utf8'));
  const names = {
    performance: 'Performance',
    accessibility: 'Accessibility',
    'best-practices': 'Best practices',
    seo: 'SEO',
  };
  const scores = Object.fromEntries(
    Object.keys(names).map((id) => [id, Math.round(report.categories[id].score * 100)]),
  );

  console.log('\nLighthouse desktop scores:');
  for (const [id, name] of Object.entries(names)) {
    console.log(`  ${name}: ${scores[id]}`);
  }

  const gated = strict ? Object.keys(names) : ['accessibility', 'best-practices', 'seo'];
  const failures = gated.filter((id) => scores[id] < 100);
  if (!strict && scores.performance < 100) {
    console.log('  Performance is host-dependent; use --strict to gate it.');
  }
  if (failures.length > 0) {
    for (const id of failures) {
      for (const ref of report.categories[id].auditRefs) {
        const audit = report.audits[ref.id];
        if (
          audit.score !== null
          && audit.score < 1
          && !['informative', 'manual', 'notApplicable'].includes(audit.scoreDisplayMode)
        ) {
          console.log(`  ${id}: ${audit.title} ${audit.displayValue ?? ''}`.trimEnd());
        }
      }
    }
    throw new Error(`Lighthouse scores below 100: ${failures.join(', ')}`);
  }
  console.log(
    strict
      ? 'All categories scored 100.'
      : 'All deterministic categories scored 100.',
  );
} catch (error) {
  console.error(error instanceof Error ? error.message : error);
  process.exitCode = 1;
} finally {
  server.closeAllConnections();
  server.close();
  fs.rmSync(publicDir, { recursive: true, force: true });
}
