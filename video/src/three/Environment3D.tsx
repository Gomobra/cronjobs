import React from 'react';
import { useCurrentFrame, useVideoConfig } from 'remotion';
import * as THREE from 'three';
import { theme } from '../theme';

export const Environment3D: React.FC<{ setIndex: number }> = ({ setIndex }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const bg = theme.backgrounds[Math.max(0, Math.min(theme.backgrounds.length - 1, setIndex))] || theme.backgrounds[0];
  const accent = (theme.accents as any)[bg.accent ? 'lamp' : 'lamp'];
  return (
    <>
      <fog attach="fog" args={[bg.sky[0], 8, 40]} />
      <hemisphereLight args={[bg.sky[1], theme.colors.bg, 0.6]} />
      <directionalLight position={[5, 8, 5]} intensity={1.2} color={bg.accent || theme.colors.lamp} />
      <directionalLight position={[-4, 6, -3]} intensity={0.5} color={theme.colors.contrast} />
      {/* ground */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]}>
        <planeGeometry args={[60, 60]} />
        <meshStandardMaterial color={theme.colors.bg} />
      </mesh>
      {/* buildings */}
      {[...Array(6)].map((_, i) => {
        const x = (i - 3) * 4 + Math.sin(i) * 2;
        const h = 3 + (i % 3) * 2;
        const flicker = 0.5 + 0.5 * Math.sin(t * 3 + i);
        return (
          <mesh key={i} position={[x, h / 2, -8 - (i % 2) * 3]}>
            <boxGeometry args={[2, h, 2]} />
            <meshStandardMaterial color={theme.colors.panel} emissive={bg.accent || theme.colors.lamp} emissiveIntensity={0.05 * flicker} />
          </mesh>
        );
      })}
      {/* particles */}
      {[...Array(80)].map((_, i) => {
        const x = ((i * 17) % 20) - 10;
        const y = (i * 7) % 8 + 0.5;
        const z = ((i * 13) % 20) - 10;
        const drift = (t * 1.2 + i * 0.2) % 8;
        return (
          <mesh key={`p${i}`} position={[x + Math.sin(t + i) * 0.2, y + Math.cos(t * 1.3 + i) * 0.4, z - drift]}>
            <sphereGeometry args={[0.08, 6, 6]} />
            <meshBasicMaterial color={bg.accent || theme.colors.lamp} transparent opacity={0.5} />
          </mesh>
        );
      })}
      {/* blinking lamp */}
      <mesh position={[Math.sin(t) * 2, 6, -5 + Math.cos(t) * 2]}>
        <sphereGeometry args={[0.3, 8, 8]} />
        <meshBasicMaterial color={theme.colors.lamp} />
      </mesh>
      <pointLight position={[Math.sin(t * 0.7) * 4, 5, Math.cos(t * 0.7) * 4]} intensity={1.5} color={bg.accent || theme.colors.lamp} />
    </>
  );
};