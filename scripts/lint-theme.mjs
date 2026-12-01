import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(process.cwd());
const srcDir = path.join(root, 'video', 'src');
const themePath = path.join(srcDir, 'theme.ts');

if (!fs.existsSync(themePath)) {
  console.error('theme.ts tidak ditemukan');
  process.exit(1);
}

const hexRe = /#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b/;
let failed = false;
function walk(dir) {
  for (const f of fs.readdirSync(dir)) {
    const p = path.join(dir, f);
    const stat = fs.statSync(p);
    if (stat.isDirectory()) walk(p);
    else if (/\.(ts|tsx|css)$/.test(f) && p !== themePath) {
      const content = fs.readFileSync(p, 'utf8');
      const lines = content.split('\n');
      lines.forEach((line, idx) => {
        // strip comments
        const code = line.split('//')[0];
        if (hexRe.test(code)) {
          console.error(`[lint:theme] hex color di luar theme.ts: ${path.relative(root, p)}:${idx + 1}: ${line.trim()}`);
          failed = true;
        }
        if (/['"`](Baloo[^'"`]*|Nunito[^'"`]*)['"`]/i.test(code)) {
          console.error(`[lint:theme] font literal di luar theme.ts: ${path.relative(root, p)}:${idx + 1}: ${line.trim()}`);
          failed = true;
        }
      });
    }
  }
}
walk(srcDir);

if (failed) {
  console.error('lint:theme GAGAL');
  process.exit(1);
}
console.log('lint:theme OK');