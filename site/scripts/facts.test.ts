import assert from 'node:assert/strict';
import { test } from 'node:test';
import { parseAgnoVersion } from '../src/facts.ts';

test('parseAgnoVersion reads the pinned version', () => {
  assert.equal(parseAgnoVersion('dependencies = [\n    "agno==3.3.4",\n    "ddgs>=9.16.1",\n]'), '3.3.4');
});

test('parseAgnoVersion fails when agno is not pinned', () => {
  assert.throws(() => parseAgnoVersion('dependencies = ["agno>=3"]'), /agno==<version> not found in pyproject\.toml/);
});

test('parseAgnoVersion skips other packages that end in agno', () => {
  const pyproject = '    "openinference-instrumentation-agno==1.2.9",\n    "agno==3.3.4",\n';
  assert.equal(parseAgnoVersion(pyproject), '3.3.4');
  assert.throws(() => parseAgnoVersion('    "openinference-instrumentation-agno==1.2.9",\n'), /not found/);
});

test('parseAgnoVersion skips a commented line and rejects a wildcard', () => {
  assert.equal(parseAgnoVersion('    # "agno==1.0.0",\n    "agno==3.3.4",\n'), '3.3.4');
  assert.throws(() => parseAgnoVersion('    "agno==3.*",\n'), /not found/);
});
