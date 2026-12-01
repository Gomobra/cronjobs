import fs from 'node:fs';
import path from 'node:path';
import { execSync, spawnSync, execFileSync } from 'node:child_process';

const root = path.resolve(process.cwd());
const episodeId = process.argv[2];
if (!episodeId) {
  console.error('Usage: render-episode <episode_id>');
  process.exit(1);
}

const ideasPath = path.join(root, 'video', 'ideas', 'ideas.json');
const episodesDir = path.join(root, 'video', 'episodes');
const episodePath = path.join(episodesDir, `${episodeId}.json`);
const outDir = path.join(root, 'out');
const publicAudioDir = path.join(root, 'public', 'audio', episodeId);

if (!fs.existsSync(episodePath)) {
  console.error('Episode tidak ditemukan:', episodePath);
  process.exit(1);
}

const ideas = JSON.parse(fs.readFileSync(ideasPath, 'utf8'));
const idea = ideas.find((i) => i.id === episodeId);
if (!idea) {
  console.error('Ide tidak ditemukan untuk episode:', episodeId);
  process.exit(1);
}
if (!['dipilih', 'ditulis'].includes(idea.status)) {
  console.error(`Pipeline gagal: ide ${episodeId} berstatus "${idea.status}". Harus "dipilih" atau "ditulis".`);
  process.exit(1);
}

const episode = JSON.parse(fs.readFileSync(episodePath, 'utf8'));

// safety: sources if factual claims? warn if butuh_riset and no sources
if (idea.butuh_riset && (!episode.sources || episode.sources.length === 0)) {
  console.warn('PERINGATAN: ide butuh riset tapi episode tidak mencantumkan sumber.');
}

fs.mkdirSync(outDir, { recursive: true });
fs.mkdirSync(publicAudioDir, { recursive: true });
fs.mkdirSync(path.join(outDir, 'previews'), { recursive: true });

// TTS per line
const voiceFor = (speaker) => (speaker === 'A' ? 'id-ID-ArdiNeural' : 'id-ID-GadisNeural');
const pitchFor = (speaker) => (speaker === 'A' ? '+0Hz' : '+5Hz');
const rateFor = (speaker) => (speaker === 'A' ? '+0%' : '-5%');

const timeline = [];
let cursor = 0;
const lines = episode.lines || [];

// hook duration 2s
cursor = 2;

for (let i = 0; i < lines.length; i++) {
  const line = lines[i];
  const speaker = line.speaker || 'A';
  const text = line.text;
  const outFile = path.join(publicAudioDir, `line-${i}.mp3`);
  const relFile = `audio/${episodeId}/line-${i}.mp3`;
  const voice = voiceFor(speaker);
  const pitch = pitchFor(speaker);
  const rate = rateFor(speaker);

  // edge-tts primary, fallback piper
  let ok = false;
  for (let attempt = 0; attempt < 2 && !ok; attempt++) {
    try {
      execFileSync('edge-tts', [
        '--voice', voice,
        `--pitch=${pitch}`,
        `--rate=${rate}`,
        '-t', text,
        '--write-media', outFile,
        '--no-progress',
      ], { stdio: 'pipe' });
      ok = fs.existsSync(outFile);
    } catch (e) {
      ok = false;
    }
  }
  if (!ok) {
    // fallback piper
    try {
      const piperCmd = `piper --model /usr/share/piper/id_ID-ardi-medium.onnx --output_file ${JSON.stringify(outFile)}`;
      // piper reads text from stdin
      execSync(`printf %s ${JSON.stringify(text)} | ${piperCmd}`, { stdio: 'pipe', shell: true });
      ok = fs.existsSync(outFile);
    } catch (e) {
      ok = false;
    }
  }
  if (!ok) {
    console.error('Gagal TTS untuk baris', i);
    process.exit(1);
  }

  // measure duration
  let dur = 0;
  try {
    const out = execFileSync('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', outFile], { encoding: 'utf8' });
    dur = parseFloat(out.trim());
  } catch (e) {
    dur = 2;
  }
  if (!isFinite(dur) || dur <= 0) dur = 2;

  timeline.push({ index: i, startSec: cursor, endSec: cursor + dur, durationSec: dur, audioFile: relFile });
  cursor += dur + 0.3; // small gap
}

