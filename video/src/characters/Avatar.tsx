import React from 'react';
import { theme } from '../theme';

export type Pose = 'idle' | 'bicara' | 'kaget' | 'takut';

export const Avatar: React.FC<{ pose: Pose; accent?: string; size?: number }> = ({
  pose,
  accent,
  size = 260,
}) => {
  const acc = accent || theme.colors.lamp;
  const eyeScale = pose === 'kaget' ? 1.4 : pose === 'takut' ? 0.7 : 1;
  const mouthOpen = pose === 'bicara';
  const armRaise = pose === 'kaget' || pose === 'takut';
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" style={{ display: 'block' }}>
      {/* body block */}
      <rect x="28" y="46" width="44" height="40" rx="8" fill={theme.colors.panel} stroke={acc} strokeWidth="2" />
      {/* head block */}
      <rect x="26" y="12" width="48" height="40" rx="10" fill={theme.colors.panel} stroke={acc} strokeWidth="2" />
      {/* eyes */}
      <ellipse cx="40" cy="28" rx={4 * eyeScale} ry={5 * eyeScale} fill={theme.colors.text} />
      <ellipse cx="60" cy="28" rx={4 * eyeScale} ry={5 * eyeScale} fill={theme.colors.text} />
      <circle cx="40" cy="29" r="2" fill={theme.colors.bg} />
      <circle cx="60" cy="29" r="2" fill={theme.colors.bg} />
      {/* mouth */}
      {mouthOpen ? (
        <rect x="44" y="36" width="12" height="6" rx="2" fill={theme.colors.contrast} />
      ) : pose === 'takut' ? (
        <circle cx="50" cy="38" r="3" fill={theme.colors.contrast} />
      ) : (
        <line x1="44" y1="38" x2="56" y2="38" stroke={theme.colors.text} strokeWidth="2" strokeLinecap="round" />
      )}
      {/* arms */}
      <rect x={armRaise ? 10 : 18} y={armRaise ? 30 : 52} width="10" height="24" rx="4" fill={theme.colors.panel} stroke={acc} strokeWidth="2" />
      <rect x={armRaise ? 80 : 72} y={armRaise ? 30 : 52} width="10" height="24" rx="4" fill={theme.colors.panel} stroke={acc} strokeWidth="2" />
      {/* legs */}
      <rect x="34" y="84" width="12" height="14" rx="4" fill={theme.colors.panel} stroke={acc} strokeWidth="2" />
      <rect x="54" y="84" width="12" height="14" rx="4" fill={theme.colors.panel} stroke={acc} strokeWidth="2" />
    </svg>
  );
};