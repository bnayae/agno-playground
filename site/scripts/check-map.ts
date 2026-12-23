import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { parseArgs } from 'node:util';
import * as z from 'zod';

export type ListName = 'capabilities' | 'runtime' | 'facts';
export type MapEntry = { list: ListName; match: string; page: string; section: string };

const MAP: z.ZodType<MapEntry[]> = z.array(
  z.strictObject({
    list: z.enum(['capabilities', 'runtime', 'facts']),
    match: z.string(),
    page: z.string(),
    section: z.string(),
  }),
);

const HEADING = /^[ \t]*(#{1,6})[ \t]+(.*)$/;
/** The `#`s that may close a heading. A `#` with no space before it, as in `C#`, is text. */
const CLOSING_HASHES = /(^|[ \t])#+[ \t]*$/;
/** An opening code fence. A backtick fence has no backtick after it: that would be inline code. */
const FENCE = /^[ \t]*(`{3,}(?=[^`]*$)|~{3,})/;
const FRONTMATTER = /^---\r?\n[\s\S]*?\r?\n---[ \t]*(?=\r?\n|$)/;
const MDX_COMMENT = /\{\/\*[\s\S]*?\*\/\}/g;
/** The first cell of a table row. An escaped pipe does not end it. */
const FIRST_CELL = /^[ \t]*\|?((?:\\.|[^\\|])*)/;

/** The lines that are Markdown text: no frontmatter, code fences or MDX comments. */
export function textLines(markdown: string): string[] {
  const kept: string[] = [];
  let fence: string | undefined;
  for (const line of markdown.replace(FRONTMATTER, '').split(/\r?\n/)) {
    if (fence !== undefined) {
      const closing = line.trim();
      if (closing.startsWith(fence) && closing === fence.charAt(0).repeat(closing.length)) {
        fence = undefined;
      }
      continue;
    }
    fence = FENCE.exec(line)?.[1];
    if (fence === undefined) {
      kept.push(line);
    }
  }
  return kept.join('\n').replace(MDX_COMMENT, '').split('\n');
}

/** The lines under the line `heading`, up to the next heading of the same or a higher level. */
function sectionLines(lines: string[], heading: string): string[] {
  const start = lines.findIndex((line) => line.trimEnd() === heading);
  if (start === -1) {
    return [];
  }
  const level = heading.indexOf(' ');
  const body = lines.slice(start + 1);
  const end = body.findIndex((line) => {
    const hashes = HEADING.exec(line)?.[1];
    return hashes !== undefined && hashes.length <= level;
  });
  return end === -1 ? body : body.slice(0, end);
}

/** The first cell of each row of the first table in `lines`. The header row is not one of them. */
function firstCells(lines: string[]): string[] {
  const delimiter = lines.findIndex((line) => /^\|[ \t:|-]+$/.test(line.trimEnd()));
  if (delimiter === -1) {
    return [];
  }
  const rows = lines.slice(delimiter + 1);
  const end = rows.findIndex((line) => line.trim() === '');
  return rows
    .slice(0, end === -1 ? rows.length : end)
    .map((row) => (FIRST_CELL.exec(row)?.[1] ?? '').replaceAll('\\|', '|').trim());
}

export function designItems(designMd: string): Record<ListName, string[]> {
  const lines = textLines(designMd);
  const items: Record<ListName, string[]> = {
    capabilities: firstCells(sectionLines(lines, '## What it shows')),
    runtime: firstCells(sectionLines(lines, '### Runtime (all in Kubernetes)')),
    facts: sectionLines(lines, '## Agno 3.x facts we rely on')
      .filter((line) => line.startsWith('- '))
      .map((line) => line.slice(2).trim()),
  };
  for (const [name, list] of Object.entries(items)) {
    if (list.length === 0) {
      throw new Error(`list "${name}" not found in docs/design.md`);
    }
  }
  return items;
}

function headings(page: string): string[] {
  return textLines(page)
    .map((line) => (HEADING.exec(line)?.[2] ?? '').replace(CLOSING_HASHES, '').trim())
    .filter((text) => text !== '');
}

/** A blank `match` is part of every item, so it must match none. */
function matches(item: string, match: string): boolean {
  return match.trim() !== '' && item.includes(match);
}

export function entryProblems(entries: MapEntry[], items: Record<ListName, string[]>, pages: Map<string, string>): string[] {
  return entries.flatMap(({ list, match, page, section }) => {
    const where = `${list} "${match}": `;
    const problems: string[] = [];
    const count = items[list].filter((item) => matches(item, match)).length;
    if (match.trim() === '') {
      problems.push(`${where}match is empty`);
    } else if (count !== 1) {
      problems.push(where + (count === 0 ? 'matches no item' : `matches ${count} items`));
    }
    const text = pages.get(page);
    if (text === undefined) {
      problems.push(`${where}page ${page} does not exist`);
    } else if (!headings(text).includes(section.trim())) {
      problems.push(`${where}no heading "${section}" on ${page}`);
    }
    return problems;
  });
}

export function missingItems(entries: MapEntry[], items: Record<ListName, string[]>): string[] {
  const lists: ListName[] = ['capabilities', 'runtime', 'facts'];
  return lists.flatMap((list) =>
    items[list]
      .filter((item) => !entries.some((entry) => entry.list === list && matches(item, entry.match)))
      .map((item) => `${list}: ${item}`),
  );
}

function readMap(file: string): MapEntry[] {
  let problem: string;
  try {
    const map = MAP.safeParse(JSON.parse(readFileSync(file, 'utf8')));
    if (map.success) {
      return map.data;
    }
    problem = map.error.issues.map((issue) => `${issue.path.join('.') || 'root'}: ${issue.message}`).join('; ');
  } catch (error) {
    if (!(error instanceof SyntaxError)) {
      throw error;
    }
    problem = error.message;
  }
  throw new Error(`capability-map.json: ${problem}`);
}

/** Checks `capability-map.json` against the design and the pages. The working directory is `site/`. */
function checkMap(complete: boolean): string[] {
  const docs = join(process.cwd(), 'src', 'content', 'docs');
  const entries = readMap(join(process.cwd(), 'capability-map.json'));
  const items = designItems(readFileSync(join(process.cwd(), '..', 'docs', 'design.md'), 'utf8'));
  const files = readdirSync(docs, { recursive: true, encoding: 'utf8' }).filter((name) => name.endsWith('.mdx'));
  const pages = new Map(files.map((file) => [file.slice(0, -'.mdx'.length), readFileSync(join(docs, file), 'utf8')]));
  return [...entryProblems(entries, items, pages), ...(complete ? missingItems(entries, items) : [])];
}

if (import.meta.main) {
  let problems: string[];
  try {
    // parseArgs rejects an unknown argument, so a mistyped --complete cannot pass as a full check.
    const { values } = parseArgs({ options: { complete: { type: 'boolean', default: false } } });
    problems = checkMap(values.complete);
  } catch (error) {
    if (!(error instanceof Error)) {
      throw error;
    }
    // A JSON syntax error quotes the file, so its message can have line breaks.
    problems = [error.message.replace(/\s*\n\s*/g, ' ')];
  }
  for (const problem of problems) {
    console.error(problem);
    process.exitCode = 1;
  }
}
