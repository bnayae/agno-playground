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

const lengthOf = ({ start, end }: Stretch): number => end - start;

const longestOf = (stretches: readonly Stretch[]): Stretch | undefined => stretches.toSorted((a, b) => lengthOf(b) - lengthOf(a))[0];

/** Noise ends a stretch and starts the next one at the same time. Typing leaves a gap. */
function joined(stretches: readonly Stretch[]): Stretch[] {
  const result: Stretch[] = [];
  for (const { start, end } of stretches) {
    const last = result.at(-1);
    if (last !== undefined && last.end === start) {
      last.end = end;
    } else {
      result.push({ start, end });
    }
  }
  return result;
}

/**
 * The part of the longest wait in a take that can be cut, read from two logs of ffmpeg's freezedetect filter.
 * The coarse log finds the wait, but does not see a typed command: a few letters change too little of the picture.
 * The fine log sees the typing, but noise of the compression can split one wait into parts.
 */
export function stillStretch(coarse: string, fine: string, takeSeconds: number): { from: number; to: number } | undefined {
  const wait = longestOf(stretchesOf(coarse, takeSeconds));
  if (wait === undefined || lengthOf(wait) <= SHORTEST) {
    return undefined;
  }
  const inside = joined(stretchesOf(fine, takeSeconds)).map(({ start, end }) => ({ start: Math.max(start, wait.start), end: Math.min(end, wait.end) }));
  const afterTyping = longestOf(inside.filter((stretch) => lengthOf(stretch) > SHORTEST));
  const from = (afterTyping ?? wait).start + BEFORE;
  const to = wait.end - AFTER;
  return from < to ? { from, to } : undefined;
}
