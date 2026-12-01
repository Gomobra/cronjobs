import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(process.cwd());
const jsonPath = path.join(root, 'video', 'ideas', 'ideas.json');
const mdPath = path.join(root, 'video', 'ideas', 'IDEAS.md');

const ideas = JSON.parse(fs.readFileSync(jsonPath, 'utf8'));
const lines = [];
lines.push('# IDEAS.md (auto-generated dari ideas.json)');
lines.push('');
lines.push(`Total ide: ${ideas.length}`);
lines.push('');
for (const ide of ideas) {
  lines.push(`## ${ide.id} — ${ide.judul_kerja}`);
  lines.push(`- Tema: ${ide.tema}`);
  lines.push(`- Format: ${ide.format}`);
  lines.push(`- Status: ${ide.status}`);
  lines.push(`- Hook: ${ide.hook}`);
  lines.push(`- Sudut unik: ${ide.sudut_unik}`);
  lines.push(`- Ringkasan: ${ide.ringkasan}`);
  lines.push(`- Kesulitan visual: ${ide.kesulitan_visual}`);
  lines.push(`- Butuh riset: ${ide.butuh_riset}`);
  if (ide.butuh_riset && ide.sumber?.length) lines.push(`- Sumber: ${ide.sumber.join(', ')}`);
  if (ide.catatan) lines.push(`- Catatan: ${ide.catatan}`);
  lines.push('');
}
fs.writeFileSync(mdPath, lines.join('\n'));
console.log('Wrote', mdPath);