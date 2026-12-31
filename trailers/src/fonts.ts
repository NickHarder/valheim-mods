import {loadFont as loadCinzel} from '@remotion/google-fonts/Cinzel';
import {loadFont as loadInter} from '@remotion/google-fonts/Inter';

const cinzel = loadCinzel('normal', {
  weights: ['700', '900'],
  subsets: ['latin'],
});

const inter = loadInter('normal', {
  weights: ['400', '600', '700'],
  subsets: ['latin'],
});

export const DISPLAY_FONT = cinzel.fontFamily;
export const BODY_FONT = inter.fontFamily;
