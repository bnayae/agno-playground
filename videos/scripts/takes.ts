import { createHash } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { parseScript } from './script.ts';

export type TakeState = 'fresh' | 'stale' | 'missing';
/** Paths relative to `videos/`. */
export type TakeFiles = { source: string; file: string; hash: string };
type TakeScene = { kind: 'terminal' | 'browser'; take: string; narration: string };

/** A take is fresh while the tape or script that made it has not changed since. */
export function takeState(sourceHash: string, recordedHash: string | undefined, fileExists: boolean): TakeState {
  if (!fileExists) {
    return 'missing';
  }
  return sourceHash === recordedHash ? 'fresh' : 'stale';
}

/** VHS writes H.264. Playwright's `.mp4` loses time, so browser takes are `.webm`. */
export function takeFiles(lesson: string, { kind, take }: Omit<TakeScene, 'narration'>): TakeFiles {
  const [source, file] = kind === 'terminal' ? ['tape', 'mp4'] : ['ts', 'webm'];
  return {
    source: `${lesson}/takes/${take}.${source}`,
    file: `.takes/${lesson}/${take}.${file}`,
    hash: `.takes/${lesson}/${take}.sha256`,
  };
}

/** The files that all takes of a kind use. */
const SHARED = {
  terminal: ['theme/terminal.tape'],
  browser: ['scripts/browser.ts', 'scripts/aspire.ts', 'voice.env'],
};

/** The recordings of the terminal takes before this one. They run the app, so later takes show their runs. */
function recordingsBefore(videos: string, lesson: string, scenes: readonly TakeScene[], take: string): Buffer[] {
  const before = scenes.slice(0, Math.max(0, scenes.findIndex((scene) => scene.take === take)));
  const files = new Set(before.filter(({ kind }) => kind === 'terminal').map((scene) => join(videos, takeFiles(lesson, scene).file)));
  return [...files].filter((file) => existsSync(file)).map((file) => readFileSync(file));
}

/**
 * The hash of what a take depends on: its tape or script, the shared files, the terminal takes before it,
 * and for a browser take the narration that it follows. `scenes` are the scenes with a take, in script order.
 */
export function sourceHash(videos: string, lesson: string, scenes: readonly TakeScene[], scene: TakeScene): string {
  const source = readFileSync(join(videos, takeFiles(lesson, scene).source), 'utf8');
  const hash = createHash('sha256').update(source);
  const helpers = [...source.matchAll(/(?:\.\.\/\.\.\/|Source videos\/|source videos\/)((?:scripts|theme)\/[a-z-]+\.(?:ts|sh|tape))/g)].map((match) => match[1] ?? '');
  const shared = SHARED[scene.kind];
  for (const file of [...shared, ...helpers.filter((helper) => !shared.includes(helper))]) {
    hash.update(readFileSync(join(videos, file)));
  }
  for (const recording of recordingsBefore(videos, lesson, scenes, scene.take)) {
    hash.update(recording);
  }
  if (scene.kind === 'browser') {
    hash.update(scene.narration);
  }
  return hash.digest('hex');
}

export function stateOf(videos: string, lesson: string, scenes: readonly TakeScene[], scene: TakeScene): TakeState {
  const files = takeFiles(lesson, scene);
  if (!existsSync(join(videos, files.source))) {
    return 'missing';
  }
  const hash = join(videos, files.hash);
  const recorded = existsSync(hash) ? readFileSync(hash, 'utf8').trim() : undefined;
  return takeState(sourceHash(videos, lesson, scenes, scene), recorded, existsSync(join(videos, files.file)));
}

/** `node takes.ts <lesson>` prints one line per take, in the order of the script: name, state, source, file, hash file, hash. */
function main(lesson: string): void {
  const videos = join(import.meta.dirname, '..');
  const scenes = parseScript(readFileSync(join(videos, lesson, 'script.md'), 'utf8')).scenes.filter((scene) => 'take' in scene);
  const seen = new Set<string>();
  for (const scene of scenes) {
    if (!seen.has(scene.take)) {
      seen.add(scene.take);
      const files = takeFiles(lesson, scene);
      if (!existsSync(join(videos, files.source))) {
        throw new Error(`${scene.id}: videos/${files.source} does not exist`);
      }
      console.log([scene.take, stateOf(videos, lesson, scenes, scene), files.source, files.file, files.hash, sourceHash(videos, lesson, scenes, scene)].join('\t'));
    }
  }
}

if (import.meta.main) {
  try {
    main(process.argv[2] ?? '');
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}
