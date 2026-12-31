import type React from 'react';
import {Audio} from '@remotion/media';
import {TransitionSeries, linearTiming} from '@remotion/transitions';
import {fade} from '@remotion/transitions/fade';
import {
  AbsoluteFill,
  interpolate,
  staticFile,
  useVideoConfig,
} from 'remotion';
import {SmashCutIntertitle} from '../../components/CinematicPrimitives';
import {TttClimaxScene} from './TttClimaxScene';
import {TttHookScene} from './TttHookScene';
import {TttInvestigationScene} from './TttInvestigationScene';
import {TttRolesScene} from './TttRolesScene';

export const TTT_TRAILER_DURATION = 630;

export const TttTrailer: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <AbsoluteFill style={{backgroundColor: '#04060A'}}>
      <TransitionSeries name="TTT Timeline">
        <TransitionSeries.Sequence
          name="TTT Hook — Courtyard Paranoia"
          durationInFrames={100}
          premountFor={fps}
        >
          <TttHookScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="Intertitle — Trust No Viking"
          durationInFrames={33}
          premountFor={fps}
        >
          <SmashCutIntertitle
            name="Trust No Viking"
            line="TRUST NO VIKING"
            accentColor="#E24B4B"
            premountFor={fps}
          />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="TTT Roles — Fenrir Eclipse"
          durationInFrames={154}
          premountFor={fps}
        >
          <TttRolesScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="Intertitle — Expose The Traitor"
          durationInFrames={33}
          premountFor={fps}
        >
          <SmashCutIntertitle
            name="Expose The Traitor"
            line="EXPOSE THE TRAITOR"
            accentColor="#4DA3FF"
            premountFor={fps}
          />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="TTT Investigation — Detective Hunt"
          durationInFrames={154}
          premountFor={fps}
        >
          <TttInvestigationScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Transition
          presentation={fade()}
          timing={linearTiming({durationInFrames: 8})}
        />

        <TransitionSeries.Sequence
          name="TTT Climax — Title Card"
          durationInFrames={164}
          premountFor={fps}
        >
          <TttClimaxScene />
        </TransitionSeries.Sequence>
      </TransitionSeries>

      <Audio
        name="Valheim Meadows Tension"
        src={staticFile('real-audio/music_meadows.wav')}
        from={0}
        durationInFrames={140}
        premountFor={fps}
        volume={(f) =>
          interpolate(f, [0, 12, 115, 140], [0, 0.48, 0.48, 0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })
        }
      />

      <Audio
        name="Valheim Combat Drop"
        src={staticFile('real-audio/music_combat.wav')}
        from={125}
        durationInFrames={505}
        premountFor={fps}
        volume={(f) =>
          interpolate(f, [0, 12, 460, 505], [0, 0.65, 0.65, 0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })
        }
      />
    </AbsoluteFill>
  );
};
