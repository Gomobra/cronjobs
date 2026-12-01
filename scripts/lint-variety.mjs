import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(process.cwd());
const episodesDir = path.join(root, 'video', 'episodes');
const ideasPath = path.join(root, 'video', 'ideas', 'ideas.json');

// determine current episode from argv or last modified
const currentId = process.argv[2] || null;
const files = fs.existsSync(episodesDir) ? fs.readdirSync(episodesDir).filter((f) => f.endsWith('.json')) : [];
const episodes = files.map((f) => ({ file: f, data: JSON.parse(fs.readFileSync(path.join(episodesDir, f), 'utf8')) }));

// sort by mtime desc
const sorted = episodes
  .map((e) => ({ ...e, mtime: fs.statSync(path.join(episodesDir, e.file)).mtimeMs }))
  .sort((a, b) => b.mtime - a.mtime);

const current = currentId ? sorted.find((e) => e.data.id === currentId) : sorted[0];
if (!current) {
  console.log('lint:variety: tidak ada episode untuk dibandingkan');
  process.exit(0);
}

const last5 = sorted.filter((e) => e.data.id !== current.data.id).slice(0, 5);
const warnings = [];
for (const prev of last5) {
  const sameLayout = prev.data.layout === current.data.layout;
  const sameBg = prev.data.background === current.data.background;
  if (sameLayout && sameBg) {
    warnings.push(`Layout+latar sama dengan episode ${prev.data.id}`);
  }
  // hook first 3 words
  const hook = current.data.lines?.[0]?.text || current.data.title || '';
  const prevHook = prev.data.lines?.[0]?.text || prev.data.title || '';
  const first3 = (s) => String(s).toLowerCase().split(/\s+/).slice(0, 3).join(' ');
  if (first3(hook) === first3(prevHook) && first3(hook).length > 0) {
    warnings.push(`3 kata pertama hook sama dengan episode ${prev.data.id}`);
  }
}

if (warnings.length) {
  console.warn('[lint:variety] PERINGATAN:');
  for (const w of warnings) console.warn(' - ' + w);
} else {
  console.log('lint:variety OK');
}
process.exit(0);