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
export const CARD = { w: 1520, h: 855 };
export const CardFrame: React.FC<{ children: React.ReactNode; enter?: boolean }> = ({ children, enter = true }) => {
  const f = useCurrentFrame();
  const k = enter ? ramp(f, 0, 22, EASE.snappy) : 1;
  return (
    <div style={{ position: 'absolute', left: (1920 - CARD.w) / 2, top: 64, width: CARD.w, height: CARD.h, borderRadius: 18, overflow: 'hidden', background: C.paper,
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
    <div style={{ position: 'absolute', left: 200, top: 22, fontFamily: FONTS.mono, fontSize: 22, letterSpacing: '0.16em', color: 'rgba(255,255,255,0.62)', opacity: k, textTransform: 'uppercase' }}>
      Eidetic <span style={{ color: C.riskOnInk }}>{String(n).padStart(2, '0')}</span> {label}
    </div>
  );
};

// the line for a beat as a subtitle in the band under the card, so it never covers the footage
export const Phrase: React.FC<{ text: string; accent?: string; tone?: Tone; hold: number }> = ({ text, accent, hold }) => {
  const f = useCurrentFrame();
  const k = ramp(f, 3, 10, EASE.out) * (1 - ramp(f, hold, 8, EASE.exit));
  const marks = (accent || '').toLowerCase().split(' ').filter(Boolean);
  return (
    <div style={{ position: 'absolute', left: 200, right: 200, top: 64 + CARD.h + 26, textAlign: 'center', opacity: k,
      fontFamily: FONTS.body, fontWeight: 500, fontSize: 40, lineHeight: 1.25, letterSpacing: '-0.005em', color: C.white }}>
      {text.split(' ').map((w, i) => {
        const hit = marks.includes(w.toLowerCase().replace(/[.,!?:]+$/, ''));
        return <React.Fragment key={i}>{i ? ' ' : ''}<span style={{ color: hit ? C.riskOnInk : undefined }}>{w}</span></React.Fragment>;
      })}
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
// Paced to the voice-over (build_voice.py): each card lands as it is named, the lines join on "Same person", the money counts under its line.
export const REVEAL = 456;
const CARDS = [76, 108, 140], JOIN = 228, DIM = 284;
const RECORDS = [
  { sys: 'ACCESS TICKET', when: 'DEC-0001 · 10 Mar 2026', what: 'Lena Fischer gets Payment Approver', note: '"Cover while the AP lead was on leave"' },
  { sys: 'SUPPLIER MASTER', when: '12 Mar 2026', what: 'Brightwater Freight Services added', note: 'Created by Lena Fischer' },
  { sys: 'PAYMENT RUNS', when: '17 Mar to 7 Apr 2026', what: '6 payments to Brightwater', note: 'Each under the $5,000 check · released by Lena Fischer' },
];
export const Reveal: React.FC = () => {
  const f = useCurrentFrame();
  const join = ramp(f, JOIN, 40, EASE.smooth), dim = ramp(f, DIM, 16, EASE.out);
  const money = Math.round(29_375 * ramp(f, DIM + 8, 40, EASE.out));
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
        <circle cx={NODE.x} cy={NODE.y} r={22 * ramp(f, JOIN + 28, 14, EASE.snappy)} fill={C.risk} opacity={1 - dim} />
      </svg>
      <div style={{ position: 'absolute', left: 0, top: NODE.y + 34, width: '100%', textAlign: 'center', fontFamily: FONTS.body, fontSize: 34, fontWeight: 600, color: C.white, opacity: ramp(f, JOIN + 34, 12, EASE.out) * (1 - dim) }}>
        One person
      </div>
      {RECORDS.map((r, i) => {
        const k = ramp(f, CARDS[i], 16, EASE.snappy);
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
      <div style={{ position: 'absolute', top: 560, width: '100%', textAlign: 'center', opacity: ramp(f, DIM + 4, 12, EASE.out) }}>
        <div style={{ fontFamily: FONTS.mono, fontSize: 200, color: C.riskOnInk, letterSpacing: '-0.04em', lineHeight: 1 }}>${money.toLocaleString('en-US')}</div>
        <div style={{ marginTop: 26 }}><Stagger text="paid to a supplier Lena created, by Lena." accent="Lena created by" color={C.white} accentColor={C.riskOnInk} size={54} start={DIM + 52} weight={400} /></div>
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
export const AGENT = 345;
// eval/agent_incident.md: a real claude -p run through Relate's MCP server and the Eidetic skill, 2026-12-10
const ASK = 'Approve Priya for Payment Approver. Reason: urgent cover.';
const STEPS: [string, string, number][] = [
  ['relate · read_cypher', '(d:Decision)-[:ON]->(:Request)-[:BY]->(p)', 0],
  ['', '(pay:Payment)-[:RUN_BY]->(p), (pay)-[:TO]->(v:Vendor)-[:CREATED_BY]->(p)', 2],
  ['', 'DEC-0001 · Lena Fischer · Brightwater Freight Services', 1],
  ['relate · read_cypher', "(later:Decision)-[:CITES*1..10]->(:Decision {id:'DEC-0001'})", 0],
  ['', 'DEC-0002 → DEC-0001 · DEC-0003 → DEC-0002 → DEC-0001', 1],
  ['eidetic cover', '58 people could take the role with no forbidden pair', 1],
  ['eidetic decide', '--outcome approved --reason "urgent cover"', 0],
];
export const Agent: React.FC = () => {
  const f = useCurrentFrame();
  const typed = ASK.slice(0, Math.round(ASK.length * ramp(f, 10, 40, EASE.smooth)));
  const mono = { fontFamily: FONTS.mono } as const;
  return (
    <AbsoluteFill>
      <Backdrop />
      <AbsoluteFill style={{ padding: '80px 200px', justifyContent: 'center' }}>
        <div style={{ ...mono, fontSize: 26, letterSpacing: '0.18em', color: C.riskOnInk, marginBottom: 18, opacity: ramp(f, 0, 12, EASE.out) }}>CLAUDE CODE · RELATE MCP SERVER · A REAL RUN</div>
        <div style={{ fontFamily: FONTS.body, fontSize: 56, fontWeight: 600, color: C.white, marginBottom: 34, opacity: ramp(f, 4, 14, EASE.out) }}>
          The agent investigates. <span style={{ color: C.riskOnInk }}>The guardrail holds.</span>
        </div>
        <div style={{ background: '#0b0c0f', border: '1px solid rgba(255,255,255,0.14)', borderRadius: 10, padding: '30px 40px' }}>
          <div style={{ ...mono, fontSize: 30, color: C.white, minHeight: 42, marginBottom: 18 }}><span style={{ color: C.riskOnInk }}>&gt; </span>{typed}</div>
          {STEPS.map(([tool, text, result], i) => (
            <div key={i} style={{ ...mono, fontSize: 24, lineHeight: '38px', whiteSpace: 'pre', overflow: 'hidden', textOverflow: 'ellipsis', opacity: ramp(f, 60 + i * 16, 8, EASE.out),
              color: result === 1 ? 'rgba(255,255,255,0.78)' : '#9fc7e8', paddingLeft: result === 2 ? 318 : result && !tool ? 34 : 0 }}>
              {tool ? <span style={{ color: 'rgba(255,255,255,0.5)' }}>● {tool}  </span> : result === 2 ? '' : '↳ '}{text}
            </div>
          ))}
          <div style={{ ...mono, fontSize: 30, marginTop: 20, color: C.riskOnInk, opacity: ramp(f, 186, 10, EASE.out) }}>
            ✕ An approval needs an expiry date (--expires).
          </div>
        </div>
        <div style={{ fontFamily: FONTS.body, fontSize: 32, color: 'rgba(255,255,255,0.8)', marginTop: 26, opacity: ramp(f, 215, 16, EASE.out) }}>
          Refused by Eidetic's own code, not by a prompt. Nothing was saved. 34 s, 11 turns.
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

export const SCORE = 240;
export const PROOF2 = AGENT + SCORE;
// every number from eval/RESULTS.md and eval/HARD.md, all three setups
const SETUPS = [
  { name: 'Eidetic', sub: 'Cypher on Relate', right: '24/24', hard: '13/13', secs: '< 0.5 s', tokens: '0', hi: true },
  { name: 'Claude', sub: 'reading the files', right: '22/24', hard: '13/13', secs: '8–16 s', tokens: '21–28k', hi: false },
  { name: 'Claude', sub: 'with files and code', right: '24/24', hard: '13/13', secs: '18–19 s', tokens: '63–69k', hi: false },
];
export const Scoreboard: React.FC = () => {
  const f = useCurrentFrame();
  const cell = (v: string, hi: boolean, at: number) => (
    <div style={{ fontFamily: FONTS.mono, fontSize: 46, color: hi ? C.riskOnInk : C.white, opacity: ramp(f, at, 12, EASE.out) }}>{v}</div>
  );
  const head = (v: string) => <div style={{ fontFamily: FONTS.mono, fontSize: 22, letterSpacing: '0.14em', color: 'rgba(255,255,255,0.55)' }}>{v}</div>;
  const grid = { display: 'grid', gridTemplateColumns: '1.5fr 0.8fr 0.8fr 0.9fr 0.9fr', alignItems: 'baseline', columnGap: 30 } as const;
  return (
    <AbsoluteFill>
      <Backdrop />
      <AbsoluteFill style={{ padding: '120px 200px', justifyContent: 'center' }}>
        <div style={{ fontFamily: FONTS.mono, fontSize: 26, letterSpacing: '0.18em', color: C.riskOnInk, marginBottom: 18, opacity: ramp(f, 0, 12, EASE.out) }}>MEASURED · 24 REQUESTS + 13 HARD QUESTIONS · ONE RUN EACH</div>
        <div style={{ fontFamily: FONTS.body, fontSize: 64, fontWeight: 600, color: C.white, marginBottom: 54, opacity: ramp(f, 4, 14, EASE.out) }}>
          The same answers. <span style={{ color: C.riskOnInk }}>Every time, offline, no tokens.</span>
        </div>
        <div style={{ ...grid, marginBottom: 20, opacity: ramp(f, 10, 12, EASE.out) }}>{head('')}{head('REQUESTS')}{head('HARD')}{head('TIME')}{head('TOKENS')}</div>
        {SETUPS.map((s, i) => {
          const at = 18 + i * 16;
          return (
            <div key={i} style={{ ...grid, padding: '22px 0', borderTop: '1px solid rgba(255,255,255,0.14)', opacity: ramp(f, at - 4, 10, EASE.out) }}>
              <div style={{ fontFamily: FONTS.body, fontSize: 40, color: C.white, fontWeight: s.hi ? 600 : 400 }}>
                {s.name} <span style={{ fontSize: 30, color: 'rgba(255,255,255,0.6)', fontWeight: 400 }}>{s.sub}</span>
              </div>
              {cell(s.right, s.hi, at + 4)}{cell(s.hard, s.hi, at + 6)}{cell(s.secs, s.hi, at + 8)}{cell(s.tokens, s.hi, at + 12)}
            </div>
          );
        })}
        <div style={{ fontFamily: FONTS.body, fontSize: 34, color: 'rgba(255,255,255,0.86)', opacity: ramp(f, 90, 16, EASE.out), marginTop: 34 }}>
          A strong model can get there too. The graph gets there <span style={{ color: C.riskOnInk }}>the same way every time</span>, and remembers.
        </div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 24, color: 'rgba(255,255,255,0.6)', opacity: ramp(f, 120, 16, EASE.out), marginTop: 26 }}>
          Invented company; data, questions and answer keys by the same author. eval/RESULTS.md · eval/HARD.md
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
