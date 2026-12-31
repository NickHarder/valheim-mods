import type React from 'react';
import {useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const TttRolesScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <GameplayClipShot
      name="TTT Fenrir Eclipse"
      videoFile="takes/ttt_sabotage.mp4"
      sfxVolume={0.95}
      accentColor="#E24B4B"
      premountFor={fps}
    />
  );
};
