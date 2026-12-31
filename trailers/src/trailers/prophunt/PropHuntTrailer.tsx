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
import {
  GameplayClipShot,
  SmashCutIntertitle,
} from '../../components/CinematicPrimitives';
import {PropHuntClimaxScene} from './PropHuntClimaxScene';
import {PropHuntDisguiseScene} from './PropHuntDisguiseScene';
import {PropHuntEscapeScene} from './PropHuntEscapeScene';
import {PropHuntHookScene} from './PropHuntHookScene';

// Exact timeline math:
// 124 + 152 + 34 + 166 + 130 + 134 = 740 frames
// minus transitions (6 + 6 + 8 = 20 frames) = 720 frames (24.0s @ 30fps)
export const PropHuntTrailer: React.FC = () => {
  const {fps} = useVideoConfig();

  return (
    <AbsoluteFill style={{backgroundColor: '#05070B'}}>
      <TransitionSeries name="Prop Hunt Timeline">
        <TransitionSeries.Sequence
          name="Scene 1 — Prop Hunt Morph"
          durationInFrames={124}
          premountFor={fps}
        >
          <PropHuntHookScene name="Prop Hunt Hook" premountFor={fps} />
        </TransitionSeries.Sequence>

        <TransitionSeries.Transition
          presentation={fade()}
          timing={linearTiming({durationInFrames: 6})}
        />

        <TransitionSeries.Sequence
          name="Scene 2 — Prop Hunt Close Call"
          durationInFrames={152}
          premountFor={fps}
        >
          <PropHuntDisguiseScene name="Prop Hunt Disguise" premountFor={fps} />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="Intertitle — Hide As Anything"
          durationInFrames={34}
          premountFor={fps}
        >
          <SmashCutIntertitle
            name="Hide As Anything Intertitle"
            line="HIDE AS ANYTHING"
            accentColor="#E5A93C"
            premountFor={fps}
          />
        </TransitionSeries.Sequence>

        <TransitionSeries.Sequence
          name="Scene 3 — Prop Hunt Escape"
          durationInFrames={166}
          premountFor={fps}
        >
          <PropHuntEscapeScene name="Prop Hunt Escape" premountFor={fps} />
        </TransitionSeries.Sequence>

        <TransitionSeries.Transition
          presentation={fade()}
          timing={linearTiming({durationInFrames: 6})}
        />

        <TransitionSeries.Sequence
          name="Scene 4 — Prop Hunt Crowd"
          durationInFrames={130}
          premountFor={fps}
        >
          <GameplayClipShot
            name="Prop Hunt Crowd"
            videoFile="takes/ph_crowd.mp4"
            sfxVolume={0.95}
            accentColor="#E5A93C"
            premountFor={fps}
          />
        </TransitionSeries.Sequence>

        <TransitionSeries.Transition
          presentation={fade()}
          timing={linearTiming({durationInFrames: 8})}
        />

        <TransitionSeries.Sequence
          name="Scene 5 — Prop Hunt Climax"
          durationInFrames={134}
          premountFor={fps}
        >
          <PropHuntClimaxScene name="Prop Hunt Climax" premountFor={fps} />
        </TransitionSeries.Sequence>
      </TransitionSeries>

      <Audio
        name="Valheim Meadows Score"
        src={staticFile('real-audio/music_meadows.wav')}
        from={0}
        durationInFrames={305}
        premountFor={fps}
        volume={(f) =>
          interpolate(f, [0, 18, 270, 305], [0, 0.52, 0.52, 0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })
        }
      />

      <Audio
        name="Valheim Combat Score"
        src={staticFile('real-audio/music_combat.wav')}
        from={270}
        durationInFrames={450}
        premountFor={fps}
        volume={(f) =>
          interpolate(f, [0, 14, 405, 450], [0, 0.62, 0.62, 0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })
        }
      />
    </AbsoluteFill>
  );
};
