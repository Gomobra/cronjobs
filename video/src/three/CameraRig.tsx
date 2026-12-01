import React from 'react';
import { useCurrentFrame, useVideoConfig } from 'remotion';
import { useThree } from '@react-three/fiber';
import * as THREE from 'three';
import { theme } from '../theme';
import type { Shot } from '../shots';

export const CameraRig: React.FC<{ shot: Shot | null }> = ({ shot }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { camera } = useThree();
  const t = frame / fps;
  const type = shot?.type || 'medium';
  const move = shot?.cameraMove || 'push-in';
  const dur = shot?.durationSec || 3;
  const localT = shot ? Math.min(1, (t - shot.startSec) / Math.max(0.1, dur)) : 0;

  let pos = new THREE.Vector3(0, 2.2, 6);
  const look = new THREE.Vector3(0, 1.6, 0);

  if (type === 'wide') pos.set(0, 3, 9);
  else if (type === 'medium') pos.set(2, 2.2, 5.5);
  else if (type === 'close') pos.set(0.8, 2.0, 3.2);
  else if (type === 'over-shoulder') pos.set(-1.2, 2.0, 4.5);
  else if (type === 'top-down') pos.set(0, 8, 0.1);
  else if (type === 'reaction') pos.set(-2, 2.0, 4.5);

  // camera move
  if (move === 'push-in') {
    pos.z -= localT * 0.8;
  } else if (move === 'orbit') {
    const a = localT * 0.6;
    const r = pos.length();
    pos.x = Math.sin(a) * 4;
    pos.z = Math.cos(a) * 4;
    pos.y = 2.5;
  } else if (move === 'pan') {
    pos.x += (localT - 0.5) * 1.2;
  } else if (move === 'handheld') {
    pos.x += Math.sin(t * 7) * 0.05;
    pos.y += Math.cos(t * 5) * 0.04;
  }

  // continuous micro-motion to avoid frozen frames
  pos.x += Math.sin(t * 9) * 0.06;
  pos.y += Math.cos(t * 7) * 0.05;
  pos.z += Math.sin(t * 5) * 0.04;
  camera.position.copy(pos);
  if (type === 'top-down') camera.lookAt(0, 0, 0);
  else camera.lookAt(look);
  return null;
};