import type React from 'react';
import {AbsoluteFill, Series, useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const SuiteActDeathrunScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <AbsoluteFill style={{backgroundColor: '#05070B'}}>
      <Series>
        <Series.Sequence
          name="Valheim Deathrun — Potato Siege"
          durationInFrames={85}
          premountFor={fps}
        >
          <GameplayClipShot
            name="Deathrun Potato Siege Shot"
            videoFile="takes/dr_potato_siege.mp4"
            cornerTag="VALHEIM DEATHRUN"
            accentColor="#FF6B35"
            premountFor={fps}
          />
        </Series.Sequence>
        <Series.Sequence
          name="Valheim Deathrun — Spleef"
          durationInFrames={95}
          premountFor={fps}
        >
          <GameplayClipShot
            name="Deathrun Spleef Shot"
            videoFile="takes/dr_spleef.mp4"
            cornerTag="VALHEIM DEATHRUN"
            accentColor="#FF6B35"
            premountFor={fps}
          />
        </Series.Sequence>
      </Series>
    </AbsoluteFill>
  );
};
