import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, mkdtempSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

export type VoiceSettings = { voice: string; speed: number };

const VIDEOS = join(import.meta.dirname, '..');

/** No account, no telemetry, and Kokoro from its own environment. */
export const HYPERFRAMES_ENV: NodeJS.ProcessEnv = {
  ...process.env,
  HYPERFRAMES_NO_TELEMETRY: '1',
  HYPERFRAMES_NO_UPDATE_CHECK: '1',
  HYPERFRAMES_PYTHON: join(VIDEOS, '.venv', 'bin', 'python'),
};
export const HYPERFRAMES = join(VIDEOS, 'node_modules', '.bin', 'hyperframes');

/** Kokoro spells "qwen" as "q-wen". Captions keep the real name. */
export function spokenForm(text: string): string {
  return text.replaceAll(/\bqwen3(:[\d.]+b)?/g, 'kwen three');
}

export function voiceKey(text: string, { voice, speed }: VoiceSettings): string {
  return createHash('sha256').update(JSON.stringify([voice, speed, spokenForm(text)])).digest('hex');
}

/** The path of a wav file with the spoken text. Text that was spoken before is not spoken again. */
export function speak(text: string, settings: VoiceSettings, cacheDir: string): string {
  const file = join(cacheDir, `${voiceKey(text, settings)}.wav`);
  if (existsSync(file)) {
    return file;
  }
  mkdirSync(cacheDir, { recursive: true });
  // Inside the cache folder, so that the rename stays on one disk.
  const work = mkdtempSync(join(cacheDir, 'tmp-'));
  try {
    const input = join(work, 'text.txt');
    const output = join(work, 'speech.wav');
    writeFileSync(input, spokenForm(text));
    const { error, status, stdout, stderr } = spawnSync(
      HYPERFRAMES,
      ['tts', '--text-file', input, '--voice', settings.voice, '--speed', String(settings.speed), '--output', output, '--json'],
      { encoding: 'utf8', env: HYPERFRAMES_ENV },
    );
    if (error !== undefined || status !== 0 || !existsSync(output)) {
      throw new Error(`voice ${settings.voice} failed: ${error?.message ?? `${stdout}${stderr}`.trim()}`);
    }
    renameSync(output, file);
    return file;
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
}

/** Reads `videos/voice.env`: one choice of voice for all videos. */
export function parseVoiceEnv(text: string): VoiceSettings {
  const value = (name: string): string | undefined => new RegExp(`^${name}=(.+)$`, 'm').exec(text)?.[1]?.trim();
  const voice = value('VOICE');
  if (voice === undefined) {
    throw new Error('voice.env: no VOICE');
  }
  const speed = Number(value('SPEED') ?? '1');
  if (!Number.isFinite(speed)) {
    throw new Error('voice.env: SPEED is not a number');
  }
  return { voice, speed };
}
