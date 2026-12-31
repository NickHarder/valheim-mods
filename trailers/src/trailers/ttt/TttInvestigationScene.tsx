import type React from 'react';
import {useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const TttInvestigationScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <GameplayClipShot
      name="TTT Detective Hunt"
      videoFile="takes/ttt_detective.mp4"
      sfxVolume={0.95}
      accentColor="#4DA3FF"
      premountFor={fps}
    />
  );
};
