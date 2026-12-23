import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { parseArgs } from 'node:util';
import { textLines } from './check-map.ts';

export const STUB_MARKER = 'This page is not written yet.';

/** The `##` headings of every lesson, in order. */
export const LESSON_SECTIONS = [
  'What Agno gives you',
  'Before you start',
  'Run it',
  'Follow the path',
  'The technique',
  'Use it yourself',
  'Try it',
  'Check',
  'If it fails',
  'Go deeper',
] as const;

const SECTION_HEADING = /^[ \t]*##[ \t]+(.*)$/;
const TESTED_LINE = /^<Tested date="\d{4}-\d{2}-\d{2}" model="[^"]*[^" \t][^"]*" \/>$/;

/** The marker must be a line of its own, so a page that only quotes it is not a stub. */
export function isStub(mdx: string): boolean {
  return textLines(mdx).some((line) => line.trim() === STUB_MARKER);
}

/** The problems of one written lesson. */
export function lessonProblems(mdx: string): string[] {
  const lines = textLines(mdx);
  const found = lines.flatMap((line) => SECTION_HEADING.exec(line)?.[1]?.trim() ?? []);
  const known: readonly string[] = LESSON_SECTIONS;
  const problems: string[] = [];
  for (const [index, section] of known.entries()) {
    const at = found.indexOf(section);
    const previous = known[index - 1];
    if (at === -1) {
      problems.push(`missing section "${section}"`);
    } else if (previous !== undefined && at < found.indexOf(previous)) {
      problems.push(`section "${section}" is out of order`);
    }
  }
  for (const name of new Set(found)) {
    if (!known.includes(name)) {
      problems.push(`unknown section "${name}"`);
    } else if (found.indexOf(name) !== found.lastIndexOf(name)) {
      problems.push(`section "${name}" appears twice`);
    }
  }
  if (!lines.some((line) => TESTED_LINE.test(line.trim()))) {
    problems.push('no <Tested date="YYYY-MM-DD" model="..." /> line');
  }
  return problems;
}

/** Checks the pages under `src/content/docs`. The working directory is `site/`. */
function checkPages(strict: boolean): string[] {
  const docs = join(process.cwd(), 'src', 'content', 'docs');
  const slugs = readdirSync(docs, { recursive: true, encoding: 'utf8' })
    .filter((name) => name.endsWith('.mdx'))
    .map((name) => name.slice(0, -'.mdx'.length))
    .sort();
  // With no lesson to read, the check would pass without checking anything.
  if (!slugs.some((slug) => slug.startsWith('lessons/'))) {
    return ['no lesson pages found in src/content/docs/lessons'];
  }
  return slugs.flatMap((slug) => {
    const mdx = readFileSync(join(docs, `${slug}.mdx`), 'utf8');
    if (isStub(mdx)) {
      return strict ? [`${slug}: not written yet`] : [];
    }
    return slug.startsWith('lessons/') ? lessonProblems(mdx).map((problem) => `${slug}: ${problem}`) : [];
  });
}

if (import.meta.main) {
  let problems: string[];
  try {
    // parseArgs rejects an unknown argument, so a mistyped --strict cannot pass as a full check.
    const { values } = parseArgs({ options: { strict: { type: 'boolean', default: false } } });
    problems = checkPages(values.strict);
  } catch (error) {
    if (!(error instanceof Error)) {
      throw error;
    }
    problems = [error.message];
  }
  for (const problem of problems) {
    console.error(problem);
    process.exitCode = 1;
  }
}
