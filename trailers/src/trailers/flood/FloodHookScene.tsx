import type React from 'react';
import {useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const FloodHookScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <GameplayClipShot
      name="Flood Raft Build"
      videoFile="takes/flood_build.mp4"
      sfxVolume={0.95}
      accentColor="#3EC8E8"
      premountFor={fps}
    />
  );
};
