import React from 'react';
import { useCurrentFrame } from 'remotion';
import { ThreeCanvas } from '@remotion/three';
import { theme } from '../theme';
import { Environment3D } from '../three/Environment3D';
import { Character3D } from '../three/Character3D';
import { CameraRig } from '../three/CameraRig';
import { buildShots, currentShot } from '../shots';
import type { EpisodeProps } from '../types';
import { currentLineIndex } from '../utils';

export const Chat3DLayout: React.FC<EpisodeProps> = ({ episode, timeline }) => {
  const frame = useCurrentFrame();
  const fps = theme.size.fps;
  const accent = (theme.accents as any)[episode.accent] || theme.accents.lamp;
  const accentColor = accent.primary;
  const shots = buildShots(timeline);
  const shot = currentShot(shots, frame, fps);
  const active = currentLineIndex(timeline, frame);
  const line = active >= 0 ? episode.lines[active] : null;
  const showHook = frame < theme.anim.hookFrames;
  const pose = (line?.pose as any) || 'idle';

  const visibleLines = timeline.filter((_, i) => i <= active && i >= Math.max(0, active - 3));

  return (
    <div style={{ position: 'absolute', inset: 0, background: theme.colors.bg }}>
      <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: '55%' }}>
        <ThreeCanvas width={theme.size.width} height={Math.round(theme.size.height * 0.55)} style={{ position: 'absolute', inset: 0 }}>
          <CameraRig shot={shot} />
          <Environment3D setIndex={episode.background} />
          <Character3D pose={pose} accent={accentColor} x={0} y={0} z={0} scale={0.8} />
        </ThreeCanvas>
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
              fontSize: 64,
              color: theme.colors.text,
              textShadow: `0 4px 24px ${accentColor}`,
            }}
          >
            {episode.lines[0]?.text || episode.title}
          </div>
        )}
      </div>
      <div
        style={{
          position: 'absolute',
          bottom: 0,
          left: 0,
          right: 0,
          height: '45%',
          background: theme.colors.panel,
          borderTop: `4px solid ${accentColor}`,
          padding: theme.spacing.md,
          display: 'flex',
          flexDirection: 'column',
          gap: theme.spacing.sm,
          overflow: 'hidden',
        }}
      >
        <div style={{ fontFamily: theme.fonts.titleFamily, fontWeight: theme.fonts.titleWeight, fontSize: 36, color: accentColor }}>
          {episode.title}
        </div>
        {visibleLines.map((tl) => {
          const l = episode.lines[tl.index];
          const isActive = tl.index === active;
          return (
            <div
              key={tl.index}
              style={{
                alignSelf: l.speaker === 'A' ? 'flex-start' : 'flex-end',
                maxWidth: '85%',
                background: l.speaker === 'A' ? theme.colors.bubbleA : theme.colors.bubbleB,
                color: theme.colors.text,
                fontFamily: theme.fonts.bodyFamily,
                fontWeight: theme.fonts.bodyWeight,
                fontSize: 30,
                padding: `${theme.spacing.sm}px ${theme.spacing.md}px`,
                borderRadius: theme.chat.bubbleRadius,
                opacity: isActive ? 1 : 0.7,
                border: isActive ? `2px solid ${accentColor}` : '2px solid transparent',
              }}
            >
              <span style={{ color: accentColor, fontWeight: theme.fonts.titleWeight, marginRight: 8 }}>{l.speaker}</span>
              {l.text}
            </div>
          );
        })}
      </div>
    </div>
  );
};
EOF
echo done