import type React from 'react';
import {AbsoluteFill, useVideoConfig} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

export const SuiteColdOpenScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <AbsoluteFill style={{backgroundColor: '#05070B'}}>
      <GameplayClipShot
        name="Meadows Campfire"
        videoFile="takes/suite_campfire.mp4"
        sfxVolume={0.95}
        accentColor="#F5C542"
        premountFor={fps}
      />
    </AbsoluteFill>
  );
};
