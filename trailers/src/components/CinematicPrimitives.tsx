import type React from 'react';
import {Video} from '@remotion/media';
import {
  AbsoluteFill,
  Easing,
  Img,
  Interactive,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
  type InteractivitySchema,
} from 'remotion';
import {BODY_FONT, DISPLAY_FONT} from '../fonts';

export type ParticleTheme = 'embers' | 'snow' | 'spray' | 'bifrost' | 'lightning';

export type CameraMotion =
  | 'push-in'
  | 'pull-out'
  | 'pan-left'
  | 'pan-right'
  | 'rise-up';

type ArtBackdropProps = {
  readonly artFile: string;
  readonly motion?: CameraMotion;
  readonly tintColor?: string;
  readonly vignetteStrength?: number;
  readonly scrimSide?: 'bottom' | 'left' | 'center';
};

export const ArtBackdrop: React.FC<ArtBackdropProps> = ({
  artFile,
  motion = 'push-in',
  tintColor = 'rgba(10, 14, 22, 0.20)',
  vignetteStrength = 0.78,
  scrimSide = 'bottom',
}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();

  const scaleStart = motion === 'pull-out' ? 1.15 : 1.04;
  const scaleEnd = motion === 'pull-out' ? 1.04 : 1.15;

  const panXStart =
    motion === 'pan-left' ? '28px' : motion === 'pan-right' ? '-28px' : '0px';
  const panXEnd =
    motion === 'pan-left' ? '-28px' : motion === 'pan-right' ? '28px' : '0px';
  const panYStart = motion === 'rise-up' ? '22px' : '0px';
  const panYEnd = motion === 'rise-up' ? '-22px' : '0px';

  const scrimGradient =
    scrimSide === 'left'
      ? 'linear-gradient(90deg, rgba(5, 7, 12, 0.90) 0%, rgba(5, 7, 12, 0.62) 48%, rgba(5, 7, 12, 0.14) 100%)'
      : scrimSide === 'center'
        ? 'radial-gradient(ellipse at center, rgba(5, 7, 12, 0.72) 0%, rgba(5, 7, 12, 0.56) 55%, rgba(5, 7, 12, 0.90) 100%)'
        : 'linear-gradient(180deg, rgba(5, 7, 12, 0.28) 0%, rgba(5, 7, 12, 0.12) 38%, rgba(5, 7, 12, 0.76) 72%, rgba(5, 7, 12, 0.94) 100%)';

  return (
    <AbsoluteFill style={{backgroundColor: '#05070B', overflow: 'hidden'}}>
      <Img
        name="Key Art"
        src={staticFile(artFile)}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          scale: interpolate(
            frame,
            [0, durationInFrames],
            [scaleStart, scaleEnd],
            {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.bezier(0.25, 0.1, 0.25, 1),
              output: 'perceptual-scale',
            },
          ),
          translate: interpolate(
            frame,
            [0, durationInFrames],
            [`${panXStart} ${panYStart}`, `${panXEnd} ${panYEnd}`],
            {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            },
          ),
        }}
      />
      <AbsoluteFill style={{backgroundColor: tintColor}} />
      <AbsoluteFill style={{background: scrimGradient}} />
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse at center, rgba(0,0,0,0) 44%, rgba(4,6,10,${vignetteStrength}) 100%)`,
        }}
      />
    </AbsoluteFill>
  );
};

type AtmosphericParticlesProps = {
  readonly theme: ParticleTheme;
  readonly count?: number;
};

const PARTICLE_SEEDS = [
  0.04, 0.11, 0.17, 0.23, 0.29, 0.34, 0.41, 0.48, 0.53, 0.59, 0.64, 0.71,
  0.76, 0.82, 0.88, 0.93, 0.07, 0.19, 0.38, 0.56, 0.68, 0.85, 0.14, 0.96,
];

export const AtmosphericParticles: React.FC<AtmosphericParticlesProps> = ({
  theme,
  count = 22,
}) => {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();

  const colorMap: Record<ParticleTheme, string> = {
    embers: '#FF9E3D',
    snow: '#DCEEFF',
    spray: '#7EE8FF',
    bifrost: '#F5C542',
    lightning: '#6CE5FF',
  };

  const baseColor = colorMap[theme];
  const isRising = theme === 'embers' || theme === 'bifrost';

  return (
    <AbsoluteFill style={{pointerEvents: 'none', overflow: 'hidden'}}>
      {PARTICLE_SEEDS.slice(0, count).map((seed, idx) => {
        const speed = 1.1 + (idx % 5) * 0.42;
        const size = theme === 'snow' ? 4 + (idx % 5) * 2.2 : 3 + (idx % 4) * 2.2;
        const baseX = seed * width;
        const driftX = Math.sin(frame * 0.032 + idx * 1.7) * (24 + (idx % 4) * 12);
        const startY = ((seed * 1731) % 1) * height;
        const rawY = isRising
          ? startY - frame * speed * 1.85
          : startY + frame * speed * 1.55;
        const y = ((rawY % height) + height) % height;
        const x = baseX + driftX;
        const pulse = 0.28 + 0.52 * (0.5 + 0.5 * Math.sin(frame * 0.08 + idx * 2.1));
        const glowColor =
          theme === 'bifrost' && idx % 3 === 0 ? '#5AE3FF' : baseColor;

        return (
          <div
            key={idx}
            style={{
              position: 'absolute',
              left: x,
              top: y,
              width: size,
              height: size,
              borderRadius: '50%',
              backgroundColor: glowColor,
              opacity: pulse,
              boxShadow: `0 0 ${size * 2.6}px ${glowColor}`,
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

export const AnamorphicLetterbox: React.FC<{
  readonly accentColor?: string;
  readonly barHeight?: number;
}> = ({accentColor = 'rgba(245, 197, 66, 0.28)', barHeight = 76}) => {
  return (
    <AbsoluteFill style={{pointerEvents: 'none'}}>
      <div
        style={{
          position: 'absolute',
          top: 0,
          left: 0,
          right: 0,
          height: barHeight,
          backgroundColor: '#04060A',
          borderBottom: `1px solid ${accentColor}`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          bottom: 0,
          left: 0,
          right: 0,
          height: barHeight,
          backgroundColor: '#04060A',
          borderTop: `1px solid ${accentColor}`,
        }}
      />
    </AbsoluteFill>
  );
};

export const ImpactFlash: React.FC<{
  readonly peakFrame?: number;
  readonly color?: string;
  readonly maxOpacity?: number;
}> = ({peakFrame = 0, color = '#FFF4D6', maxOpacity = 0.55}) => {
  const frame = useCurrentFrame();
  const opacity = interpolate(
    frame,
    [peakFrame - 1, peakFrame, peakFrame + 12],
    [0, maxOpacity, 0],
    {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.bezier(0.16, 1, 0.3, 1),
    },
  );
  if (opacity <= 0.005) {
    return null;
  }
  return (
    <AbsoluteFill
      style={{
        backgroundColor: color,
        opacity,
        pointerEvents: 'none',
      }}
    />
  );
};

type NarrativeBeatProps = {
  readonly artFile: string;
  readonly kicker: string;
  readonly headline: string;
  readonly hookLine: string;
  readonly accentColor: string;
  readonly motion?: CameraMotion;
  readonly particleTheme?: ParticleTheme;
  readonly align?: 'left' | 'center';
  readonly style?: React.CSSProperties;
  readonly children?: React.ReactNode;
};

const NarrativeBeatInner: React.FC<NarrativeBeatProps> = ({
  artFile,
  kicker,
  headline,
  hookLine,
  accentColor,
  motion = 'push-in',
  particleTheme = 'embers',
  align = 'left',
  style,
  children,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  const isCentered = align === 'center';

  return (
    <Interactive.Div
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        overflow: 'hidden',
        ...style,
      }}
    >
      <ArtBackdrop
        artFile={artFile}
        motion={motion}
        scrimSide={isCentered ? 'center' : 'bottom'}
      />
      <AtmosphericParticles theme={particleTheme} count={20} />

      {children}

      <div
        style={{
          position: 'absolute',
          left: 144,
          right: 144,
          bottom: isCentered ? undefined : 148,
          top: isCentered ? 240 : undefined,
          display: 'flex',
          flexDirection: 'column',
          alignItems: isCentered ? 'center' : 'flex-start',
          textAlign: isCentered ? 'center' : 'left',
          gap: 18,
        }}
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 16,
            opacity: interpolate(frame, [6, 22], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.bezier(0.16, 1, 0.3, 1),
            }),
            translate: interpolate(frame, [6, 22], ['0px 18px', '0px 0px'], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.bezier(0.16, 1, 0.3, 1),
            }),
          }}
        >
          <div
            style={{
              width: 54,
              height: 4,
              borderRadius: 2,
              backgroundColor: accentColor,
              boxShadow: `0 0 18px ${accentColor}`,
            }}
          />
          <span
            style={{
              fontFamily: BODY_FONT,
              fontSize: 28,
              fontWeight: 700,
              letterSpacing: 6,
              textTransform: 'uppercase',
              color: accentColor,
              textShadow: '0 4px 18px rgba(0, 0, 0, 0.9)',
            }}
          >
            {kicker}
          </span>
          {isCentered ? (
            <div
              style={{
                width: 54,
                height: 4,
                borderRadius: 2,
                backgroundColor: accentColor,
                boxShadow: `0 0 18px ${accentColor}`,
              }}
            />
          ) : null}
        </div>

        <div
          style={{
            fontFamily: DISPLAY_FONT,
            fontSize: isCentered ? 104 : 96,
            fontWeight: 900,
            lineHeight: 1.04,
            letterSpacing: 3,
            textTransform: 'uppercase',
            color: '#F8F4EA',
            maxWidth: isCentered ? 1560 : 1480,
            textShadow:
              '0 10px 36px rgba(0, 0, 0, 0.95), 0 2px 6px rgba(0, 0, 0, 0.95)',
            opacity: interpolate(frame, [12, 30], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.bezier(0.16, 1, 0.3, 1),
            }),
            translate: interpolate(frame, [12, 30], ['0px 32px', '0px 0px'], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.bezier(0.16, 1, 0.3, 1),
            }),
          }}
        >
          {headline}
        </div>

        <div
          style={{
            fontFamily: BODY_FONT,
            fontSize: 48,
            fontWeight: 600,
            lineHeight: 1.28,
            color: '#E3EAF4',
            maxWidth: isCentered ? 1360 : 1380,
            textShadow: '0 6px 24px rgba(0, 0, 0, 0.95)',
            opacity: interpolate(frame, [Math.round(fps * 0.75), Math.round(fps * 1.4)], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.bezier(0.16, 1, 0.3, 1),
            }),
            translate: interpolate(
              frame,
              [Math.round(fps * 0.75), Math.round(fps * 1.4)],
              ['0px 22px', '0px 0px'],
              {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
                easing: Easing.bezier(0.16, 1, 0.3, 1),
              },
            ),
          }}
        >
          {hookLine}
        </div>
      </div>

      <AnamorphicLetterbox accentColor={`${accentColor}55`} />
    </Interactive.Div>
  );
};

const narrativeBeatSchema = {
  kicker: {type: 'text-content', default: 'VALHEIM PARTY SUITE', description: 'Eyebrow kicker'},
  headline: {type: 'text-content', default: 'HEADLINE', description: 'Main headline'},
  hookLine: {type: 'text-content', default: 'Story hook line.', description: 'Story hook'},
  accentColor: {type: 'color', default: '#F5C542', description: 'Accent color'},
} as const satisfies InteractivitySchema;

export const NarrativeBeatScene = Interactive.withSchema({
  Component: NarrativeBeatInner,
  componentName: '<NarrativeBeatScene>',
  schema: narrativeBeatSchema,
  wrapInSequence: true,
});

type TrailerClimaxCardProps = {
  readonly artFile?: string;
  readonly videoFile?: string;
  readonly crestFile: string;
  readonly title: string;
  readonly tagline: string;
  readonly accentColor: string;
  readonly pillOne: string;
  readonly pillTwo: string;
  readonly pillThree: string;
  readonly footerNote: string;
  readonly particleTheme?: ParticleTheme;
  readonly style?: React.CSSProperties;
};

const TrailerClimaxCardInner: React.FC<TrailerClimaxCardProps> = ({
  artFile,
  videoFile,
  crestFile,
  title,
  tagline,
  accentColor,
  pillOne,
  pillTwo,
  pillThree,
  footerNote,
  style,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  return (
    <Interactive.Div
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
      {videoFile ? (
        <AbsoluteFill style={{backgroundColor: '#05070B', overflow: 'hidden'}}>
          <Video
            name="Climax Video Backdrop"
            src={staticFile(videoFile)}
            muted
            loop
            premountFor={fps}
            objectFit="cover"
            style={{
              width: '100%',
              height: '100%',
              opacity: 0.44,
              scale: interpolate(frame, [0, 120], [1.06, 1.0], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
                easing: Easing.bezier(0.25, 0.1, 0.25, 1),
                output: 'perceptual-scale',
              }),
            }}
          />
          <AbsoluteFill
            style={{
              background:
                'radial-gradient(ellipse at center, rgba(5, 7, 12, 0.52) 0%, rgba(5, 7, 12, 0.78) 62%, rgba(4, 6, 10, 0.96) 100%)',
            }}
          />
        </AbsoluteFill>
      ) : artFile ? (
        <ArtBackdrop
          artFile={artFile}
          motion="pull-out"
          scrimSide="center"
          vignetteStrength={0.88}
        />
      ) : null}
      <ImpactFlash peakFrame={4} color={accentColor} maxOpacity={0.28} />

      <div
        style={{
          position: 'absolute',
          inset: 0,
          padding: '132px 144px',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          textAlign: 'center',
          gap: 22,
        }}
      >
        <div
          style={{
            position: 'relative',
            width: 248,
            height: 248,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            scale: interpolate(frame, [4, 28], [0.55, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.spring({damping: 14, stiffness: 120}),
              output: 'perceptual-scale',
            }),
            opacity: interpolate(frame, [2, 16], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            }),
          }}
        >
          <div
            style={{
              position: 'absolute',
              inset: -18,
              borderRadius: '50%',
              border: `2px solid ${accentColor}`,
              opacity: interpolate(frame, [8, 42], [0.85, 0.25], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
              }),
              scale: interpolate(frame, [8, 42], [0.85, 1.18], {
                extrapolateLeft: 'clamp',
                extrapolateRight: 'clamp',
                easing: Easing.bezier(0.16, 1, 0.3, 1),
                output: 'perceptual-scale',
              }),
              boxShadow: `0 0 42px ${accentColor}66`,
            }}
          />
          <div
            style={{
              width: 236,
              height: 236,
              borderRadius: 48,
              overflow: 'hidden',
              border: `2px solid ${accentColor}AA`,
              boxShadow: `0 16px 38px rgba(0, 0, 0, 0.88), 0 0 32px ${accentColor}55`,
              backgroundColor: '#0A0E16',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <Img
              name="Mod Crest"
              src={staticFile(crestFile)}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
              }}
            />
          </div>
        </div>

        <div
          style={{
            fontFamily: DISPLAY_FONT,
            fontSize: 108,
            fontWeight: 900,
            lineHeight: 1.02,
            letterSpacing: 5,
            textTransform: 'uppercase',
            color: '#FFF9EC',
            textShadow: `0 12px 42px rgba(0,0,0,0.95), 0 0 36px ${accentColor}55`,
            opacity: interpolate(frame, [14, 30], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            }),
            scale: interpolate(frame, [14, 34], [1.14, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.bezier(0.16, 1, 0.3, 1),
              output: 'perceptual-scale',
            }),
          }}
        >
          {title}
        </div>

        <div
          style={{
            fontFamily: BODY_FONT,
            fontSize: 46,
            fontWeight: 600,
            color: '#E6EEF8',
            maxWidth: 1320,
            textShadow: '0 6px 24px rgba(0, 0, 0, 0.95)',
            opacity: interpolate(frame, [26, 44], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            }),
            translate: interpolate(frame, [26, 44], ['0px 20px', '0px 0px'], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.bezier(0.16, 1, 0.3, 1),
            }),
          }}
        >
          {tagline}
        </div>

        <div
          style={{
            display: 'flex',
            gap: 24,
            marginTop: 12,
            opacity: interpolate(frame, [42, 62], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            }),
            translate: interpolate(frame, [42, 62], ['0px 18px', '0px 0px'], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.bezier(0.16, 1, 0.3, 1),
            }),
          }}
        >
          {[pillOne, pillTwo, pillThree].map((pill, idx) => (
            <div
              key={idx}
              style={{
                padding: '14px 30px',
                borderRadius: 999,
                backgroundColor: 'rgba(10, 14, 22, 0.82)',
                border: `2px solid ${accentColor}AA`,
                fontFamily: BODY_FONT,
                fontSize: 28,
                fontWeight: 700,
                letterSpacing: 3,
                textTransform: 'uppercase',
                color: '#FBF7ED',
                boxShadow: '0 8px 24px rgba(0, 0, 0, 0.65)',
              }}
            >
              {pill}
            </div>
          ))}
        </div>

        <div
          style={{
            marginTop: 10,
            fontFamily: BODY_FONT,
            fontSize: 28,
            fontWeight: 600,
            letterSpacing: 4,
            textTransform: 'uppercase',
            color: accentColor,
            textShadow: '0 4px 16px rgba(0, 0, 0, 0.95)',
            opacity: interpolate(frame, [56, 76], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            }),
          }}
        >
          {footerNote}
        </div>
      </div>

      <AnamorphicLetterbox accentColor={`${accentColor}80`} />
    </Interactive.Div>
  );
};

const climaxSchema = {
  title: {type: 'text-content', default: 'VALHEIM PARTY SUITE', description: 'Title'},
  tagline: {type: 'text-content', default: 'Four iconic party games inside Valheim.', description: 'Tagline'},
  accentColor: {type: 'color', default: '#F5C542', description: 'Accent color'},
  pillOne: {type: 'text-content', default: 'VALHEIM 1.0', description: 'Badge 1'},
  pillTwo: {type: 'text-content', default: 'FRIENDS & AI BOTS', description: 'Badge 2'},
  pillThree: {type: 'text-content', default: '1-CLICK INSTALL', description: 'Badge 3'},
  footerNote: {type: 'text-content', default: 'FREE MOD FOR VALHEIM 1.0', description: 'Footer CTA'},
} as const satisfies InteractivitySchema;

export const TrailerClimaxCard = Interactive.withSchema({
  Component: TrailerClimaxCardInner,
  componentName: '<TrailerClimaxCard>',
  schema: climaxSchema,
  wrapInSequence: true,
});

type GameplayClipShotProps = {
  readonly videoFile: string;
  readonly trimBeforeFrames?: number;
  readonly sfxVolume?: number;
  readonly cornerTag?: string;
  readonly accentColor?: string;
  readonly letterboxHeight?: number;
  readonly style?: React.CSSProperties;
};

const GameplayClipShotInner: React.FC<GameplayClipShotProps> = ({
  videoFile,
  trimBeforeFrames = 0,
  sfxVolume = 0.9,
  cornerTag = '',
  accentColor = '#F5C542',
  letterboxHeight = 40,
  style,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();

  return (
    <Interactive.Div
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
      <Video
        name="Gameplay Take"
        src={staticFile(videoFile)}
        trimBefore={trimBeforeFrames}
        volume={sfxVolume}
        premountFor={fps}
        objectFit="cover"
        style={{
          width: '100%',
          height: '100%',
        }}
      />
      <AbsoluteFill
        style={{
          pointerEvents: 'none',
          background:
            'radial-gradient(ellipse at center, rgba(0,0,0,0) 60%, rgba(4,6,10,0.34) 100%)',
        }}
      />
      {cornerTag ? (
        <div
          style={{
            position: 'absolute',
            top: letterboxHeight + 28,
            left: 52,
            display: 'flex',
            alignItems: 'center',
            gap: 12,
            padding: '10px 22px',
            borderRadius: 999,
            backgroundColor: 'rgba(6, 9, 15, 0.72)',
            border: `1.5px solid ${accentColor}AA`,
            boxShadow: '0 8px 24px rgba(0, 0, 0, 0.55)',
            opacity: interpolate(frame, [4, 14], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.bezier(0.16, 1, 0.3, 1),
            }),
            translate: interpolate(frame, [4, 14], ['-16px 0px', '0px 0px'], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
              easing: Easing.bezier(0.16, 1, 0.3, 1),
            }),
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
              letterSpacing: 4,
              textTransform: 'uppercase',
              color: '#F7F3E9',
            }}
          >
            {cornerTag}
          </span>
        </div>
      ) : null}
      {letterboxHeight > 0 ? (
        <AnamorphicLetterbox
          accentColor={`${accentColor}38`}
          barHeight={letterboxHeight}
        />
      ) : null}
    </Interactive.Div>
  );
};

const gameplayClipSchema = {
  cornerTag: {type: 'text-content', default: '', description: 'Optional mode pill'},
  accentColor: {type: 'color', default: '#F5C542', description: 'Accent color'},
  sfxVolume: {
    type: 'number',
    default: 0.9,
    min: 0,
    max: 1.5,
    step: 0.05,
    hiddenFromList: false,
    description: 'Gameplay SFX volume',
  },
} as const satisfies InteractivitySchema;

export const GameplayClipShot = Interactive.withSchema({
  Component: GameplayClipShotInner,
  componentName: '<GameplayClipShot>',
  schema: gameplayClipSchema,
  wrapInSequence: true,
});

type SmashCutIntertitleProps = {
  readonly line: string;
  readonly accentColor: string;
  readonly style?: React.CSSProperties;
};

const SmashCutIntertitleInner: React.FC<SmashCutIntertitleProps> = ({
  line,
  accentColor,
  style,
}) => {
  const frame = useCurrentFrame();

  return (
    <Interactive.Div
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        backgroundColor: '#05070B',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        overflow: 'hidden',
        ...style,
      }}
    >
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse at center, ${accentColor}26 0%, rgba(5, 7, 11, 0.92) 64%, #04060A 100%)`,
        }}
      />
      <ImpactFlash peakFrame={0} color={accentColor} maxOpacity={0.22} />
      <div
        style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          gap: 24,
          padding: '0 120px',
          textAlign: 'center',
          opacity: interpolate(frame, [0, 6], [0, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          }),
          scale: interpolate(frame, [0, 12], [1.12, 1.0], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: Easing.bezier(0.16, 1, 0.3, 1),
            output: 'perceptual-scale',
          }),
        }}
      >
        <div
          style={{
            width: 140,
            height: 3,
            borderRadius: 2,
            backgroundColor: accentColor,
            boxShadow: `0 0 22px ${accentColor}`,
          }}
        />
        <div
          style={{
            fontFamily: DISPLAY_FONT,
            fontSize: 104,
            fontWeight: 900,
            lineHeight: 1.06,
            letterSpacing: 6,
            textTransform: 'uppercase',
            color: '#FFF9EC',
            textShadow: `0 12px 42px rgba(0,0,0,0.95), 0 0 32px ${accentColor}44`,
          }}
        >
          {line}
        </div>
        <div
          style={{
            width: 140,
            height: 3,
            borderRadius: 2,
            backgroundColor: accentColor,
            boxShadow: `0 0 22px ${accentColor}`,
          }}
        />
      </div>
      <AnamorphicLetterbox accentColor={`${accentColor}55`} barHeight={40} />
    </Interactive.Div>
  );
};

const smashCutSchema = {
  line: {type: 'text-content', default: 'HIDE AS ANYTHING', description: 'Smash-cut text'},
  accentColor: {type: 'color', default: '#F5C542', description: 'Accent color'},
} as const satisfies InteractivitySchema;

export const SmashCutIntertitle = Interactive.withSchema({
  Component: SmashCutIntertitleInner,
  componentName: '<SmashCutIntertitle>',
  schema: smashCutSchema,
  wrapInSequence: true,
});
