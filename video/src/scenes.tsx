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
export const Cold3: React.FC = () => (
  <Field bg={C.paper}>
    <Stagger text="A typical fraud costs $104,000 and runs 12 months before it is found." accent="$104,000 12 months" color={C.ink} accentColor={C.risk} size={84} start={4} />
    <Source text="Median case, ACFE Report to the Nations, 2026" color={C.grey} at={26} />
  </Field>
);

// ---- the reveal: three records that each look fine join into one path that ends at the money --------------------
// Facts from the sample data: DEC-0001 (history.csv), V-025 (vendors.csv), Lena's six payments (python -m eidetic scan).
export const REVEAL = 330;
const RECORDS = [
  { sys: 'ACCESS TICKET', when: 'DEC-0001 · 10 Mar 2026', what: 'Lena Fischer gets Payment Approver', note: '"Cover while the AP lead was on leave"' },
  { sys: 'SUPPLIER MASTER', when: '12 Mar 2026', what: 'Brightwater Freight Services added', note: 'Created by Lena Fischer' },
  { sys: 'PAYMENT RUNS', when: '17 Mar to 7 Apr 2026', what: '6 payments to Brightwater', note: 'Each under the $5,000 check · released by Lena Fischer' },
];
export const Reveal: React.FC = () => {
  const f = useCurrentFrame();
  const join = ramp(f, 112, 40, EASE.smooth), dim = ramp(f, 178, 16, EASE.out);
  const money = Math.round(29_375 * ramp(f, 186, 40, EASE.out));
  const X = [180, 710, 1240], W = 500, TOP = 210, H = 290, NODE = { x: 960, y: 610 };
  const name = (s: string) => s.split('Lena Fischer').flatMap((part, i) => i ? [<span key={i} style={{ color: join > 0.05 ? C.riskOnInk : undefined, fontWeight: join > 0.05 ? 600 : undefined }}>Lena Fischer</span>, part] : [part]);
  return (
    <AbsoluteFill>
      <Backdrop />
      <div style={{ position: 'absolute', top: 110, width: '100%', textAlign: 'center', fontFamily: FONTS.mono, fontSize: 26, letterSpacing: '0.18em', color: 'rgba(255,255,255,0.62)', opacity: ramp(f, 0, 12, EASE.out) }}>
        THREE RECORDS · THREE SYSTEMS · <span style={{ color: C.riskOnInk }}>EACH ONE LOOKS FINE</span>
      </div>
      <svg width={1920} height={1080} style={{ position: 'absolute', inset: 0 }}>
        {X.map((x, i) => {
          const sx = x + W / 2, sy = TOP + H;
          const d = `M ${sx} ${sy} C ${sx} ${sy + 80}, ${NODE.x} ${NODE.y - 90}, ${NODE.x} ${NODE.y - 22}`;
          return <path key={i} d={d} fill="none" stroke={C.risk} strokeWidth={4} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - join} opacity={1 - dim} />;
        })}
        <circle cx={NODE.x} cy={NODE.y} r={22 * ramp(f, 140, 14, EASE.snappy)} fill={C.risk} opacity={1 - dim} />
      </svg>
      <div style={{ position: 'absolute', left: 0, top: NODE.y + 34, width: '100%', textAlign: 'center', fontFamily: FONTS.body, fontSize: 34, fontWeight: 600, color: C.white, opacity: ramp(f, 146, 12, EASE.out) * (1 - dim) }}>
        One person
      </div>
      {RECORDS.map((r, i) => {
        const k = ramp(f, 10 + i * 30, 16, EASE.snappy);
        return (
          <div key={i} style={{ position: 'absolute', left: X[i], top: TOP, width: W, height: H, boxSizing: 'border-box', background: C.paper, borderRadius: 10, padding: '26px 30px',
            boxShadow: '0 30px 80px rgba(0,0,0,0.5)', opacity: k * (1 - 0.6 * dim), transform: `translateY(${((1 - k) * 40).toFixed(1)}px)` }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontFamily: FONTS.mono, fontSize: 20, letterSpacing: '0.12em', color: C.grey }}>
              <span>{r.sys}</span>
              <span style={{ color: join > 0.5 ? C.risk : '#3f7d4f' }}>{join > 0.5 ? '● SAME PERSON' : '✓ OK'}</span>
            </div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 22, color: C.grey, marginTop: 22 }}>{r.when}</div>
            <div style={{ fontFamily: FONTS.body, fontSize: 36, fontWeight: 600, color: C.ink, lineHeight: 1.15, marginTop: 10 }}>{name(r.what)}</div>
            <div style={{ fontFamily: FONTS.body, fontSize: 24, color: C.grey, lineHeight: 1.3, marginTop: 14 }}>{name(r.note)}</div>
          </div>
        );
      })}
      <div style={{ position: 'absolute', top: 560, width: '100%', textAlign: 'center', opacity: ramp(f, 182, 12, EASE.out) }}>
        <div style={{ fontFamily: FONTS.mono, fontSize: 200, color: C.riskOnInk, letterSpacing: '-0.04em', lineHeight: 1 }}>${money.toLocaleString('en-US')}</div>
        <div style={{ marginTop: 26 }}><Stagger text="paid to a supplier Lena created, by Lena." accent="Lena created by" color={C.white} accentColor={C.riskOnInk} size={54} start={214} weight={400} /></div>
      </div>
    </AbsoluteFill>
  );
};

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
// Claude Code using the graph through Relate's MCP server. Every line is from the real run recorded in eval/agent_run.md
// (claude-sonnet-5-5, 2026-12-10): one read_cypher call, 12.6 s; the answer matches `python -m eidetic scan`.
export const AGENT = 300;
const ASK = 'Does Ibrahim Nasser hold both halves of any forbidden pair today?';
const CYPHER = [
  "MATCH (p:Person {name:'Ibrahim Nasser'})",
  'MATCH path=(p)-[:MEMBER_OF*0..]->(h)-[hr:HAS_ROLE]->(r:Role)',
  '      -[:GRANTS]->(pm:Permission)-[:PART_OF]->(k:Risk)',
  "WHERE hr.since <= date('2026-12-10') AND (hr.expires IS NULL OR ...)",
];
const ANSWER: [string, string][] = [
  ['Yes: ', 'Self-granted access (RISK-06)'],
  ['Manage group membership: ', 'Ibrahim → Infrastructure → IT Admin'],
  ['Release bank payments: ', 'Ibrahim → Cash Desk → Treasury → Treasury Operator'],
];
export const Agent: React.FC = () => {
  const f = useCurrentFrame();
  const typed = ASK.slice(0, Math.round(ASK.length * ramp(f, 10, 50, EASE.smooth)));
  const mono = { fontFamily: FONTS.mono } as const;
  return (
    <AbsoluteFill>
      <Backdrop />
      <AbsoluteFill style={{ padding: '90px 200px', justifyContent: 'center' }}>
        <div style={{ ...mono, fontSize: 26, letterSpacing: '0.18em', color: C.riskOnInk, marginBottom: 18, opacity: ramp(f, 0, 12, EASE.out) }}>CLAUDE CODE · RELATE MCP SERVER · LIVE, READ-ONLY</div>
        <div style={{ fontFamily: FONTS.body, fontSize: 56, fontWeight: 600, color: C.white, marginBottom: 40, opacity: ramp(f, 4, 14, EASE.out) }}>
          An agent asks the graph, <span style={{ color: C.riskOnInk }}>instead of guessing.</span>
        </div>
        <div style={{ background: '#0b0c0f', border: '1px solid rgba(255,255,255,0.14)', borderRadius: 10, padding: '34px 40px' }}>
          <div style={{ ...mono, fontSize: 32, color: C.white, minHeight: 44 }}><span style={{ color: C.riskOnInk }}>&gt; </span>{typed}</div>
          <div style={{ opacity: ramp(f, 70, 12, EASE.out), marginTop: 26 }}>
            <div style={{ ...mono, fontSize: 22, color: 'rgba(255,255,255,0.5)', marginBottom: 10 }}>● relate · read_cypher</div>
            {CYPHER.map((l, i) => (
              <div key={i} style={{ ...mono, fontSize: 25, lineHeight: '36px', whiteSpace: 'pre', color: '#9fc7e8', opacity: ramp(f, 74 + i * 6, 8, EASE.out) }}>{l}</div>
            ))}
          </div>
          <div style={{ marginTop: 28 }}>
            {ANSWER.map(([k, v], i) => (
              <div key={i} style={{ fontFamily: FONTS.body, fontSize: 34, lineHeight: '50px', color: C.white, opacity: ramp(f, 130 + i * 18, 12, EASE.out) }}>
                <span style={{ color: i ? 'rgba(255,255,255,0.7)' : C.riskOnInk, fontWeight: 600 }}>{k}</span>{v}
              </div>
            ))}
          </div>
        </div>
        <div style={{ ...mono, fontSize: 26, color: 'rgba(255,255,255,0.65)', marginTop: 28, opacity: ramp(f, 200, 16, EASE.out) }}>
          One query, two team chains, 12.6 s. Same answer as Eidetic's own scan.
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

export const SCORE = 240;
export const PROOF2 = AGENT + SCORE;
// every number from eval/RESULTS.md, all three setups
const SETUPS = [
  { name: 'Eidetic', sub: 'one Cypher query on Relate', right: 24, secs: '0.012 s', tokens: '0', hi: true },
  { name: 'Claude', sub: 'reading the same files', right: 22, secs: '8 s', tokens: '20,986', hi: false },
  { name: 'Claude', sub: 'with the files and code', right: 24, secs: '18 s', tokens: '69,200', hi: false },
];
export const Scoreboard: React.FC = () => {
  const f = useCurrentFrame();
  const cell = (v: string, hi: boolean, at: number) => (
    <div style={{ fontFamily: FONTS.mono, fontSize: 46, color: hi ? C.riskOnInk : C.white, opacity: ramp(f, at, 12, EASE.out) }}>{v}</div>
  );
  const head = (v: string) => <div style={{ fontFamily: FONTS.mono, fontSize: 22, letterSpacing: '0.14em', color: 'rgba(255,255,255,0.55)' }}>{v}</div>;
  const grid = { display: 'grid', gridTemplateColumns: '1.6fr 1fr 1fr 1fr', alignItems: 'baseline', columnGap: 30 } as const;
  return (
    <AbsoluteFill>
      <Backdrop />
      <AbsoluteFill style={{ padding: '120px 200px', justifyContent: 'center' }}>
        <div style={{ fontFamily: FONTS.mono, fontSize: 26, letterSpacing: '0.18em', color: C.riskOnInk, marginBottom: 18, opacity: ramp(f, 0, 12, EASE.out) }}>MEASURED · 24 TEST REQUESTS · ONE RUN EACH</div>
        <div style={{ fontFamily: FONTS.body, fontSize: 64, fontWeight: 600, color: C.white, marginBottom: 54, opacity: ramp(f, 4, 14, EASE.out) }}>
          24 of 24 right. <span style={{ color: C.riskOnInk }}>No model, no tokens.</span>
        </div>
        <div style={{ ...grid, marginBottom: 20, opacity: ramp(f, 10, 12, EASE.out) }}>{head('')}{head('RIGHT RISKS')}{head('TIME')}{head('TOKENS')}</div>
        {SETUPS.map((s, i) => {
          const at = 18 + i * 16;
          return (
            <div key={i} style={{ ...grid, padding: '22px 0', borderTop: '1px solid rgba(255,255,255,0.14)', opacity: ramp(f, at - 4, 10, EASE.out) }}>
              <div style={{ fontFamily: FONTS.body, fontSize: 40, color: C.white, fontWeight: s.hi ? 600 : 400 }}>
                {s.name} <span style={{ fontSize: 30, color: 'rgba(255,255,255,0.6)', fontWeight: 400 }}>{s.sub}</span>
              </div>
              {cell(`${s.right}/24`, s.hi, at + 4)}{cell(s.secs, s.hi, at + 8)}{cell(s.tokens, s.hi, at + 12)}
            </div>
          );
        })}
        <div style={{ fontFamily: FONTS.body, fontSize: 34, color: 'rgba(255,255,255,0.86)', opacity: ramp(f, 90, 16, EASE.out), marginTop: 34 }}>
          Reading files alone, Claude missed access <span style={{ color: C.riskOnInk }}>inherited through nested teams</span>.
        </div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 24, color: 'rgba(255,255,255,0.6)', opacity: ramp(f, 120, 16, EASE.out), marginTop: 26 }}>
          Invented company and answer key, written by the same author. Details: eval/RESULTS.md
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
