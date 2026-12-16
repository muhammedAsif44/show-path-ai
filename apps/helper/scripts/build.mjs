// Builds the extension into dist/ (or dist-test/ with --test).
//
//   pnpm --filter @showpath/helper build         normal build
//   pnpm --filter @showpath/helper build:test    test build: also allows http://localhost/* without asking
//                                                (Playwright cannot click Chrome's permission question)
//
// Chrome needs: background.js (module), content.js (ONE plain file, no imports), popup.html/js/css, manifest.json.
import { createHash } from 'node:crypto';
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { build } from 'vite';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const test = process.argv.includes('--test');
const outDir = resolve(root, test ? 'dist-test' : 'dist');

/** Read KEY=value lines from .env (if present) without adding a dependency. */
function readEnv() {
  const env = { ...process.env };
  const file = resolve(root, '.env');
  if (existsSync(file)) {
    for (const line of readFileSync(file, 'utf8').split(/\r?\n/)) {
      const m = /^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$/.exec(line);
      if (m && env[m[1]] === undefined) env[m[1]] = m[2];
    }
  }
  return env;
}

const env = readEnv();
const meetOrigins = (env.HELPER_MEET_ORIGINS || 'http://localhost:5173/*')
  .split(',')
  .map((s) => s.trim())
  .filter(Boolean);
for (const pattern of meetOrigins) {
  if (!/^https?:\/\/[^/*]+\/\*$/.test(pattern)) {
    throw new Error(`HELPER_MEET_ORIGINS: "${pattern}" must look like https://meet.example.com/* (no wildcard host)`);
  }
}
const publicKey = env.HELPER_PUBLIC_KEY || readFileSync(resolve(root, 'dev-extension-key.txt'), 'utf8').trim();

/** The extension id Chrome derives from the public key. Put it in apps/meet/.env as VITE_HELPER_EXTENSION_ID. */
function extensionId(keyBase64) {
  const digest = createHash('sha256').update(Buffer.from(keyBase64, 'base64')).digest();
  return [...digest.subarray(0, 16)]
    .map((b) => String.fromCharCode(97 + (b >> 4)) + String.fromCharCode(97 + (b & 15)))
    .join('');
}

const manifest = {
  manifest_version: 3,
  name: 'Showpath Helper',
  description: 'Lets the Showpath AI presenter point at buttons on your screen during an onboarding meeting. It never clicks or types for you.',
  version: JSON.parse(readFileSync(resolve(root, 'package.json'), 'utf8')).version,
  key: publicKey,
  minimum_chrome_version: '120',
  action: { default_title: 'Showpath Helper', default_popup: 'popup.html' },
  background: { service_worker: 'background.js', type: 'module' },
  // Only our meeting page may talk to the extension.
  externally_connectable: { matches: meetOrigins },
  // storage: keep state while the background worker sleeps. scripting: start the content script on the
  // product tab. alarms: end the meeting if the meeting page disappears.
  permissions: ['storage', 'scripting', 'alarms'],
  // The product domain is only known at runtime, so Chrome asks the user for that ONE site during a meeting.
  // The extension has no permission for any website until the user presses "Allow".
  optional_host_permissions: ['https://*/*', 'http://localhost/*', 'http://127.0.0.1/*'],
  ...(test ? { host_permissions: ['http://localhost/*'] } : {}),
};

rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });

const common = { configFile: false, logLevel: 'warn', root, publicDir: false };

// 1) Background worker: an ES module.
await build({
  ...common,
  build: {
    outDir,
    emptyOutDir: false,
    minify: false,
    target: 'es2022',
    lib: { entry: resolve(root, 'src/background/index.ts'), formats: ['es'], fileName: () => 'background.js' },
  },
});

// 2) Content script: ONE self-contained file (content scripts cannot import modules).
await build({
  ...common,
  build: {
    outDir,
    emptyOutDir: false,
    minify: false,
    target: 'es2022',
    lib: { entry: resolve(root, 'src/content/index.ts'), formats: ['iife'], name: 'ShowpathHelperContent', fileName: () => 'content.js' },
  },
});

// 3) Popup: a small page with one script.
await build({
  ...common,
  build: {
    outDir,
    emptyOutDir: false,
    minify: false,
    target: 'es2022',
    rollupOptions: {
      input: resolve(root, 'src/popup/popup.html'),
      output: { entryFileNames: 'popup.js', assetFileNames: '[name][extname]' },
    },
  },
});
// Vite keeps the folder structure of the html entry. Move it to the top of dist.
const nested = resolve(outDir, 'src/popup/popup.html');
if (existsSync(nested)) {
  cpSync(nested, resolve(outDir, 'popup.html'));
  rmSync(resolve(outDir, 'src'), { recursive: true, force: true });
}

writeFileSync(resolve(outDir, 'manifest.json'), `${JSON.stringify(manifest, null, 2)}\n`);
console.log(`Built ${test ? 'TEST ' : ''}extension in ${outDir}`);
console.log(`Extension id: ${extensionId(publicKey)}`);
