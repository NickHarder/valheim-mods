import type React from 'react';
import {Audio} from '@remotion/media';
import {linearTiming, TransitionSeries} from '@remotion/transitions';
import {fade} from '@remotion/transitions/fade';
import {
  AbsoluteFill,
  interpolate,
  staticFile,
  useVideoConfig,
} from 'remotion';
import {SmashCutIntertitle} from '../../components/CinematicPrimitives';
import {FloodBattleScene} from './FloodBattleScene';
import {FloodBuildScene} from './FloodBuildScene';
import {FloodClimaxScene} from './FloodClimaxScene';
import {FloodHookScene} from './FloodHookScene';

export const FloodTrailer: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <AbsoluteFill style={{backgroundColor: '#04060A'}}>
      <TransitionSeries name="Flood Timeline">
        <TransitionSeries.Sequence
          name="Scene 1: Raft Build"
          durationInFrames={102}
          premountFor={fps}
        >
          <FloodHookScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="Intertitle 1: Build Before It Boils"
          durationInFrames={33}
          premountFor={fps}
        >
          <SmashCutIntertitle
            name="Build Before It Boils"
            line="BUILD BEFORE IT BOILS"
            accentColor="#3EC8E8"
            premountFor={fps}
          />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="Scene 2: Rising Waters"
          durationInFrames={130}
          premountFor={fps}
        >
          <FloodBuildScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="Intertitle 2: Sink Every Rival"
          durationInFrames={30}
          premountFor={fps}
        >
          <SmashCutIntertitle
            name="Sink Every Rival"
            line="SINK EVERY RIVAL"
            accentColor="#F5A623"
            premountFor={fps}
          />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="Scene 3: Drakkar Storm"
          durationInFrames={115}
          premountFor={fps}
        >
          <FloodBattleScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Transition
          presentation={fade()}
          timing={linearTiming({durationInFrames: 8})}
        />

        <TransitionSeries.Sequence
          name="Scene 4: Flood Climax"
          durationInFrames={138}
          premountFor={fps}
        >
          <FloodClimaxScene />
        </TransitionSeries.Sequence>
      </TransitionSeries>

      <Audio
        name="Valheim Sailing Score"
        src={staticFile('real-audio/music_sailing.wav')}
        from={0}
        durationInFrames={280}
        premountFor={fps}
        volume={(f) =>
          interpolate(f, [0, 14, 245, 280], [0, 0.56, 0.56, 0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })
        }
      />

      <Audio
        name="Valheim Combat Score"
        src={staticFile('real-audio/music_combat.wav')}
        from={255}
        durationInFrames={285}
        premountFor={fps}
        volume={(f) =>
          interpolate(f, [0, 16, 240, 285], [0, 0.62, 0.62, 0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })
        }
      />
    </AbsoluteFill>
  );
};
