import type React from 'react';
import {useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const DeathrunHookScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <GameplayClipShot
      name="Deathrun Sky Islands"
      videoFile="takes/dr_potato_siege.mp4"
      sfxVolume={0.95}
      accentColor="#FF6B35"
      premountFor={fps}
    />
  );
};
