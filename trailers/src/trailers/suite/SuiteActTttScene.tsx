import type React from 'react';
import {AbsoluteFill, Series, useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const SuiteActTttScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <AbsoluteFill style={{backgroundColor: '#05070B'}}>
      <Series>
        <Series.Sequence
          name="Trouble in Valheim — Paranoia"
          durationInFrames={85}
          premountFor={fps}
        >
          <GameplayClipShot
            name="TTT Paranoia Shot"
            videoFile="takes/ttt_paranoia.mp4"
            cornerTag="TROUBLE IN VALHEIM"
            accentColor="#E24B4B"
            premountFor={fps}
          />
        </Series.Sequence>
        <Series.Sequence
          name="Trouble in Valheim — Sabotage"
          durationInFrames={95}
          premountFor={fps}
        >
          <GameplayClipShot
            name="TTT Sabotage Shot"
            videoFile="takes/ttt_sabotage.mp4"
            cornerTag="TROUBLE IN VALHEIM"
            accentColor="#E24B4B"
            premountFor={fps}
          />
        </Series.Sequence>
      </Series>
    </AbsoluteFill>
  );
};
