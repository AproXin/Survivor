import fs from 'node:fs';
import path from 'node:path';
import { defineConfig, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

const MIME_MAP: Record<string, string> = {
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.ttf': 'font/ttf',
};

function serveGodotAssetsPlugin(): Plugin {
  const assetsRoot = path.resolve(__dirname, 'assets');
  return {
    name: 'serve-godot-assets',
    configureServer(server) {
      server.middlewares.use('/assets', (req, res, next) => {
        const cleanUrl = (req.url || '').split('?')[0];
        const rel = decodeURIComponent(cleanUrl).replace(/^\/+/, '');
        const fullPath = path.resolve(assetsRoot, rel);
        if (!fullPath.startsWith(assetsRoot) || !fs.existsSync(fullPath) || !fs.statSync(fullPath).isFile()) {
          next();
          return;
        }
        const ext = path.extname(fullPath).toLowerCase();
        res.setHeader('Content-Type', MIME_MAP[ext] || 'application/octet-stream');
        res.setHeader('Cache-Control', 'no-cache');
        fs.createReadStream(fullPath).pipe(res);
      });
    },
    writeBundle(options) {
      const outDir = options.dir ? path.resolve(options.dir) : path.resolve(__dirname, 'dist');
      for (const sub of ['sprites', 'world', 'items', 'vfx']) {
        const srcSub = path.join(assetsRoot, sub);
        const dstSub = path.join(outDir, 'assets', sub);
        if (fs.existsSync(srcSub)) {
          fs.cpSync(srcSub, dstSub, {
            recursive: true,
            filter: (src) => !src.endsWith('.import'),
          });
        }
      }
    },
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), serveGodotAssetsPlugin()],
  server: {
    port: 3000,
    host: '0.0.0.0',
    allowedHosts: true,
    hmr: process.env.DISABLE_HMR !== 'true',
  },
  preview: {
    port: 3000,
    host: '0.0.0.0',
    allowedHosts: true,
  },
});
