import assert from 'node:assert/strict';
import { test } from 'node:test';
import { runIdIn } from './dashboard.ts';

test('the run id is read from the output of an evaluation, also when make prints lines around it', () => {
  const id = '1d2d6f3f-67ff-478e-a93b-242b2f5b9036';
  assert.equal(runIdIn(`using port 27777\n{\n    "run_id": "${id}",\n    "status": "paused"\n}\ntook 120 s\n`), id);
});

test('an output without a run id is an error', () => {
  assert.throws(() => runIdIn('curl: (28) timed out'), { message: /no run_id/ });
});
