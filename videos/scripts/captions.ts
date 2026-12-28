export type SpokenScene = { narration: string; start: number; voiceSeconds: number };

const LINE = 42;
const LINES_PER_CUE = 2;

/**
 * WebVTT captions. The time of a scene is shared between its cues by their length.
 * The note names the video: site/scripts/check-videos.ts reads it, because some videos are equally long.
 */
export function toVtt(video: string, scenes: readonly SpokenScene[]): string {
  const cues = scenes.flatMap(({ narration, start, voiceSeconds }) => {
    const texts = cueTexts(narration);
    const total = texts.reduce((sum, lines) => sum + size(lines), 0);
    let before = 0;
    return texts.map((lines) => {
      const from = start + (voiceSeconds * before) / total;
      before += size(lines);
      const to = start + (voiceSeconds * before) / total;
      return `${timestamp(from)} --> ${timestamp(to)}\n${lines.map(escape).join('\n')}\n`;
    });
  });
  return ['WEBVTT\n', `NOTE video: ${video}\n`, ...cues].join('\n');
}

const size = (lines: readonly string[]): number => lines.join(' ').length;

/** Splits at sentence ends first, then wraps each sentence at spaces. */
function cueTexts(narration: string): string[][] {
  return narration.split(/(?<=[.!?])\s+/).flatMap((sentence) => {
    const lines = wrap(sentence);
    const groups: string[][] = [];
    for (let at = 0; at < lines.length; at += LINES_PER_CUE) {
      groups.push(lines.slice(at, at + LINES_PER_CUE));
    }
    return groups;
  });
}

function wrap(sentence: string): string[] {
  const lines: string[] = [];
  let line = '';
  for (const word of sentence.split(/\s+/)) {
    if (line !== '' && line.length + 1 + word.length > LINE) {
      lines.push(line);
      line = word;
    } else {
      line = line === '' ? word : `${line} ${word}`;
    }
  }
  return [...lines, line];
}

function timestamp(seconds: number): string {
  const ms = Math.round(seconds * 1000);
  const pad = (value: number, width: number): string => String(value).padStart(width, '0');
  const whole = Math.floor(ms / 1000);
  return `${pad(Math.floor(whole / 3600), 2)}:${pad(Math.floor(whole / 60) % 60, 2)}:${pad(whole % 60, 2)}.${pad(ms % 1000, 3)}`;
}

/** WebVTT reads `<` and `&` as markup, and `-->` ends the cue text. */
const escape = (text: string): string =>
  text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
