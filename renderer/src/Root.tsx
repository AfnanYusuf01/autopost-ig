import React from 'react';
import { Composition } from 'remotion';
import { MultiStyleReels } from './MultiStyleReels';
import { ReelCover } from './ReelCover';
import jobRaw from './data/render_job.json';
import type { RenderJob } from './types';

const job = jobRaw as RenderJob;

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="MultiStyleReels"
        component={MultiStyleReels}
        durationInFrames={job.totalFrames}
        fps={job.fps}
        width={1080}
        height={1920}
      />
      <Composition
        id="ReelCover"
        component={ReelCover}
        durationInFrames={1}
        fps={30}
        width={1080}
        height={1920}
      />
    </>
  );
};
