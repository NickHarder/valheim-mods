import type React from 'react';
import {Audio} from '@remotion/media';
import {linearTiming, TransitionSeries} from '@remotion/transitions';
import {fade} from '@remotion/transitions/fade';
import {AbsoluteFill, interpolate, staticFile, useVideoConfig} from 'remotion';
import {SmashCutIntertitle} from '../../components/CinematicPrimitives';
import {SuiteActDeathrunScene} from './SuiteActDeathrunScene';
import {SuiteActFloodScene} from './SuiteActFloodScene';
import {SuiteActPropHuntScene} from './SuiteActPropHuntScene';
import {SuiteActTttScene} from './SuiteActTttScene';
import {SuiteColdOpenScene} from './SuiteColdOpenScene';
import {SuiteCrownFinaleScene} from './SuiteCrownFinaleScene';

export const PARTY_SUITE_DURATION_IN_FRAMES = 1140;

export const PartySuiteTrailer: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <AbsoluteFill style={{backgroundColor: '#04060A'}}>
      <Audio
        name="Valheim Meadows Cold Open"
        src={staticFile('real-audio/music_meadows.wav')}
        from={0}
        durationInFrames={195}
        premountFor={fps}
        volume={(f) =>
          interpolate(f, [0, 14, 165, 195], [0, 0.54, 0.54, 0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })
        }
      />
      <Audio
        name="Valheim Combat Montage"
        src={staticFile('real-audio/music_combat.wav')}
        from={180}
        durationInFrames={960}
        premountFor={fps}
        volume={(f) =>
          interpolate(f, [0, 14, 905, 960], [0, 0.62, 0.62, 0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })
        }
      />

      <TransitionSeries name="Party Suite Timeline">
        <TransitionSeries.Sequence
          name="Cold Open — Meadows Campfire"
          durationInFrames={150}
          premountFor={fps}
        >
          <SuiteColdOpenScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="Intertitle — Four Party Games"
          durationInFrames={36}
          premountFor={fps}
        >
          <SmashCutIntertitle
            name="Four Party Games Intertitle"
            line="FOUR PARTY GAMES. ONE WORLD."
            accentColor="#F5C542"
            premountFor={fps}
          />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="Act 01 — Prop Hunt"
          durationInFrames={180}
          premountFor={fps}
        >
          <SuiteActPropHuntScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Transition
          presentation={fade()}
          timing={linearTiming({durationInFrames: 6})}
        />

        <TransitionSeries.Sequence
          name="Act 02 — Trouble in Valheim"
          durationInFrames={180}
          premountFor={fps}
        >
          <SuiteActTttScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Transition
          presentation={fade()}
          timing={linearTiming({durationInFrames: 6})}
        />

        <TransitionSeries.Sequence
          name="Act 03 — Valheim Flood"
          durationInFrames={180}
          premountFor={fps}
        >
          <SuiteActFloodScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Transition
          presentation={fade()}
          timing={linearTiming({durationInFrames: 6})}
        />

        <TransitionSeries.Sequence
          name="Act 04 — Valheim Deathrun"
          durationInFrames={180}
          premountFor={fps}
        >
          <SuiteActDeathrunScene />
        </TransitionSeries.Sequence>

        <TransitionSeries.Transition
          presentation={fade()}
          timing={linearTiming({durationInFrames: 6})}
        />

        <TransitionSeries.Sequence
          name="Finale — Crown the Champion"
          durationInFrames={258}
          premountFor={fps}
        >
          <SuiteCrownFinaleScene />
        </TransitionSeries.Sequence>
      </TransitionSeries>
    </AbsoluteFill>
  );
};
