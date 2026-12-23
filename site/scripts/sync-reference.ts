import { mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

/** Inline link or image target `](target)`, or reference definition `[id]: target`. */
const LINK_TARGETS = /\]\(\s*([^\s)]+)|^ {0,3}\[(?!\^)[^\]]+\]:\s*(\S+)/gm;
const ALLOWED_TARGET = /^(https:\/\/|http:\/\/|#|\/)/;
const LEADING_H1 = /^\s*# +(.+)\n*/;
const ADR_FILE_NAME = /^((\d{4})-.+)\.md$/;

export function glossaryPage(source: string): string {
  assertNoRelativeLinks('GLOSSARY.md', source);
  return page(['title: "Glossary"'], 'GLOSSARY.md', source.replace(LEADING_H1, ''));
}

export function adrPage(fileName: string, source: string): { slug: string; content: string } {
  const [, slug, number] = ADR_FILE_NAME.exec(fileName) ?? [];
  if (slug === undefined || number === undefined) {
    throw new Error(`${fileName}: ADR file name must look like 0001-name.md`);
  }
  const heading = LEADING_H1.exec(source)?.[1];
  if (heading === undefined) {
    throw new Error(`${fileName}: no H1 title on the first line`);
  }
  assertNoRelativeLinks(fileName, source);
  const frontmatter = [
    `title: ${JSON.stringify(`ADR ${number}: ${heading.trim()}`)}`,
    'sidebar:',
    `  order: ${Number(number)}`,
  ];
  return { slug, content: page(frontmatter, `adr/${fileName}`, source.replace(LEADING_H1, '')) };
}

function assertNoRelativeLinks(fileName: string, source: string): void {
  for (const match of source.matchAll(LINK_TARGETS)) {
    const target = match[1] ?? match[2];
    if (target !== undefined && !ALLOWED_TARGET.test(target)) {
      throw new Error(`${fileName}: relative link '${target}' is not supported in synced pages`);
    }
  }
}

function page(frontmatter: string[], sourcePath: string, body: string): string {
  const notice = `<!-- Generated from docs/${sourcePath}. Edit that file, not this one. -->`;
  return ['---', ...frontmatter, '---', notice, '', body].join('\n');
}

/** Reads `../docs` and writes the pages. The working directory is `site/`. */
function sync(): void {
  const docs = join(process.cwd(), '..', 'docs');
  const reference = join(process.cwd(), 'src', 'content', 'docs', 'reference');
  const decisions = join(reference, 'decisions');

  writeFileSync(join(reference, 'glossary.md'), glossaryPage(readFileSync(join(docs, 'GLOSSARY.md'), 'utf8')));

  // Start empty, so a renamed or deleted ADR leaves no old page behind.
  rmSync(decisions, { recursive: true, force: true });
  mkdirSync(decisions, { recursive: true });
  for (const fileName of readdirSync(join(docs, 'adr')).filter((name) => name.endsWith('.md'))) {
    const { slug, content } = adrPage(fileName, readFileSync(join(docs, 'adr', fileName), 'utf8'));
    writeFileSync(join(decisions, `${slug}.md`), content);
  }
}

if (import.meta.main) {
  sync();
}
