import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const root = path.resolve(process.cwd());
const video = process.argv[2] || path.join(root, 'out', 'video.mp4');
if (!fs.existsSync(video)) { console.error('Video tidak ditemukan:', video); process.exit(1); }

// duration
const durOut = execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', video], { encoding: 'utf8' });
const dur = parseFloat(durOut.trim());
const samples = [0, dur * 0.25, dur * 0.5, dur * 0.75, Math.max(0, dur - 1)];
let failed = false;
for (const t of samples) {
  let stderr = '';
  try {
    execFileSync('ffmpeg', ['-ss', String(t), '-i', video, '-vframes', '1', '-vf', 'signalstats', '-f', 'null', '-'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  } catch (e) {
    stderr = (e.stderr || e.message || '').toString();
  }
  // parse mean Y from showinfo? signalstats prints YAVG in metadata not stdout. Fallback: use showinfo mean.
  // Re-run with showinfo to get mean
  let se2 = '';
  try {
    execFileSync('ffmpeg', ['-ss', String(t), '-i', video, '-vframes', '1', '-vf', 'showinfo', '-f', 'null', '-'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  } catch (e) {
    se2 = (e.stderr || e.message || '').toString();
  }
  const m = se2.match(/mean:\[(\d+)\s+(\d+)\s+(\d+)\]/);
  const yavg = m ? parseInt(m[1], 10) : null;
  if (yavg === null) {
    console.warn(`[lint:frames] t=${t.toFixed(1)}s: tidak bisa baca mean`);
    continue;
  }
  if (yavg < 8) {
    console.error(`[lint:frames] GAGAL: frame t=${t.toFixed(1)}s hampir hitam (YAVG=${yavg})`);
    failed = true;
  }
  console.log(`[lint:frames] t=${t.toFixed(1)}s YAVG=${yavg}`);
}
if (failed) process.exit(1);
console.log('[lint:frames] OK');
EOF
echo done