import assert from 'node:assert/strict';
import { test } from 'node:test';
import { LESSON_SECTIONS, isStub, lessonProblems } from './check-pages.ts';

const lesson = (sections: readonly string[], tested = '<Tested date="2026-12-24" model="qwen3:0.6b" />') =>
  sections.map((s) => `## ${s}\n\ntext\n`).join('\n') + `\n${tested}\n`;

const NO_TESTED = 'no <Tested date="YYYY-MM-DD" model="..." /> line';

test('a complete lesson has no problems', () => {
  assert.deepEqual(lessonProblems(lesson(LESSON_SECTIONS)), []);
});

test('a missing section is named', () => {
  assert.deepEqual(lessonProblems(lesson(LESSON_SECTIONS.filter((s) => s !== 'Try it'))), ['missing section "Try it"']);
});

test('sections out of order are reported', () => {
  const swapped = LESSON_SECTIONS.map((s) =>
    s === 'Run it' ? 'Follow the path' : s === 'Follow the path' ? 'Run it' : s,
  );
  assert.deepEqual(lessonProblems(lesson(swapped)), ['section "Follow the path" is out of order']);
});

test('a missing or malformed Tested line is reported', () => {
  assert.deepEqual(lessonProblems(lesson(LESSON_SECTIONS, '')), ['no <Tested date="YYYY-MM-DD" model="..." /> line']);
  assert.deepEqual(lessonProblems(lesson(LESSON_SECTIONS, '<Tested date="24/12/2026" model="x" />')), ['no <Tested date="YYYY-MM-DD" model="..." /> line']);
});

test('isStub finds the marker', () => {
  assert.equal(isStub(':::caution\nThis page is not written yet.\n:::\n'), true);
  assert.equal(isStub('## What Agno gives you\n'), false);
});

test('isStub ignores the marker inside a sentence, a code block or a comment', () => {
  assert.equal(isStub('A stub says "This page is not written yet." in a box.\n'), false);
  assert.equal(isStub('```md\nThis page is not written yet.\n```\n'), false);
  assert.equal(isStub('{/*\nThis page is not written yet.\n*/}\n'), false);
});

test('a page with frontmatter, an import line and CRLF endings is read', () => {
  const page = `---\ntitle: Agent\n# a YAML comment\n---\nimport Tested from '../../../components/Tested.astro';\n\n${lesson(LESSON_SECTIONS)}`;
  assert.deepEqual(lessonProblems(page), []);
  assert.deepEqual(lessonProblems(page.replaceAll('\n', '\r\n')), []);
});

test('trailing spaces do not change a heading or the Tested line', () => {
  const page = lesson(LESSON_SECTIONS).replace('## Run it\n', '## Run it   \n').replace('/>\n', '/>  \n');
  assert.deepEqual(lessonProblems(page), []);
});

test('headings and a Tested line in code, comments or frontmatter do not count', () => {
  const rest = LESSON_SECTIONS.filter((s) => s !== 'Try it');
  const hidden = '## Try it\n';
  for (const page of [
    `${lesson(rest)}\n\`\`\`md\n${hidden}\`\`\`\n`,
    `${lesson(rest)}\n~~~~md\n~~~\n${hidden}~~~~\n`,
    `${lesson(rest)}\n{/*\n${hidden}*/}\n`,
    `---\n${hidden}---\n${lesson(rest)}`,
  ]) {
    assert.deepEqual(lessonProblems(page), ['missing section "Try it"']);
  }
  const tested = '```mdx\n<Tested date="2026-12-24" model="qwen3:0.6b" />\n```';
  assert.deepEqual(lessonProblems(lesson(LESSON_SECTIONS, tested)), [NO_TESTED]);
});

test('the Tested line is a whole line with a model', () => {
  for (const tested of [
    'See <Tested date="2026-12-24" model="x" />',
    '<Tested date="2026-12-24" model="" />',
    '<Tested date="2026-12-24" model="  " />',
    '<Tested date="2026-12-24" />',
  ]) {
    assert.deepEqual(lessonProblems(lesson(LESSON_SECTIONS, tested)), [NO_TESTED]);
  }
});

test('an extra or repeated ## section is a problem, a deeper heading is not', () => {
  const page = lesson(LESSON_SECTIONS);
  assert.deepEqual(lessonProblems(`${page}\n### Extra\n`), []);
  assert.deepEqual(lessonProblems(`${page}\n## Extra\n`), ['unknown section "Extra"']);
  assert.deepEqual(lessonProblems(`${page}\n## Check\n`), ['section "Check" appears twice']);
  assert.deepEqual(lessonProblems(`${page}\n## Check\n\n## Check\n`), ['section "Check" appears twice']);
});

test('the Tested line may be indented or appear twice', () => {
  const tested = '<Tested date="2026-12-24" model="qwen3:0.6b" />';
  assert.deepEqual(lessonProblems(lesson(LESSON_SECTIONS, `  ${tested}`)), []);
  assert.deepEqual(lessonProblems(lesson(LESSON_SECTIONS, `${tested}\n${tested}`)), []);
});

test('closing #s on a heading fail the lesson instead of passing it', () => {
  const page = lesson(LESSON_SECTIONS).replace('## Check\n', '## Check ##\n');
  assert.deepEqual(lessonProblems(page), ['missing section "Check"', 'unknown section "Check ##"']);
});
