import assert from 'node:assert/strict';
import { test } from 'node:test';
import { takeState } from './takes.ts';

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
