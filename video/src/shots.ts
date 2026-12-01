import { theme } from './theme';
import type { TimelineEntry } from './types';

export type Shot = {
  index: number;
  lineIndex: number;
  type: string;
  cameraMove: string;
  startSec: number;
  durationSec: number;
};

export function buildShots(timeline: TimelineEntry[]): Shot[] {
  const shots: Shot[] = [];
  const types = theme.shots.types;
  const moves = theme.shots.cameraMoves;
  const maxDur = theme.shots.maxShotDuration;
  let prevType: string | null = null;
  let ti = 0;
  timeline.forEach((tl) => {
    const n = Math.max(1, Math.ceil(tl.durationSec / maxDur));
    const part = tl.durationSec / n;
    for (let s = 0; s < n; s++) {
      let type = types[ti % types.length];
      if (type === prevType) {
        ti++;
        type = types[ti % types.length];
      }
      ti++;
      shots.push({
        index: shots.length,
        lineIndex: tl.index,
        type,
        cameraMove: moves[shots.length % moves.length],
        startSec: tl.startSec + s * part,
        durationSec: part,
      });
      prevType = type;
    }
  });
  return shots;
}

export function currentShot(shots: Shot[], frame: number, fps: number): Shot | null {
  const sec = frame / fps;
  for (let i = shots.length - 1; i >= 0; i--) {
    if (sec >= shots[i].startSec) return shots[i];
  }
  return shots[0] || null;
}
EOF
echo done