// Eidetic demo video, second cut (SCRIPT.md). Every footage clip is the real page driven by record.mjs.
import React from 'react';
import { AbsoluteFill, Audio, Sequence, staticFile } from 'remotion';
import { OUTRO_DURATION, Outro } from './shots';
import { Agent, AGENT, Backdrop, CardClip, CardFrame, COLD_CARD, Cold3, Head, Phrase, PROOF2, REVEAL, Reveal, Scoreboard, TITLE2, TitleCard, Tone } from './scenes';
import { loadFonts } from './theme';
import cutsJson from './cuts.json';

export const FPS = 30;

// `from` = second in run/raw.mp4, `len` = seconds on screen. Written by make_cuts.py from cut_spec.json.
type Cut = { from: number; src: string; len: number; rate?: number; focus?: [number, number]; zoom?: [number, number];
  head?: string; phrase?: { text: string; accent?: string; tone?: Tone; hold?: number } };
export const CUTS = cutsJson as unknown as Record<string, Cut[]>;

const sec = (s: number) => Math.round(s * FPS);

export const layout = () => {
  const t = { cold: 0, title: REVEAL + COLD_CARD } as Record<string, number>;
  t.main = t.title + TITLE2;
  t.proof = t.main + CUTS.main.reduce((a, c) => a + sec(c.len), 0);
  t.outro = t.proof + PROOF2;
  t.end = t.outro + OUTRO_DURATION;
  return t;
};

const Main: React.FC = () => {
  let at = 0, n = 0;
  return (
    <AbsoluteFill>
      <Backdrop />
      <CardFrame>
        {CUTS.main.map((c, i) => {
          const start = at;
          at += sec(c.len);
          return (
            <Sequence key={i} from={start} durationInFrames={sec(c.len)}>
              <CardClip src={c.src} rate={c.rate} zoom={c.zoom ?? [1.0, 1.04]} focus={c.focus ?? [50, 50]} />
            </Sequence>
          );
        })}
      </CardFrame>
      {(() => {
        at = 0;
        return CUTS.main.map((c, i) => {
          const start = at;
          at += sec(c.len);
          if (c.head) n += 1;
          return (
            <Sequence key={i} from={start} durationInFrames={sec(c.len)}>
              {c.head && <Head n={n} label={c.head} />}
              {c.phrase && <Phrase {...c.phrase} hold={sec(c.phrase.hold ?? c.len - 0.6)} />}
            </Sequence>
          );
        });
      })()}
    </AbsoluteFill>
  );
};

export const Demo: React.FC<{ music: boolean; voice?: boolean }> = ({ music, voice = false }) => {
  loadFonts();
  const t = layout();
  return (
    <AbsoluteFill style={{ background: '#121317' }}>
      <Sequence from={0} durationInFrames={REVEAL}><Reveal /></Sequence>
      <Sequence from={REVEAL} durationInFrames={COLD_CARD}><Cold3 /></Sequence>
      <Sequence from={t.title} durationInFrames={TITLE2}><TitleCard /></Sequence>
      <Sequence from={t.main} durationInFrames={t.proof - t.main}><Main /></Sequence>
      <Sequence from={t.proof} durationInFrames={AGENT}><Agent /></Sequence>
      <Sequence from={t.proof + AGENT} durationInFrames={PROOF2 - AGENT}><Scoreboard /></Sequence>
      <Sequence from={t.outro} durationInFrames={OUTRO_DURATION}><Outro dark /></Sequence>
      {music && <Audio src={staticFile('audio/final_mix.wav')} volume={voice ? 0.5 : 1} />}  {/* score + effects, mastered to -14 LUFS by video/mix.py */}
      {voice && <Audio src={staticFile('voice/voiceover.wav')} />}
    </AbsoluteFill>
  );
};
