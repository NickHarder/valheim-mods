import type React from 'react';
import {useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const TttHookScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <GameplayClipShot
      name="TTT Courtyard Paranoia"
      videoFile="takes/ttt_paranoia.mp4"
      sfxVolume={0.95}
      accentColor="#E24B4B"
      premountFor={fps}
    />
  );
};
