import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';

import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv } from 'vite';

import { privacyPage, unfinished } from './src/privacy.js';

// `npm run build:prod` (mode "prod", .env.prod) builds production's pages.
// Their assetlinks.json comes from assetlinks.prod.json instead of public/,
// so the development app's debug certificate never reaches production.
function productionAssetLinks() {
  let outDir;
  return {
    name: 'production-assetlinks',
    apply: 'build',
    configResolved(config) {
      outDir = resolve(config.root, config.build.outDir);
    },
    closeBundle() {
      const links = readFileSync('assetlinks.prod.json', 'utf8');
      JSON.parse(links);
      writeFileSync(resolve(outDir, '.well-known/assetlinks.json'), links);
    },
  };
}

// /privacy, built from docs/legal/privacy-policy.md. Production refuses a
// policy that still has a placeholder or says it is a draft.
const POLICY = '../../docs/legal/privacy-policy.md';

function privacyPolicy(mode) {
  let outDir;
  return {
    name: 'privacy-policy',
    apply: 'build',
    configResolved(config) {
      outDir = resolve(config.root, config.build.outDir);
    },
    buildStart() {
      this.addWatchFile(resolve(POLICY));
      const problems = unfinished(readFileSync(POLICY, 'utf8'));
      if (mode === 'prod' && problems.length) {
        throw new Error(`The privacy policy isn't ready to publish: ${problems.join('; ')}.`);
      }
    },
    closeBundle() {
      writeFileSync(resolve(outDir, 'privacy.html'), privacyPage(readFileSync(POLICY, 'utf8')));
      const css = ['src/tokens.css', 'src/privacy.css'].map((path) => readFileSync(path, 'utf8'));
      writeFileSync(resolve(outDir, 'privacy.css'), css.join('\n'));
    },
  };
}

export default defineConfig(({ command, mode }) => {
  // A production build fixes this address in the pages, so a missing or example
  // value must stop the build, not reach a deployment.
  if (command === 'build') {
    const url = loadEnv(mode, process.cwd(), 'VITE_').VITE_NEON_AUTH_URL ?? '';
    if (!url.startsWith('https://') || url.includes('ep-example')) {
      throw new Error('Set VITE_NEON_AUTH_URL in .env.local. See README.md.');
    }
  }
  return {
    plugins: [
      react(),
      privacyPolicy(mode),
      ...(mode === 'prod' ? [productionAssetLinks()] : []),
    ],
  };
});
