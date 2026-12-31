import type React from 'react';
import {useVideoConfig} from 'remotion';
import {TrailerClimaxCard} from '../../components/CinematicPrimitives';

export const DeathrunClimaxScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <TrailerClimaxCard
      name="Deathrun Climax"
      videoFile="takes/dr_spleef.mp4"
      crestFile="crests/deathrun.png"
      title="VALHEIM DEATHRUN"
      tagline="Run the gauntlet. Outlast every trap."
      accentColor="#FF6B35"
      pillOne="VALHEIM 1.0"
      pillTwo="13 COURSES"
      pillThree="SPLEEF + TRAPS"
      footerNote="PART OF THE VALHEIM PARTY SUITE"
      premountFor={fps}
    />
  );
};
