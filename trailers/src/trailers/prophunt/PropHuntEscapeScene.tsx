import type React from 'react';
import {
  Interactive,
  useVideoConfig,
  type InteractivitySchema,
} from 'remotion';
import {GameplayClipShot} from '../../components/CinematicPrimitives';

type PropHuntEscapeSceneProps = {
  readonly sfxVolume?: number;
  readonly accentColor?: string;
  readonly style?: React.CSSProperties;
};

const PropHuntEscapeSceneInner: React.FC<PropHuntEscapeSceneProps> = ({
  sfxVolume = 0.95,
  accentColor = '#E5A93C',
  style,
}) => {
  const {fps} = useVideoConfig();

  return (
    <Interactive.Div
      name="Prop Hunt Escape Scene"
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        overflow: 'hidden',
        ...style,
      }}
    >
      <GameplayClipShot
        name="Prop Hunt Escape"
        videoFile="takes/ph_escape.mp4"
        sfxVolume={sfxVolume}
        accentColor={accentColor}
        premountFor={fps}
      />
    </Interactive.Div>
  );
};

const propHuntEscapeSchema = {
  sfxVolume: {
    type: 'number',
    default: 0.95,
    min: 0,
    max: 1.5,
    step: 0.05,
    hiddenFromList: false,
    description: 'Gameplay SFX volume',
  },
  accentColor: {
    type: 'color',
    default: '#E5A93C',
    description: 'Amber accent color',
  },
} as const satisfies InteractivitySchema;

export const PropHuntEscapeScene = Interactive.withSchema({
  Component: PropHuntEscapeSceneInner,
  componentName: '<PropHuntEscapeScene>',
  schema: propHuntEscapeSchema,
  wrapInSequence: true,
});
