import assert from 'node:assert/strict';
import { test } from 'node:test';
import { toVtt } from './captions.ts';

const LONG =
  'An Agno agent joins three things: a model, instructions, and tools. The model writes text. ' +
  'The instructions tell it how to work, and a tool is a function that the model can ask for on any run.';

const seconds = (time: string): number =>
  time.split(':').reduce((total, part) => total * 60 + Number(part), 0);
const cues = (vtt: string) =>
  vtt.trim().split('\n\n').slice(2).map((block) => {
    const [times = '', ...lines] = block.split('\n');
    const [from = '', to = ''] = times.split(' --> ');
    return { from: seconds(from), to: seconds(to), lines };
  });

test('the file starts with the header and the name of the video, and uses full timestamps', () => {
  const vtt = toVtt('m1', [{ narration: 'Hello there.', start: 65.25, voiceSeconds: 2 }]);
  assert.equal(vtt, 'WEBVTT\n\nNOTE video: m1\n\n00:01:05.250 --> 00:01:07.250\nHello there.\n');
});

test('a time just below a full second is rounded without 1000 milliseconds', () => {
  const vtt = toVtt('m1', [{ narration: 'Hello.', start: 1.9999, voiceSeconds: 58 }]);
  assert.match(vtt, /00:00:02\.000 --> 00:01:00\.000/);
});

test('a cue has at most two lines of 42 characters', () => {
  for (const { lines } of cues(toVtt('m1', [{ narration: LONG, start: 0, voiceSeconds: 12 }]))) {
    assert.ok(lines.length <= 2 && lines.every((line) => line.length <= 42), lines.join('|'));
  }
});

test('the cues hold the whole narration, in order', () => {
  const text = cues(toVtt('m1', [{ narration: LONG, start: 0, voiceSeconds: 12 }])).flatMap((cue) => cue.lines).join(' ');
  assert.equal(text, LONG);
});

test('a new sentence starts a new cue', () => {
  const all = cues(toVtt('m1', [{ narration: 'One is here. Two is here.', start: 0, voiceSeconds: 4 }]));
  assert.deepEqual(all.map((cue) => cue.lines), [['One is here.'], ['Two is here.']]);
});

test('cues follow each other, share the time by length, and end with the voice', () => {
  const all = cues(toVtt('m1', [{ narration: 'Aaaa bbbb. Aaaa bbbb cccc dddd eeee.', start: 10, voiceSeconds: 7 }]));
  assert.equal(all.length, 2);
  assert.equal(all[0]?.from, 10);
  assert.equal(all[0]?.to, all[1]?.from);
  assert.equal(all[1]?.to, 17);
  // 10 and 25 characters of 35, over 7 seconds.
  assert.equal(all[0]?.to, 12);
});

test('markup in the narration is escaped', () => {
  assert.match(toVtt('m1', [{ narration: 'a < b & c --> d', start: 0, voiceSeconds: 1 }]), /\na &lt; b &amp; c --&gt; d\n$/);
});
