/** Shorter than this is a pause for the voice, not a wait for the model. */
const SHORTEST = 4;
/** The typed command stays visible this long before the cut. */
const BEFORE = 2;
/** The end of the wait stays visible this long after the cut. */
const AFTER = 1;

type Stretch = { start: number; end: number };

function stretchesOf(log: string, takeSeconds: number): Stretch[] {
  const ends = [...log.matchAll(/freeze_end: ([\d.]+)/g)].map((match) => Number(match[1]));
  return [...log.matchAll(/freeze_start: ([\d.]+)/g)].map((match, index) => ({ start: Number(match[1]), end: ends[index] ?? takeSeconds }));
}

const isWait = ({ start, end }: Stretch): boolean => end - start > SHORTEST;

/**
 * The part of the longest wait in a take that can be cut, read from two logs of ffmpeg's freezedetect filter.
 * The coarse log finds the wait, but does not see a typed command: a few letters change too little of the picture.
 * The fine log sees the typing, but noise of the compression can split one wait into parts.
 */
export function stillStretch(coarse: string, fine: string, takeSeconds: number): { from: number; to: number } | undefined {
  const longest = stretchesOf(coarse, takeSeconds).toSorted((a, b) => b.end - b.start - (a.end - a.start))[0];
  if (longest === undefined || !isWait(longest)) {
    return undefined;
  }
  const typed = stretchesOf(fine, takeSeconds).find((stretch) => isWait(stretch) && stretch.start >= longest.start && stretch.end <= longest.end);
  const from = (typed ?? longest).start + BEFORE;
  const to = longest.end - AFTER;
  return from < to ? { from, to } : undefined;
}
