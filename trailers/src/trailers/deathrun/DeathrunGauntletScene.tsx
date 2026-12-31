import type React from 'react';
import {useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const DeathrunGauntletScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <GameplayClipShot
      name="Deathrun Runic Spleef"
      videoFile="takes/dr_spleef.mp4"
      sfxVolume={0.95}
      accentColor="#FF6B35"
      premountFor={fps}
    />
  );
};
