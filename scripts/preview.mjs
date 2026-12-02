#!/usr/bin/env node
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';

const root = path.resolve(import.meta.dirname, '..');
const publicDir = path.join(root, 'public');
const host = '127.0.0.1';
const port = Number(process.env.PREVIEW_PORT || 8000);
const url = `http://${host}:${port}/`;
const logPath = path.join(os.tmpdir(), 'opencode-deals-preview.log');
const uv = process.env.UV_BIN || (process.platform === 'win32' ? 'uv.exe' : 'uv');

function run(command, args) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, {
      cwd: root,
      stdio: 'inherit',
    });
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

async function responds() {
  try {
    const response = await fetch(url, { signal: AbortSignal.timeout(1000) });
    return response.ok;
  } catch {
    return false;
  }
}

await run(uv, ['run', 'opencode-monitor', '--render-only']);

if (await responds()) {
  console.log(`Preview reused: ${url}`);
} else {
  const logFd = fs.openSync(logPath, 'a');
  const server = spawn(
    uv,
    [
      'run',
      'python',
      '-m',
      'http.server',
      String(port),
      '--bind',
      host,
      '--directory',
      publicDir,
    ],
    {
      cwd: root,
      detached: true,
      windowsHide: true,
      stdio: ['ignore', logFd, logFd],
    },
  );
  server.unref();
  fs.closeSync(logFd);

  for (let attempt = 0; attempt < 100; attempt += 1) {
    if (await responds()) {
      console.log(`Preview started: ${url}`);
      console.log(`Server log: ${logPath}`);
      process.exit(0);
    }
    await delay(100);
  }
  throw new Error(`Preview server did not start. See ${logPath}`);
}
