import assert from 'node:assert/strict';
import { test } from 'node:test';
import { designItems, entryProblems, missingItems, type MapEntry } from './check-map.ts';

const DESIGN = [
  '## What it shows', '', '| Agno capability | Where |', '| --- | --- |',
  '| Agent + toolkits | M1 |', '| Team (`coordinate`) | M3 |', '',
  '### Runtime (all in Kubernetes)', '', '| Component | Image |', '| --- | --- |', '| `ollama` | x |', '',
  '## Agno 3.x facts we rely on', '', 'Checked on a date.', '', '- "Culture" was removed in v3.', '- `Step.max_retries` defaults to 3.', '',
].join('\n');
const items = designItems(DESIGN);
const pages = new Map([['lessons/1-agent', '## The technique\n\ntext\n\n### A pitfall\n']]);
const entry = (over: Partial<MapEntry>): MapEntry => ({ list: 'capabilities', match: 'Agent + toolkits', page: 'lessons/1-agent', section: 'The technique', ...over });

test('designItems reads the three lists', () => {
  assert.deepEqual(items.capabilities, ['Agent + toolkits', 'Team (`coordinate`)']);
  assert.deepEqual(items.runtime, ['`ollama`']);
  assert.deepEqual(items.facts, ['"Culture" was removed in v3.', '`Step.max_retries` defaults to 3.']);
});

test('designItems fails on a missing list', () => {
  assert.throws(() => designItems('## Something else\n'), /list "capabilities" not found in docs\/design\.md/);
});

test('a valid entry has no problems', () => {
  assert.deepEqual(entryProblems([entry({})], items, pages), []);
  assert.deepEqual(entryProblems([entry({ section: 'A pitfall' })], items, pages), []);
});

test('entryProblems names each bad entry', () => {
  assert.deepEqual(entryProblems([entry({ match: 'Nope' })], items, pages), ['capabilities "Nope": matches no item']);
  assert.deepEqual(entryProblems([entry({ list: 'facts', match: 'e' })], items, pages), ['facts "e": matches 2 items']);
  assert.deepEqual(entryProblems([entry({ page: 'lessons/9' })], items, pages), ['capabilities "Agent + toolkits": page lessons/9 does not exist']);
  assert.deepEqual(entryProblems([entry({ section: 'Gone' })], items, pages), ['capabilities "Agent + toolkits": no heading "Gone" on lessons/1-agent']);
});

test('missingItems lists items without an entry', () => {
  assert.deepEqual(missingItems([entry({})], items), [
    'capabilities: Team (`coordinate`)', 'runtime: `ollama`',
    'facts: "Culture" was removed in v3.', 'facts: `Step.max_retries` defaults to 3.',
  ]);
});

const BOTH = entry({ list: 'runtime', match: '' });

test('an empty match matches nothing, even on a list of one item', () => {
  assert.deepEqual(entryProblems([BOTH], items, pages), ['runtime "": match is empty']);
  assert.ok(missingItems([BOTH], items).includes('runtime: `ollama`'));
});

test('an entry reports its match problem and its page problem', () => {
  assert.deepEqual(entryProblems([entry({ match: 'Nope', page: 'lessons/9' })], items, pages), [
    'capabilities "Nope": matches no item',
    'capabilities "Nope": page lessons/9 does not exist',
  ]);
});

test('matching is case-sensitive and stays within the list of the entry', () => {
  assert.deepEqual(entryProblems([entry({ match: 'agent + toolkits' })], items, pages), ['capabilities "agent + toolkits": matches no item']);
  assert.deepEqual(entryProblems([entry({ list: 'runtime' })], items, pages), ['runtime "Agent + toolkits": matches no item']);
});

test('an item that is a prefix of another item cannot be matched alone', () => {
  const twins = { ...items, capabilities: ['Team', 'Team modes'] };
  assert.deepEqual(entryProblems([entry({ match: 'Team' })], twins, pages), ['capabilities "Team": matches 2 items']);
});

test('two entries may cover the same item', () => {
  const twice = [entry({}), entry({ section: 'A pitfall' })];
  assert.deepEqual(entryProblems(twice, items, pages), []);
  assert.equal(missingItems(twice, items).length, 4);
});

test('a heading may have any level, trailing #s, inline code and CRLF line ends', () => {
  const page = new Map([['p', '# One\r\n###### Six ##\r\n## Use `Team` ###   \r\n## C#\r\n']]);
  for (const section of ['One', 'Six', 'Use `Team`', 'C#', '  One  ']) {
    assert.deepEqual(entryProblems([entry({ page: 'p', section })], items, page), [], section);
  }
});

test('a # line that is not a heading does not count', () => {
  const hidden: [string, string][] = [
    ['a code fence', '```bash\n# Hidden\n```\n'],
    ['a longer fence around a fence', '````md\n```\n# Hidden\n```\n````\n'],
    ['a tilde fence', '  ~~~\n# Hidden\n  ~~~\n'],
    ['a fence that is not closed', '```\n# Hidden\n'],
    ['frontmatter', '---\ntitle: x\n# Hidden\n---\n'],
    ['an MDX comment', '{/*\n## Hidden\n*/}\n'],
  ];
  for (const [name, text] of hidden) {
    assert.deepEqual(
      entryProblems([entry({ page: 'p', section: 'Hidden' })], items, new Map([['p', text]])),
      ['capabilities "Agent + toolkits": no heading "Hidden" on p'],
      name,
    );
  }
});

test('a heading after a fence, frontmatter or comment counts', () => {
  const page = new Map([['p', '---\ntitle: x\n---\n{/* a */}\n```\ncode\n```\n## Seen\n']]);
  assert.deepEqual(entryProblems([entry({ page: 'p', section: 'Seen' })], items, page), []);
});

test('table cells keep code spans and escaped pipes, and a row needs no leading pipe', () => {
  const design = DESIGN.replace('| Team (`coordinate`) | M3 |', '| `a \\| b` \\| c | M3 |\nBare row | M4');
  assert.deepEqual(designItems(design).capabilities, ['Agent + toolkits', '`a | b` | c', 'Bare row']);
});

test('a section ends at the next heading of its level, and a fact is a top-level bullet', () => {
  const design = `${DESIGN}  - indented\n\`\`\`\n- in a fence\n\`\`\`\n### Sub\n\n- still a fact\n\n## Next\n\n- not a fact\n`;
  assert.deepEqual(designItems(design).facts.slice(2), ['still a fact']);
});

test('designItems fails on each list that is empty', () => {
  assert.throws(() => designItems(DESIGN.replace('| `ollama` | x |', '')), /list "runtime" not found/);
  assert.throws(() => designItems(DESIGN.slice(0, DESIGN.indexOf('- "Culture"'))), /list "facts" not found/);
});

test('a blank match or an empty section never passes', () => {
  assert.deepEqual(entryProblems([entry({ match: ' ' })], items, pages), ['capabilities " ": match is empty']);
  assert.deepEqual(
    entryProblems([entry({ page: 'p', section: '' })], items, new Map([['p', '## \n## ##\n']])),
    ['capabilities "Agent + toolkits": no heading "" on p'],
  );
});

test('inline triple backticks at the start of a line open no fence', () => {
  const page = new Map([['p', '```a``` is code\n## Seen\n']]);
  assert.deepEqual(entryProblems([entry({ page: 'p', section: 'Seen' })], items, page), []);
});
