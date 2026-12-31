import type React from 'react';
import {
  AbsoluteFill,
  Img,
  Interactive,
  staticFile,
  useVideoConfig,
  type InteractivitySchema,
} from 'remotion';
import {BODY_FONT, DISPLAY_FONT} from '../../fonts';

type PropHuntThumbnailProps = {
  readonly title?: string;
  readonly subtitle?: string;
  readonly accentColor?: string;
  readonly style?: React.CSSProperties;
};

const PropHuntThumbnailInner: React.FC<PropHuntThumbnailProps> = ({
  title = 'VALHEIM PROP HUNT',
  subtitle = 'HIDE IN PLAIN SIGHT',
  accentColor = '#E5A93C',
  style,
}) => {
  const {fps} = useVideoConfig();

  return (
    <Interactive.Div
      name="Prop Hunt Thumbnail"
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        overflow: 'hidden',
        backgroundColor: '#05070B',
        ...style,
      }}
    >
      {/* Key art backdrop */}
      <Img
        name="Tavern Mimic Art"
        src={staticFile('art/prophunt-tavern-mimic.jpg')}
        premountFor={fps}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
        }}
      />

      {/* Top and left legibility scrim preserving foreground barrel & right seeker */}
      <AbsoluteFill
        style={{
          background:
            'linear-gradient(180deg, rgba(4, 7, 12, 0.88) 0%, rgba(4, 7, 12, 0.42) 38%, rgba(4, 7, 12, 0.14) 68%, rgba(4, 7, 12, 0.62) 100%)',
        }}
      />

      {/* Cinematic edge vignette */}
      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse at center, rgba(0, 0, 0, 0) 42%, rgba(4, 6, 10, 0.82) 100%)',
        }}
      />

      {/* Subtle emerald + amber border frame */}
      <div
        style={{
          position: 'absolute',
          inset: 28,
          borderRadius: 18,
          border: `2px solid ${accentColor}55`,
          boxShadow: 'inset 0 0 42px rgba(0, 0, 0, 0.5)',
          pointerEvents: 'none',
        }}
      />

      {/* Diegetic golden-emerald seeker reticle highlighting the peeking barrel */}
      <div
        style={{
          position: 'absolute',
          left: 382,
          top: 668,
          width: 224,
          height: 224,
          borderRadius: '50%',
          border: '4px solid rgba(245, 166, 35, 0.9)',
          boxShadow:
            '0 0 32px rgba(245, 166, 35, 0.6), inset 0 0 24px rgba(47, 214, 142, 0.25)',
          pointerEvents: 'none',
        }}
      >
        <div
          style={{
            position: 'absolute',
            top: -26,
            right: -18,
            width: 76,
            height: 76,
            borderRadius: '50%',
            backgroundColor: 'rgba(8, 13, 18, 0.92)',
            border: `3px solid ${accentColor}`,
            boxShadow: `0 8px 24px rgba(0, 0, 0, 0.85), 0 0 24px ${accentColor}AA`,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontFamily: DISPLAY_FONT,
            fontSize: 48,
            fontWeight: 900,
            color: '#F5A623',
            textShadow: '0 0 16px rgba(245, 166, 35, 0.8)',
          }}
        >
          ?
        </div>
      </div>

      {/* Upper-left to center Steam/YouTube hero lockup */}
      <div
        style={{
          position: 'absolute',
          top: 72,
          left: 84,
          right: 84,
          display: 'flex',
          alignItems: 'center',
          gap: 36,
        }}
      >
        <div
          style={{
            position: 'relative',
            width: 224,
            height: 224,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            flexShrink: 0,
          }}
        >
          <div
            style={{
              position: 'absolute',
              inset: -10,
              borderRadius: '50%',
              border: `2.5px solid ${accentColor}AA`,
              boxShadow: `0 0 42px ${accentColor}66`,
            }}
          />
          <Img
            name="Prop Hunt Crest"
            src={staticFile('crests/prophunt.png')}
            premountFor={fps}
            style={{
              width: 214,
              height: 214,
              objectFit: 'contain',
              filter: `drop-shadow(0 16px 34px rgba(0, 0, 0, 0.9)) drop-shadow(0 0 24px ${accentColor}66)`,
            }}
          />
        </div>

        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'flex-start',
            gap: 18,
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 16,
            }}
          >
            <div
              style={{
                width: 48,
                height: 4,
                borderRadius: 2,
                backgroundColor: '#F5A623',
                boxShadow: '0 0 16px #F5A623',
              }}
            />
            <span
              style={{
                fontFamily: BODY_FONT,
                fontSize: 28,
                fontWeight: 700,
                letterSpacing: 6,
                textTransform: 'uppercase',
                color: '#F5A623',
                textShadow: '0 4px 16px rgba(0, 0, 0, 0.95)',
              }}
            >
              VALHEIM PARTY SUITE
            </span>
          </div>

          <div
            style={{
              fontFamily: DISPLAY_FONT,
              fontSize: 104,
              fontWeight: 900,
              lineHeight: 0.98,
              letterSpacing: 4,
              textTransform: 'uppercase',
              color: '#FFF9EC',
              textShadow: `0 12px 38px rgba(0, 0, 0, 0.96), 0 0 32px ${accentColor}55`,
            }}
          >
            {title}
          </div>

          <div
            style={{
              padding: '14px 32px',
              borderRadius: 999,
              backgroundColor: 'rgba(6, 14, 15, 0.88)',
              border: `2.5px solid ${accentColor}`,
              boxShadow: `0 10px 28px rgba(0, 0, 0, 0.82), 0 0 24px ${accentColor}55`,
              fontFamily: BODY_FONT,
              fontSize: 34,
              fontWeight: 700,
              letterSpacing: 5,
              textTransform: 'uppercase',
              color: accentColor,
              textShadow: '0 2px 12px rgba(0, 0, 0, 0.9)',
            }}
          >
            {subtitle}
          </div>
        </div>
      </div>
    </Interactive.Div>
  );
};

const propHuntThumbnailSchema = {
  title: {
    type: 'text-content',
    default: 'VALHEIM PROP HUNT',
    description: 'Poster title',
  },
  subtitle: {
    type: 'text-content',
    default: 'HIDE IN PLAIN SIGHT',
    description: 'Poster subtitle',
  },
  accentColor: {
    type: 'color',
    default: '#E5A93C',
    description: 'Amber accent color',
  },
} as const satisfies InteractivitySchema;

export const PropHuntThumbnail = Interactive.withSchema({
  Component: PropHuntThumbnailInner,
  componentName: '<PropHuntThumbnail>',
  schema: propHuntThumbnailSchema,
  wrapInSequence: true,
});
