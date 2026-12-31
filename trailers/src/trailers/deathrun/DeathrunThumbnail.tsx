import type React from 'react';
import {
  AbsoluteFill,
  Img,
  Interactive,
  staticFile,
  type InteractivitySchema,
} from 'remotion';
import {BODY_FONT, DISPLAY_FONT} from '../../fonts';

type DeathrunThumbnailProps = {
  readonly title?: string;
  readonly subtitle?: string;
  readonly accentColor?: string;
  readonly topBadge?: string;
  readonly style?: React.CSSProperties;
};

const DeathrunThumbnailInner: React.FC<DeathrunThumbnailProps> = ({
  title = 'VALHEIM DEATHRUN',
  subtitle = 'RUN THE GAUNTLET. OUTLAST EVERY TRAP.',
  accentColor = '#FF6B35',
  topBadge = '13 COURSES · SPLEEF + TRAPS',
  style,
}) => {
  return (
    <Interactive.Div
      name="Deathrun Poster Thumbnail"
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        overflow: 'hidden',
        backgroundColor: '#05070C',
        ...style,
      }}
    >
      <Img
        name="Deathrun Spleef Still"
        src={staticFile('takes/dr_spleef.png')}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          scale: 1.03,
        }}
      />

      <AbsoluteFill
        style={{
          background:
            'linear-gradient(180deg, rgba(4, 7, 14, 0.34) 0%, rgba(4, 7, 14, 0.14) 38%, rgba(4, 7, 14, 0.78) 72%, rgba(4, 7, 14, 0.96) 100%)',
        }}
      />

      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse at 50% 42%, rgba(0, 0, 0, 0) 44%, rgba(4, 6, 12, 0.72) 100%)',
        }}
      />

      <div
        style={{
          position: 'absolute',
          inset: 28,
          borderRadius: 12,
          border: `2px solid ${accentColor}55`,
          pointerEvents: 'none',
        }}
      />

      <Interactive.Div
        name="Top Right Poster Pill"
        style={{
          position: 'absolute',
          top: 58,
          right: 68,
          display: 'flex',
          alignItems: 'center',
          gap: 12,
          padding: '14px 26px',
          borderRadius: 999,
          backgroundColor: 'rgba(6, 11, 20, 0.86)',
          border: `2px solid ${accentColor}AA`,
          boxShadow: `0 12px 32px rgba(0, 0, 0, 0.75), 0 0 24px ${accentColor}44`,
        }}
      >
        <div
          style={{
            width: 11,
            height: 11,
            borderRadius: '50%',
            backgroundColor: accentColor,
            boxShadow: `0 0 14px ${accentColor}`,
          }}
        />
        <span
          style={{
            fontFamily: BODY_FONT,
            fontSize: 24,
            fontWeight: 700,
            letterSpacing: 3.2,
            textTransform: 'uppercase',
            color: '#FFF8F0',
          }}
        >
          {topBadge}
        </span>
      </Interactive.Div>

      <Interactive.Div
        name="Poster Title Lockup"
        style={{
          position: 'absolute',
          left: 84,
          right: 84,
          bottom: 72,
          display: 'flex',
          alignItems: 'center',
          gap: 40,
        }}
      >
        <div
          style={{
            width: 224,
            height: 224,
            borderRadius: 44,
            overflow: 'hidden',
            border: `2px solid ${accentColor}AA`,
            boxShadow: `0 16px 38px rgba(0, 0, 0, 0.9), 0 0 32px ${accentColor}55`,
            backgroundColor: '#0A0E16',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            flexShrink: 0,
          }}
        >
          <Img
            name="Deathrun Crest"
            src={staticFile('crests/deathrun.png')}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
            }}
          />
        </div>

        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: 14,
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
                width: 64,
                height: 5,
                borderRadius: 3,
                backgroundColor: accentColor,
                boxShadow: `0 0 18px ${accentColor}`,
              }}
            />
            <span
              style={{
                fontFamily: BODY_FONT,
                fontSize: 30,
                fontWeight: 700,
                letterSpacing: 6,
                textTransform: 'uppercase',
                color: accentColor,
                textShadow: '0 4px 20px rgba(0, 0, 0, 0.95)',
              }}
            >
              {subtitle}
            </span>
          </div>

          <div
            style={{
              fontFamily: DISPLAY_FONT,
              fontSize: 112,
              fontWeight: 900,
              lineHeight: 0.98,
              letterSpacing: 5,
              textTransform: 'uppercase',
              color: '#FFF9EE',
              textShadow: `0 12px 40px rgba(0, 0, 0, 0.98), 0 0 38px ${accentColor}55`,
            }}
          >
            {title}
          </div>
        </div>
      </Interactive.Div>
    </Interactive.Div>
  );
};

const deathrunThumbnailSchema = {
  title: {
    type: 'text-content',
    default: 'VALHEIM DEATHRUN',
    description: 'Poster title',
  },
  subtitle: {
    type: 'text-content',
    default: 'RUN THE GAUNTLET. OUTLAST EVERY TRAP.',
    description: 'Poster subtitle',
  },
  accentColor: {
    type: 'color',
    default: '#FF6B35',
    description: 'Deathrun ember accent',
  },
  topBadge: {
    type: 'text-content',
    default: '13 COURSES · SPLEEF + TRAPS',
    description: 'Top-right badge copy',
  },
} as const satisfies InteractivitySchema;

export const DeathrunThumbnail = Interactive.withSchema({
  Component: DeathrunThumbnailInner,
  componentName: '<DeathrunThumbnail>',
  schema: deathrunThumbnailSchema,
  wrapInSequence: true,
});
