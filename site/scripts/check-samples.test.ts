import assert from 'node:assert/strict';
import { test } from 'node:test';
import { checkSample, findSamples, readAtTag, type Sample } from './check-samples.ts';

const FILE = ['import a', '', 'def f():', '    x = 1', '    return x', ''].join('\n');
const page = (code: string, title = 'title="src/f.py (as of m1)"') =>
  ['# P', '', '{/* sample: m1:src/f.py#L3-L5 */}', '```python ' + title, code, '```', ''].join('\n');
const only = (samples: Sample[]): Sample => {
  const [sample] = samples;
  assert.ok(sample, 'expected one sample');
  assert.equal(samples.length, 1);
  return sample;
};
const sampleOf = (range: string, ...code: string[]): Sample =>
  only(
    findSamples(
      'p',
      [`{/* sample: m1:src/f.py#${range} */}`, '```python title="src/f.py (as of m1)"', ...code, '```'].join('\n'),
    ),
  );

test('findSamples reads the marker, the title and the code', () => {
  const sample = only(findSamples('lessons/x', page('def f():\n    x = 1\n    return x')));
  assert.deepEqual(sample.ref, { tag: 'm1', path: 'src/f.py', start: 3, end: 5 });
  assert.equal(sample.title, 'src/f.py (as of m1)');
  assert.equal(sample.page, 'lessons/x');
  assert.equal(sample.line, 3);
});

test('checkSample passes on an exact copy', () => {
  const sample = only(findSamples('p', page('def f():\n    x = 1\n    return x')));
  assert.deepEqual(checkSample(sample, FILE), []);
});

test('checkSample ignores common indentation', () => {
  const md = ['{/* sample: m1:src/f.py#L4-L5 */}', '```python title="src/f.py (as of m1)"', 'x = 1', 'return x', '```'].join('\n');
  assert.deepEqual(checkSample(only(findSamples('p', md)), FILE), []);
});

test('checkSample reports a changed line', () => {
  const sample = only(findSamples('p', page('def f():\n    x = 2\n    return x')));
  assert.deepEqual(checkSample(sample, FILE), ['code differs from src/f.py at m1, lines 3-5']);
});

test('checkSample reports a wrong title', () => {
  const sample = only(findSamples('p', page('def f():\n    x = 1\n    return x', 'title="f.py"')));
  assert.deepEqual(checkSample(sample, FILE), ['title must be "src/f.py (as of m1)"']);
});

test('checkSample reports a range past the end of the file', () => {
  const md = ['{/* sample: m1:src/f.py#L5-L9 */}', '```python title="src/f.py (as of m1)"', 'return x', '```'].join('\n');
  assert.deepEqual(checkSample(only(findSamples('p', md)), FILE), ['lines 5-9 are outside src/f.py at m1 (5 lines)']);
});

test('findSamples fails on a marker without a fence', () => {
  assert.throws(() => findSamples('p', '{/* sample: m1:src/f.py#L1-L2 */}\n\ntext\n'), /p:1: sample marker is not followed by a code fence/);
});

test('readAtTag reports a missing tag', () => {
  assert.throws(() => readAtTag(process.cwd() + '/..', 'm999', 'README.md'), /tag m999 not found: run "git fetch --tags"/);
});

test('a blank line does not count for the common indentation', () => {
  const file = ['class A:', '    def f(self):', '        x = 1', '', '        return x', ''].join('\n');
  assert.deepEqual(checkSample(sampleOf('L3-L5', 'x = 1', '', 'return x'), file), []);
});

test('indentation inside the sample still counts', () => {
  assert.deepEqual(checkSample(sampleOf('L3-L5', 'def f():', 'x = 1', 'return x'), FILE), [
    'code differs from src/f.py at m1, lines 3-5',
  ]);
});

test('tabs are indentation, and trailing spaces do not count', () => {
  const file = 'if a:\n\tif b:\n\t\tc()  \n';
  assert.deepEqual(checkSample(sampleOf('L2-L3', 'if b:   ', '\tc()'), file), []);
});

test('a CRLF page and file compare equal to LF', () => {
  const mdx = page('def f():\n    x = 1\n    return x').replaceAll('\n', '\r\n');
  assert.deepEqual(checkSample(only(findSamples('p', mdx)), FILE.replaceAll('\n', '\r\n')), []);
});

