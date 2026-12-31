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

type FloodThumbnailProps = {
  readonly title?: string;
  readonly tagline?: string;
  readonly eyebrow?: string;
  readonly accentColor?: string;
  readonly style?: React.CSSProperties;
};

const FloodThumbnailInner: React.FC<FloodThumbnailProps> = ({
  title = 'VALHEIM FLOOD',
  tagline = 'BUILD YOUR RAFT. SURVIVE THE SEA.',
  eyebrow = 'VALHEIM PARTY SUITE',
  accentColor = '#3EC8E8',
  style,
}) => {
  const {fps} = useVideoConfig();

  return (
    <Interactive.Div
      name="Flood Thumbnail Root"
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        backgroundColor: '#05080F',
        overflow: 'hidden',
        ...style,
      }}
    >
      <Img
        name="Flood Gameplay Backdrop"
        src={staticFile('takes/flood_boil_sink.png')}
        premountFor={fps}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          scale: 1.04,
        }}
      />

      <AbsoluteFill
        style={{
          background:
            'linear-gradient(94deg, rgba(4, 8, 16, 0.94) 0%, rgba(4, 8, 16, 0.78) 42%, rgba(4, 8, 16, 0.24) 68%, rgba(4, 8, 16, 0.14) 100%)',
        }}
      />

      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse 56% 52% at 24% 78%, rgba(245, 166, 35, 0.22) 0%, rgba(0, 0, 0, 0) 70%)',
        }}
      />

      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse at center, rgba(0, 0, 0, 0) 52%, rgba(3, 6, 12, 0.78) 100%)',
        }}
      />

      <Interactive.Div
        name="Thumbnail Poster Frame"
        premountFor={fps}
        style={{
          position: 'absolute',
          inset: 34,
          borderRadius: 20,
          border: '2px solid rgba(62, 200, 232, 0.36)',
          boxShadow: 'inset 0 0 42px rgba(4, 8, 16, 0.72)',
          pointerEvents: 'none',
        }}
      />

      <Interactive.Div
        name="Thumbnail Title Lockup"
        premountFor={fps}
        style={{
          position: 'absolute',
          left: 112,
          top: 96,
          bottom: 96,
          width: 940,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          alignItems: 'flex-start',
          gap: 28,
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 28,
          }}
        >
          <Img
            name="Flood Crest"
            src={staticFile('crests/flood.png')}
            premountFor={fps}
            style={{
              width: 216,
              height: 216,
              objectFit: 'contain',
              filter:
                'drop-shadow(0 16px 34px rgba(0, 0, 0, 0.92)) drop-shadow(0 0 28px rgba(62, 200, 232, 0.52))',
            }}
          />

          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              gap: 12,
            }}
          >
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 12,
                padding: '10px 22px',
                borderRadius: 999,
                backgroundColor: 'rgba(8, 14, 24, 0.88)',
                border: `2px solid ${accentColor}`,
                boxShadow: `0 0 24px ${accentColor}44`,
              }}
            >
              <div
                style={{
                  width: 10,
                  height: 10,
                  borderRadius: '50%',
                  backgroundColor: '#F5A623',
                  boxShadow: '0 0 12px #F5A623',
                }}
              />
              <span
                style={{
                  fontFamily: BODY_FONT,
                  fontSize: 24,
                  fontWeight: 700,
                  letterSpacing: 4,
                  textTransform: 'uppercase',
                  color: '#E8F6FF',
                }}
              >
                {eyebrow}
              </span>
            </div>
          </div>
        </div>

        <div
          style={{
            fontFamily: DISPLAY_FONT,
            fontSize: 132,
            fontWeight: 900,
            lineHeight: 0.96,
            letterSpacing: 4,
            textTransform: 'uppercase',
            color: '#FFF9EC',
            textShadow:
              '0 14px 40px rgba(0, 0, 0, 0.98), 0 0 42px rgba(62, 200, 232, 0.42)',
          }}
        >
          {title}
        </div>

        <div
          style={{
            width: 340,
            height: 6,
            borderRadius: 999,
            background: `linear-gradient(90deg, ${accentColor} 0%, #F5A623 100%)`,
            boxShadow:
              '0 0 24px rgba(62, 200, 232, 0.55), 0 0 18px rgba(245, 166, 35, 0.45)',
          }}
        />

        <div
          style={{
            padding: '16px 30px',
            borderRadius: 14,
            backgroundColor: 'rgba(8, 13, 22, 0.86)',
            border: '2px solid rgba(245, 166, 35, 0.82)',
            boxShadow:
              '0 14px 36px rgba(0, 0, 0, 0.82), 0 0 28px rgba(245, 166, 35, 0.28)',
            fontFamily: BODY_FONT,
            fontSize: 40,
            fontWeight: 700,
            letterSpacing: 4,
            textTransform: 'uppercase',
            color: '#F5A623',
            textShadow: '0 4px 16px rgba(0, 0, 0, 0.92)',
          }}
        >
          {tagline}
        </div>
      </Interactive.Div>
    </Interactive.Div>
  );
};

const floodThumbnailSchema = {
  title: {
    type: 'text-content',
    default: 'VALHEIM FLOOD',
    description: 'Poster title',
  },
  tagline: {
    type: 'text-content',
    default: 'BUILD YOUR RAFT. SURVIVE THE SEA.',
    description: 'Poster tagline',
  },
  eyebrow: {
    type: 'text-content',
    default: 'VALHEIM PARTY SUITE',
    description: 'Suite eyebrow badge',
  },
  accentColor: {
    type: 'color',
    default: '#3EC8E8',
    description: 'Accent color',
  },
} as const satisfies InteractivitySchema;

export const FloodThumbnail = Interactive.withSchema({
  Component: FloodThumbnailInner,
  componentName: '<FloodThumbnail>',
  schema: floodThumbnailSchema,
  wrapInSequence: true,
});
