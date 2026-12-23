import assert from 'node:assert/strict';
import { test } from 'node:test';
import { adrPage, glossaryPage } from './sync-reference.ts';

test('glossaryPage adds frontmatter and drops the H1', () => {
  const page = glossaryPage('# Company Evaluation\n\nIntro.\n\n## Thinking styles\n');
  assert.ok(page.startsWith('---\ntitle: "Glossary"\n'));
  assert.ok(!page.includes('# Company Evaluation'));
  assert.ok(page.includes('Intro.\n\n## Thinking styles\n'));
});

test('adrPage builds slug, title and order from the file name', () => {
  const { slug, content } = adrPage(
    '0003-team-inside-workflow.md',
    '# A non-deterministic Team inside a deterministic Workflow\n\nBody.\n',
  );
  assert.equal(slug, '0003-team-inside-workflow');
  assert.ok(content.startsWith('---\ntitle: "ADR 0003: A non-deterministic Team inside a deterministic Workflow"\n'));
  assert.ok(content.includes('sidebar:\n  order: 3\n'));
  assert.ok(content.endsWith('Body.\n'));
});

test('a relative link in a source fails loudly', () => {
  assert.throws(
    () => adrPage('0001-x.md', '# T\n\nSee [design](../design.md).\n'),
    /0001-x\.md: relative link '\.\.\/design\.md' is not supported in synced pages/,
  );
});

test('an https link is kept', () => {
  const { content } = adrPage('0001-x.md', '# T\n\nSee [agno](https://docs.agno.com).\n');
  assert.ok(content.includes('[agno](https://docs.agno.com)'));
});

test('http, anchor and root-absolute links are kept', () => {
  const body = '[a](http://x.test) [b](#part) [c](/agno-playground/reference/glossary/)\n';
  assert.ok(glossaryPage(`# G\n\n${body}`).endsWith(body));
});

test('a relative link at the start of a line or second on a line fails', () => {
  assert.throws(() => glossaryPage('# G\n\n[a](a.md)\n'), /GLOSSARY\.md: relative link 'a\.md'/);
  assert.throws(
    () => glossaryPage('# G\n\n[a](#ok) and [b](b.md "Title")\n'),
    /GLOSSARY\.md: relative link 'b\.md'/,
  );
});

test('a relative link inside a code span fails too', () => {
  assert.throws(() => glossaryPage('# G\n\nWrite `[a](a.md)`.\n'), /relative link 'a\.md'/);
});

test('an ADR with no H1 on its first line fails', () => {
  assert.throws(() => adrPage('0001-x.md', 'Body.\n\n# Late\n'), /0001-x\.md: no H1 title/);
});

test('an ADR file name with no number fails', () => {
  assert.throws(() => adrPage('notes.md', '# T\n'), /notes\.md: ADR file name/);
});

test('a relative reference definition fails', () => {
  assert.throws(() => glossaryPage('# G\n\nSee [a][id].\n\n[id]: a.md\n'), /relative link 'a\.md'/);
});

test('a footnote definition is not a link', () => {
  const body = 'Claim.[^1]\n\n[^1]: Source text.\n';
  assert.ok(glossaryPage(`# G\n\n${body}`).endsWith(body));
});

test('a glossary with no H1 keeps its whole body', () => {
  assert.ok(glossaryPage('Intro.\n').endsWith('\n\nIntro.\n'));
});
