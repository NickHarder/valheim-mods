import type React from 'react';
import {
  AbsoluteFill,
  Img,
  Interactive,
  staticFile,
  type InteractivitySchema,
} from 'remotion';
import {BODY_FONT, DISPLAY_FONT} from '../../fonts';

type TttThumbnailProps = {
  readonly title?: string;
  readonly subtitle?: string;
  readonly accentColor?: string;
  readonly style?: React.CSSProperties;
};

const TttThumbnailInner: React.FC<TttThumbnailProps> = ({
  title = 'VALHEIM TTT',
  subtitle = 'TRUST NO VIKING',
  accentColor = '#E24B4B',
  style,
}) => {
  return (
    <Interactive.Div
      name="TTT Thumbnail Poster"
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
        name="Fenrir Eclipse Gameplay Still"
        src={staticFile('takes/ttt_sabotage.png')}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          scale: 1.08,
          translate: '150px 0px',
        }}
      />

      <AbsoluteFill
        style={{
          background:
            'linear-gradient(96deg, rgba(5, 7, 12, 0.96) 0%, rgba(5, 7, 12, 0.88) 42%, rgba(5, 7, 12, 0.34) 70%, rgba(5, 7, 12, 0.14) 100%)',
        }}
      />

      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse at 78% 72%, rgba(226, 75, 75, 0.22) 0%, rgba(5, 7, 12, 0) 56%)',
          boxShadow:
            'inset 0 0 180px rgba(4, 6, 11, 0.88), inset -80px 0 150px rgba(226, 75, 75, 0.24)',
        }}
      />

      <div
        style={{
          position: 'absolute',
          inset: 28,
          borderRadius: 12,
          border: '1px solid rgba(245, 197, 66, 0.30)',
          pointerEvents: 'none',
        }}
      />

      <div
        style={{
          position: 'absolute',
          left: 112,
          top: 96,
          bottom: 96,
          width: 980,
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          alignItems: 'flex-start',
          gap: 26,
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 28,
          }}
        >
          <div
            style={{
              width: 196,
              height: 196,
              borderRadius: 30,
              backgroundColor: 'rgba(10, 7, 14, 0.92)',
              border: `2.5px solid ${accentColor}`,
              boxShadow: `0 18px 46px rgba(0, 0, 0, 0.88), 0 0 42px ${accentColor}55`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              overflow: 'hidden',
              padding: 10,
            }}
          >
            <Img
              name="TTT Crest"
              src={staticFile('crests/ttt.png')}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'contain',
              }}
            />
          </div>

          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              gap: 10,
            }}
          >
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 12,
                padding: '10px 22px',
                borderRadius: 999,
                backgroundColor: 'rgba(226, 75, 75, 0.16)',
                border: `2px solid ${accentColor}`,
                boxShadow: '0 8px 24px rgba(0, 0, 0, 0.6)',
              }}
            >
              <div
                style={{
                  width: 10,
                  height: 10,
                  borderRadius: '50%',
                  backgroundColor: accentColor,
                  boxShadow: `0 0 12px ${accentColor}`,
                }}
              />
              <span
                style={{
                  fontFamily: BODY_FONT,
                  fontSize: 22,
                  fontWeight: 700,
                  letterSpacing: 4.5,
                  textTransform: 'uppercase',
                  color: '#FFD7DB',
                }}
              >
                TROUBLE IN VIKING TOWN
              </span>
            </div>

            <span
              style={{
                fontFamily: BODY_FONT,
                fontSize: 24,
                fontWeight: 600,
                letterSpacing: 4,
                textTransform: 'uppercase',
                color: '#4DA3FF',
                paddingLeft: 4,
              }}
            >
              SOCIAL DEDUCTION MOD
            </span>
          </div>
        </div>

        <Interactive.Div
          name="Poster Title"
          style={{
            fontFamily: DISPLAY_FONT,
            fontSize: 132,
            fontWeight: 900,
            lineHeight: 0.96,
            letterSpacing: 4,
            textTransform: 'uppercase',
            color: '#FFF9EC',
            textShadow: `0 14px 44px rgba(0, 0, 0, 0.96), 0 0 44px ${accentColor}66`,
          }}
        >
          {title}
        </Interactive.Div>

        <div
          style={{
            width: 440,
            height: 6,
            borderRadius: 3,
            background:
              'linear-gradient(90deg, #E24B4B 0%, #F5C542 62%, rgba(245, 197, 66, 0) 100%)',
            boxShadow: `0 0 22px ${accentColor}88`,
          }}
        />

        <Interactive.Div
          name="Poster Tagline"
          style={{
            fontFamily: BODY_FONT,
            fontSize: 56,
            fontWeight: 700,
            letterSpacing: 7,
            textTransform: 'uppercase',
            color: '#F5C542',
            textShadow: '0 8px 28px rgba(0, 0, 0, 0.95)',
          }}
        >
          {subtitle}
        </Interactive.Div>

        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 24,
            marginTop: 8,
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 10,
              padding: '10px 22px',
              borderRadius: 999,
              backgroundColor: 'rgba(8, 12, 20, 0.86)',
              border: '1.5px solid rgba(46, 196, 134, 0.72)',
            }}
          >
            <div
              style={{
                width: 10,
                height: 10,
                borderRadius: '50%',
                backgroundColor: '#2EC486',
              }}
            />
            <span
              style={{
                fontFamily: BODY_FONT,
                fontSize: 22,
                fontWeight: 700,
                letterSpacing: 3,
                color: '#E5F7EF',
              }}
            >
              INNOCENTS
            </span>
          </div>

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 10,
              padding: '10px 22px',
              borderRadius: 999,
              backgroundColor: 'rgba(8, 12, 20, 0.86)',
              border: '1.5px solid rgba(77, 163, 255, 0.78)',
            }}
          >
            <div
              style={{
                width: 10,
                height: 10,
                borderRadius: '50%',
                backgroundColor: '#4DA3FF',
              }}
            />
            <span
              style={{
                fontFamily: BODY_FONT,
                fontSize: 22,
                fontWeight: 700,
                letterSpacing: 3,
                color: '#E3F2FF',
              }}
            >
              DETECTIVE
            </span>
          </div>

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 10,
              padding: '10px 22px',
              borderRadius: 999,
              backgroundColor: 'rgba(18, 7, 11, 0.90)',
              border: '1.5px solid rgba(226, 75, 75, 0.86)',
            }}
          >
            <div
              style={{
                width: 10,
                height: 10,
                borderRadius: '50%',
                backgroundColor: '#E24B4B',
              }}
            />
            <span
              style={{
                fontFamily: BODY_FONT,
                fontSize: 22,
                fontWeight: 700,
                letterSpacing: 3,
                color: '#FFE5E8',
              }}
            >
              TRAITORS
            </span>
          </div>
        </div>
      </div>
    </Interactive.Div>
  );
};

const tttThumbnailSchema = {
  title: {
    type: 'text-content',
    default: 'VALHEIM TTT',
    description: 'Poster title',
  },
  subtitle: {
    type: 'text-content',
    default: 'TRUST NO VIKING',
    description: 'Poster subtitle',
  },
  accentColor: {
    type: 'color',
    default: '#E24B4B',
    description: 'Accent color',
  },
} as const satisfies InteractivitySchema;

export const TttThumbnail = Interactive.withSchema({
  Component: TttThumbnailInner,
  componentName: '<TttThumbnail>',
  schema: tttThumbnailSchema,
  wrapInSequence: true,
});
