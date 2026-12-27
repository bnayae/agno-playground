import assert from 'node:assert/strict';
import { test } from 'node:test';
import { stillStretch } from './still.ts';

const freeze = (start: number, end?: number): string =>
  `[freezedetect @ 0x1] lavfi.freezedetect.freeze_start: ${start}\n` +
  (end === undefined ? '' : `[freezedetect @ 0x1] lavfi.freezedetect.freeze_duration: ${end - start}\n[freezedetect @ 0x1] lavfi.freezedetect.freeze_end: ${end}\n`);

test('the longest still stretch is cut, but one second stays on each side', () => {
  assert.deepEqual(stillStretch(freeze(0, 6) + freeze(10.5, 200.5) + freeze(210, 230), 240), { from: 11.5, to: 199.5 });
});

test('a picture that never moves again is still to the end of the take', () => {
  assert.deepEqual(stillStretch(freeze(0, 6) + freeze(20), 60), { from: 21, to: 59 });
});

test('a short pause is not a wait', () => {
  assert.equal(stillStretch(freeze(0, 4), 60), undefined);
  assert.equal(stillStretch('', 60), undefined);
});
