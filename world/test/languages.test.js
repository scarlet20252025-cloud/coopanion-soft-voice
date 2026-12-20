import test from 'node:test';
import assert from 'node:assert/strict';
import { SPEECH_LANGUAGES, SPEECH_LANGUAGE_VALUES, TEST_PHRASES, speechLanguageOf, speechLanguageInstruction } from '../src/languages.js';
import { DEFAULTS, CONFIG_GROUP, validateConfigPatch } from '../src/config.js';
import { SoftVoiceWorld } from '../src/world.js';

test('speech language defaults to Chinese and is part of the config schema', () => {
  assert.equal(DEFAULTS.speechLanguage, 'Chinese');
  const prop = CONFIG_GROUP.schema.properties['worlds.soft-voice.speechLanguage'];
  assert.ok(prop, 'the speech language must be a configurable world setting');
  assert.deepEqual([...prop.enum], SPEECH_LANGUAGE_VALUES);
  assert.equal(prop.default, 'Chinese');
  assert.deepEqual(validateConfigPatch({ speechLanguage: 'English' }), { speechLanguage: 'English' });
  assert.throws(() => validateConfigPatch({ speechLanguage: 'Cantonese' }), /语音语言/);
});

test('every language has a test phrase written in it', () => {
  for (const { value } of SPEECH_LANGUAGES) {
    assert.equal(typeof TEST_PHRASES[value], 'string');
    assert.ok(TEST_PHRASES[value].length > 0);
  }
  assert.deepEqual(Object.keys(TEST_PHRASES).sort(), [...SPEECH_LANGUAGE_VALUES].sort());
});

test('env prompt language instruction follows the selected language', () => {
  assert.match(speechLanguageInstruction('Chinese'), /中文/);
  assert.doesNotMatch(speechLanguageInstruction('Chinese'), /不要用中文/);
  assert.match(speechLanguageInstruction('English'), /English/);
  assert.match(speechLanguageInstruction('English'), /不要用中文/);
  // An unknown persisted value falls back to Chinese instead of breaking the prompt.
  assert.equal(speechLanguageOf({ speechLanguage: 'Klingon' }), 'Chinese');
});

test('saving the speech language updates the env prompt and persists the choice', () => {
  const persisted = [];
  const w = new SoftVoiceWorld({ cfg: {}, dataDir: '.', persist: patch => persisted.push(patch) });
  w.writeSettings = settings => { w.settings = settings; };
  assert.match(w.envPromptVars()['softVoice.language'], /中文/);
  const out = w.saveConfig({ speechLanguage: 'Japanese' });
  assert.equal(out.values.speechLanguage, 'Japanese');
  assert.deepEqual(persisted, [{ speechLanguage: 'Japanese' }]);
  assert.match(w.envPromptVars()['softVoice.language'], /Japanese/);
  assert.match(w.envPromptVars()['softVoice.language'], /不要用中文/);
  assert.equal(w.settings.config.speechLanguage, 'Japanese');
  // Switching back restores the Chinese instruction.
  w.saveConfig({ speechLanguage: 'Chinese' });
  assert.doesNotMatch(w.envPromptVars()['softVoice.language'], /不要用中文/);
});

test('the audition button speaks the draft in the selected language', async () => {
  const w = new SoftVoiceWorld({ cfg: {}, dataDir: '.', persist: () => {} });
  w.active = true; w.accepting = true; w.speechEnabled = true; w.blocked = false; w.speaking = false; w.queue = [];
  w.writeSettings = settings => { w.settings = settings; };
  const spoken = [];
  w.runtime = { status: () => ({ phase: 'ready' }), speak: async text => { spoken.push(text); }, root: '.' };
  const ui = w.webUi('zh');
  await ui.invoke('controls', 'test', []);
  assert.deepEqual(spoken, [TEST_PHRASES.Chinese]);
  await w.draining;
  w.saveConfig({ speechLanguage: 'Korean' });
  await ui.invoke('controls', 'test', []);
  assert.deepEqual(spoken[1], TEST_PHRASES.Korean);
  await w.draining;
});
