import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

const root = path.resolve(process.cwd());
const jsonPath = path.join(root, 'video', 'ideas', 'ideas.json');

function load() {
  return JSON.parse(fs.readFileSync(jsonPath, 'utf8'));
}
function save(data) {
  fs.writeFileSync(jsonPath, JSON.stringify(data, null, 2) + '\n');
  spawnSync(process.execPath, [path.join(root, 'scripts', 'gen-ideas-md.mjs')], { stdio: 'inherit' });
}

function normalize(s) {
  return String(s || '').toLowerCase().replace(/[^a-z0-9\s]/g, ' ').replace(/\s+/g, ' ').trim();
}
function words(s) { return normalize(s).split(' ').filter(Boolean); }
function similar(a, b) {
  const wa = new Set(words(a));
  const wb = new Set(words(b));
  if (wa.size === 0 || wb.size === 0) return false;
  let inter = 0;
  for (const w of wa) if (wb.has(w)) inter++;
  const union = new Set([...wa, ...wb]).size;
  const jaccard = inter / union;
  // first 3 words same
  const fa = words(a).slice(0, 3).join(' ');
  const fb = words(b).slice(0, 3).join(' ');
  const first3same = fa.length > 0 && fa === fb;
  return jaccard >= 0.5 || first3same;
}

const args = process.argv.slice(2);
const cmd = args[0];

if (cmd === 'list') {
  const data = load();
  let filtered = data;
  const statusIdx = args.indexOf('--status');
  if (statusIdx !== -1 && args[statusIdx + 1]) {
    const st = args[statusIdx + 1];
    filtered = filtered.filter((i) => i.status === st);
  }
  const temaIdx = args.indexOf('--tema');
  if (temaIdx !== -1 && args[temaIdx + 1]) {
    const t = args[temaIdx + 1].toLowerCase();
    filtered = filtered.filter((i) => String(i.tema).toLowerCase().includes(t));
  }
  for (const ide of filtered) {
    console.log(`${ide.id} | ${ide.status} | ${ide.tema} | ${ide.judul_kerja}`);
    console.log(`   hook: ${ide.hook}`);
  }
  console.log(`\nTotal: ${filtered.length}`);
} else if (cmd === 'set-status') {
  const id = args[1];
  const status = args[2];
  const valid = ['baru', 'dipilih', 'ditulis', 'dirender', 'dipublikasi', 'dibuang'];
  if (!id || !status || !valid.includes(status)) {
    console.error('Usage: set-status <id> <status>');
    process.exit(1);
  }
  const data = load();
  const ide = data.find((i) => i.id === id);
  if (!ide) { console.error('Ide tidak ditemukan:', id); process.exit(1); }
  ide.status = status;
  save(data);
  console.log(`Status ${id} -> ${status}`);
} else if (cmd === 'add') {
  // read JSON from file arg or stdin
  let raw = '';
  if (args[1] && args[1] !== '--stdin') {
    raw = fs.readFileSync(path.resolve(args[1]), 'utf8');
  } else {
    raw = fs.readFileSync(0, 'utf8');
  }
  let incoming;
  try { incoming = JSON.parse(raw); } catch (e) { console.error('JSON tidak valid:', e.message); process.exit(1); }
  const items = Array.isArray(incoming) ? incoming : [incoming];
  const data = load();
  const added = [];
  for (const item of items) {
    if (!item.id || !item.hook || !item.sudut_unik) {
      console.error('Ide wajib punya id, hook, sudut_unik');
      process.exit(1);
    }
    // duplicate check
    for (const existing of data) {
      if (similar(item.hook, existing.hook)) {
        console.error(`Ditolak: hook mirip ide ${existing.id}`);
        process.exit(1);
      }
      if (similar(item.sudut_unik, existing.sudut_unik)) {
        console.error(`Ditolak: sudut_unik mirip ide ${existing.id}`);
        process.exit(1);
      }
    }
    if (data.some((e) => e.id === item.id)) {
      console.error('Ditolak: id sudah ada:', item.id);
      process.exit(1);
    }
    const ide = {
      id: item.id,
      tema: item.tema || '',
      judul_kerja: item.judul_kerja || '',
      hook: item.hook,
      format: item.format || 'chat',
      sudut_unik: item.sudut_unik,
      ringkasan: item.ringkasan || '',
      kesulitan_visual: item.kesulitan_visual || 1,
      butuh_riset: !!item.butuh_riset,
      sumber: item.sumber || [],
      status: item.status || 'baru',
      catatan: item.catatan || '',
    };
    data.push(ide);
    added.push(ide);
  }
  save(data);
  for (const ide of added) {
    console.log(`${ide.id} | ${ide.judul_kerja} | ${ide.hook}`);
  }
} else {
  console.log('Perintah: list [--status X] [--tema X], add [file|--stdin], set-status <id> <status>');
}