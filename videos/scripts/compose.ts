import type { Scene } from './script.ts';
import type { Segment, TimedScene } from './timeline.ts';

export type CodeSample = { title: string; first: number; code: string };
/** Everything the page shows or plays. Paths are relative to the page. */
export type Assets = {
  theme: string;
  voices: ReadonlyMap<string, string>; // by scene id
  takes: ReadonlyMap<string, string>; // by take name
  drawings: ReadonlyMap<string, string>; // HTML, by drawing name
  samples: ReadonlyMap<string, CodeSample>; // by scene id
};

/** A little before the end of the take, so that the player still finds a frame there. */
const LAST_FRAME = 0.05;

/** The HyperFrames page of one video. */
export function toHtml(title: string, scenes: readonly TimedScene[], assets: Assets): string {
  const last = scenes.at(-1);
  const seconds = last === undefined ? 0 : last.start + last.seconds;
  return `<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><title>${escape(title)}</title>
<style>
${assets.theme}
</style></head>
<body>
<div id="root" data-composition-id="root" data-width="1920" data-height="1080" data-start="0" ${duration(seconds)} data-fps="30" data-no-timeline>
${scenes.map((scene) => sceneHtml(title, scene, assets)).join('\n')}
</div>
</body>
</html>
`;
}

/** When the voice reaches a phrase, in seconds from the start of the scene. */
export function cueTime({ id, narration }: Pick<Scene, 'id' | 'narration'>, phrase: string, voiceSeconds: number): number {
  const at = narration.indexOf(phrase);
  if (at === -1) {
    throw new Error(`${id}: the narration does not say "${phrase}"`);
  }
  return round((voiceSeconds * at) / narration.length);
}

/** A browser ignores a second style attribute, so an element with a style of its own gets the new part inside it. */
function withStyle(tag: string, style: string): string {
  return tag.includes(' style="') ? tag.replace(' style="', ` style="${style};`) : tag.replace(/>$/, ` style="${style}">`);
}

function sceneHtml(title: string, timed: TimedScene, assets: Assets): string {
  const { scene, start, seconds, voiceSeconds, segments } = timed;
  const { id } = scene;
  const voice = need(assets.voices.get(id), id, 'voice', id);
  const parts = [`<audio id="${id}-voice" src="${voice}" ${span(start, voiceSeconds)}></audio>`];
  if (scene.kind === 'concept') {
    const drawing = need(assets.drawings.get(scene.drawing), id, 'drawing', scene.drawing).replaceAll(
      /<[^>]*data-cue="([^"]+)"[^>]*>/g,
      (tag, phrase: string) => withStyle(tag, `animation-delay:${cueTime(scene, phrase, voiceSeconds)}s`),
    );
    parts.push(clip(`${id}-drawing`, 'drawing', start, seconds, `${eyebrow(title)}${drawing}`));
  } else if (scene.kind === 'code') {
    const sample = need(assets.samples.get(id), id, 'sample', scene.sample);
    parts.push(clip(`${id}-code`, 'code', start, seconds, `${eyebrow(title)}${codeHtml(sample)}`));
    parts.push(...highlights(timed, 'focus', scene.focus, ({ first, last }) => `--first:${first - sample.first};--lines:${last - first + 1}`));
  } else if (segments.length > 0) {
    const take = need(assets.takes.get(scene.take), id, 'take', scene.take);
    parts.push(...segments.map((segment, index) => segmentHtml(`${id}-${index}`, start, segment, take)));
  }
  parts.push(
    ...highlights(timed, 'mark', scene.marks, ({ x, y, width, height }) => `left:${x}px;top:${y}px;width:${width}px;height:${height}px`),
  );
  return parts.join('\n');
}

/** Each highlight lasts from its phrase until the next one, or until the end of the scene. */
function highlights<T extends { phrase: string }>(timed: TimedScene, kind: string, items: readonly T[], style: (item: T) => string): string[] {
  const { scene, start, seconds, voiceSeconds } = timed;
  const times = items.map(({ phrase }) => cueTime(scene, phrase, voiceSeconds));
  return items.map((item, index) => {
    const from = times[index] ?? 0;
    if (from < (times[index - 1] ?? 0)) {
      throw new Error(`${scene.id}: "${item.phrase}" comes before the line above it`);
    }
    return clip(`${scene.id}-${kind}-${index}`, kind, start + from, (times[index + 1] ?? seconds) - from, '', style(item));
  });
}

function segmentHtml(id: string, sceneStart: number, segment: Segment, take: string): string {
  const start = sceneStart + segment.at;
  if (segment.type === 'card') {
    return clip(id, 'card', start, segment.seconds, `<p>${escape(segment.text)}</p>`);
  }
  // HyperFrames shows the last frame of a clip that ends early, so a hold is a clip that starts there.
  const from = segment.type === 'take' ? segment.mediaStart : Math.max(0, segment.mediaTime - LAST_FRAME);
  return `<video id="${id}" class="clip take" src="${take}" muted playsinline ${span(start, segment.seconds)} data-media-start="${round(from)}"></video>`;
}

const clip = (id: string, kind: string, start: number, seconds: number, content: string, style?: string): string =>
  `<div id="${id}" class="clip ${kind}"${style === undefined ? '' : ` style="${style}"`} ${span(start, seconds)}>${content}</div>`;

const eyebrow = (title: string): string => `<p class="eyebrow">${escape(title)}</p>`;
const duration = (seconds: number): string => `data-duration="${round(seconds)}"`;
const span = (start: number, seconds: number): string => `data-start="${round(start)}" ${duration(seconds)}`;
const round = (seconds: number): number => Math.round(seconds * 1e6) / 1e6;

function need(value: string | undefined, id: string, what: string, name: string): string;
function need(value: CodeSample | undefined, id: string, what: string, name: string): CodeSample;
function need(value: string | CodeSample | undefined, id: string, what: string, name: string): string | CodeSample {
  if (value === undefined) {
    throw new Error(`${id}: no ${what} "${name}"`);
  }
  return value;
}

function codeHtml({ title, first, code }: CodeSample): string {
  const lines = code
    .split('\n')
    .map((line, index) => `<div class="line"><span class="number">${first + index}</span>${colour(line)}</div>`);
  return `<p class="file">${escape(title)}</p><div class="lines">${lines.join('')}</div>`;
}

const TOKEN = /(#.*$)|("[^"]*"|'[^']*')|\b(def|return|if|else|for|in|from|import|class|None|True|False|not|and|or)\b/g;

/** Colours comments, strings and keywords: enough for the short Python samples of the lessons. */
function colour(line: string): string {
  let html = '';
  let done = 0;
  for (const match of line.matchAll(TOKEN)) {
    const [text, comment, string] = match;
    const kind = comment !== undefined ? 'comment' : string !== undefined ? 'string' : 'keyword';
    html += `${escape(line.slice(done, match.index))}<span class="${kind}">${escape(text)}</span>`;
    done = match.index + text.length;
  }
  return html + escape(line.slice(done));
}

const escape = (text: string): string =>
  text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
