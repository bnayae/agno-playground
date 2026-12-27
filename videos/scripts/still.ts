/** Shorter than this is a pause for the voice, not a wait for the model. */
const SHORTEST = 4;
/** Stays visible before and after the cut. */
const EDGE = 1;

/** The part of the longest wait in a take that can be cut, read from the log of ffmpeg's freezedetect filter. */
export function stillStretch(log: string, takeSeconds: number): { from: number; to: number } | undefined {
  const ends = [...log.matchAll(/freeze_end: ([\d.]+)/g)].map((match) => Number(match[1]));
  const stretches = [...log.matchAll(/freeze_start: ([\d.]+)/g)].map((match, index) => {
    const start = Number(match[1]);
    return { start, end: ends[index] ?? takeSeconds };
  });
  const longest = stretches.toSorted((a, b) => b.end - b.start - (a.end - a.start))[0];
  if (longest === undefined || longest.end - longest.start <= SHORTEST) {
    return undefined;
  }
  return { from: longest.start + EDGE, to: longest.end - EDGE };
}
