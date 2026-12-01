import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(process.cwd());
const video = process.argv[2] || path.join(root, 'out', 'video.mp4');
if (!fs.existsSync(video)) { console.error('Video tidak ditemukan:', video); process.exit(1); }

let stderr = '';
try {
  execFileSync('ffmpeg', ['-i', video, '-vf', 'freezedetect=n=0.003:d=1.5', '-f', 'null', '-'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
} catch (e) {
  stderr = (e.stderr || e.message || '').toString();
}
// collect freeze durations
const durations = [];
const re = /freeze_duration:\s*([\d.]+)/g;
let m;
while ((m = re.exec(stderr)) !== null) durations.push(parseFloat(m[1]));
const bad = durations.filter((d) => d >= 1.5);
if (bad.length) {
  console.error(`[lint:motion] GAGAL: ${bad.length} segmen beku >=1.5s (durations: ${bad.map((d) => d.toFixed(2)).join(', ')})`);
  process.exit(1);
}
console.log(`[lint:motion] OK (freeze segments: ${durations.length})`);
EOF
echo done