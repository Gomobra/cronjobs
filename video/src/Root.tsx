import React from 'react';
import { Composition, Audio, Sequence, staticFile } from 'remotion';
import { z } from 'zod';
import { ChatLayout } from './layouts/Chat';
import { DialogLayout } from './layouts/Dialog';
import { KartuFaktaLayout } from './layouts/KartuFakta';
import { HitungMundurLayout } from './layouts/HitungMundur';
import { Cinematic3DLayout } from './layouts/Cinematic3D';
import { Chat3DLayout } from './layouts/Chat3D';
import type { Episode, TimelineEntry } from './types';

const episodeSchema = z.object({
  id: z.string(),
  idea_id: z.string().optional(),
  title: z.string(),
  layout: z.enum(['chat', 'dialog', 'kartu-fakta', 'hitung-mundur', 'cinematic3d', 'chat3d']),
  accent: z.string(),
  background: z.number(),
  lines: z.array(z.object({ speaker: z.string(), text: z.string(), pose: z.string().optional() })),
  narration: z.string().optional(),
  sources: z.array(z.string()).optional(),
  fiction: z.boolean().optional(),
});

const propsSchema = z.object({
  episode: episodeSchema,
  timeline: z.array(z.object({
    index: z.number(),
    startSec: z.number(),
    endSec: z.number(),
    durationSec: z.number(),
    audioFile: z.string(),
  })),
  totalDurationSec: z.number(),
});

const defaultEpisode: Episode = {
  id: 'demo',
  idea_id: 'demo',
  title: 'Demo',
  layout: 'chat',
  accent: 'lamp',
  background: 0,
  lines: [{ speaker: 'A', text: 'Halo', pose: 'bicara' }],
  sources: [],
  fiction: false,
};

const LayoutRouter: React.FC<{ episode: Episode; timeline: TimelineEntry[]; totalDurationSec: number }> = (props) => {
  const { episode, timeline } = props;
  const audioNodes = timeline.map((tl) => {
    const startFrame = Math.round(tl.startSec * 30);
    const durFrames = Math.max(1, Math.round(tl.durationSec * 30));
    if (!tl.audioFile) return null;
    return (
      <Sequence key={tl.index} from={startFrame} durationInFrames={durFrames}>
        <Audio src={staticFile(tl.audioFile)} />
      </Sequence>
    );
  });
  const view = (() => {
    switch (episode.layout) {
      case 'chat':
        return <ChatLayout {...props} />;
      case 'dialog':
        return <DialogLayout {...props} />;
      case 'kartu-fakta':
        return <KartuFaktaLayout {...props} />;
      case 'hitung-mundur':
        return <HitungMundurLayout {...props} />;
      case 'cinematic3d':
        return <Cinematic3DLayout {...props} />;
      case 'chat3d':
        return <Chat3DLayout {...props} />;
      default:
        return <ChatLayout {...props} />;
    }
  })();
  return (
    <>
      {audioNodes}
      {view}
    </>
  );
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="Episode"
        component={LayoutRouter as any}
        durationInFrames={300}
        fps={30}
        width={1080}
        height={1920}
        schema={propsSchema}
        defaultProps={{
          episode: defaultEpisode,
          timeline: [{ index: 0, startSec: 0, endSec: 2, durationSec: 2, audioFile: '' }],
          totalDurationSec: 10,
        }}
        calculateMetadata={async ({ props }) => {
          const dur = (props as any).totalDurationSec || 10;
          return { durationInFrames: Math.max(30, Math.round(dur * 30)) };
        }}
      />
    </>
  );
};