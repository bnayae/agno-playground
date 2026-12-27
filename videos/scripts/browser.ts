import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, dirname, join } from 'node:path';
import { type Page, chromium } from 'playwright';
import { run, secondsOf } from './check.ts';
import { cueTime } from './compose.ts';
import { parseScript } from './script.ts';
import { parseVoiceEnv, speak } from './voice.ts';

/** Waits until the voice reaches this phrase of the scene. */
export type At = (phrase: string) => Promise<void>;

const VIDEOS = join(import.meta.dirname, '..');
/**
 * A window of 1440x810 that fills 1920x1080 pixels, so that the text of the page is large in the video.
 * These are flags of the browser because the recording ignores `deviceScaleFactor` of the context.
 */
const WINDOW = ['--window-size=1440,810', '--force-device-scale-factor=1.33333333'];

/**
 * Records one browser take: `node <lesson>/takes/<take>.ts <output>`.
 * `prepare` runs before the recording. `act` runs in time with the narration of the scene.
 * Every take gets a new browser profile, so no personal data can show.
 */
export async function record(prepare: (page: Page) => Promise<void>, act: (page: Page, at: At) => Promise<void>): Promise<void> {
  const [, source = '', output] = process.argv;
  if (output === undefined) {
    throw new Error(`usage: node ${source} <output.webm>`);
  }
  const take = basename(source, '.ts');
  const lesson = basename(dirname(dirname(source)));
  const { scenes } = parseScript(readFileSync(join(VIDEOS, lesson, 'script.md'), 'utf8'));
  const scene = scenes.find((candidate) => 'take' in candidate && candidate.take === take);
  if (scene === undefined) {
    throw new Error(`no scene of ${lesson} uses the take "${take}"`);
  }
  const settings = parseVoiceEnv(readFileSync(join(VIDEOS, 'voice.env'), 'utf8'));
  const voiceSeconds = secondsOf(speak(scene.narration, settings, join(VIDEOS, '.build', 'voice')));

  const work = mkdtempSync(join(tmpdir(), 'take-'));
  const browser = await chromium.launch({ args: WINDOW });
  try {
    const context = await browser.newContext({ viewport: null, colorScheme: 'dark' });
    const page = await context.newPage();
    await prepare(page);
    await page.screencast.showActions({ duration: 900, style: { title: 'display: none', highlight: 'outline: 3px solid #ffb547' } });
    const raw = join(work, 'raw.webm');
    await page.screencast.start({ path: raw, size: { width: 1920, height: 1080 } });
    const start = Date.now();
    const until = (seconds: number): Promise<void> => page.waitForTimeout(Math.max(0, seconds * 1000 - (Date.now() - start)));
    await act(page, (phrase) => until(cueTime(scene, phrase, voiceSeconds)));
    if (Date.now() - start > voiceSeconds * 1000) {
      throw new Error(`${scene.id}: the actions took longer than the narration`);
    }
    await until(voiceSeconds);
    await page.screencast.stop();
    // Playwright adds idle frames after the end.
    run('ffmpeg', ['-v', 'error', '-y', '-i', raw, '-t', String(voiceSeconds), '-c', 'copy', output]);
  } finally {
    await browser.close();
    rmSync(work, { recursive: true, force: true });
  }
}
