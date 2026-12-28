import assert from 'node:assert/strict';
import { test } from 'node:test';
import { stillStretch } from './still.ts';

const freeze = (start: number, end?: number): string =>
  `[freezedetect @ 0x1] lavfi.freezedetect.freeze_start: ${start}\n` +
  (end === undefined ? '' : `[freezedetect @ 0x1] lavfi.freezedetect.freeze_duration: ${end - start}\n[freezedetect @ 0x1] lavfi.freezedetect.freeze_end: ${end}\n`);

test('the longest still stretch is cut, with the command visible before it and one second after it', () => {
  const log = freeze(0, 6) + freeze(10.5, 200.5) + freeze(210, 230);
  assert.deepEqual(stillStretch(log, log, 240), { from: 12.5, to: 199.5 });
});

// The numbers are from the take "evaluate" of lesson 3.
test('typing that only the fine log sees stays before the cut', () => {
  const coarse = freeze(0, 230.48) + freeze(230.52);
  const fine = freeze(0, 1.44) + freeze(2.4, 10) + freeze(10, 230) + freeze(230.92);
  assert.deepEqual(stillStretch(coarse, fine, 233.4), { from: 4.4, to: 229.48 });
});

test('a pause before the typing is not the wait', () => {
  assert.deepEqual(stillStretch(freeze(0, 100), freeze(0, 6) + freeze(8, 100), 110), { from: 10, to: 99 });
});

test('noise that splits the wait into short parts does not hide the typing', () => {
  const fine = freeze(0, 1.4) + freeze(2.4, 5) + freeze(5, 8.5) + freeze(8.5, 12);
  assert.deepEqual(stillStretch(freeze(0, 12), fine, 20), { from: 4.4, to: 11 });
});

test('without a long stretch in the fine log, the wait starts where the coarse log says', () => {
  assert.deepEqual(stillStretch(freeze(3, 60), freeze(0, 1), 70), { from: 5, to: 59 });
});

test('a picture that never moves again is still to the end of the take', () => {
  const log = freeze(0, 6) + freeze(20);
  assert.deepEqual(stillStretch(log, log, 60), { from: 22, to: 59 });
});

test('a short pause is not a wait', () => {
  assert.equal(stillStretch(freeze(0, 4), freeze(0, 4), 60), undefined);
  assert.equal(stillStretch('', '', 60), undefined);
});
