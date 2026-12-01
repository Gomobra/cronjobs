import React from 'react';
import { useCurrentFrame, interpolate } from 'remotion';
import { theme } from '../theme';
import { Background } from '../backgrounds/Background';
import type { EpisodeProps } from '../types';
import { currentLineIndex } from '../utils';

export const HitungMundurLayout: React.FC<EpisodeProps> = ({ episode, timeline }) => {
  const frame = useCurrentFrame();
  const accent = (theme.accents as any)[episode.accent] || theme.accents.lamp;
  const active = currentLineIndex(timeline, frame);
  const showHook = frame < theme.anim.hookFrames;
  return (
    <div style={{ position: 'absolute', inset: 0 }}>
      <Background setIndex={episode.background} frame={frame} />
      <div
        style={{
          position: 'absolute',
          top: theme.safeArea.top,
          left: theme.safeArea.left,
          right: theme.safeArea.right,
          bottom: theme.safeArea.bottom,
          display: 'flex',
          flexDirection: 'column',
          gap: theme.spacing.md,
        }}
      >
        <div
          style={{
            fontFamily: theme.fonts.titleFamily,
            fontWeight: theme.fonts.titleWeight,
            fontSize: 56,
            color: accent.primary,
            textAlign: 'center',
            marginBottom: theme.spacing.md,
          }}
        >
          {showHook ? (episode.lines[0]?.text || episode.title) : episode.title}
        </div>
        {!showHook &&
          episode.lines.map((line, i) => {
            const reached = i <= active;
            const scale = reached ? 1 : 0.9;
            const opacity = reached ? 1 : 0.35;
            return (
              <div
                key={i}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: theme.spacing.md,
                  opacity,
                  transform: `scale(${scale})`,
                  transformOrigin: 'left center',
                }}
              >
                <div
                  style={{
                    width: 72,
                    height: 72,
                    borderRadius: 36,
                    background: reached ? accent.primary : theme.colors.panel,
                    color: reached ? theme.colors.bg : theme.colors.muted,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontFamily: theme.fonts.titleFamily,
                    fontWeight: theme.fonts.titleWeight,
                    fontSize: 40,
                    flexShrink: 0,
                  }}
                >
                  {i + 1}
                </div>
                <div
                  style={{
                    fontFamily: theme.fonts.bodyFamily,
                    fontWeight: theme.fonts.bodyWeight,
                    fontSize: 40,
                    color: theme.colors.text,
                    lineHeight: 1.2,
                  }}
                >
                  {line.text}
                </div>
              </div>
            );
          })}
      </div>
    </div>
  );
};