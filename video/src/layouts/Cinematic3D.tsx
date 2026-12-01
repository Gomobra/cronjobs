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

export const Cinematic3DLayout: React.FC<EpisodeProps> = ({ episode, timeline }) => {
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

  return (
    <div style={{ position: 'absolute', inset: 0, background: theme.colors.bg }}>
      <ThreeCanvas width={theme.size.width} height={theme.size.height} style={{ position: 'absolute', inset: 0 }}>
        <CameraRig shot={shot} />
        <Environment3D setIndex={episode.background} />
        <Character3D pose={pose} accent={accentColor} x={0} y={0} z={0} />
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
            fontSize: 72,
            color: theme.colors.text,
            textShadow: `0 4px 24px ${accentColor}`,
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
            border: `3px solid ${accentColor}`,
          }}
        >
          <div style={{ fontFamily: theme.fonts.titleFamily, fontWeight: theme.fonts.titleWeight, fontSize: 34, color: accentColor, marginBottom: theme.spacing.sm }}>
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
EOF
echo done