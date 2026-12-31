import type React from 'react';
import {
  AbsoluteFill,
  Img,
  Interactive,
  staticFile,
  type InteractivitySchema,
} from 'remotion';
import {BODY_FONT, DISPLAY_FONT} from '../../fonts';

type SuiteThumbnailProps = {
  readonly eyebrow?: string;
  readonly title?: string;
  readonly subtitle?: string;
  readonly accentColor?: string;
  readonly style?: React.CSSProperties;
};

const SuiteThumbnailInner: React.FC<SuiteThumbnailProps> = ({
  eyebrow = 'VALHEIM 1.0 • ALL-IN-ONE PARTY BUNDLE',
  title = 'VALHEIM PARTY SUITE',
  subtitle = 'FOUR PARTY GAMES. AI BOTS. ONE-CLICK BUNDLE.',
  accentColor = '#F5C542',
  style,
}) => {
  return (
    <Interactive.Div
      name="Suite Thumbnail Poster"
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
      <Img
        name="Thumbnail Gameplay Still"
        src={staticFile('takes/suite_campfire.png')}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
        }}
      />

      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse at 50% 42%, rgba(6, 9, 15, 0.38) 0%, rgba(5, 7, 12, 0.72) 58%, rgba(4, 6, 10, 0.94) 100%)',
        }}
      />

      <AbsoluteFill
        style={{
          background:
            'linear-gradient(180deg, rgba(4, 6, 10, 0.45) 0%, rgba(4, 6, 10, 0.18) 36%, rgba(4, 6, 10, 0.74) 76%, rgba(4, 6, 10, 0.94) 100%)',
        }}
      />

      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse 56% 42% at 50% 34%, rgba(245, 197, 66, 0.22) 0%, rgba(245, 197, 66, 0) 70%)',
          pointerEvents: 'none',
        }}
      />

      <div
        style={{
          position: 'absolute',
          inset: 30,
          border: `1.5px solid ${accentColor}44`,
          borderRadius: 16,
          pointerEvents: 'none',
        }}
      />

      <div
        style={{
          position: 'absolute',
          top: 96,
          left: 120,
          right: 120,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          textAlign: 'center',
          gap: 20,
        }}
      >
        <div
          style={{
            position: 'relative',
            width: 256,
            height: 256,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <div
            style={{
              position: 'absolute',
              inset: -14,
              borderRadius: '50%',
              border: `2px solid ${accentColor}99`,
              boxShadow: `0 0 54px ${accentColor}66`,
            }}
          />
          <div
            style={{
              width: 244,
              height: 244,
              borderRadius: 48,
              overflow: 'hidden',
              border: `2px solid ${accentColor}AA`,
              boxShadow: `0 18px 38px rgba(0, 0, 0, 0.9), 0 0 32px ${accentColor}55`,
              backgroundColor: '#0A0E16',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <Img
              name="Suite Hero Crest"
              src={staticFile('crests/suite.png')}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
              }}
            />
          </div>
        </div>

        <Interactive.Div
          name="Thumbnail Eyebrow"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 18,
            marginTop: 8,
          }}
        >
          <div
            style={{
              width: 56,
              height: 3,
              backgroundColor: accentColor,
              boxShadow: `0 0 16px ${accentColor}`,
            }}
          />
          <span
            style={{
              fontFamily: BODY_FONT,
              fontSize: 26,
              fontWeight: 700,
              letterSpacing: 6,
              textTransform: 'uppercase',
              color: accentColor,
              textShadow: '0 4px 18px rgba(0, 0, 0, 0.95)',
            }}
          >
            {eyebrow}
          </span>
          <div
            style={{
              width: 56,
              height: 3,
              backgroundColor: accentColor,
              boxShadow: `0 0 16px ${accentColor}`,
            }}
          />
        </Interactive.Div>

        <Interactive.Div
          name="Thumbnail Title"
          style={{
            fontFamily: DISPLAY_FONT,
            fontSize: 112,
            fontWeight: 900,
            lineHeight: 1.02,
            letterSpacing: 6,
            textTransform: 'uppercase',
            color: '#FFF9EC',
            textShadow: `0 14px 44px rgba(0, 0, 0, 0.96), 0 0 42px ${accentColor}55`,
          }}
        >
          {title}
        </Interactive.Div>

        <Interactive.Div
          name="Thumbnail Subtitle"
          style={{
            fontFamily: BODY_FONT,
            fontSize: 34,
            fontWeight: 700,
            letterSpacing: 4,
            textTransform: 'uppercase',
            color: '#E6EEF8',
            textShadow: '0 6px 24px rgba(0, 0, 0, 0.96)',
          }}
        >
          {subtitle}
        </Interactive.Div>
      </div>

      <div
        style={{
          position: 'absolute',
          left: 96,
          right: 96,
          bottom: 78,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          gap: 22,
        }}
      >
        <Interactive.Div
          name="Game Crest Prop Hunt"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            padding: '12px 26px 12px 14px',
            borderRadius: 999,
            backgroundColor: 'rgba(8, 12, 18, 0.88)',
            border: '2px solid rgba(229, 169, 60, 0.85)',
            boxShadow: '0 10px 28px rgba(0, 0, 0, 0.75)',
          }}
        >
          <Img
            name="Mini Crest Prop Hunt"
            src={staticFile('crests/prophunt.png')}
            style={{
              width: 52,
              height: 52,
              borderRadius: 12,
              objectFit: 'cover',
            }}
          />
          <span
            style={{
              fontFamily: BODY_FONT,
              fontSize: 22,
              fontWeight: 700,
              letterSpacing: 3,
              textTransform: 'uppercase',
              color: '#FAF6EE',
            }}
          >
            PROP HUNT
          </span>
        </Interactive.Div>

        <Interactive.Div
          name="Game Crest Trouble in Valheim"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            padding: '12px 26px 12px 14px',
            borderRadius: 999,
            backgroundColor: 'rgba(8, 12, 18, 0.88)',
            border: '2px solid rgba(226, 75, 75, 0.85)',
            boxShadow: '0 10px 28px rgba(0, 0, 0, 0.75)',
          }}
        >
          <Img
            name="Mini Crest TTT"
            src={staticFile('crests/ttt.png')}
            style={{
              width: 52,
              height: 52,
              borderRadius: 12,
              objectFit: 'cover',
            }}
          />
          <span
            style={{
              fontFamily: BODY_FONT,
              fontSize: 22,
              fontWeight: 700,
              letterSpacing: 3,
              textTransform: 'uppercase',
              color: '#FDF4F5',
            }}
          >
            TROUBLE IN VALHEIM
          </span>
        </Interactive.Div>

        <Interactive.Div
          name="Game Crest Valheim Flood"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            padding: '12px 26px 12px 14px',
            borderRadius: 999,
            backgroundColor: 'rgba(8, 12, 18, 0.88)',
            border: '2px solid rgba(62, 200, 232, 0.85)',
            boxShadow: '0 10px 28px rgba(0, 0, 0, 0.75)',
          }}
        >
          <Img
            name="Mini Crest Flood"
            src={staticFile('crests/flood.png')}
            style={{
              width: 52,
              height: 52,
              borderRadius: 12,
              objectFit: 'cover',
            }}
          />
          <span
            style={{
              fontFamily: BODY_FONT,
              fontSize: 22,
              fontWeight: 700,
              letterSpacing: 3,
              textTransform: 'uppercase',
              color: '#F2FAFD',
            }}
          >
            VALHEIM FLOOD
          </span>
        </Interactive.Div>

        <Interactive.Div
          name="Game Crest Valheim Deathrun"
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            padding: '12px 26px 12px 14px',
            borderRadius: 999,
            backgroundColor: 'rgba(8, 12, 18, 0.88)',
            border: '2px solid rgba(255, 107, 53, 0.85)',
            boxShadow: '0 10px 28px rgba(0, 0, 0, 0.75)',
          }}
        >
          <Img
            name="Mini Crest Deathrun"
            src={staticFile('crests/deathrun.png')}
            style={{
              width: 52,
              height: 52,
              borderRadius: 12,
              objectFit: 'cover',
            }}
          />
          <span
            style={{
              fontFamily: BODY_FONT,
              fontSize: 22,
              fontWeight: 700,
              letterSpacing: 3,
              textTransform: 'uppercase',
              color: '#FFF6F0',
            }}
          >
            VALHEIM DEATHRUN
          </span>
        </Interactive.Div>
      </div>
    </Interactive.Div>
  );
};

const suiteThumbnailSchema = {
  eyebrow: {
    type: 'text-content',
    default: 'VALHEIM 1.0 • ALL-IN-ONE PARTY BUNDLE',
    description: 'Poster eyebrow',
  },
  title: {
    type: 'text-content',
    default: 'VALHEIM PARTY SUITE',
    description: 'Poster title',
  },
  subtitle: {
    type: 'text-content',
    default: 'FOUR PARTY GAMES. AI BOTS. ONE-CLICK BUNDLE.',
    description: 'Poster subtitle',
  },
  accentColor: {
    type: 'color',
    default: '#F5C542',
    description: 'Accent color',
  },
} as const satisfies InteractivitySchema;

export const SuiteThumbnail = Interactive.withSchema({
  Component: SuiteThumbnailInner,
  componentName: '<SuiteThumbnail>',
  schema: suiteThumbnailSchema,
  wrapInSequence: true,
});
