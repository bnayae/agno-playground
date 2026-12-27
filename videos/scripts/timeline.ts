import type { Cut, Scene } from './script.ts';

/** `at` counts from the start of the scene. */
export type Segment =
  | { type: 'take'; at: number; seconds: number; mediaStart: number }
  | { type: 'card'; at: number; seconds: number; text: string }
  | { type: 'hold'; at: number; seconds: number; mediaTime: number };
export type TimedScene = { scene: Scene; start: number; seconds: number; voiceSeconds: number; segments: Segment[] };

/** The pause after the voice of each scene. */
export const PAUSE = 0.6;
const CARD = 1.5;
/** Below one frame at 30 fps, a difference is rounding. */
const ROUNDING = 0.02;

type Piece = { type: 'take'; seconds: number; mediaStart: number } | { type: 'card'; seconds: number; text: string };
type Run = { take: string; end: number; pieces: Piece[] };

/** `voiceSeconds` is keyed by scene id, `takeSeconds` by take name. */
export function buildTimeline(
  scenes: readonly Scene[],
  voiceSeconds: ReadonlyMap<string, number>,
  takeSeconds: ReadonlyMap<string, number>,
): TimedScene[] {
  let start = 0;
  let run: Run | undefined;
  return scenes.map((scene, index) => {
    const voice = voiceSeconds.get(scene.id);
    if (voice === undefined) {
      throw new Error(`${scene.id}: no voice`);
    }
    const seconds = round(voice + PAUSE);
    const timed: TimedScene = { scene, start, seconds, voiceSeconds: voice, segments: [] };
    start = round(start + seconds);

    const take = takeOf(scene);
    if (take === undefined) {
      run = undefined;
      return timed;
    }
    if (run?.take !== take) {
      run = startRun(scenes.slice(index), take, takeSeconds.get(take));
    }
    timed.segments = play(run, seconds);
    const left = run.pieces.reduce((sum, piece) => sum + piece.seconds, 0);
    if (takeOf(scenes[index + 1]) !== take && left > ROUNDING) {
      throw new Error(`${scene.id}: take is ${left.toFixed(1)} s longer than the narration: add a cut or more text`);
    }
    return timed;
  });
}

const takeOf = (scene: Scene | undefined): string | undefined =>
  scene !== undefined && 'take' in scene ? scene.take : undefined;

/** Keeps sums of decimals exact to the microsecond. */
const round = (seconds: number): number => Math.round(seconds * 1e6) / 1e6;

/** Scenes in a row with the same take share it: the pieces cover the take once, with the cuts of all those scenes. */
function startRun(scenes: readonly Scene[], take: string, end: number | undefined): Run {
  const next = scenes.findIndex((scene) => takeOf(scene) !== take);
  const sharing = next === -1 ? scenes : scenes.slice(0, next);
  if (end === undefined) {
    throw new Error(`${sharing[0]?.id}: no take "${take}"`);
  }
  const cuts: { id: string; cut: Cut }[] = sharing
    .flatMap(({ id, cuts }) => cuts.map((cut) => ({ id, cut })))
    .sort((a, b) => a.cut.from - b.cut.from);
  const pieces: Piece[] = [];
  let position = 0;
  for (const { id, cut } of cuts) {
    if (cut.to > end) {
      throw new Error(`${id}: cut ${cut.from}-${cut.to} is outside the take (${end} s)`);
    }
    if (cut.from < position) {
      throw new Error(`${id}: cut ${cut.from}-${cut.to} overlaps the cut before it`);
    }
    pieces.push({ type: 'take', seconds: round(cut.from - position), mediaStart: position });
    pieces.push({ type: 'card', seconds: CARD, text: cut.card });
    position = cut.to;
  }
  pieces.push({ type: 'take', seconds: round(end - position), mediaStart: position });
  return { take, end, pieces: pieces.filter((piece) => piece.seconds > 0) };
}

/** Takes the next `seconds` from the run. When the take is over, its last frame holds. */
function play(run: Run, seconds: number): Segment[] {
  const segments: Segment[] = [];
  let at = 0;
  while (round(seconds - at) > 0) {
    const left = round(seconds - at);
    const piece = run.pieces.shift();
    if (piece === undefined) {
      segments.push({ type: 'hold', at, seconds: left, mediaTime: run.end });
      break;
    }
    const used = Math.min(left, piece.seconds);
    const rest = round(piece.seconds - used);
    if (piece.type === 'take') {
      segments.push({ type: 'take', at, seconds: used, mediaStart: piece.mediaStart });
      if (rest > 0) {
        run.pieces.unshift({ ...piece, seconds: rest, mediaStart: round(piece.mediaStart + used) });
      }
    } else {
      segments.push({ type: 'card', at, seconds: used, text: piece.text });
      if (rest > 0) {
        run.pieces.unshift({ ...piece, seconds: rest });
      }
    }
    at = round(at + used);
  }
  return segments;
}