test('a range that starts at 0 or runs backwards is outside, with no code problem', () => {
  assert.deepEqual(checkSample(sampleOf('L0-L2', 'zzz'), FILE), ['lines 0-2 are outside src/f.py at m1 (5 lines)']);
  assert.deepEqual(checkSample(sampleOf('L5-L3', 'zzz'), FILE), ['lines 5-3 are outside src/f.py at m1 (5 lines)']);
});

test('a wrong title and changed code are both reported, title first', () => {
  const sample = only(findSamples('p', page('nope', 'title="f.py"')));
  assert.deepEqual(checkSample(sample, FILE), [
    'title must be "src/f.py (as of m1)"',
    'code differs from src/f.py at m1, lines 3-5',
  ]);
});

test('a fence with no title is a title problem', () => {
  const sample = only(findSamples('p', page('def f():\n    x = 1\n    return x', '')));
  assert.equal(sample.title, null);
  assert.deepEqual(checkSample(sample, FILE), ['title must be "src/f.py (as of m1)"']);
});

test('findSamples reads two samples, the second on the last lines of the page', () => {
  const one = '{/* sample: m1:src/f.py#L1-L1 */}\n```python\nimport a\n```';
  const two = '{/* sample: m2:src/g.py#L2-L2 */}\n```python\nb\n```';
  const samples = findSamples('p', `${one}\n\ntext\n\n${two}`);
  assert.deepEqual(
    samples.map((sample) => [sample.line, sample.ref.tag, sample.code]),
    [
      [1, 'm1', 'import a'],
      [8, 'm2', 'b'],
    ],
  );
});

test('a longer fence may hold a shorter one', () => {
  const mdx = '{/* sample: m1:docs/x.md#L1-L3 */}\n````md\n```\na\n```\n````\n';
  assert.equal(only(findSamples('p', mdx)).code, '```\na\n```');
});

test('an indented fence loses its own indentation only', () => {
  const mdx = '1. Step\n\n{/* sample: m1:src/f.py#L4-L5 */}\n   ```python\n       x = 1\n       return x\n   ```\n';
  assert.equal(only(findSamples('p', mdx)).code, '    x = 1\n    return x');
});

test('findSamples fails on a blank line between marker and fence', () => {
  assert.throws(
    () => findSamples('p', 'a\n{/* sample: m1:src/f.py#L1-L1 */}\n\n```py\nx\n```\n'),
    /p:2: sample marker is not followed by a code fence/,
  );
});

test('findSamples fails on a fence that is never closed', () => {
  assert.throws(() => findSamples('p', '{/* sample: m1:src/f.py#L1-L1 */}\n```py\nx\n'), /p:1: code fence is not closed/);
});

test('readAtTag reads a file at a tag', () => {
  assert.ok(readAtTag(process.cwd() + '/..', 'm1', 'src/agno_demo/app.py').includes('import'));
});

test('readAtTag reports a file missing at the tag', () => {
  assert.throws(() => readAtTag(process.cwd() + '/..', 'm1', 'no/such.py'), {
    message: 'no/such.py not found at m1',
  });
});

test('findSamples reads a marker that is indented or has trailing spaces', () => {
  const mdx = '  {/* sample: m1:src/f.py#L1-L1 */}  \n  ```py\n  import a\n  ```\n';
  assert.equal(only(findSamples('p', mdx)).code, 'import a');
});

test('findSamples fails on a malformed marker instead of skipping it', () => {
  assert.throws(() => findSamples('p', '{/* sample: m9:src/f.py#L1-L1 */}\n```py\nx\n```\n'), /p:1: sample marker is malformed/);
});

for (const marker of [
  '{/*sample: m1:src/f.py#L1-L1 */}',
  '{/*  sample: m1:src/f.py#L1-L1 */}',
  '{/* Sample: m1:src/f.py#L1-L1 */}',
  '- {/* sample: m1:src/f.py#L1-L1 */}',
  '> {/* sample: m1:src/f.py#L1-L1 */}',
]) {
  test(`findSamples fails on the near-miss marker ${marker}`, () => {
    assert.throws(() => findSamples('p', `a\n${marker}\n\`\`\`py\nwrong\n\`\`\`\n`), /p:2: sample marker is malformed/);
  });
}
