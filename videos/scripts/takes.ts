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

/** The hash of what a take depends on: its tape or script, the shared files, and for a browser take the narration that it follows. */
export function sourceHash(videos: string, lesson: string, scene: TakeScene): string {
  const hash = createHash('sha256').update(readFileSync(join(videos, takeFiles(lesson, scene).source)));
  for (const file of SHARED[scene.kind]) {
    hash.update(readFileSync(join(videos, file)));
  }
  if (scene.kind === 'browser') {
    hash.update(scene.narration);
  }
  return hash.digest('hex');
}

export function stateOf(videos: string, lesson: string, scene: TakeScene): TakeState {
  const files = takeFiles(lesson, scene);
  if (!existsSync(join(videos, files.source))) {
    return 'missing';
  }
  const hash = join(videos, files.hash);
  const recorded = existsSync(hash) ? readFileSync(hash, 'utf8').trim() : undefined;
  return takeState(sourceHash(videos, lesson, scene), recorded, existsSync(join(videos, files.file)));
}

/** `node takes.ts <lesson>` prints one line per take, in the order of the script: name, state, source, file, hash file, hash. */
function main(lesson: string): void {
  const videos = join(import.meta.dirname, '..');
  const { scenes } = parseScript(readFileSync(join(videos, lesson, 'script.md'), 'utf8'));
  const seen = new Set<string>();
  for (const scene of scenes) {
    if ('take' in scene && !seen.has(scene.take)) {
      seen.add(scene.take);
      const files = takeFiles(lesson, scene);
      if (!existsSync(join(videos, files.source))) {
        throw new Error(`${scene.id}: videos/${files.source} does not exist`);
      }
      console.log([scene.take, stateOf(videos, lesson, scene), files.source, files.file, files.hash, sourceHash(videos, lesson, scene)].join('\t'));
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
