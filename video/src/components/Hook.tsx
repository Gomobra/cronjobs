import React from 'react';
import { useCurrentFrame, interpolate } from 'remotion';
import { theme } from '../theme';

export const Hook: React.FC<{ text: string; accent: string }> = ({ text, accent }) => {
  const frame = useCurrentFrame();
  const a = (theme.accents as any)[accent] || theme.accents.lamp;
  const opacity = interpolate(frame, [0, 8, theme.anim.hookFrames - 8, theme.anim.hookFrames], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const scale = interpolate(frame, [0, 8], [0.9, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  return (
    <div
      style={{
        position: 'absolute',
        top: theme.safeArea.top,
        left: theme.safeArea.left,
        right: theme.safeArea.right,
        textAlign: 'center',
        opacity,
        transform: `scale(${scale})`,
        fontFamily: theme.fonts.titleFamily,
        fontWeight: theme.fonts.titleWeight,
        fontSize: 72,
        lineHeight: 1.1,
        color: theme.colors.text,
        textShadow: `0 4px 24px ${a.primary}`,
      }}
    >
      {text}
    </div>
  );
};