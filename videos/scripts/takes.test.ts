import assert from 'node:assert/strict';
import { test } from 'node:test';
import { takeFiles, takeState } from './takes.ts';

test('a take without a file is missing, even when a hash was recorded', () => {
  assert.equal(takeState('abc', 'abc', false), 'missing');
});

test('a take from another or an unknown source is stale', () => {
  assert.equal(takeState('abc', 'def', true), 'stale');
  assert.equal(takeState('abc', undefined, true), 'stale');
});

test('a take from the same source is fresh', () => {
  assert.equal(takeState('abc', 'abc', true), 'fresh');
});

test('a terminal take comes from a tape, a browser take from a script', () => {
  assert.deepEqual(takeFiles('m1', { kind: 'terminal', take: 'ask' }), {
    source: 'm1/takes/ask.tape', file: '.takes/m1/ask.mp4', hash: '.takes/m1/ask.sha256',
  });
  assert.deepEqual(takeFiles('m1', { kind: 'browser', take: 'trace' }), {
    source: 'm1/takes/trace.ts', file: '.takes/m1/trace.webm', hash: '.takes/m1/trace.sha256',
  });
});
