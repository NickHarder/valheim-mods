import type React from 'react';
import {Audio} from '@remotion/media';
import {TransitionSeries, linearTiming} from '@remotion/transitions';
import {fade} from '@remotion/transitions/fade';
import {AbsoluteFill, interpolate, staticFile, useVideoConfig} from 'remotion';
import {
  GameplayClipShot,
  SmashCutIntertitle,
} from '../../components/CinematicPrimitives';
import {DeathrunClimaxScene} from './DeathrunClimaxScene';
import {DeathrunGauntletScene} from './DeathrunGauntletScene';
import {DeathrunHookScene} from './DeathrunHookScene';
import {DeathrunLokiTrapScene} from './DeathrunLokiTrapScene';

export const DEATHRUN_TRAILER_DURATION = 660;

export const DeathrunTrailer: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <AbsoluteFill style={{backgroundColor: '#04060A'}}>
      <Audio
        name="Valheim Combat Score"
        src={staticFile('real-audio/music_combat.wav')}
        from={0}
        durationInFrames={660}
        premountFor={fps}
        volume={(f) =>
          interpolate(f, [0, 14, 610, 660], [0, 0.64, 0.64, 0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })
        }
      />

      <TransitionSeries name="Deathrun Timeline">
        <TransitionSeries.Sequence
          name="Deathrun Hook — Sky Islands"
          durationInFrames={135}
          premountFor={fps}
        >
          <DeathrunHookScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="Intertitle — One Pulls Every Trap"
          durationInFrames={33}
          premountFor={fps}
        >
          <SmashCutIntertitle
            name="One Pulls Every Trap"
            line="ONE PULLS EVERY TRAP"
            accentColor="#FF6B35"
            premountFor={fps}
          />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="Deathrun Gauntlet — Runic Spleef"
          durationInFrames={155}
          premountFor={fps}
        >
          <DeathrunGauntletScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Transition
          presentation={fade()}
          timing={linearTiming({durationInFrames: 6})}
        />

        <TransitionSeries.Sequence
          name="Deathrun Traps — Ashlands Charge"
          durationInFrames={132}
          premountFor={fps}
        >
          <DeathrunLokiTrapScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Transition
          presentation={fade()}
          timing={linearTiming({durationInFrames: 6})}
        />

        <TransitionSeries.Sequence
          name="Deathrun Lever Drop"
          durationInFrames={85}
          premountFor={fps}
        >
          <GameplayClipShot
            name="Deathrun Lever Drop"
            videoFile="takes/dr_lever_drop.mp4"
            sfxVolume={0.95}
            accentColor="#FF6B35"
            premountFor={fps}
          />
        </TransitionSeries.Sequence>

        <TransitionSeries.Transition
          presentation={fade()}
          timing={linearTiming({durationInFrames: 8})}
        />

        <TransitionSeries.Sequence
          name="Deathrun Climax Title Card"
          durationInFrames={140}
          premountFor={fps}
        >
          <DeathrunClimaxScene />
        </TransitionSeries.Sequence>
      </TransitionSeries>
    </AbsoluteFill>
  );
};
