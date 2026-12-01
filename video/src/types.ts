export type Line = {
  speaker: string;
  text: string;
  pose?: string;
};

export type Episode = {
  id: string;
  idea_id: string;
  title: string;
  layout: 'chat' | 'dialog' | 'kartu-fakta' | 'hitung-mundur' | 'cinematic3d' | 'chat3d';
  accent: string;
  background: number;
  lines: Line[];
  narration?: string;
  sources?: string[];
  fiction?: boolean;
};

export type TimelineEntry = {
  index: number;
  startSec: number;
  endSec: number;
  durationSec: number;
  audioFile: string;
};

export type EpisodeProps = {
  episode: Episode;
  timeline: TimelineEntry[];
  totalDurationSec: number;
};