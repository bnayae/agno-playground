import assert from 'node:assert/strict';
import { test } from 'node:test';
import { type Measured, lastCaptionEnd, longestSilence, videoProblems } from './check.ts';

const GOOD: Measured = {
  seconds: 360, bytes: 50_000_000, codec: 'h264', width: 1920, height: 1080, rate: '30/1',
  hasAudio: true, longestSilence: 0, captionsEnd: 359.4, voiceEnd: 359.4,
};

test('a good video has no problems, also at the limits', () => {
  assert.deepEqual(videoProblems(GOOD), []);
  assert.deepEqual(videoProblems({ ...GOOD, seconds: 540, bytes: 60_000_000, longestSilence: 3, captionsEnd: 358.9 }), []);
});

const BAD: [string, Partial<Measured>][] = [
  ['length', { seconds: 541 }],
  ['size', { bytes: 60_000_001 }],
  ['codec', { codec: 'av1' }],
  ['frame', { width: 1280, height: 720 }],
  ['rate', { rate: '25/1' }],
  ['audio', { hasAudio: false }],
  ['silence', { longestSilence: 3.1 }],
  ['captions', { captionsEnd: 358.8 }],
];
for (const [name, change] of BAD) {
  test(`a bad ${name} is the one problem reported`, () => {
    const problems = videoProblems({ ...GOOD, ...change });
    assert.equal(problems.length, 1);
    assert.match(problems[0] ?? '', new RegExp(`^${name}: `));
  });
}

test('the longest silence is read from the ffmpeg log', () => {
  const log = '[silencedetect] silence_end: 9.1 | silence_duration: 3.25\n[silencedetect] silence_end: 60 | silence_duration: 12.5\n';
  assert.equal(longestSilence(log), 12.5);
  assert.equal(longestSilence('frame= 10'), 0);
});

test('the end of the last caption is read from the VTT file', () => {
  assert.equal(lastCaptionEnd('WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nA\n\n00:00:02.000 --> 00:01:05.250\nB\n'), 65.25);
  assert.equal(lastCaptionEnd('WEBVTT\n'), 0);
});
