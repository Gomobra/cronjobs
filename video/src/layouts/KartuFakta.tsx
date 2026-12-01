import React from 'react';
import { useCurrentFrame, interpolate } from 'remotion';
import { theme } from '../theme';
import { Background } from '../backgrounds/Background';
import type { EpisodeProps } from '../types';
import { currentLineIndex } from '../utils';

export const KartuFaktaLayout: React.FC<EpisodeProps> = ({ episode, timeline }) => {
  const frame = useCurrentFrame();
  const accent = (theme.accents as any)[episode.accent] || theme.accents.lamp;
  const active = currentLineIndex(timeline, frame);
  const line = active >= 0 ? episode.lines[active] : episode.lines[0];
  const showHook = frame < theme.anim.hookFrames;
  const opacity = interpolate(frame, [theme.anim.hookFrames, theme.anim.hookFrames + 10], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return (
    <div style={{ position: 'absolute', inset: 0 }}>
      <Background setIndex={episode.background} frame={frame} />
      <div
        style={{
          position: 'absolute',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: theme.spacing.xl,
          gap: theme.spacing.lg,
        }}
      >
        {showHook ? (
          <div
            style={{
              fontFamily: theme.fonts.titleFamily,
              fontWeight: theme.fonts.titleWeight,
              fontSize: 80,
              color: theme.colors.text,
              textAlign: 'center',
              textShadow: `0 4px 24px ${accent.primary}`,
            }}
          >
            {episode.lines[0]?.text || episode.title}
          </div>
        ) : (
          <>
            {/* SVG icon */}
            <svg width={240} height={240} viewBox="0 0 100 100">
              <circle cx="50" cy="50" r="40" fill="none" stroke={accent.primary} strokeWidth="6" />
              <path d="M30,55 L45,70 L72,38" fill="none" stroke={accent.secondary} strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            <div
              style={{
                opacity,
                fontFamily: theme.fonts.titleFamily,
                fontWeight: theme.fonts.titleWeight,
                fontSize: 52,
                color: theme.colors.text,
                textAlign: 'center',
                lineHeight: 1.2,
              }}
            >
              {line?.text}
            </div>
            {/* simple bar chart */}
            <div style={{ display: 'flex', gap: 12, alignItems: 'flex-end', height: 120 }}>
              {[0.4, 0.7, 0.5, 0.9, 0.6].map((v, i) => (
                <div
                  key={i}
                  style={{
                    width: 40,
                    height: `${v * 100}%`,
                    background: i === 2 ? accent.secondary : accent.primary,
                    borderRadius: 8,
                  }}
                />
              ))}
            </div>
            <div
              style={{
                fontFamily: theme.fonts.bodyFamily,
                fontWeight: theme.fonts.bodyWeight,
                fontSize: 28,
                color: theme.colors.muted,
                textAlign: 'center',
              }}
            >
              {episode.title}
            </div>
          </>
        )}
      </div>
    </div>
  );
};