import assert from 'node:assert/strict';
import { mkdtempSync, readdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { parseVoiceEnv, speak, spokenForm, voiceKey } from './voice.ts';

const SETTINGS = { voice: 'af_heart', speed: 1 };

test('the key is equal for equal input and changes with text, voice and speed', () => {
  const key = voiceKey('Hello.', SETTINGS);
  assert.match(key, /^[0-9a-f]{64}$/);
  assert.equal(voiceKey('Hello.', { ...SETTINGS }), key);
  const others = [voiceKey('Hello!', SETTINGS), voiceKey('Hello.', { ...SETTINGS, voice: 'bf_emma' }), voiceKey('Hello.', { ...SETTINGS, speed: 0.9 })];
  assert.equal(new Set([key, ...others]).size, 4);
});

test('a sentence that was spoken before comes from the cache', () => {
  const cache = mkdtempSync(join(tmpdir(), 'voice-'));
  // This voice does not exist, so a real run would fail.
  const settings = { voice: 'no_such_voice', speed: 1 };
  const file = join(cache, `${voiceKey('Hello.', settings)}.wav`);
  writeFileSync(file, 'sound');
  assert.equal(speak('Hello.', settings, cache), file);
});

test('a failed run throws and leaves nothing in the cache', () => {
  const cache = mkdtempSync(join(tmpdir(), 'voice-'));
  assert.throws(() => speak('Hello.', { voice: 'no_such_voice', speed: 1 }, cache), { message: /^voice no_such_voice failed: / });
  assert.deepEqual(readdirSync(cache), []);
});

test('voice.env gives the voice and the speed', () => {
  assert.deepEqual(parseVoiceEnv('# comment\nVOICE=bf_emma\nSPEED=0.95\n'), { voice: 'bf_emma', speed: 0.95 });
  assert.throws(() => parseVoiceEnv('SPEED=1\n'), { message: /^voice.env: no VOICE/ });
  assert.throws(() => parseVoiceEnv('VOICE=a\nSPEED=fast\n'), { message: /^voice.env: SPEED is not a number/ });
});

test('a name that Kokoro says wrong gets a spoken form', () => {
  assert.equal(spokenForm('Ollama runs qwen3:0.6b, and qwen3 answers.'), 'Ollama runs kwen three, and kwen three answers.');
});
