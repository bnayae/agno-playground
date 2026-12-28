import { spawnSync } from 'node:child_process';
import { cpSync, existsSync, mkdirSync, readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { parseArgs } from 'node:util';
import { readAtTag } from '../../site/scripts/check-samples.ts';
import { toVtt } from './captions.ts';
import { run, secondsOf } from './check.ts';
import { type CodeSample, toHtml } from './compose.ts';
import { type Scene, parseScript } from './script.ts';
import { stillStretch } from './still.ts';
import { stateOf, takeFiles } from './takes.ts';
import { buildTimeline } from './timeline.ts';
import { HYPERFRAMES, HYPERFRAMES_ENV, parseVoiceEnv, speak } from './voice.ts';

const VIDEOS = join(import.meta.dirname, '..');
const FONTS = join(VIDEOS, 'node_modules/hyperframes/dist/skills/hyperframes/assets/frame-presets/code-editorial/fonts');

/** More lines run out of the picture. */
const MOST_LINES = 22;

function readSample(sample: string): CodeSample {
  const [, tag = '', path = '', first, last] = /^(m\d):(\S+)#L(\d+)-L(\d+)$/.exec(sample) ?? [];
  const lines = readAtTag(join(VIDEOS, '..'), tag, path).split('\n').slice(Number(first) - 1, Number(last));
  if (lines.length > MOST_LINES) {
    throw new Error(`${sample}: ${lines.length} lines, only ${MOST_LINES} fit on the screen`);
  }
  return { title: `${path} (as of ${tag})`, first: Number(first), code: lines.join('\n') };
}

function hyperframes(args: string[]): void {
  const { error, status } = spawnSync(HYPERFRAMES, args, { stdio: 'inherit', env: HYPERFRAMES_ENV });
  if (error !== undefined || status !== 0) {
    throw new Error(`hyperframes ${args[0]} failed${error === undefined ? '' : `: ${error.message}`}`);
  }
}

/** Turns a `cut: still` into the seconds of the longest wait in the take. */
function resolveStillCut(lesson: string, scene: Scene): Scene {
  if (scene.stillCard === undefined || !('take' in scene)) {
    return scene;
  }
  const file = join(VIDEOS, takeFiles(lesson, scene).file);
  const freezes = (noise: string): string => run('ffmpeg', ['-hide_banner', '-i', file, '-vf', `freezedetect=n=${noise}:d=1`, '-an', '-f', 'null', '-']).stderr;
  const stretch = stillStretch(freezes('-60dB'), freezes('-80dB'), secondsOf(file));
  if (stretch === undefined) {
    throw new Error(`${scene.id}: no still stretch to cut in take "${scene.take}"`);
  }
  return { ...scene, cuts: [...scene.cuts, { ...stretch, card: scene.stillCard }] };
}

/** Writes the self-contained page of the video and its captions to `project`. */
function compose(lesson: string, title: string, scenes: readonly Scene[], project: string): void {
  const takes = new Map<string, string>();
  const takeSeconds = new Map<string, number>();
  const problems: string[] = [];
  for (const scene of scenes) {
    if (!('take' in scene) || takes.has(scene.take)) {
      continue;
    }
    const files = takeFiles(lesson, scene);
    const state = stateOf(VIDEOS, lesson, scenes.filter((other) => 'take' in other), scene);
    if (state === 'fresh') {
      takes.set(scene.take, files.file.replace(`.takes/${lesson}`, 'takes'));
      takeSeconds.set(scene.take, secondsOf(join(VIDEOS, files.file)));
    } else {
      problems.push(`${scene.id}: take "${scene.take}" is ${state}`);
    }
  }
  if (problems.length > 0) {
    throw new Error(`${problems.join('\n')}\nrun make video-takes L=${lesson}`);
  }

  const timed = scenes.map((scene) => resolveStillCut(lesson, scene));

  rmSync(project, { recursive: true, force: true });
  mkdirSync(join(project, 'voice'), { recursive: true });
  cpSync(FONTS, join(project, 'fonts'), { recursive: true });
  for (const scene of scenes) {
    if ('take' in scene) {
      const { file } = takeFiles(lesson, scene);
      cpSync(join(VIDEOS, file), join(project, takes.get(scene.take) ?? ''));
    }
  }

  const settings = parseVoiceEnv(readFileSync(join(VIDEOS, 'voice.env'), 'utf8'));
  const voices = new Map<string, string>();
  const voiceSeconds = new Map<string, number>();
  for (const { id, narration } of scenes) {
    const spoken = speak(narration, settings, join(VIDEOS, '.build', 'voice'));
    cpSync(spoken, join(project, 'voice', `${id}.wav`));
    voices.set(id, `voice/${id}.wav`);
    voiceSeconds.set(id, secondsOf(spoken));
  }

  const drawings = new Map<string, string>();
  const samples = new Map<string, CodeSample>();
  for (const scene of scenes) {
    if (scene.kind === 'concept') {
      const file = join(VIDEOS, lesson, 'composition', `${scene.drawing}.html`);
      if (existsSync(file)) {
        drawings.set(scene.drawing, readFileSync(file, 'utf8'));
      }
    } else if (scene.kind === 'code') {
      samples.set(scene.id, readSample(scene.sample));
    }
  }

  const timeline = buildTimeline(timed, voiceSeconds, takeSeconds);
  const theme = readFileSync(join(VIDEOS, 'theme', 'theme.css'), 'utf8');
  writeFileSync(join(project, 'index.html'), toHtml(title, timeline, { theme, voices, takes, drawings, samples }));
  for (const { scene, start, seconds } of timeline) {
    console.log(`${start.toFixed(1).padStart(6)} s  ${seconds.toFixed(1).padStart(5)} s  ${scene.id}`);
  }
  const spoken = timeline.map(({ scene, start, voiceSeconds: seconds }) => ({ narration: scene.narration, start, voiceSeconds: seconds }));
  writeFileSync(join(project, 'captions.vtt'), toVtt(lesson, spoken));
}

/**
 * `node build.ts <lesson>` renders the video and its captions to `out/`.
 * `node build.ts <lesson> --drawings` does the same for only the scenes that need no take, as a preview.
 */
function main(): void {
  const { values, positionals } = parseArgs({ allowPositionals: true, options: { drawings: { type: 'boolean', default: false } } });
  const [lesson = ''] = positionals;
  const { title, scenes } = parseScript(readFileSync(join(VIDEOS, lesson, 'script.md'), 'utf8'));
  const name = values.drawings ? `${lesson}-drawings` : lesson;
  const project = join(VIDEOS, '.build', name);
  compose(lesson, title, values.drawings ? scenes.filter((scene) => !('take' in scene)) : scenes, project);
  hyperframes(['check', project]);
  const out = join(VIDEOS, 'out');
  mkdirSync(out, { recursive: true });
  const partial = join(project, 'render.mp4');
  hyperframes(['render', project, '--fps', '30', '--no-browser-gpu', '--video-frame-format', 'png', '-o', partial]);
  renameSync(partial, join(out, `${name}.mp4`));
  renameSync(join(project, 'captions.vtt'), join(out, `${name}.vtt`));
  console.log(join(out, `${name}.mp4`));
}

if (import.meta.main) {
  try {
    main();
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}
