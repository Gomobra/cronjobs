import React from 'react';
import { useCurrentFrame } from 'remotion';
import { theme } from '../theme';
import { Background } from '../backgrounds/Background';
import { Avatar } from '../characters/Avatar';
import type { EpisodeProps } from '../types';
import { currentLineIndex } from '../utils';

export const ChatLayout: React.FC<EpisodeProps> = ({ episode, timeline }) => {
  const frame = useCurrentFrame();
  const accent = (theme.accents as any)[episode.accent] || theme.accents.lamp;
  const active = currentLineIndex(timeline, frame);
  const showHook = frame < theme.anim.hookFrames;
  const hookText = episode.lines[0]?.text || episode.title;
  // show up to last 4 bubbles
  const visibleLines = timeline.filter((_, i) => i <= active && i >= Math.max(0, active - 3));
  return (
    <div style={{ position: 'absolute', inset: 0, background: theme.colors.bg }}>
      <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: '55%' }}>
        <Background setIndex={episode.background} frame={frame} />
        <div style={{ position: 'absolute', bottom: 40, left: theme.safeArea.left }}>
          <Avatar pose={(episode.lines[active]?.pose as any) || 'idle'} accent={accent.primary} />
        </div>
        {showHook && <HookOverlay text={hookText} accent={episode.accent} />}
      </div>
      <div
        style={{
          position: 'absolute',
          bottom: 0,
          left: 0,
          right: 0,
          height: '45%',
          background: theme.colors.panel,
          borderTop: `4px solid ${accent.primary}`,
          padding: theme.spacing.md,
          display: 'flex',
          flexDirection: 'column',
          gap: theme.spacing.sm,
          overflow: 'hidden',
        }}
      >
        <div style={{ fontFamily: theme.fonts.titleFamily, fontWeight: theme.fonts.titleWeight, fontSize: 36, color: accent.primary }}>
          {episode.title}
        </div>
        {visibleLines.map((tl) => {
          const line = episode.lines[tl.index];
          const isActive = tl.index === active;
          return (
            <div
              key={tl.index}
              style={{
                alignSelf: line.speaker === 'A' ? 'flex-start' : 'flex-end',
                maxWidth: '85%',
                background: line.speaker === 'A' ? theme.colors.bubbleA : theme.colors.bubbleB,
                color: theme.colors.text,
                fontFamily: theme.fonts.bodyFamily,
                fontWeight: theme.fonts.bodyWeight,
                fontSize: 30,
                padding: `${theme.spacing.sm}px ${theme.spacing.md}px`,
                borderRadius: theme.chat.bubbleRadius,
                opacity: isActive ? 1 : 0.7,
                border: isActive ? `2px solid ${accent.primary}` : '2px solid transparent',
              }}
            >
              <span style={{ color: accent.primary, fontWeight: theme.fonts.titleWeight, marginRight: 8 }}>{line.speaker}</span>
              {line.text}
            </div>
          );
        })}
      </div>
    </div>
  );
};

// local hook overlay import avoided circular: inline
const HookOverlay: React.FC<{ text: string; accent: string }> = ({ text, accent }) => {
  const frame = useCurrentFrame();
  const a = (theme.accents as any)[accent] || theme.accents.lamp;
  const opacity = frame < theme.anim.hookFrames ? 1 : 0;
  return (
    <div
      style={{
        position: 'absolute',
        top: theme.safeArea.top,
        left: theme.safeArea.left,
        right: theme.safeArea.right,
        textAlign: 'center',
        opacity,
        fontFamily: theme.fonts.titleFamily,
        fontWeight: theme.fonts.titleWeight,
        fontSize: 64,
        color: theme.colors.text,
        textShadow: `0 4px 24px ${a.primary}`,
      }}
    >
      {text}
    </div>
  );
};