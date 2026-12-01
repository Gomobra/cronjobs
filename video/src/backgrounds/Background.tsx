import React from 'react';
import { theme } from '../theme';

export const Background: React.FC<{ setIndex: number; frame: number }> = ({ setIndex, frame }) => {
  const set = theme.backgrounds[Math.max(0, Math.min(theme.backgrounds.length - 1, setIndex))] || theme.backgrounds[0];
  const sky = set.sky;
  const t = frame / theme.size.fps;
  return (
    <div style={{ position: 'absolute', inset: 0, overflow: 'hidden' }}>
      {/* sky gradient */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: `linear-gradient(180deg, ${sky[0]} 0%, ${sky[1]} 60%, ${theme.colors.bg} 100%)`,
        }}
      />
      {/* stars */}
      {set.stars > 0 && (
        <div style={{ position: 'absolute', inset: 0 }}>
          {Array.from({ length: set.stars }).map((_, i) => {
            const x = (i * 37 + 13) % 100;
            const y = (i * 71 + 7) % 60;
            const tw = 0.5 + 0.5 * Math.sin(t * 2 + i);
            return (
              <div
                key={i}
                style={{
                  position: 'absolute',
                  left: `${x}%`,
                  top: `${y}%`,
                  width: 4,
                  height: 4,
                  borderRadius: 2,
                  background: theme.colors.text,
                  opacity: 0.3 + 0.7 * tw,
                }}
              />
            );
          })}
        </div>
      )}
      {/* parallax layers */}
      {set.layers.map((layer, li) => {
        const offset = (t * 40 * layer.speed) % 200;
        return (
          <div
            key={li}
            style={{
              position: 'absolute',
              left: 0,
              right: 0,
              bottom: 0,
              height: `${layer.height * 100}%`,
              background: layer.color,
              transform: `translateX(${-offset}px)`,
              opacity: 0.85,
            }}
          >
            {/* simple hill silhouette */}
            <svg width="100%" height="100%" preserveAspectRatio="none" viewBox="0 0 1080 400">
              <path d="M0,200 Q270,80 540,180 T1080,160 L1080,400 L0,400 Z" fill={layer.color} />
            </svg>
          </div>
        );
      })}
      {/* vignette */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: 'radial-gradient(ellipse at center, transparent 50%, rgba(0,0,0,0.55) 100%)',
          pointerEvents: 'none',
        }}
      />
    </div>
  );
};