// Shot recipes adapted from video-shotcraft (Apache-2.0, github.com/Vincentwei1021/video-shotcraft):
// text-as-mask (opening), blur-slide (captions), grain-dissolve (outro).
// The tuning (curves, staggers, beats) is the original's; the content, fonts and colours are Eidetic's.
import React, { useEffect, useId, useState } from 'react';
import { AbsoluteFill, OffthreadVideo, continueRender, delayRender, interpolate, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { EASE, E, bezier, ramp, rand, seg } from './lib/ease';
import { C, FONTS } from './theme';

// ---- footage ------------------------------------------------------------------------------------------
// A clip of the recorded run (record.mjs): the real page, driven like a person would.
// focus: where in the frame (percent) a slow push-in heads, so the app's own text becomes readable
export const Clip: React.FC<{ src: string; zoom?: [number, number]; focus?: [number, number] }> = ({ src, zoom, focus = [50, 50] }) => {
  const f = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const z = zoom ? zoom[0] + (zoom[1] - zoom[0]) * ramp(f, 0, durationInFrames, EASE.smooth) : 1;
  return (
    <AbsoluteFill style={{ background: C.paper, overflow: 'hidden' }}>
      <OffthreadVideo src={staticFile(src)} muted style={{ width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${z.toFixed(4)})`, transformOrigin: `${focus[0]}% ${focus[1]}%` }} />
    </AbsoluteFill>
  );
};

// ---- blur-slide caption -------------------------------------------------------------------------------
type Word = { text: string; start: number; dur: number; style?: React.CSSProperties };
const Words: React.FC<{ words: Word[]; frame: number; dy: number; blur: number; style: React.CSSProperties }> = ({ words, frame, dy, blur, style }) => (
  <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'center', alignItems: 'baseline', columnGap: '0.26em', ...style }}>
    {words.map((w, i) => {
      const p = ramp(frame, w.start, w.dur, EASE.out);
      return (
        <span key={i} style={{ display: 'inline-block', opacity: p, transform: `translateY(${((1 - p) * dy).toFixed(2)}px)`, filter: p >= 0.999 ? undefined : `blur(${((1 - p) * blur).toFixed(2)}px)`, ...w.style }}>
          {w.text}
        </span>
      );
    })}
  </div>
);

// A lower-third caption on a soft ink band, so it reads on the light page: a mono kicker, a rule, then the line.
export const Caption: React.FC<{ kicker?: string; line: string; accent?: string; start?: number; hold: number }> = ({ kicker, line, accent, start = 6, hold }) => {
  const f = useCurrentFrame();
  const words: Word[] = line.split(' ').map((t, i) => ({
    text: t, start: start + 6 + i * 4, dur: 22,
    style: accent && t.replace(/[.,!?]/g, '') === accent ? { color: C.riskOnInk } : undefined,
  }));
  const end = start + hold;
  const out = 1 - ramp(f, end, 12, EASE.exit);
  const band = ramp(f, 0, 14, EASE.out);
  const rule = ramp(f, start, 24, EASE.snappy);
  const k = ramp(f, start, 18, EASE.out);
  return (
    <AbsoluteFill style={{ justifyContent: 'flex-end', alignItems: 'center', paddingBottom: 92, opacity: out, pointerEvents: 'none' }}>
      <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, height: 440, opacity: band, background: 'linear-gradient(0deg, rgba(13,15,18,0.92) 0%, rgba(13,15,18,0.78) 55%, rgba(13,15,18,0) 100%)' }} />
      <div style={{ position: 'relative', textAlign: 'center' }}>
        {kicker && (
          <div style={{ display: 'inline-block', fontFamily: FONTS.mono, fontSize: 26, letterSpacing: `${(0.2 - 0.08 * k).toFixed(3)}em`, color: C.riskOnInk, opacity: k, marginBottom: 14, textTransform: 'uppercase', background: 'rgba(13,15,18,0.88)', padding: '4px 14px 4px 18px', borderRadius: 3 }}>
            {kicker}
          </div>
        )}
        <div style={{ width: `${(rule * 200).toFixed(1)}px`, height: 2, margin: '0 auto 20px', background: `linear-gradient(90deg, transparent, ${C.riskOnInk}, transparent)` }} />
        <Words words={words} frame={f} dy={30} blur={12} style={{ fontFamily: FONTS.body, fontSize: 64, fontWeight: 600, letterSpacing: '-0.01em', color: C.white, textShadow: '0 2px 16px rgba(0,0,0,0.5)', maxWidth: 1560, lineHeight: 1.18 }} />
      </div>
    </AbsoluteFill>
  );
};

// ---- text-as-mask title ---------------------------------------------------------------------------------
// The route seen through the letters of EIDETIC; the letters breathe in, then rush into the footage.
// Beats are the original card's (165 f): in 0-18, drift 18-96, breath 96-104, rush 104-128, land 132.
export const TITLE_DURATION = 165;
const WORD = 'EIDETIC';
const FS = 300;
const BASE_Y = 640;
// the mask is an SVG image, which cannot see the page's fonts, so it carries IBM Plex Sans inside it
const useEmbeddedFont = () => {
  const [css, setCss] = useState<string | null>(null);
  const [h] = useState(() => delayRender('mask font'));
  useEffect(() => {
    fetch(staticFile('fonts/ibm-plex-sans-latin-600-normal.woff2'))
      .then((r) => r.arrayBuffer())
      .then((buf) => {
        let s = '';
        new Uint8Array(buf).forEach((b) => { s += String.fromCharCode(b); });
        setCss(`@font-face{font-family:P;font-weight:600;src:url(data:font/woff2;base64,${btoa(s)}) format('woff2')}`);
        continueRender(h);
      })
      .catch((e) => { console.error(e); setCss(''); continueRender(h); });
  }, [h]);
  return css;
};
const textSvg = (fill: string, css: string) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080"><style>${css}</style><text x="960" y="${BASE_Y}" font-family="P, Segoe UI, sans-serif" font-size="${FS}" font-weight="600" letter-spacing="-4" text-anchor="middle" fill="${fill}">${WORD}</text></svg>`;

export const TITLE_ORIGIN: [number, number] = [588, 545]; // inside the first I's stem; measured on a rendered still

export const TitleMask: React.FC<{ src: string }> = ({ src }) => {
  const f = useCurrentFrame();
  const uid = useId().replace(/[^a-zA-Z0-9]/g, '');
  const css = useEmbeddedFont();
  const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;
  const OX = TITLE_ORIGIN[0], OY = TITLE_ORIGIN[1], MAX_S = 46;
  const intro = ramp(f, 0, 18, EASE.snappy);
  const wipe = ramp(f, 0, 16, EASE.out);
  const introS = 1.04 - 0.04 * intro;
  const breath = ramp(f, 96, 8, EASE.swift);
  const rush = Math.pow(ramp(f, 104, 24, EASE.linear), 1.8);
  const s0 = introS * (1 - 0.035 * breath);
  const S = s0 * Math.pow(MAX_S / s0, rush);
  const cdx = (960 - OX) * rush, cdy = (540 - OY) * rush;
  const wrapT = `translate(${cdx.toFixed(2)}px, ${cdy.toFixed(2)}px) scale(${S})`;
  const innerT = `scale(${1 / S}) translate(${(-cdx).toFixed(2)}px, ${(-cdy).toFixed(2)}px)`;
  const drift = ramp(f, 18, 78, bezier(0.3, 0, 0.7, 1));
  const land = ramp(f, 104, 28, EASE.snappy);
  const dx = (90 - 180 * drift) * (1 - land);
  const plateS = 1.22 + (1 - 1.22) * land;
  const cover = interpolate(rush, [0.86, 0.95], [0, 1], clamp);
  const shadowA = 1 - interpolate(rush, [0, 0.25], [0, 1], clamp);
  const eyebrow = ramp(f, 6, 20, EASE.out);
  const sub = ramp(f, 14, 18, EASE.out);
  const out = 1 - ramp(f, 96, 10, EASE.exit);
  if (css === null) return <AbsoluteFill style={{ background: C.paper }} />;
  const mask = `url("data:image/svg+xml,${encodeURIComponent(textSvg('white', css))}")`;
  const shadowSvg = `data:image/svg+xml,${encodeURIComponent(textSvg(C.ink, css))}`;
  const clipBottom = `inset(0 0 ${((1 - wipe) * (1080 - BASE_Y + FS * 0.72)).toFixed(1)}px 0)`;
  // inside the letters the page is shown inverted (dark, lines light) so the word reads; normal once it fills the frame
  const plate = (dark: boolean) => (
    <div style={{ position: 'absolute', inset: 0, transform: `translateX(${dx.toFixed(2)}px) scale(${plateS.toFixed(4)})`, filter: dark ? 'invert(1) hue-rotate(180deg) contrast(1.1)' : undefined }}>
      <Clip src={src} />
    </div>
  );
  return (
    <AbsoluteFill key={uid} style={{ background: C.paper, overflow: 'hidden' }}>
      {/* a soft ink shadow under the letters so the light footage inside them reads as cut-out type */}
      <img src={shadowSvg} style={{ position: 'absolute', left: 0, top: 0, width: 1920, height: 1080, opacity: 0.35 * shadowA * intro, filter: 'blur(18px)', transform: `${wrapT} translateY(10px)`, transformOrigin: `${OX}px ${OY}px`, clipPath: clipBottom }} />
      <div style={{ position: 'absolute', inset: 0, background: C.ink, transform: wrapT, transformOrigin: `${OX}px ${OY}px`, clipPath: clipBottom, WebkitMaskImage: mask, maskImage: mask, WebkitMaskRepeat: 'no-repeat', maskRepeat: 'no-repeat', WebkitMaskSize: '1920px 1080px', maskSize: '1920px 1080px' }}>
        <div style={{ position: 'absolute', inset: 0, transform: innerT, transformOrigin: `${OX}px ${OY}px` }}>{plate(true)}</div>
      </div>
      {cover > 0 && <div style={{ position: 'absolute', inset: 0, opacity: cover }}>{plate(false)}</div>}
      <div style={{ position: 'absolute', top: 258, width: '100%', textAlign: 'center', opacity: eyebrow * out, fontFamily: FONTS.mono, fontSize: 30, color: C.risk, letterSpacing: `${(0.22 + (1 - eyebrow) * 0.3).toFixed(3)}em` }}>
        ACCESS REVIEW WITH A MEMORY
      </div>
      <div style={{ position: 'absolute', top: BASE_Y + 64, width: '100%', textAlign: 'center', fontFamily: FONTS.body, fontSize: 44, color: C.ink, opacity: sub * out, transform: `translateY(${((1 - sub) * 16).toFixed(2)}px)` }}>
        See what access combines with, <span style={{ color: C.risk }}>and what you decided last time.</span>
      </div>
    </AbsoluteFill>
  );
};

// ---- grain-dissolve outro ---------------------------------------------------------------------------------
// The tagline breaks into grains that settle into the EIDETIC wordmark (turbulence + displacement).
export const OUTRO_DURATION = 180;
export const Outro: React.FC = () => {
  const f = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const t = Math.min(1, f / Math.max(1, durationInFrames - 1));
  const uid = useId().replace(/[^a-zA-Z0-9]/g, '');
  const tagIn = seg(t, 0.0, 0.08, E.outCubic);
  const burst = seg(t, 0.3, 0.42, E.outCubic);
  const cond = seg(t, 0.47, 0.6, E.inOutCubic);
  const lock = seg(t, 0.56, 0.72, E.outCubic);
  const boil = Math.floor(t * 46);
  const tagA = tagIn * (1 - cond);
  const markA = cond;
  const markScale = 1 + 0.06 * (1 - lock);
  const credits = ramp(f, Math.round(0.7 * durationInFrames), 24, EASE.out);
  const SAND = Array.from({ length: 160 }, (_, i) => {
    const r = (k: number) => rand(i * 13.7 + k * 101.3);
    const ang = r(3) * Math.PI * 2;
    return { hx: 380 + r(1) * 1160, hy: 470 + r(2) * 70, dx: Math.cos(ang) * (30 + r(4) * 90), dy: Math.sin(ang) * (20 + r(5) * 50), tx: 640 + r(6) * 640, ty: 470 + r(7) * 110, size: 1.2 + r(8) * 2.4, alpha: 0.3 + r(9) * 0.6, lag: r(10) * 0.05 };
  });
  return (
    <AbsoluteFill style={{ background: C.paper }}>
      <svg width={1920} height={1080} style={{ position: 'absolute', inset: 0 }}>
        <defs>
          <filter id={`g${uid}`} x="-20%" y="-150%" width="140%" height="400%" colorInterpolationFilters="sRGB">
            <feTurbulence type="fractalNoise" baseFrequency={0.9 + burst * 0.4} numOctaves={2} seed={boil} result="n" />
            <feDisplacementMap in="SourceGraphic" in2="n" scale={burst * 150 * (1 - lock)} xChannelSelector="R" yChannelSelector="G" result="d" />
            <feGaussianBlur in="d" stdDeviation={burst * 3 * (1 - lock)} />
          </filter>
        </defs>
        <g filter={`url(#g${uid})`}>
          {tagA > 0.01 && (
            <text x={960} y={530} textAnchor="middle" fontFamily="IBM Plex Sans" fontWeight={600} fontSize={68} fill={C.ink} opacity={tagA}>
              Decide once. <tspan fill={C.risk}>Remember why.</tspan>
            </text>
          )}
          {markA > 0.01 && (
            <text x={960} y={575} textAnchor="middle" fontFamily="IBM Plex Sans" fontWeight={600} fontSize={160} letterSpacing={-2} fill={C.ink} opacity={markA} transform={`translate(960 530) scale(${markScale}) translate(-960 -530)`}>
              Eidetic
            </text>
          )}
        </g>
        {SAND.map((s, i) => {
          const away = burst * (1 - cond);
          const pull = seg(cond, s.lag, 1, E.inOutCubic);
          const x = (s.hx + s.dx * away) * (1 - pull) + s.tx * pull;
          const y = (s.hy + s.dy * away) * (1 - pull) + s.ty * pull;
          const a = s.alpha * Math.min(1, burst * 2) * (1 - lock);
          return a > 0.01 ? <circle key={i} cx={x} cy={y} r={s.size} fill={i % 3 ? C.risk : C.ask} opacity={a} /> : null;
        })}
      </svg>
      <div style={{ position: 'absolute', top: 680, width: '100%', textAlign: 'center', opacity: credits, transform: `translateY(${((1 - credits) * 16).toFixed(1)}px)` }}>
        <div style={{ fontFamily: FONTS.body, fontSize: 38, color: C.ink }}>Built on Relate, the embedded graph database by Neo4j</div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 30, color: C.grey, marginTop: 16 }}>github.com/siddkumdev/eidetic</div>
        <div style={{ fontFamily: FONTS.body, fontSize: 26, color: C.grey, marginTop: 30 }}>Real footage of the app. The company and its people are invented.</div>
      </div>
    </AbsoluteFill>
  );
};
