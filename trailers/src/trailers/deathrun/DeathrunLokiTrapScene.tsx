import type React from 'react';
import {useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const DeathrunLokiTrapScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <GameplayClipShot
      name="Deathrun Ashlands Charge"
      videoFile="takes/dr_crushers.mp4"
      sfxVolume={0.95}
      accentColor="#FF6B35"
      premountFor={fps}
    />
  );
};
