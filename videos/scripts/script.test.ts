import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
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
      '- mark: 80,420,900,60 @ The reply',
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
        marks: [{ x: 80, y: 420, width: 900, height: 60, phrase: 'The reply' }],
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
  assert.throws(() => parseScript(ask('- take: ask', '- Mark: 1')), { message: /^ask: malformed field "- Mark: 1"/ });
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

test('a cut that ends before it starts is an error', () => {
  assert.throws(() => parseScript(ask('- take: ask', '- cut: 96-14 Later')), { message: /^ask: cut ends before it starts/ });
  assert.throws(() => parseScript(ask('- take: ask', '- mark: 1,2 @ Ask')), { message: /^ask: malformed mark "1,2 @ Ask"/ });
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

test('a cut can ask for the longest still stretch of the take', () => {
  const [scene] = parseScript(ask('- take: ask', '- cut: still A few minutes later')).scenes;
  assert.equal(scene?.stillCard, 'A few minutes later');
  assert.deepEqual(scene.cuts, []);
  assert.throws(() => parseScript(ask('- take: ask', '- cut: still One', '- cut: still Two')), { message: /^ask: more than one "cut: still"/ });
});

test('a scene without a take cannot have a cut, because nothing would be cut', () => {
  for (const cut of ['1-2 Later', 'still Later']) {
    assert.throws(() => parseScript(script('## a', '- kind: concept', '- drawing: x', `- cut: ${cut}`, '', 'Text.')), {
      message: /^a: concept scene cannot have "cut"/,
    });
  }
});

test('a scene id is a plain name, because it becomes a file name', () => {
  for (const id of ['two words', 'a/b', 'A', '']) {
    assert.throws(() => parseScript(script(`## ${id}`, '- kind: concept', '- drawing: x', '', 'Text.')), { message: /a scene id has only/ });
  }
});

test('a heading inside a scene is an error, not spoken text', () => {
  assert.throws(() => parseScript(script('## a', '- kind: concept', '- drawing: x', '', '### Part', 'Text.')), {
    message: /^a: heading inside the scene: "### Part"/,
  });
});

const VIDEOS = join(import.meta.dirname, '..');
for (const name of readdirSync(VIDEOS).filter((folder) => existsSync(join(VIDEOS, folder, 'script.md')))) {
  test(`the script of ${name} parses and fits its length target`, () => {
    const { scenes } = parseScript(readFileSync(join(VIDEOS, name, 'script.md'), 'utf8'));
    const words = scenes.flatMap((scene) => scene.narration.split(' ')).length;
    const [least, most] = name === 'overview' ? [280, 420] : [650, 900];
    assert.ok(words >= least && words <= most, `${words} words, expected ${least} to ${most}`);
  });
}
