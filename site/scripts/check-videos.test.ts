import assert from 'node:assert/strict';
import { test } from 'node:test';
import { captionProblems, captionsEnd, expectedVideo, movieSeconds, pageProblems, pairProblems } from './check-videos.ts';

/** The movie header of an MP4 file, version 0: a length in units of 1/timescale seconds. */
function movie(timescale: number, duration: number): Buffer {
  const box = Buffer.alloc(8 + 100);
  box.writeUInt32BE(box.length, 0);
  box.write('mvhd', 4, 'latin1');
  box.writeUInt32BE(timescale, 8 + 12);
  box.writeUInt32BE(duration, 8 + 16);
  return Buffer.concat([Buffer.from('....ftypisom'), box]);
}
const captions = (end: string, name = 'm0') => `WEBVTT\n\nNOTE video: ${name}\n\n00:00:00.000 --> 00:00:02.000\nOne\n\n00:00:02.000 --> ${end}\nTwo\n`;

test('each lesson and the start page has a video of its own', () => {
  assert.equal(expectedVideo('lessons/0-kubernetes'), 'm0');
  assert.equal(expectedVideo('lessons/8-learnings'), 'm8');
  assert.equal(expectedVideo('start/what-agno-gives-you'), 'overview');
  assert.equal(expectedVideo('start/setup'), undefined);
});

test('a page with its video has no problem', () => {
  assert.deepEqual(pageProblems('lessons/3-team', '## Run\n\n<LessonVideo name="m3" title="Lesson 3" />\n'), []);
});

test('a page without its video, or with the one of another page, is a problem', () => {
  assert.deepEqual(pageProblems('lessons/3-team', 'text\n'), ['lessons/3-team: expected one <LessonVideo name="m3" ... /> line, found none']);
  assert.deepEqual(pageProblems('lessons/3-team', '<LessonVideo name="m2" title="x" />\n'), ['lessons/3-team: expected one <LessonVideo name="m3" ... /> line, found m2']);
});

test('a video tag in a code block or a comment does not count', () => {
  assert.equal(pageProblems('lessons/3-team', '```mdx\n<LessonVideo name="m3" title="x" />\n```\n').length, 1);
});

test('a video without captions, and captions without a video, are problems', () => {
  assert.deepEqual(pairProblems(['m0.mp4', 'm0.vtt', 'm1.mp4', 'm2.vtt', '.DS_Store']), ['m1.mp4 has no m1.vtt', 'm2.vtt has no m2.mp4']);
});

test('the length of a movie comes from its header', () => {
  assert.equal(movieSeconds(movie(1000, 126_600)), 126.6);
  assert.throws(() => movieSeconds(Buffer.from('<html>Not found</html>')), /not an MP4/);
});

test('the captions end with their last cue', () => {
  assert.equal(captionsEnd(captions('00:02:06.000')), 126);
  assert.throws(() => captionsEnd('<html>'), /no cue/);
});

test('captions that belong to another video are a problem', () => {
  assert.deepEqual(captionProblems('m0', movie(1000, 126_600), captions('00:02:06.000')), []);
  assert.deepEqual(captionProblems('m0', movie(1000, 126_600), captions('00:03:00.000')), ['m0.vtt ends at 180 s, but m0.mp4 is 126.6 s long']);
  assert.deepEqual(captionProblems('m0', movie(1000, 126_600), captions('00:01:00.000')), ['m0.vtt ends at 60 s, but m0.mp4 is 126.6 s long']);
  // m2 and m6 differ by less than one second, so the length alone does not tell them apart.
  assert.deepEqual(captionProblems('m2', movie(1000, 126_600), captions('00:02:06.000', 'm6')), ['m2.vtt does not say "NOTE video: m2": build the video again']);
});
