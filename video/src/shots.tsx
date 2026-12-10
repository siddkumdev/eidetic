// Shot recipe adapted from video-shotcraft (Apache-2.0, github.com/Vincentwei1021/video-shotcraft): grain-dissolve (outro).
// The tuning (curves, beats) is the original's; the content, fonts and colours are Eidetic's.
import React, { useId } from 'react';
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from 'remotion';
import { EASE, E, ramp, rand, seg } from './lib/ease';
import { C, FONTS } from './theme';

// ---- grain-dissolve outro ---------------------------------------------------------------------------------
// The tagline breaks into grains that settle into the EIDETIC wordmark (turbulence + displacement).
export const OUTRO_DURATION = 240;
export const Outro: React.FC<{ dark?: boolean }> = ({ dark = false }) => {
  const ink = dark ? C.white : C.ink, soft = dark ? 'rgba(255,255,255,0.62)' : C.grey;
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
  const credits = ramp(f, Math.round(0.5 * durationInFrames), 24, EASE.out);
  const SAND = Array.from({ length: 160 }, (_, i) => {
    const r = (k: number) => rand(i * 13.7 + k * 101.3);
    const ang = r(3) * Math.PI * 2;
    return { hx: 380 + r(1) * 1160, hy: 470 + r(2) * 70, dx: Math.cos(ang) * (30 + r(4) * 90), dy: Math.sin(ang) * (20 + r(5) * 50), tx: 640 + r(6) * 640, ty: 470 + r(7) * 110, size: 1.2 + r(8) * 2.4, alpha: 0.3 + r(9) * 0.6, lag: r(10) * 0.05 };
  });
  return (
    <AbsoluteFill style={{ background: dark ? '#121317' : C.paper }}>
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
            <text x={960} y={530} textAnchor="middle" fontFamily="IBM Plex Sans" fontWeight={600} fontSize={68} fill={ink} opacity={tagA}>
              Decide once. <tspan fill={dark ? C.riskOnInk : C.risk}>Remember why.</tspan>
            </text>
          )}
          {markA > 0.01 && (
            <text x={960} y={575} textAnchor="middle" fontFamily="IBM Plex Sans" fontWeight={600} fontSize={160} letterSpacing={-2} fill={ink} opacity={markA} transform={`translate(960 530) scale(${markScale}) translate(-960 -530)`}>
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
        <div style={{ fontFamily: FONTS.body, fontSize: 38, color: ink }}>Built on Relate, the embedded graph database by Neo4j</div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 30, color: soft, marginTop: 16 }}>github.com/siddkumdev/eidetic</div>
        <div style={{ fontFamily: FONTS.body, fontSize: 26, color: soft, marginTop: 30 }}>Real footage of the app. The company, its people and its payments are invented.</div>
      </div>
    </AbsoluteFill>
  );
};
