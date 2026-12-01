import { loadFont } from '@remotion/google-fonts/Baloo2';
import { loadFont as loadNunito } from '@remotion/google-fonts/Nunito';

// Font loading: selalu isi style, weights, subsets
const baloo = loadFont('normal', {
  weights: ['700'],
  subsets: ['latin', 'latin-ext'],
});
const nunito = loadNunito('normal', {
  weights: ['600'],
  subsets: ['latin', 'latin-ext'],
});

export const FPS = 30;

export const theme = {
  size: {
    width: 1080,
    height: 1920,
    fps: 30,
  },
  colors: {
    bg: '#0A0E1F',
    panel: '#121833',
    text: '#EDEFF7',
    lamp: '#FFC857',
    contrast: '#FF3B5C',
    muted: '#9AA3C7',
    bubbleA: '#1E2750',
    bubbleB: '#2A1E3F',
  },
  accents: {
    lamp: { primary: '#FFC857', secondary: '#FF3B5C', name: 'lamp' },
    ocean: { primary: '#4CC9F0', secondary: '#F72585', name: 'ocean' },
    mint: { primary: '#06D6A0', secondary: '#118AB2', name: 'mint' },
    sunset: { primary: '#FF6B6B', secondary: '#FFE66D', name: 'sunset' },
  },
  fonts: {
    titleFamily: baloo.fontFamily,
    bodyFamily: nunito.fontFamily,
    titleWeight: 700,
    bodyWeight: 600,
  },
  spacing: {
    xs: 8,
    sm: 16,
    md: 24,
    lg: 32,
    xl: 48,
    xxl: 64,
  },
  safeArea: {
    top: 120,
    bottom: 200,
    left: 60,
    right: 60,
  },
  anim: {
    hookFrames: 60, // 0-2 detik @30fps
    fadeFrames: 12,
    popFrames: 8,
    staggerFrames: 6,
  },
  shots: {
    types: ['wide', 'medium', 'close', 'over-shoulder', 'top-down', 'reaction'],
    cameraMoves: ['push-in', 'orbit', 'pan', 'handheld'],
    maxShotDuration: 3,
    minPer45s: 14,
  },
  backgrounds: [
    {
      name: 'malam-kota',
      sky: ['#0A0E1F', '#1A2250'],
      stars: 40,
      layers: [
        { color: '#121833', height: 0.35, speed: 0.2 },
        { color: '#1A2250', height: 0.25, speed: 0.5 },
      ],
      accent: '#FFC857',
    },
    {
      name: 'hutan-glow',
      sky: ['#0A0E1F', '#0F2A2A'],
      stars: 20,
      layers: [
        { color: '#12332A', height: 0.4, speed: 0.3 },
        { color: '#1A4035', height: 0.2, speed: 0.6 },
      ],
      accent: '#06D6A0',
    },
    {
      name: 'angkasa',
      sky: ['#050814', '#1B1F3B'],
      stars: 80,
      layers: [
        { color: '#121833', height: 0.3, speed: 0.15 },
      ],
      accent: '#4CC9F0',
    },
    {
      name: 'ruang-kelas',
      sky: ['#0A0E1F', '#1F1A2E'],
      stars: 0,
      layers: [
        { color: '#121833', height: 0.5, speed: 0.1 },
        { color: '#2A2240', height: 0.2, speed: 0.4 },
      ],
      accent: '#FF6B6B',
    },
    {
      name: 'cyber-grid',
      sky: ['#0A0E1F', '#140A1F'],
      stars: 10,
      layers: [
        { color: '#1A0E2E', height: 0.45, speed: 0.35 },
      ],
      accent: '#F72585',
    },
  ],
  chat: {
    maxBubbles: 6,
    bubbleRadius: 20,
  },
};

export const accentFor = (name: string) => {
  return (theme.accents as any)[name] || theme.accents.lamp;
};

export default theme;