import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { sourceHash, stateOf, takeFiles, takeState } from './takes.ts';

test('a take without a file is missing, even when a hash was recorded', () => {
  assert.equal(takeState('abc', 'abc', false), 'missing');
});

test('a take from another or an unknown source is stale', () => {
  assert.equal(takeState('abc', 'def', true), 'stale');
  assert.equal(takeState('abc', undefined, true), 'stale');
});

test('a take from the same source is fresh', () => {
  assert.equal(takeState('abc', 'abc', true), 'fresh');
});

test('a terminal take comes from a tape, a browser take from a script', () => {
  assert.deepEqual(takeFiles('m1', { kind: 'terminal', take: 'ask' }), {
    source: 'm1/takes/ask.tape', file: '.takes/m1/ask.mp4', hash: '.takes/m1/ask.sha256',
  });
  assert.deepEqual(takeFiles('m1', { kind: 'browser', take: 'trace' }), {
    source: 'm1/takes/trace.ts', file: '.takes/m1/trace.webm', hash: '.takes/m1/trace.sha256',
  });
});

type Take = Parameters<typeof sourceHash>[3];

function writeShared(videos: string): void {
  mkdirSync(join(videos, 'scripts'));
  mkdirSync(join(videos, 'theme'));
  for (const file of ['scripts/browser.ts', 'scripts/aspire.ts', 'theme/terminal.tape']) {
    writeFileSync(join(videos, file), 'shared');
  }
}

test('a change of the shared recorder or look makes the takes that use it stale', () => {
  const videos = mkdtempSync(join(tmpdir(), 'takes-'));
  mkdirSync(join(videos, 'm1', 'takes'), { recursive: true });
  for (const file of ['m1/takes/a.ts', 'm1/takes/a.tape', 'voice.env']) {
    writeFileSync(join(videos, file), 'code');
  }
  writeShared(videos);
  const hash = (kind: 'terminal' | 'browser'): string => sourceHash(videos, 'm1', [], { kind, take: 'a', narration: 'One.' });
  const changes = (file: string): string[] => {
    const before = { terminal: hash('terminal'), browser: hash('browser') };
    writeFileSync(join(videos, file), 'changed');
    return [...(hash('terminal') === before.terminal ? [] : ['terminal']), ...(hash('browser') === before.browser ? [] : ['browser'])];
  };
  assert.deepEqual(changes('scripts/browser.ts'), ['browser']);
  assert.deepEqual(changes('scripts/aspire.ts'), ['browser']);
  assert.deepEqual(changes('theme/terminal.tape'), ['terminal']);
});

test('a browser take follows the voice, so new narration or a new voice makes it stale', () => {
  const videos = mkdtempSync(join(tmpdir(), 'takes-'));
  mkdirSync(join(videos, 'm1', 'takes'), { recursive: true });
  writeFileSync(join(videos, 'm1/takes/a.ts'), 'code');
  writeFileSync(join(videos, 'm1/takes/a.tape'), 'code');
  writeShared(videos);
  const hash = (kind: 'terminal' | 'browser', narration: string, voice: string): string => {
    writeFileSync(join(videos, 'voice.env'), voice);
    return sourceHash(videos, 'm1', [], { kind, take: 'a', narration });
  };
  const browser = hash('browser', 'One.', 'VOICE=a');
  assert.equal(hash('browser', 'One.', 'VOICE=a'), browser);
  assert.notEqual(hash('browser', 'Two.', 'VOICE=a'), browser);
  assert.notEqual(hash('browser', 'One.', 'VOICE=b'), browser);
  assert.equal(hash('terminal', 'One.', 'VOICE=a'), hash('terminal', 'Two.', 'VOICE=b'));
});

test('a new recording of a terminal take makes the takes after it stale, because they show its run', () => {
  const videos = mkdtempSync(join(tmpdir(), 'takes-'));
  mkdirSync(join(videos, 'm1', 'takes'), { recursive: true });
  mkdirSync(join(videos, '.takes', 'm1'), { recursive: true });
  writeFileSync(join(videos, 'voice.env'), 'VOICE=a');
  writeShared(videos);
  const smoke: Take = { kind: 'terminal', take: 'smoke', narration: 'One.' };
  const ask: Take = { kind: 'terminal', take: 'ask', narration: 'Two.' };
  const trace: Take = { kind: 'browser', take: 'trace', narration: 'Three.' };
  const scenes = [smoke, ask, { ...ask, narration: 'More.' }, trace];
  const recordTake = (scene: Take, picture: string): void => {
    const files = takeFiles('m1', scene);
    writeFileSync(join(videos, files.source), 'code');
    writeFileSync(join(videos, files.file), picture);
    writeFileSync(join(videos, files.hash), sourceHash(videos, 'm1', scenes, scene));
  };
  const states = (): string[] => scenes.map((scene) => stateOf(videos, 'm1', scenes, scene));
  for (const scene of [smoke, ask, trace]) {
    recordTake(scene, 'run A');
  }
  assert.deepEqual(states(), ['fresh', 'fresh', 'fresh', 'fresh']);
  recordTake(ask, 'run B');
  assert.deepEqual(states(), ['fresh', 'fresh', 'fresh', 'stale']);
  recordTake(trace, 'run B');
  recordTake(smoke, 'run C');
  assert.deepEqual(states(), ['fresh', 'stale', 'stale', 'stale']);
});

test('a change of a local module that a browser take imports makes it stale', () => {
  const videos = mkdtempSync(join(tmpdir(), 'takes-'));
  mkdirSync(join(videos, 'm1', 'takes'), { recursive: true });
  writeFileSync(join(videos, 'voice.env'), 'VOICE=a');
  writeShared(videos);
  writeFileSync(join(videos, 'scripts/dashboard.ts'), 'one');
  writeFileSync(join(videos, 'm1/takes/a.ts'), "import { x } from '../../scripts/dashboard.ts';\nimport { y } from '../../scripts/browser.ts';\n");
  const hash = (): string => sourceHash(videos, 'm1', [], { kind: 'browser', take: 'a', narration: 'One.' });
  const before = hash();
  assert.equal(hash(), before);
  writeFileSync(join(videos, 'scripts/dashboard.ts'), 'two');
  assert.notEqual(hash(), before);
});
