import { execFileSync } from 'node:child_process';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

export type SampleRef = { tag: string; path: string; start: number; end: number };
export type Sample = { ref: SampleRef; title: string | null; code: string; page: string; line: number };

const MARKER = /^\{\/\* sample: (m[0-8]):(\S+)#L(\d+)-L(\d+) \*\/\}$/;
/** Finds a line that means to be a marker, typos too. It must match MARKER, or the sample would go unchecked. */
const MARKER_INTENT = /\{\/\*\s*sample\b/i;
const FENCE = /^([ \t]*)(`{3,}|~{3,})(.*)$/;
const TITLE = /\btitle="([^"]*)"/;

export function findSamples(page: string, mdx: string): Sample[] {
  const lines = mdx.split(/\r?\n/);
  return lines.flatMap((text, index) => {
    const marker = text.trim();
    if (!MARKER_INTENT.test(marker)) {
      return [];
    }
    const line = index + 1;
    const [, tag, path, start, end] = MARKER.exec(marker) ?? [];
    if (tag === undefined || path === undefined) {
      throw new Error(`${page}:${line}: sample marker is malformed`);
    }
    const ref = { tag, path, start: Number(start), end: Number(end) };
    return [{ ref, ...readFence(lines, index + 1, `${page}:${line}`), page, line }];
  });
}

/** Reads the code fence that opens on `lines[first]`. */
function readFence(lines: string[], first: number, where: string): { title: string | null; code: string } {
  const [, indent, fence, info] = FENCE.exec(lines[first] ?? '') ?? [];
  if (indent === undefined || fence === undefined || info === undefined) {
    throw new Error(`${where}: sample marker is not followed by a code fence`);
  }
  const body = lines.slice(first + 1);
  const length = body.findIndex((text) => {
    const closing = text.trim();
    return closing.startsWith(fence) && closing === fence.charAt(0).repeat(closing.length);
  });
  if (length === -1) {
    throw new Error(`${where}: code fence is not closed`);
  }
  const code = body
    .slice(0, length)
    .map((text) => (text.startsWith(indent) ? text.slice(indent.length) : text.trimStart()))
    .join('\n');
  return { title: TITLE.exec(info)?.[1] ?? null, code };
}

export function checkSample(sample: Sample, fileAtTag: string): string[] {
  const { tag, path, start, end } = sample.ref;
  const problems: string[] = [];
  const title = `${path} (as of ${tag})`;
  if (sample.title !== title) {
    problems.push(`title must be "${title}"`);
  }
  const lines = fileAtTag.split(/\r?\n/);
  if (lines.at(-1) === '') {
    lines.pop();
  }
  if (start < 1 || start > end || end > lines.length) {
    problems.push(`lines ${start}-${end} are outside ${path} at ${tag} (${lines.length} lines)`);
  } else if (normalise(sample.code.split('\n')) !== normalise(lines.slice(start - 1, end))) {
    problems.push(`code differs from ${path} at ${tag}, lines ${start}-${end}`);
  }
  return problems;
}

/** Removes trailing whitespace, then the leading whitespace that all non-blank lines share. */
function normalise(lines: string[]): string {
  const trimmed = lines.map((line) => line.trimEnd());
  const indents = trimmed.filter((line) => line !== '').map((line) => line.slice(0, line.length - line.trimStart().length));
  const common = indents.reduce((shared, indent) => {
    let length = 0;
    while (length < shared.length && shared[length] === indent[length]) {
      length += 1;
    }
    return shared.slice(0, length);
  }, indents[0] ?? '');
  return trimmed.map((line) => line.slice(common.length)).join('\n');
}

export function readAtTag(repoRoot: string, tag: string, path: string): string {
  // Pipe stderr, so that git's own messages never reach the output.
  const git = (args: string[]): string =>
    execFileSync('git', args, { cwd: repoRoot, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  try {
    git(['rev-parse', '--verify', '--quiet', `refs/tags/${tag}`]);
  } catch {
    throw new Error(`tag ${tag} not found: run "git fetch --tags"`);
  }
  try {
    return git(['show', `${tag}:${path}`]);
  } catch {
    throw new Error(`${path} not found at ${tag}`);
  }
}

function report(problem: string): void {
  console.error(problem);
  process.exitCode = 1;
}

/** An expected problem is an `Error`: its message is the report. Anything else is thrown on. */
function messageOf(error: unknown): string {
  if (!(error instanceof Error)) {
    throw error;
  }
  return error.message;
}

/** Checks every page under `src/content/docs/`. The working directory is `site/`. */
function checkPages(): void {
  const docs = join(process.cwd(), 'src', 'content', 'docs');
  const repoRoot = join(process.cwd(), '..');
  const files = readdirSync(docs, { recursive: true, encoding: 'utf8' }).filter((name) => name.endsWith('.mdx'));
  for (const file of files.sort()) {
    const page = file.slice(0, -'.mdx'.length);
    let samples: Sample[] = [];
    try {
      samples = findSamples(page, readFileSync(join(docs, file), 'utf8'));
    } catch (error) {
      // The message of findSamples already names the page and the line.
      report(messageOf(error));
    }
    for (const sample of samples) {
      const where = `${page}:${sample.line}: `;
      try {
        for (const problem of checkSample(sample, readAtTag(repoRoot, sample.ref.tag, sample.ref.path))) {
          report(where + problem);
        }
      } catch (error) {
        report(where + messageOf(error));
      }
    }
  }
}

if (import.meta.main) {
  checkPages();
}
