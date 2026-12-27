import { createHash } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

export type TakeState = 'fresh' | 'stale' | 'missing';
/** Paths relative to `videos/`. */
export type TakeFiles = { source: string; file: string; hash: string };

/** A take is fresh while the tape or script that made it has not changed since. */
export function takeState(sourceHash: string, recordedHash: string | undefined, fileExists: boolean): TakeState {
  if (!fileExists) {
    return 'missing';
  }
  return sourceHash === recordedHash ? 'fresh' : 'stale';
}

/** VHS writes H.264. Playwright's `.mp4` loses time, so browser takes are `.webm`. */
export function takeFiles(lesson: string, { kind, take }: { kind: 'terminal' | 'browser'; take: string }): TakeFiles {
  const [source, file] = kind === 'terminal' ? ['tape', 'mp4'] : ['ts', 'webm'];
  return {
    source: `${lesson}/takes/${take}.${source}`,
    file: `.takes/${lesson}/${take}.${file}`,
    hash: `.takes/${lesson}/${take}.sha256`,
  };
}

/** The hash of the tape or script. An edit of it makes the take stale. */
export function sourceHash(videos: string, { source }: TakeFiles): string {
  return createHash('sha256').update(readFileSync(join(videos, source))).digest('hex');
}

export function stateOf(videos: string, files: TakeFiles): TakeState {
  if (!existsSync(join(videos, files.source))) {
    return 'missing';
  }
  const hash = join(videos, files.hash);
  const recorded = existsSync(hash) ? readFileSync(hash, 'utf8').trim() : undefined;
  return takeState(sourceHash(videos, files), recorded, existsSync(join(videos, files.file)));
}
