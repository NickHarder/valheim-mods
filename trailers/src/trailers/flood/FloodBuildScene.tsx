import type React from 'react';
import {useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const FloodBuildScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <GameplayClipShot
      name="Flood Rising Waters"
      videoFile="takes/flood_boil_sink.mp4"
      sfxVolume={0.95}
      accentColor="#3EC8E8"
      premountFor={fps}
    />
  );
};
