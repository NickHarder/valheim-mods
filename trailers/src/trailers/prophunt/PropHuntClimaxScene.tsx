import type React from 'react';
import {
  Interactive,
  useVideoConfig,
  type InteractivitySchema,
} from 'remotion';
import {TrailerClimaxCard} from '../../components/CinematicPrimitives';

type PropHuntClimaxSceneProps = {
  readonly title?: string;
  readonly tagline?: string;
  readonly accentColor?: string;
  readonly pillOne?: string;
  readonly pillTwo?: string;
  readonly pillThree?: string;
  readonly footerNote?: string;
  readonly style?: React.CSSProperties;
};

const PropHuntClimaxSceneInner: React.FC<PropHuntClimaxSceneProps> = ({
  title = 'VALHEIM PROP HUNT',
  tagline = 'Hide, morph, or blend into the crowd.',
  accentColor = '#E5A93C',
  pillOne = 'VALHEIM 1.0',
  pillTwo = 'FRIENDS + BOTS',
  pillThree = '9 SKY ARENAS',
  footerNote = 'PART OF THE VALHEIM PARTY SUITE',
  style,
}) => {
  const {fps} = useVideoConfig();

  return (
    <Interactive.Div
      name="Prop Hunt Climax Scene"
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        overflow: 'hidden',
        ...style,
      }}
    >
      <TrailerClimaxCard
        name="Prop Hunt Climax"
        videoFile="takes/ph_escape.mp4"
        crestFile="crests/prophunt.png"
        title={title}
        tagline={tagline}
        accentColor={accentColor}
        pillOne={pillOne}
        pillTwo={pillTwo}
        pillThree={pillThree}
        footerNote={footerNote}
        premountFor={fps}
      />
    </Interactive.Div>
  );
};

const propHuntClimaxSchema = {
  title: {
    type: 'text-content',
    default: 'VALHEIM PROP HUNT',
    description: 'Trailer title',
  },
  tagline: {
    type: 'text-content',
    default: 'Hide, morph, or blend into the crowd.',
    description: 'Closing tagline',
  },
  accentColor: {
    type: 'color',
    default: '#E5A93C',
    description: 'Amber accent color',
  },
  pillOne: {
    type: 'text-content',
    default: 'VALHEIM 1.0',
    description: 'Feature pill 1',
  },
  pillTwo: {
    type: 'text-content',
    default: 'FRIENDS + BOTS',
    description: 'Feature pill 2',
  },
  pillThree: {
    type: 'text-content',
    default: '9 SKY ARENAS',
    description: 'Feature pill 3',
  },
  footerNote: {
    type: 'text-content',
    default: 'PART OF THE VALHEIM PARTY SUITE',
    description: 'Footer line',
  },
} as const satisfies InteractivitySchema;

export const PropHuntClimaxScene = Interactive.withSchema({
  Component: PropHuntClimaxSceneInner,
  componentName: '<PropHuntClimaxScene>',
  schema: propHuntClimaxSchema,
  wrapInSequence: true,
});
