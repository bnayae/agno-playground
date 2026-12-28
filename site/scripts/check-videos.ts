import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { parseArgs } from 'node:util';
import { textLines } from './check-map.ts';

const VIDEO_LINE = /^<LessonVideo name="([^"]+)" title="[^"]+" \/>$/;
/** The video ends less than one second after the voice. */
const LONGEST_REST = 2;

export const VIDEOS: readonly string[] = ['overview', 'm0', 'm1', 'm2', 'm3', 'm4', 'm5', 'm6', 'm7', 'm8'];

/** The video that a page must show, or undefined for a page without one. */
export function expectedVideo(slug: string): string | undefined {
  const lesson = /^lessons\/(\d+)-/.exec(slug)?.[1];
  if (lesson !== undefined) {
    return `m${lesson}`;
  }
  return slug === 'start/what-agno-gives-you' ? 'overview' : undefined;
}

export function pageProblems(slug: string, mdx: string): string[] {
  const expected = expectedVideo(slug);
  const found = textLines(mdx).flatMap((line) => VIDEO_LINE.exec(line.trim())?.[1] ?? []);
  if (expected === undefined || (found.length === 1 && found[0] === expected)) {
    return [];
  }
  return [`${slug}: expected one <LessonVideo name="${expected}" ... /> line, found ${found.join(', ') || 'none'}`];
}

export function pairProblems(files: readonly string[]): string[] {
  const partner = (file: string): string => (file.endsWith('.mp4') ? file.replace(/mp4$/, 'vtt') : file.replace(/vtt$/, 'mp4'));
  return files.filter((file) => /\.(mp4|vtt)$/.test(file) && !files.includes(partner(file))).map((file) => `${file} has no ${partner(file)}`);
}

/** Reads the movie header box, so that the check needs no ffmpeg on the build machine. */
export function movieSeconds(file: Buffer): number {
  const box = file.indexOf('mvhd', 0, 'latin1');
  if (box === -1) {
    throw new Error('not an MP4 file');
  }
  const body = box + 4;
  // Version 1 of the box has 64-bit times.
  const [scaleAt, duration] =
    file.readUInt8(body) === 1 ? [body + 20, Number(file.readBigUInt64BE(body + 24))] : [body + 12, file.readUInt32BE(body + 16)];
  return duration / file.readUInt32BE(scaleAt);
}

export function captionsEnd(vtt: string): number {
  const last = [...vtt.matchAll(/--> (\d+):(\d+):(\d+\.\d+)/g)].at(-1);
  if (last === undefined) {
    throw new Error('no cue in the captions');
  }
  return Number(last[1]) * 3600 + Number(last[2]) * 60 + Number(last[3]);
}

export function captionProblems(name: string, movie: Buffer, vtt: string): string[] {
  const note = `NOTE video: ${name}`;
  if (!vtt.split(/\r?\n/).includes(note)) {
    return [`${name}.vtt does not say "${note}": build the video again`];
  }
  const seconds = movieSeconds(movie);
  const end = captionsEnd(vtt);
  return end <= seconds && seconds - end <= LONGEST_REST ? [] : [`${name}.vtt ends at ${end} s, but ${name}.mp4 is ${seconds} s long`];
}

/** Checks the files that are there. With `complete`, all videos of the site must be there. */
function folderProblems(folder: string, complete: boolean): string[] {
  const files = existsSync(folder) ? readdirSync(folder) : [];
  const missing = complete ? VIDEOS.filter((name) => !files.includes(`${name}.mp4`)).map((name) => `${name}.mp4 is missing`) : [];
  const pairs = pairProblems(files);
  const captions = files
    .filter((file) => file.endsWith('.mp4') && files.includes(file.replace(/mp4$/, 'vtt')))
    .flatMap((file) => {
      const name = file.slice(0, -'.mp4'.length);
      try {
        return captionProblems(name, readFileSync(join(folder, file)), readFileSync(join(folder, `${name}.vtt`), 'utf8'));
      } catch (error) {
        return [`${name}: ${error instanceof Error ? error.message : String(error)}`];
      }
    });
  return [...missing, ...pairs, ...captions];
}

/** Checks the pages under `src/content/docs`. The working directory is `site/`. */
function allPageProblems(): string[] {
  const docs = join(process.cwd(), 'src', 'content', 'docs');
  const slugs = readdirSync(docs, { recursive: true, encoding: 'utf8' })
    .filter((name) => name.endsWith('.mdx'))
    .map((name) => name.slice(0, -'.mdx'.length));
  const found = slugs.map(expectedVideo);
  return [
    ...VIDEOS.filter((name) => !found.includes(name)).map((name) => `no page for the video ${name}`),
    ...slugs.flatMap((slug) => pageProblems(slug, readFileSync(join(docs, `${slug}.mdx`), 'utf8'))),
  ];
}

if (import.meta.main) {
  // --files checks only a folder, before scripts/site-videos.sh puts its videos in the site. --some: not all must be there.
  const { values } = parseArgs({ options: { files: { type: 'string' }, some: { type: 'boolean', default: false } } });
  const problems =
    values.files === undefined
      ? [...allPageProblems(), ...folderProblems(join(process.cwd(), 'public', 'videos'), false)]
      : folderProblems(values.files, !values.some);
  for (const problem of problems) {
    console.error(problem);
    process.exitCode = 1;
  }
}
