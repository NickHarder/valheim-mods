import type React from 'react';
import {useVideoConfig} from 'remotion';
import {TrailerClimaxCard} from '../../components/CinematicPrimitives';

export const FloodClimaxScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <TrailerClimaxCard
      name="Flood Climax"
      videoFile="takes/flood_boil_sink.mp4"
      crestFile="crests/flood.png"
      title="VALHEIM FLOOD"
      tagline="Build your raft. Survive the rising sea."
      accentColor="#3EC8E8"
      pillOne="VALHEIM 1.0"
      pillTwo="RAFT + DRAKKAR"
      pillThree="6 SKY BASINS"
      footerNote="PART OF THE VALHEIM PARTY SUITE"
      premountFor={fps}
    />
  );
};
