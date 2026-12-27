import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { parseScript } from './script.ts';

const TITLE = '# Lesson 1: An agent, its tools and its model';
const script = (...lines: string[]) => [TITLE, '', ...lines, ''].join('\n');
const ask = (...fields: string[]) => script('## ask', '- kind: terminal', ...fields, '', 'Ask the agent.');

test('a terminal scene is read with its take, cuts, marks and narration', () => {
  const parsed = parseScript(
    script(
      '## ask-the-agent',
      '- kind: terminal',
      '- take: ask',
      '- cut: 14.0-96.0 About a minute later',
      '- mark: 80,420,900,60 @ 2.0-6.0',
      '',
      'Now ask the agent yourself.',
      'The reply shows the model.',
      '',
      'Then it shows the answer.',
    ),
  );
  assert.deepEqual(parsed, {
    title: 'Lesson 1: An agent, its tools and its model',
    scenes: [
      {
        id: 'ask-the-agent',
        kind: 'terminal',
        take: 'ask',
        cuts: [{ from: 14, to: 96, card: 'About a minute later' }],
        marks: [{ x: 80, y: 420, width: 900, height: 60, from: 2, to: 6 }],
        narration: 'Now ask the agent yourself. The reply shows the model. Then it shows the answer.',
      },
    ],
  });
});

test('concept and code scenes keep their drawing and sample', () => {
  const { scenes } = parseScript(
    script('## a', '- kind: concept', '- drawing: agent', '', 'One.', '', '## b', '- kind: code', '- sample: m1:src/a.py#L1-L2', '', 'Two.'),
  );
  assert.deepEqual(scenes, [
    { id: 'a', kind: 'concept', drawing: 'agent', cuts: [], marks: [], narration: 'One.' },
    { id: 'b', kind: 'code', sample: 'm1:src/a.py#L1-L2', focus: [], cuts: [], marks: [], narration: 'Two.' },
  ]);
});

test('a code scene can focus on lines when the voice reaches a phrase', () => {
  const code = (...focus: string[]) =>
    parseScript(script('## c', '- kind: code', '- sample: m1:src/a.py#L10-L20', ...focus, '', 'The id comes first.'));
  const [scene] = code('- focus: 12-14 @ The id').scenes;
  assert.ok(scene?.kind === 'code');
  assert.deepEqual(scene.focus, [{ first: 12, last: 14, phrase: 'The id' }]);
  assert.throws(() => code('- focus: 12-21 @ The id'), { message: /^c: focus 12-21 is outside the sample/ });
  assert.throws(() => code('- focus: later'), { message: /^c: malformed focus "later"/ });
  assert.throws(() => parseScript(ask('- take: ask', '- focus: 1-2 @ Ask')), { message: /^ask: terminal scene cannot have "focus"/ });
});

test('a scene id that appears twice is an error', () => {
  const scene = ['## intro', '- kind: concept', '- drawing: x', '', 'Text.', ''];
  assert.throws(() => parseScript(script(...scene, ...scene)), { message: /^intro: id appears twice/ });
});

test('a terminal scene needs a take', () => {
  assert.throws(() => parseScript(ask()), { message: /^ask: terminal scene needs "take"/ });
});

test('an unknown kind is an error', () => {
  assert.throws(() => parseScript(script('## a', '- kind: movie', '', 'Text.')), { message: /^a: unknown kind "movie"/ });
});

test('an unknown field is an error', () => {
  assert.throws(() => parseScript(ask('- take: ask', '- foo: 1')), { message: /^ask: unknown field "foo"/ });
});

test('a field that appears twice is an error, because one value would be lost', () => {
  assert.throws(() => parseScript(ask('- take: ask', '- take: other')), { message: /^ask: field "take" appears twice/ });
});

test('a field that belongs to another kind is an error', () => {
  assert.throws(() => parseScript(ask('- take: ask', '- drawing: x')), { message: /^ask: terminal scene cannot have "drawing"/ });
});

test('a list item after the narration is an error, not spoken text', () => {
  const late = script('## ask', '- kind: terminal', '- take: ask', '', 'Text.', '- cut: 1-2 Later');
  assert.throws(() => parseScript(late), { message: /^ask: field after the narration/ });
});

test('a scene without narration is an error', () => {
  assert.throws(() => parseScript(script('## ask', '- kind: terminal', '- take: ask')), { message: /^ask: no narration/ });
});

test('a cut or mark that ends before it starts is an error', () => {
  assert.throws(() => parseScript(ask('- take: ask', '- cut: 96-14 Later')), { message: /^ask: cut ends before it starts/ });
  assert.throws(() => parseScript(ask('- take: ask', '- mark: 1,2,3,4 @ 6-2')), { message: /^ask: mark ends before it starts/ });
});

test('a malformed cut or sample is an error', () => {
  assert.throws(() => parseScript(ask('- take: ask', '- cut: soon')), { message: /^ask: malformed cut "soon"/ });
  assert.throws(() => parseScript(script('## c', '- kind: code', '- sample: src/a.py', '', 'Text.')), {
    message: /^c: malformed sample "src\/a.py"/,
  });
});

test('a script without a title or without scenes is an error', () => {
  assert.throws(() => parseScript('## a\n'), { message: /^script: no title/ });
  assert.throws(() => parseScript(`${TITLE}\n`), { message: /^script: no scenes/ });
});

test('the lesson 1 script parses and fits the length target', () => {
  const { scenes } = parseScript(readFileSync(new URL('../m1/script.md', import.meta.url), 'utf8'));
  const words = scenes.flatMap((scene) => scene.narration.split(' ')).length;
  assert.ok(words >= 750 && words <= 900, `${words} words`);
});
