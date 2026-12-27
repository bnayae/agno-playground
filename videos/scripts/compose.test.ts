import assert from 'node:assert/strict';
import { test } from 'node:test';
import { type Assets, cueTime, toHtml } from './compose.ts';
import type { Scene } from './script.ts';
import type { TimedScene } from './timeline.ts';

const NONE = { cuts: [], marks: [] };
const timed = (scene: Scene, rest: Partial<TimedScene> = {}): TimedScene => ({ scene, start: 0, seconds: 10.6, voiceSeconds: 10, segments: [], ...rest });
const assets = (changes: Partial<Assets> = {}): Assets => ({
  theme: 'body{}', voices: new Map([['a', 'voice/a.wav']]), takes: new Map(), drawings: new Map(), samples: new Map(), ...changes,
});
const html = (scene: TimedScene, changes: Partial<Assets> = {}): string => toHtml('A & B', [scene], assets(changes));
/** The opening tags of one element name. */
const tags = (text: string, name: string): string[] => text.match(new RegExp(`<${name}\\b[^>]*>`, 'g')) ?? [];

const TERMINAL: Scene = { id: 'a', kind: 'terminal', take: 'ask', ...NONE, narration: 'Text.' };
const CONCEPT: Scene = { id: 'a', kind: 'concept', drawing: 'd', ...NONE, narration: '0123456789 tools' };

test('the page has the size, the length and the frame rate of the video', () => {
  const root = tags(html(timed(TERMINAL, { start: 0 }), { takes: new Map([['ask', 'takes/ask.mp4']]) }), 'div')[0] ?? '';
  for (const part of ['data-width="1920"', 'data-height="1080"', 'data-duration="10.6"', 'data-fps="30"']) {
    assert.ok(root.includes(part), root);
  }
});

test('each scene plays its voice', () => {
  const [audio = '', ...more] = tags(html(timed(TERMINAL, { start: 5 })), 'audio');
  assert.equal(more.length, 0);
  assert.match(audio, /src="voice\/a\.wav"/);
  assert.match(audio, /data-start="5" data-duration="10"/);
});

test('takes, cards and holds become clips at their times in the video', () => {
  const text = html(
    timed(TERMINAL, {
      start: 5,
      segments: [
        { type: 'take', at: 0, seconds: 2, mediaStart: 1 },
        { type: 'card', at: 2, seconds: 1.5, text: 'Later <b>' },
        { type: 'hold', at: 3.5, seconds: 3, mediaTime: 20 },
      ],
    }),
    { takes: new Map([['ask', 'takes/ask.mp4']]) },
  );
  const [take = '', hold = ''] = tags(text, 'video');
  assert.match(take, /src="takes\/ask\.mp4" muted/);
  assert.match(take, /data-start="5" data-duration="2" data-media-start="1"/);
  assert.match(hold, /data-start="8.5" data-duration="3" data-media-start="19.95"/);
  assert.match(text, /data-start="7" data-duration="1.5"[^>]*>.*Later &lt;b&gt;/);
});

test('a mark is a box from its phrase to the next mark', () => {
  const marks = [
    { x: 80, y: 420, width: 900, height: 60, phrase: 'Text' },
    { x: 0, y: 0, width: 10, height: 10, phrase: '.' },
  ];
  assert.match(
    html(timed({ ...TERMINAL, marks }, { start: 5 })),
    /<div[^>]*class="clip mark"[^>]*style="left:80px;top:420px;width:900px;height:60px"[^>]*data-start="5" data-duration="8"/,
  );
});

test('marks out of order stop the build', () => {
  const marks = ['two', 'One'].map((phrase) => ({ x: 0, y: 0, width: 10, height: 10, phrase }));
  assert.throws(() => html(timed({ ...TERMINAL, marks, narration: 'One two.' })), { message: /^a: "One" comes before the line above it/ });
});

test('a part of a drawing appears when the voice reaches its phrase', () => {
  assert.equal(cueTime({ id: 'a', narration: '0123456789 tools' }, 'tools', 16), 11);
  const text = html(timed(CONCEPT, { voiceSeconds: 16 }), { drawings: new Map([['d', '<p data-cue="tools">T</p>']]) });
  assert.match(text, /<p data-cue="tools" style="animation-delay:11s">T<\/p>/);
});

test('a phrase that the voice never says stops the build', () => {
  assert.throws(() => html(timed(CONCEPT), { drawings: new Map([['d', '<p data-cue="teams">T</p>']]) }), {
    message: /^a: the narration does not say "teams"/,
  });
});

test('a missing drawing is named', () => {
  assert.throws(() => html(timed(CONCEPT)), { message: /^a: no drawing "d"/ });
});

test('code is escaped, numbered, and focused until the next focus', () => {
  const scene: Scene = {
    id: 'a', kind: 'code', sample: 'm1:src/a.py#L10-L12', ...NONE, narration: '01234 next',
    focus: [{ first: 10, last: 10, phrase: '01234' }, { first: 11, last: 12, phrase: 'next' }],
  };
  const text = html(timed(scene, { start: 100 }), {
    samples: new Map([['a', { title: 'src/a.py (as of m1)', first: 10, code: 'if a < b & c:\n    # note\n    return "x"' }]]),
  });
  assert.match(text, /a &lt; b &amp; c/);
  assert.match(text, /src\/a\.py \(as of m1\)/);
  const bands = tags(text, 'div').filter((tag) => tag.includes('focus'));
  assert.equal(bands.length, 2);
  assert.match(bands[0] ?? '', /--first:0;--lines:1.*data-start="100" data-duration="6"/);
  assert.match(bands[1] ?? '', /--first:1;--lines:2.*data-start="106" data-duration="4.6"/);
});

test('a cued element keeps its own style and still waits for its phrase', () => {
  for (const attributes of ['style="color:red" data-cue="tools"', 'data-cue="tools" style="color:red"']) {
    const text = html(timed(CONCEPT), { drawings: new Map([['d', `<p ${attributes}>x</p>`]]) });
    const p = tags(text, 'p').find((tag) => tag.includes('data-cue')) ?? '';
    assert.equal(p.match(/style=/g)?.length, 1, p);
    assert.match(p, /color:red/);
    assert.match(p, /animation-delay:6\.\d+s/);
  }
});
