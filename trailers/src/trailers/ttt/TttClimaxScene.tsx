import type React from 'react';
import {useVideoConfig} from 'remotion';
import {TrailerClimaxCard} from '../../components/CinematicPrimitives';

export const TttClimaxScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <TrailerClimaxCard
      name="TTT Climax"
      videoFile="takes/ttt_sabotage.mp4"
      crestFile="crests/ttt.png"
      title="VALHEIM TTT"
      tagline="Social deduction and sabotage for Valheim."
      accentColor="#E24B4B"
      pillOne="VALHEIM 1.0"
      pillTwo="FRIENDS + BOTS"
      pillThree="8 SKY ARENAS"
      footerNote="PART OF THE VALHEIM PARTY SUITE"
      premountFor={fps}
    />
  );
};