// closing: 2s
const totalDurationSec = cursor + 2;

// run lints
function runLint(name) {
  const r = spawnSync('npm', ['run', name], { stdio: 'inherit', cwd: root });
  if (r.status !== 0) {
    console.error(`Lint ${name} gagal`);
    process.exit(1);
  }
}
runLint('lint:theme');
runLint('lint:layout');
runLint('lint:variety');

// write props.json
const props = { episode, timeline, totalDurationSec };
fs.writeFileSync(path.join(outDir, 'props.json'), JSON.stringify(props, null, 2));

// write meta.txt
const metaLines = [];
metaLines.push(`Judul: ${episode.title}`);
metaLines.push('');
metaLines.push(`Deskripsi: ${episode.narration || episode.lines.map((l) => l.text).join(' ')}`);
metaLines.push('');
metaLines.push(`Hashtag: #edukasi #fakta #belajar #video`);
if (episode.fiction) metaLines.push('Label: FIKSI');
if (episode.sources && episode.sources.length) {
  metaLines.push('');
  metaLines.push('Sumber:');
  for (const s of episode.sources) metaLines.push(`- ${s}`);
}
fs.writeFileSync(path.join(outDir, 'meta.txt'), metaLines.join('\n'));

// previews: remotion still per scene (best effort)
const stillCmd = `npx --prefix /data/data/com.termux/files/usr/tmp/scratchpad remotion still video/src/index.ts Episode out/previews/scene-{{i}}.png --props=out/props.json --frame={{f}}`;
// We'll skip local preview render if no browser; attempt but don't fail
try {
  for (let i = 0; i < Math.min(lines.length, 5); i++) {
    const tl = timeline[i];
    const frame = Math.round((tl.startSec + 0.5) * 30);
    const cmd = `npx remotion still video/src/index.ts Episode ${path.join(outDir, 'previews', `scene-${i}.png`)} --props=${path.join(outDir, 'props.json')} --frame=${frame}`;
    // run from root; use local node_modules if available
    spawnSync('npx', ['remotion', 'still', 'video/src/index.ts', 'Episode', path.join(outDir, 'previews', `scene-${i}.png`), `--props=${path.join(outDir, 'props.json')}`, `--frame=${frame}`], { stdio: 'pipe', cwd: root });
  }
} catch (e) {
  console.warn('Preview render dilewati:', e.message);
}

// build full audio track
try {
  const silencePath = path.join(outDir, 'silence.mp3');
  execFileSync('ffmpeg', ['-y', '-f', 'lavfi', '-i', 'anullsrc=r=24000:cl=mono', '-t', '0.3', '-q:a', '9', '-acodec', 'libmp3lame', silencePath], { stdio: 'pipe' });
  const listPath = path.join(outDir, 'audio-concat.txt');
  const listLines = [];
  timeline.forEach((_, i) => {
    listLines.push(`file '${path.join(publicAudioDir, `line-${i}.mp3`)}'`);
    listLines.push(`file '${silencePath}'`);
  });
  for (let i = 0; i < 7; i++) listLines.push(`file '${silencePath}'`);
  fs.writeFileSync(listPath, listLines.join('\n'));
  execFileSync('ffmpeg', ['-y', '-f', 'concat', '-safe', '0', '-i', listPath, '-c', 'copy', path.join(outDir, 'audio-full.mp3')], { stdio: 'pipe' });
} catch (e) {
  console.warn('Audio-full build gagal:', (e.stderr || e.message || '').toString().slice(0, 200));
}

// update idea status
idea.status = 'dirender';
fs.writeFileSync(ideasPath, JSON.stringify(ideas, null, 2) + '\n');
spawnSync(process.execPath, [path.join(root, 'scripts', 'gen-ideas-md.mjs')], { stdio: 'inherit' });

console.log('Pipeline selesai. Durasi total:', totalDurationSec.toFixed(2), 'detik');
console.log('Props:', path.join(outDir, 'props.json'));