import type React from 'react';
import {AbsoluteFill, Series, useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const SuiteActPropHuntScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <AbsoluteFill style={{backgroundColor: '#05070B'}}>
      <Series>
        <Series.Sequence
          name="Prop Hunt — Morph"
          durationInFrames={85}
          premountFor={fps}
        >
          <GameplayClipShot
            name="Prop Hunt Morph Shot"
            videoFile="takes/ph_morph.mp4"
            cornerTag="PROP HUNT"
            accentColor="#E5A93C"
            premountFor={fps}
          />
        </Series.Sequence>
        <Series.Sequence
          name="Prop Hunt — Escape"
          durationInFrames={95}
          premountFor={fps}
        >
          <GameplayClipShot
            name="Prop Hunt Escape Shot"
            videoFile="takes/ph_escape.mp4"
            cornerTag="PROP HUNT"
            accentColor="#E5A93C"
            premountFor={fps}
          />
        </Series.Sequence>
      </Series>
    </AbsoluteFill>
  );
};
