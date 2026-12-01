import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(process.cwd());
const video = process.argv[2] || path.join(root, 'out', 'video.mp4');
if (!fs.existsSync(video)) { console.error('Video tidak ditemukan:', video); process.exit(1); }

let stderr = '';
try {
  execFileSync('ffmpeg', ['-i', video, '-vf', "select='gt(scene,0.3)',showinfo", '-f', 'null', '-'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
} catch (e) {
  stderr = (e.stderr || e.message || '').toString();
}
const cuts = (stderr.match(/pts_time:/g) || []).length;
const target = 14;
if (cuts < target) {
  console.warn(`[lint:cuts] PERINGATAN: ${cuts} shot terdeteksi (< target ${target})`);
} else {
  console.log(`[lint:cuts] OK: ${cuts} shot terdeteksi (target ${target})`);
}
process.exit(0);
EOF
echo done