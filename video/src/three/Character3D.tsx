import React, { useMemo, useRef } from 'react';
import { useCurrentFrame, useVideoConfig } from 'remotion';
import * as THREE from 'three';
import { theme } from '../theme';

export type Pose3D = 'idle' | 'bicara' | 'kaget' | 'takut' | 'jalan';

export const Character3D: React.FC<{ pose: Pose3D; accent: string; x?: number; y?: number; z?: number; scale?: number }> = ({
  pose,
  accent,
  x = 0,
  y = 0,
  z = 0,
  scale = 1,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const mixerRef = useRef<THREE.AnimationMixer | null>(null);
  if (!mixerRef.current) mixerRef.current = new THREE.AnimationMixer(new THREE.Group());
  const mixer = mixerRef.current;
  mixer.setTime(t);

  const bob = Math.sin(t * 2.4) * 0.05;
  const armSwing = pose === 'jalan' ? Math.sin(t * 4) * 0.6 : pose === 'bicara' ? Math.sin(t * 6) * 0.3 : 0;
  const talk = pose === 'bicara' ? Math.sin(t * 8) * 0.05 : 0;

  const bodyColor = theme.colors.panel;
  const accColor = accent;

  return (
    <group position={[x, y, z]} scale={scale}>
      {/* body */}
      <mesh position={[0, 1.0 + bob, 0]}>
        <boxGeometry args={[0.8, 1.2, 0.5]} />
        <meshStandardMaterial color={bodyColor} emissive={accColor} emissiveIntensity={0.05} />
      </mesh>
      {/* head */}
      <mesh position={[0, 2.0 + bob + talk, 0]}>
        <boxGeometry args={[0.7, 0.7, 0.6]} />
        <meshStandardMaterial color={bodyColor} emissive={accColor} emissiveIntensity={0.1} />
      </mesh>
      {/* eyes */}
      <mesh position={[-0.15, 2.05 + bob, 0.31]}>
        <boxGeometry args={[0.12, pose === 'kaget' ? 0.2 : 0.1, 0.05]} />
        <meshStandardMaterial color={theme.colors.text} emissive={theme.colors.text} emissiveIntensity={0.3} />
      </mesh>
      <mesh position={[0.15, 2.05 + bob, 0.31]}>
        <boxGeometry args={[0.12, pose === 'kaget' ? 0.2 : 0.1, 0.05]} />
        <meshStandardMaterial color={theme.colors.text} emissive={theme.colors.text} emissiveIntensity={0.3} />
      </mesh>
      {/* left arm */}
      <mesh position={[-0.55, 1.3 + bob, 0]} rotation={[armSwing, 0, 0.2]}>
        <boxGeometry args={[0.2, 0.9, 0.2]} />
        <meshStandardMaterial color={bodyColor} />
      </mesh>
      {/* right arm */}
      <mesh position={[0.55, 1.3 + bob, 0]} rotation={[-armSwing, 0, -0.2]}>
        <boxGeometry args={[0.2, 0.9, 0.2]} />
        <meshStandardMaterial color={bodyColor} />
      </mesh>
      {/* legs */}
      <mesh position={[-0.2, 0.3, 0]}>
        <boxGeometry args={[0.25, 0.6, 0.25]} />
        <meshStandardMaterial color={bodyColor} />
      </mesh>
      <mesh position={[0.2, 0.3, 0]}>
        <boxGeometry args={[0.25, 0.6, 0.25]} />
        <meshStandardMaterial color={bodyColor} />
      </mesh>
      {/* blob shadow */}
      <mesh position={[0, 0.02, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[0.7, 16]} />
        <meshBasicMaterial color={theme.colors.bg} transparent opacity={0.35} />
      </mesh>
    </group>
  );
};
EOF
echo done