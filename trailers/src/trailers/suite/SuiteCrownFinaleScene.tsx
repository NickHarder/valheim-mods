import type React from 'react';
import {AbsoluteFill, Series, useVideoConfig} from 'remotion';
import {
  GameplayClipShot,
  TrailerClimaxCard,
} from '../../components/CinematicPrimitives';

export const SuiteCrownFinaleScene: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <AbsoluteFill style={{backgroundColor: '#05070B'}}>
      <Series>
        <Series.Sequence
          name="Suite Finale — Crown Podium"
          durationInFrames={120}
          premountFor={fps}
        >
          <GameplayClipShot
            name="Suite Podium Shot"
            videoFile="takes/suite_podium.mp4"
            cornerTag="CROWN THE CHAMPION"
            accentColor="#F5C542"
            premountFor={fps}
          />
        </Series.Sequence>
        <Series.Sequence
          name="Suite Finale — Climax Card"
          durationInFrames={138}
          premountFor={fps}
        >
          <TrailerClimaxCard
            name="Party Suite Climax"
            videoFile="takes/suite_campfire.mp4"
            crestFile="crests/suite.png"
            title="VALHEIM PARTY SUITE"
            tagline="Four party games. AI bots. One-click bundle."
            accentColor="#F5C542"
            pillOne="4 PARTY MODS"
            pillTwo="PARTY HUB [F2]"
            pillThree="VALHEIM 1.0"
            footerNote="1-CLICK ALL-IN-ONE BUNDLE & R2MODMAN PROFILE"
            premountFor={fps}
          />
        </Series.Sequence>
      </Series>
    </AbsoluteFill>
  );
};
