import React from 'react';
import { useCurrentFrame, interpolate } from 'remotion';
import { theme } from '../theme';
import { Background } from '../backgrounds/Background';
import { Avatar } from '../characters/Avatar';
import type { EpisodeProps } from '../types';
import { currentLineIndex } from '../utils';

export const DialogLayout: React.FC<EpisodeProps> = ({ episode, timeline }) => {
  const frame = useCurrentFrame();
  const accent = (theme.accents as any)[episode.accent] || theme.accents.lamp;
  const active = currentLineIndex(timeline, frame);
  const line = active >= 0 ? episode.lines[active] : null;
  const showHook = frame < theme.anim.hookFrames;
  const captionOpacity = interpolate(frame, [theme.anim.hookFrames, theme.anim.hookFrames + 8], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return (
    <div style={{ position: 'absolute', inset: 0 }}>
      <Background setIndex={episode.background} frame={frame} />
      <div style={{ position: 'absolute', bottom: 260, left: '50%', transform: 'translateX(-50%)' }}>
        <Avatar pose={(line?.pose as any) || 'idle'} accent={accent.primary} size={360} />
      </div>
      {showHook && (
        <div
          style={{
            position: 'absolute',
            top: theme.safeArea.top,
            left: theme.safeArea.left,
            right: theme.safeArea.right,
            textAlign: 'center',
            fontFamily: theme.fonts.titleFamily,
            fontWeight: theme.fonts.titleWeight,
            fontSize: 72,
            color: theme.colors.text,
            textShadow: `0 4px 24px ${accent.primary}`,
          }}
        >
          {episode.lines[0]?.text || episode.title}
        </div>
      )}
      {!showHook && line && (
        <div
          style={{
            position: 'absolute',
            bottom: theme.safeArea.bottom,
            left: theme.safeArea.left,
            right: theme.safeArea.right,
            background: theme.colors.panel,
            borderRadius: 24,
            padding: theme.spacing.lg,
            opacity: captionOpacity,
            border: `3px solid ${accent.primary}`,
          }}
        >
          <div style={{ fontFamily: theme.fonts.titleFamily, fontWeight: theme.fonts.titleWeight, fontSize: 34, color: accent.primary, marginBottom: theme.spacing.sm }}>
            {line.speaker}
          </div>
          <div style={{ fontFamily: theme.fonts.bodyFamily, fontWeight: theme.fonts.bodyWeight, fontSize: 44, color: theme.colors.text, lineHeight: 1.3 }}>
            {line.text}
          </div>
        </div>
      )}
    </div>
  );
};