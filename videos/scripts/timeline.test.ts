import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { Cut, Scene } from './script.ts';
import { buildTimeline } from './timeline.ts';

const terminal = (id: string, cuts: Cut[] = [], take = 'ask'): Scene => ({ id, kind: 'terminal', take, cuts, marks: [], narration: 'x' });
const concept = (id: string): Scene => ({ id, kind: 'concept', drawing: 'd', cuts: [], marks: [], narration: 'x' });
const cut = (from: number, to: number): Cut => ({ from, to, card: 'Later' });
const map = (values: Record<string, number>): Map<string, number> => new Map(Object.entries(values));

test('a scene lasts its voice plus 0.6 s, and scenes follow without a gap', () => {
  const timed = buildTimeline([concept('a'), concept('b')], map({ a: 4.4, b: 2.4 }), map({}));
  assert.deepEqual(timed.map(({ start, seconds, voiceSeconds, segments }) => ({ start, seconds, voiceSeconds, segments })), [
    { start: 0, seconds: 5, voiceSeconds: 4.4, segments: [] },
    { start: 5, seconds: 3, voiceSeconds: 2.4, segments: [] },
  ]);
});

test('a cut becomes a card of 1.5 s between two parts of the take', () => {
  const [scene] = buildTimeline([terminal('a', [cut(2, 90)])], map({ a: 5.9 }), map({ ask: 93 }));
  assert.deepEqual(scene?.segments, [
    { type: 'take', at: 0, seconds: 2, mediaStart: 0 },
    { type: 'card', at: 2, seconds: 1.5, text: 'Later' },
    { type: 'take', at: 3.5, seconds: 3, mediaStart: 90 },
  ]);
});

test('a take that is shorter than its scene holds its last frame', () => {
  const [scene] = buildTimeline([terminal('a')], map({ a: 9.4 }), map({ ask: 4 }));
  assert.deepEqual(scene?.segments, [
    { type: 'take', at: 0, seconds: 4, mediaStart: 0 },
    { type: 'hold', at: 4, seconds: 6, mediaTime: 4 },
  ]);
});

test('a take that is longer than its scene stops the build', () => {
  assert.throws(() => buildTimeline([terminal('a')], map({ a: 3.4 }), map({ ask: 10 })), {
    message: /^a: take is 6\.0 s longer than the narration/,
  });
});

test('a cut outside the take, and cuts that overlap, stop the build', () => {
  assert.throws(() => buildTimeline([terminal('a', [cut(2, 11)])], map({ a: 9.4 }), map({ ask: 10 })), {
    message: /^a: cut 2-11 is outside the take/,
  });
  assert.throws(() => buildTimeline([terminal('a', [cut(2, 6), cut(5, 8)])], map({ a: 9.4 }), map({ ask: 10 })), {
    message: /^a: cut 5-8 overlaps/,
  });
});

test('scenes in a row that share a take continue it, and only the last must reach its end', () => {
  const timed = buildTimeline([terminal('a'), terminal('b')], map({ a: 3.4, b: 5.4 }), map({ ask: 10 }));
  assert.deepEqual(timed.map((scene) => scene.segments), [
    [{ type: 'take', at: 0, seconds: 4, mediaStart: 0 }],
    [{ type: 'take', at: 0, seconds: 6, mediaStart: 4 }],
  ]);
});

test('a card can run over the border of two scenes', () => {
  const timed = buildTimeline([terminal('a'), terminal('b', [cut(3, 8)])], map({ a: 3.4, b: 1.9 }), map({ ask: 10 }));
  assert.deepEqual(timed.map((scene) => scene.segments), [
    [
      { type: 'take', at: 0, seconds: 3, mediaStart: 0 },
      { type: 'card', at: 3, seconds: 1, text: 'Later' },
    ],
    [
      { type: 'card', at: 0, seconds: 0.5, text: 'Later' },
      { type: 'take', at: 0.5, seconds: 2, mediaStart: 8 },
    ],
  ]);
});

test('a take starts again when another scene came between', () => {
  const timed = buildTimeline([terminal('a'), concept('c'), terminal('b')], map({ a: 3.4, c: 1, b: 3.4 }), map({ ask: 4 }));
  assert.deepEqual(timed[2]?.segments, [{ type: 'take', at: 0, seconds: 4, mediaStart: 0 }]);
});

test('a missing voice or take length is named', () => {
  assert.throws(() => buildTimeline([concept('a')], map({}), map({})), { message: /^a: no voice/ });
  assert.throws(() => buildTimeline([terminal('a')], map({ a: 1 }), map({})), { message: /^a: no take "ask"/ });
});
