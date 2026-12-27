import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { PAUSE } from './timeline.ts';

export type Measured = {
  seconds: number;
  bytes: number;
  codec: string;
  width: number;
  height: number;
  /** Frames per second as ffprobe writes it, such as `30/1`. */
  rate: string;
  hasAudio: boolean;
  longestSilence: number;
  captionsEnd: number;
  voiceEnd: number;
};

const CHECKS: { name: string; problem: (m: Measured) => string | false }[] = [
  { name: 'length', problem: (m) => !(m.seconds <= 540) && `${m.seconds.toFixed(1)} s, the limit is 540 s` },
  { name: 'size', problem: (m) => m.bytes > 60_000_000 && `${(m.bytes / 1e6).toFixed(1)} MB, the limit is 60 MB` },
  { name: 'codec', problem: (m) => m.codec !== 'h264' && `${m.codec}, expected h264` },
  { name: 'frame', problem: (m) => (m.width !== 1920 || m.height !== 1080) && `${m.width}x${m.height}, expected 1920x1080` },
  { name: 'rate', problem: (m) => m.rate !== '30/1' && `${m.rate} frames per second, expected 30/1` },
  { name: 'audio', problem: (m) => !m.hasAudio && 'no audio stream' },
  { name: 'silence', problem: (m) => m.longestSilence > 3 && `${m.longestSilence.toFixed(1)} s without sound, the limit is 3 s` },
  {
    name: 'captions',
    problem: (m) => m.voiceEnd - m.captionsEnd > 0.5 + 1e-6 && `end at ${m.captionsEnd.toFixed(1)} s, the voice at ${m.voiceEnd.toFixed(1)} s`,
  },
];

/** One "<check>: <reason>" per failed check. */
export function videoProblems(m: Measured): string[] {
  return CHECKS.flatMap(({ name, problem }) => {
    const reason = problem(m);
    return reason === false ? [] : [`${name}: ${reason}`];
  });
}

/** The longest `silence_duration` that ffmpeg's silencedetect filter logged. */
export function longestSilence(log: string): number {
  return Math.max(0, ...[...log.matchAll(/silence_duration: ([\d.]+)/g)].map((match) => Number(match[1])));
}

/** The end of the last cue, in seconds. */
export function lastCaptionEnd(vtt: string): number {
  const [, hours, minutes, seconds] = [...vtt.matchAll(/--> (\d+):(\d+):([\d.]+)/g)].at(-1) ?? [];
  return Number(hours ?? 0) * 3600 + Number(minutes ?? 0) * 60 + Number(seconds ?? 0);
}

/** Runs a tool and returns its output and its log. */
export function run(command: string, args: string[]): { stdout: string; stderr: string } {
  const { error, status, stdout, stderr } = spawnSync(command, args, { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  if (error !== undefined) {
    throw new Error(`cannot run ${command}: ${error.message}`);
  }
  if (status !== 0) {
    throw new Error(`${command} failed: ${stderr.trim().split('\n').at(-1)}`);
  }
  return { stdout, stderr };
}

/** The length of a sound or video file. */
export function secondsOf(file: string): number {
  const text = run('ffprobe', ['-v', 'error', '-show_entries', 'format=duration', '-of', 'default=nw=1:nk=1', file]).stdout;
  const seconds = Number(text);
  if (!(seconds > 0)) {
    throw new Error(`${file} has no length`);
  }
  return seconds;
}

function measure(video: string, captions: string): Measured {
  const probe = (stream: string, entries: string): string[] =>
    run('ffprobe', ['-v', 'error', ...(stream === '' ? [] : ['-select_streams', stream]), '-show_entries', entries, '-of', 'default=nw=1:nk=1', video])
      .stdout.trim().split('\n');
  const [codec = '', width, height, rate = ''] = probe('v:0', 'stream=codec_name,width,height,r_frame_rate');
  const hasAudio = probe('a:0', 'stream=codec_name')[0] !== '';
  const seconds = Number(probe('', 'format=duration')[0]);
  const silence = hasAudio
    ? longestSilence(run('ffmpeg', ['-hide_banner', '-i', video, '-vn', '-af', 'silencedetect=noise=-50dB:d=3', '-f', 'null', '-']).stderr)
    : 0;
  return {
    seconds,
    bytes: statSync(video).size,
    codec,
    width: Number(width),
    height: Number(height),
    rate,
    hasAudio,
    longestSilence: silence,
    captionsEnd: lastCaptionEnd(readFileSync(captions, 'utf8')),
    voiceEnd: seconds - PAUSE,
  };
}

/** `node check.ts <lesson>` prints PASS or FAIL for each check of a rendered video. */
function main(lesson: string): void {
  const out = join(import.meta.dirname, '..', 'out');
  const video = join(out, `${lesson}.mp4`);
  const captions = join(out, `${lesson}.vtt`);
  for (const file of [video, captions]) {
    if (!existsSync(file)) {
      throw new Error(`${file} does not exist: run make videos L=${lesson}`);
    }
  }
  const problems = videoProblems(measure(video, captions));
  for (const { name } of CHECKS) {
    const problem = problems.find((text) => text.startsWith(`${name}: `));
    console.log(problem === undefined ? `PASS ${name}` : `FAIL ${problem}`);
  }
  process.exitCode = problems.length === 0 ? 0 : 1;
}

if (import.meta.main) {
  try {
    main(process.argv[2] ?? '');
  } catch (error) {
    console.error(`FAIL check: ${error instanceof Error ? error.message : String(error)}`);
    process.exitCode = 1;
  }
}
