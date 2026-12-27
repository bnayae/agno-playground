export type TakeState = 'fresh' | 'stale' | 'missing';

/** A take is fresh while the tape or script that made it has not changed since. */
export function takeState(sourceHash: string, recordedHash: string | undefined, fileExists: boolean): TakeState {
  if (!fileExists) {
    return 'missing';
  }
  return sourceHash === recordedHash ? 'fresh' : 'stale';
}
