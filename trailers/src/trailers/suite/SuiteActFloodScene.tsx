import type React from 'react';
import {AbsoluteFill, Series, useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const SuiteActFloodScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <AbsoluteFill style={{backgroundColor: '#05070B'}}>
      <Series>
        <Series.Sequence
          name="Valheim Flood — Build"
          durationInFrames={85}
          premountFor={fps}
        >
          <GameplayClipShot
            name="Flood Build Shot"
            videoFile="takes/flood_build.mp4"
            cornerTag="VALHEIM FLOOD"
            accentColor="#3EC8E8"
            premountFor={fps}
          />
        </Series.Sequence>
        <Series.Sequence
          name="Valheim Flood — Boil & Sink"
          durationInFrames={95}
          premountFor={fps}
        >
          <GameplayClipShot
            name="Flood Boil Sink Shot"
            videoFile="takes/flood_boil_sink.mp4"
            cornerTag="VALHEIM FLOOD"
            accentColor="#3EC8E8"
            premountFor={fps}
          />
        </Series.Sequence>
      </Series>
    </AbsoluteFill>
  );
};
