import { theme } from './theme';
import type { TimelineEntry } from './types';

export const currentLineIndex = (timeline: TimelineEntry[], frame: number): number => {
  const sec = frame / theme.size.fps;
  for (let i = timeline.length - 1; i >= 0; i--) {
    if (sec >= timeline[i].startSec) return i;
  }
  return -1;
};

export const secToFrame = (sec: number) => Math.round(sec * theme.size.fps);