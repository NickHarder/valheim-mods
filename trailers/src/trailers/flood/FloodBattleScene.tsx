import type React from 'react';
import {useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const FloodBattleScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <GameplayClipShot
      name="Flood Drakkar Storm"
      videoFile="takes/flood_drakkar.mp4"
      sfxVolume={0.95}
      accentColor="#3EC8E8"
      premountFor={fps}
    />
  );
};
