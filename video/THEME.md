# THEME.md — Identitas Visual (Dikunci)

Semua token visual (palet, font, spacing, safe area, preset animasi, latar) berada di `video/src/theme.ts`.

Aturan:
- Komponen DILARANG memakai hex color, nama font, atau durasi di luar theme.ts. Gunakan `theme.colors.*`, `theme.fonts.*Family`, `theme.spacing.*`, `theme.safeArea.*`, `theme.anim.*`.
- Font lewat `@remotion/google-fonts`: Baloo 2 (judul, weight 700) + Nunito (isi, weight 600), dengan style/weights/subsets diisi.
- Format: 1080x1920, fps 30.
- Palet dasar: latar #0A0E1F, panel #121833, teks #EDEFF7, aksen lampu #FFC857, aksen kontras #FF3B5C.
- 3 preset aksen alternatif: ocean, mint, sunset (pilih per episode via field `accent`).
- Latar berlapis (parallax) minimal 5 set, didefinisikan di theme.backgrounds.
- Karakter: avatar blok 2D flat SVG buatan sendiri (bukan aset/logo Roblox). Pose: idle, bicara, kaget, takut.
- Layout: chat, dialog, kartu-fakta, hitung-mundur — semua memakai token yang sama.
- Struktur video: hook (0-2 dtk) -> isi -> penutup. Tanpa musik/SFX dulu.