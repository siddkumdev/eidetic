// The second cut's look: Eidetic's own palette pushed louder. Colour fields for the stakes, the real page as a floating
// card on a warm-dark backdrop, and big phrases in coloured blocks instead of a caption band.
import React from 'react';
import { AbsoluteFill, OffthreadVideo, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { EASE, ramp } from './lib/ease';
import { C, FONTS } from './theme';

const BLOCK = {
  ink: { bg: C.ink, fg: C.white, accent: C.riskOnInk },
  risk: { bg: C.risk, fg: C.white, accent: C.ink },
  ask: { bg: C.ask, fg: C.white, accent: '#ffd9bf' },
} as const;
export type Tone = keyof typeof BLOCK;

// warm dark, two slow glows in the product's two signal colours, and a faint dot grid like graph paper
export const Backdrop: React.FC = () => {
  const f = useCurrentFrame();
  const a = Math.sin(f / 90) * 60, b = Math.cos(f / 110) * 50;
  return (
    <AbsoluteFill style={{ background: '#121317' }}>
      <AbsoluteFill style={{ background: `radial-gradient(900px 700px at ${180 + a}px ${980 + b}px, rgba(213,94,0,0.38), transparent 70%), radial-gradient(1000px 760px at ${1780 - b}px ${80 + a}px, rgba(0,114,178,0.34), transparent 70%)` }} />
      <AbsoluteFill style={{ backgroundImage: 'radial-gradient(rgba(255,255,255,0.07) 1.2px, transparent 1.4px)', backgroundSize: '28px 28px' }} />
    </AbsoluteFill>
  );
};

// the card the footage plays in; tilts up into place when a section starts
export const CARD = { w: 1600, h: 900 };
export const CardFrame: React.FC<{ children: React.ReactNode; enter?: boolean }> = ({ children, enter = true }) => {
  const f = useCurrentFrame();
  const k = enter ? ramp(f, 0, 22, EASE.snappy) : 1;
  return (
    <div style={{ position: 'absolute', left: (1920 - CARD.w) / 2, top: (1080 - CARD.h) / 2 + 18, width: CARD.w, height: CARD.h, borderRadius: 18, overflow: 'hidden', background: C.paper,
      boxShadow: '0 50px 140px rgba(0,0,0,0.6), 0 0 0 1px rgba(255,255,255,0.09)', opacity: k,
      transform: `perspective(2600px) rotateX(${((1 - k) * 10).toFixed(2)}deg) translateY(${((1 - k) * 60).toFixed(1)}px) scale(${(0.94 + 0.06 * k).toFixed(4)})` }}>
      {children}
    </div>
  );
};

export const CardClip: React.FC<{ src: string; zoom: [number, number]; focus: [number, number]; rate?: number }> = ({ src, zoom, focus, rate = 1 }) => {
  const f = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const z = zoom[0] + (zoom[1] - zoom[0]) * ramp(f, 0, durationInFrames, EASE.smooth);
  return <OffthreadVideo src={staticFile(src)} muted playbackRate={rate} style={{ width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${z.toFixed(4)})`, transformOrigin: `${focus[0]}% ${focus[1]}%` }} />;
};

// a running section label in the top margin, like a dossier's running head
export const Head: React.FC<{ n: number; label: string }> = ({ n, label }) => {
  const f = useCurrentFrame();
  const k = ramp(f, 2, 14, EASE.out);
  return (
    <div style={{ position: 'absolute', left: 160, top: 34, fontFamily: FONTS.mono, fontSize: 22, letterSpacing: '0.16em', color: 'rgba(255,255,255,0.62)', opacity: k, textTransform: 'uppercase' }}>
      Eidetic <span style={{ color: C.riskOnInk }}>{String(n).padStart(2, '0')}</span> {label}
    </div>
  );
};

// the line for a beat, in a coloured block that wipes in over the card's lower-left corner
export const Phrase: React.FC<{ text: string; accent?: string; tone?: Tone; hold: number }> = ({ text, accent, tone = 'ink', hold }) => {
  const f = useCurrentFrame();
  const s = BLOCK[tone];
  const wipe = ramp(f, 4, 16, EASE.snappy);
  const out = 1 - ramp(f, hold, 10, EASE.exit);
  const marks = (accent || '').toLowerCase().split(' ').filter(Boolean);
  const words = text.split(' ');
  return (
    <div style={{ position: 'absolute', left: 110, bottom: 34, maxWidth: 1500, opacity: out, clipPath: `inset(0 ${((1 - wipe) * 100).toFixed(1)}% 0 0)`,
      background: s.bg, padding: '22px 34px 24px', borderRadius: 6, boxShadow: '0 24px 60px rgba(0,0,0,0.45)' }}>
      <div style={{ fontFamily: FONTS.body, fontWeight: 600, fontSize: 56, lineHeight: 1.14, letterSpacing: '-0.015em', color: s.fg, display: 'flex', flexWrap: 'wrap', columnGap: '0.24em' }}>
        {words.map((w, i) => {
          const p = ramp(f, 8 + i * 2.2, 14, EASE.out);
          const hit = marks.includes(w.toLowerCase().replace(/[.,!?:]+$/, ''));
          return <span key={i} style={{ display: 'inline-block', opacity: p, transform: `translateY(${((1 - p) * 18).toFixed(1)}px)`, color: hit ? s.accent : undefined }}>{w}</span>;
        })}
      </div>
    </div>
  );
};

// ---- cold open: the stakes, on colour fields ------------------------------------------------------------------
const Stagger: React.FC<{ text: string; accent?: string; color: string; accentColor: string; size: number; start?: number; weight?: number }> = ({ text, accent, color, accentColor, size, start = 0, weight = 600 }) => {
  const f = useCurrentFrame();
  const marks = (accent || '').toLowerCase().split(' ');
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'center', columnGap: '0.24em', fontFamily: FONTS.body, fontWeight: weight, fontSize: size, lineHeight: 1.12, letterSpacing: '-0.02em', color, maxWidth: 1500 }}>
      {text.split(' ').map((w, i) => {
        const p = ramp(f, start + i * 2.5, 16, EASE.out);
        const hit = marks.includes(w.toLowerCase().replace(/[.,!?:]+$/, ''));
        return <span key={i} style={{ display: 'inline-block', opacity: p, transform: `translateY(${((1 - p) * 26).toFixed(1)}px)`, filter: p > 0.99 ? undefined : `blur(${((1 - p) * 8).toFixed(1)}px)`, color: hit ? accentColor : undefined }}>{w}</span>;
      })}
    </div>
  );
};
const Source: React.FC<{ text: string; color: string; at: number }> = ({ text, color, at }) => {
  const k = ramp(useCurrentFrame(), at, 14, EASE.out);
  return <div style={{ position: 'absolute', bottom: 70, width: '100%', textAlign: 'center', fontFamily: FONTS.mono, fontSize: 24, letterSpacing: '0.06em', color, opacity: k }}>{text}</div>;
};
const Field: React.FC<{ bg: string; children: React.ReactNode }> = ({ bg, children }) => {
  const k = ramp(useCurrentFrame(), 0, 10, EASE.snappy);
  return <AbsoluteFill style={{ background: bg, justifyContent: 'center', alignItems: 'center', transform: `translateY(${((1 - k) * 40).toFixed(1)}px)` }}>{children}</AbsoluteFill>;
};

export const COLD_CARD = 84;
export const Cold1: React.FC = () => (
  <Field bg={C.risk}>
    <Stagger text="One person ran both sides of a city's money." accent="both sides" color={C.white} accentColor={C.ink} size={96} start={4} />
  </Field>
);
export const Cold2: React.FC = () => {
  const f = useCurrentFrame();
  const n = Math.round(53_700_000 * ramp(f, 4, 46, EASE.out));
  return (
    <Field bg={C.ink}>
      <div style={{ fontFamily: FONTS.mono, fontSize: 190, color: C.riskOnInk, letterSpacing: '-0.04em' }}>${n.toLocaleString('en-US')}</div>
      <div style={{ marginTop: 18 }}><Stagger text="taken over 20 years before anyone noticed." accent="20 years" color={C.white} accentColor={C.riskOnInk} size={60} start={24} weight={400} /></div>
      <Source text="Rita Crundwell, Dixon, Illinois · US Department of Justice, 2013" color="rgba(255,255,255,0.55)" at={30} />
    </Field>
  );
};
export const Cold3: React.FC = () => (
  <Field bg={C.paper}>
    <Stagger text="A typical fraud costs $104,000 and runs 12 months before it is found." accent="$104,000 12 months" color={C.ink} accentColor={C.risk} size={84} start={4} />
    <Source text="Median case, ACFE Report to the Nations, 2026" color={C.grey} at={26} />
  </Field>
);

// ---- title: the word lands, a vermilion rule wipes under it --------------------------------------------------
export const TITLE2 = 78;
export const TitleCard: React.FC = () => {
  const f = useCurrentFrame();
  const rule = ramp(f, 14, 18, EASE.snappy);
  const sub = ramp(f, 22, 16, EASE.out);
  const eyebrow = ramp(f, 4, 16, EASE.out);
  return (
    <AbsoluteFill style={{ background: C.ink, justifyContent: 'center', alignItems: 'center' }}>
      <div style={{ fontFamily: FONTS.mono, fontSize: 28, letterSpacing: `${(0.22 + (1 - eyebrow) * 0.3).toFixed(3)}em`, color: C.riskOnInk, opacity: eyebrow, marginBottom: 26 }}>ACCESS REVIEW WITH A MEMORY</div>
      <div style={{ display: 'flex', fontFamily: FONTS.body, fontWeight: 600, fontSize: 250, letterSpacing: '-0.02em', color: C.white, lineHeight: 1 }}>
        {'EIDETIC'.split('').map((ch, i) => {
          const p = ramp(f, i * 2, 16, EASE.snappy);
          return <span key={i} style={{ display: 'inline-block', opacity: p, transform: `translateY(${((1 - p) * 70).toFixed(1)}px) scale(${(1.15 - 0.15 * p).toFixed(3)})` }}>{ch}</span>;
        })}
      </div>
      <div style={{ width: `${(rule * 1000).toFixed(0)}px`, height: 10, background: C.risk, margin: '30px 0 34px' }} />
      <div style={{ fontFamily: FONTS.body, fontSize: 48, color: 'rgba(255,255,255,0.86)', opacity: sub, transform: `translateY(${((1 - sub) * 14).toFixed(1)}px)` }}>
        Catch it before you grant it. <span style={{ color: C.riskOnInk }}>Catch it after.</span>
      </div>
    </AbsoluteFill>
  );
};

// ---- proof: the measured numbers as a scoreboard ---------------------------------------------------------------
export const PROOF2 = 186;
export const Scoreboard: React.FC = () => {
  const f = useCurrentFrame();
  const row = (label: string, score: number, color: string, at: number) => {
    const k = ramp(f, at, 30, EASE.out), shown = Math.round(score * k);
    return (
      <div style={{ marginBottom: 46, opacity: ramp(f, at - 6, 10, EASE.out) }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontFamily: FONTS.body, fontSize: 44, color: C.white, marginBottom: 14 }}>
          <span>{label}</span><span style={{ fontFamily: FONTS.mono, color }}>{shown} / 24</span>
        </div>
        <div style={{ height: 26, background: 'rgba(255,255,255,0.1)', borderRadius: 3 }}>
          <div style={{ width: `${((score / 24) * 100 * k).toFixed(2)}%`, height: '100%', background: color, borderRadius: 3 }} />
        </div>
      </div>
    );
  };
  const note = ramp(f, 64, 16, EASE.out), last = ramp(f, 96, 16, EASE.out);
  return (
    <AbsoluteFill>
      <Backdrop />
      <AbsoluteFill style={{ padding: '150px 240px', justifyContent: 'center' }}>
        <div style={{ fontFamily: FONTS.mono, fontSize: 26, letterSpacing: '0.18em', color: C.riskOnInk, marginBottom: 44, opacity: ramp(f, 0, 12, EASE.out) }}>MEASURED · 24 TEST REQUESTS</div>
        {row('Claude, reading the same files', 22, '#9aa0a8', 8)}
        {row('Eidetic, one Cypher query on Relate', 24, C.risk, 26)}
        <div style={{ fontFamily: FONTS.body, fontSize: 40, color: 'rgba(255,255,255,0.86)', opacity: note, marginTop: 4 }}>
          Both misses: access <span style={{ color: C.riskOnInk }}>inherited through nested teams</span>.
        </div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 28, color: 'rgba(255,255,255,0.6)', opacity: last, marginTop: 40 }}>
          Graph vs plain-Python reference: 300 people × 46 dates, 0 differences.
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
