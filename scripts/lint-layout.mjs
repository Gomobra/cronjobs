import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(process.cwd());

// try canvas for fitText
let fitText = null;
try {
  const canvas = await import('canvas');
  const { createCanvas } = canvas;
  const c = createCanvas(10, 10);
  global.document = { createElement: (tag) => (tag === 'canvas' ? createCanvas(10, 10) : {}) };
  const mod = await import('@remotion/layout-utils');
  fitText = mod.fitText;
} catch (e) {
  console.warn('[lint:layout] canvas/fitText tidak tersedia, pakai heuristik:', e.message);
}

const episodesDir = path.join(root, 'video', 'episodes');
const files = fs.existsSync(episodesDir) ? fs.readdirSync(episodesDir).filter((f) => f.endsWith('.json')) : [];

let failed = false;
const MAX_WIDTH = 960; // safe text width

for (const f of files) {
  const ep = JSON.parse(fs.readFileSync(path.join(episodesDir, f), 'utf8'));
  const title = ep.title || '';
  const lines = ep.lines || [];
  const texts = [title, ...lines.map((l) => l.text)];
  for (const t of texts) {
    if (!t) continue;
    if (fitText) {
      try {
        const size = fitText({ text: t, withinWidth: MAX_WIDTH, fontFamily: 'Nunito', fontWeight: '600' });
        // fitText returns an object with fontSize
        const fsz = typeof size === 'object' ? size.fontSize : size;
        if (!fsz || fsz < 24) {
          console.error(`[lint:layout] teks terlalu panjang untuk layout: "${t.slice(0, 40)}..."`);
          failed = true;
        }
      } catch (e) {
        // fallback heuristic
        if (t.length > 80) {
          console.error(`[lint:layout] teks panjang: "${t.slice(0, 40)}..."`);
          failed = true;
        }
      }
    } else {
      if (t.length > 80) {
        console.error(`[lint:layout] teks panjang: "${t.slice(0, 40)}..."`);
        failed = true;
      }
    }
  }
}

if (failed) {
  console.error('lint:layout GAGAL');
  process.exit(1);
}
console.log('lint:layout OK (episode files:', files.length + ')');