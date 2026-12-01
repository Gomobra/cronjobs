# ASSETS.md — Aset 3D

Status: aset CC0 belum berhasil diunduh otomatis di lingkungan ini (butuh browser).
Sementara pipeline memakai karakter prosedural dari BoxGeometry agar tetap jalan.

## Sumber target (CC0)
- Kenney "Blocky Characters" (glTF, 18 skin, 27 animasi)
  - URL: https://kenney.nl/assets/blocky-characters
  - Lisensi: CC0 1.0 Universal
- Pack lingkungan (pilih salah satu): Kenney "City Kit (Suburban)" atau Quaternius "Ultimate Animated Character Pack" / "Modular Sci-Fi MegaKit"
  - URL Kenney: https://kenney.nl/assets/city-kit-suburban
  - URL Quaternius: https://quaternius.com
  - Lisensi: CC0 1.0 Universal

## Instruksi unduh manual
1. Unduh zip dari URL di atas.
2. Ekstrak folder glTF ke `video/public/assets/3d/kenney-blocky-characters/` (dan env pack ke `video/public/assets/3d/env-*/`).
3. Pastikan total aset <= 30 MB.
4. Catat versi/hash di sini.

## Struktur yang diharapkan
```
video/public/assets/3d/
  kenney-blocky-characters/
    character.glb (atau .gltf + .bin + textures)
  env-pack/
    ...
```

## Status saat ini
- Tidak ada file aset (fallback prosedural aktif).
- Jika aset ditambahkan, perbarui loader di `video/src/three/` untuk memakai GLTFLoader + AnimationMixer setTime.
