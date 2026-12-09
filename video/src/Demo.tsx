// Eidetic demo video, under 2:00 (SCRIPT.md). Every footage clip is the real page driven by record.mjs.
import React from 'react';
import { AbsoluteFill, Sequence } from 'remotion';
import { Caption, Clip, OUTRO_DURATION, Outro, TITLE_DURATION, TitleMask } from './shots';
import { C } from './theme';
import { loadFonts } from './theme';
import cutsJson from './cuts.json';

export const FPS = 30;

// `from` = second in run/raw.mp4, `len` = seconds on screen. Written by make_cuts.py from cut_spec.json.
type Cut = { from: number; src: string; len: number; focus?: [number, number]; zoom?: [number, number]; caption?: { kicker?: string; line: string; accent?: string; hold?: number } };
export const CUTS = cutsJson as unknown as Record<string, Cut[]>;

const sec = (s: number) => Math.round(s * FPS);
const total = (cs: Cut[]) => cs.reduce((a, c) => a + sec(c.len), 0);

const Run: React.FC<{ cuts: Cut[] }> = ({ cuts }) => {
  let at = 0;
  return (
    <>
      {cuts.map((c, i) => {
        const start = at;
        at += sec(c.len);
        return (
          <Sequence key={i} from={start} durationInFrames={sec(c.len)}>
            <Clip src={c.src} zoom={c.zoom ?? [1.0, 1.025]} focus={c.focus} />
            {c.caption && <Caption {...c.caption} hold={sec(c.caption.hold ?? Math.min(c.len - 1, 4))} />}
          </Sequence>
        );
      })}
    </>
  );
};

export const layout = () => {
  const t = { hook: 0, title: total(CUTS.hook) } as Record<string, number>;
  t.main = t.title + TITLE_DURATION;
  t.proof = t.main + total(CUTS.main);
  t.outro = t.proof + total(CUTS.proof);
  t.end = t.outro + OUTRO_DURATION;
  return t;
};

export const Demo: React.FC<{ music: boolean }> = () => {
  loadFonts();
  const t = layout();
  const span = (a: string, b: string) => t[b] - t[a];
  return (
    <AbsoluteFill style={{ background: C.paper }}>
      <Sequence from={t.hook} durationInFrames={span('hook', 'title')}><Run cuts={CUTS.hook} /></Sequence>
      <Sequence from={t.title} durationInFrames={TITLE_DURATION}><TitleMask src={CUTS.titlePlate[0].src} /></Sequence>
      <Sequence from={t.main} durationInFrames={span('main', 'proof')}><Run cuts={CUTS.main} /></Sequence>
      <Sequence from={t.proof} durationInFrames={span('proof', 'outro')}><Run cuts={CUTS.proof} /></Sequence>
      <Sequence from={t.outro} durationInFrames={OUTRO_DURATION}><Outro /></Sequence>
    </AbsoluteFill>
  );
};
