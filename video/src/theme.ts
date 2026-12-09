// The video's look comes from the product (video-shotcraft rule: the film grows out of the product's own design):
// Eidetic's paper and ink, request blue and conflict vermilion, and its IBM Plex typefaces (OFL, eidetic/static/fonts).
import { continueRender, delayRender, staticFile } from 'remotion';

export const C = {
  paper: '#f5f4f0',
  sheet: '#ffffff',
  ink: '#14161a',
  inkDeep: '#0d0f12',
  grey: '#5d6168',
  ask: '#0072b2',
  risk: '#d55e00',
  riskOnInk: '#ff9152', // vermilion lifted so it reads on the dark caption band
  white: '#ffffff',
  white2: 'rgba(255,255,255,0.78)',
};

export const FONTS = {
  title: '"IBM Plex Sans", "Segoe UI", sans-serif',
  body: '"IBM Plex Sans", "Segoe UI", sans-serif',
  mono: '"IBM Plex Mono", Consolas, monospace',
};

const faces: [string, string, FontFaceDescriptors][] = [
  ['IBM Plex Sans', 'fonts/ibm-plex-sans-latin-400-normal.woff2', { weight: '400' }],
  ['IBM Plex Sans', 'fonts/ibm-plex-sans-latin-600-normal.woff2', { weight: '600' }],
  ['IBM Plex Mono', 'fonts/ibm-plex-mono-latin-400-normal.woff2', { weight: '400' }],
];

let started = false;
export const loadFonts = () => {
  if (started || typeof document === 'undefined') return;
  started = true;
  const h = delayRender('fonts');
  Promise.all(
    faces.map(([family, file, desc]) => {
      const f = new FontFace(family, `url(${staticFile(file)})`, desc);
      return f.load().then((loaded) => document.fonts.add(loaded));
    }),
  )
    .then(() => continueRender(h))
    .catch((e) => {
      console.error(e);
      continueRender(h);
    });
};
