import test from 'node:test';
import assert from 'node:assert/strict';
import { SPEECH_LANGUAGES, SPEECH_LANGUAGE_VALUES, TEST_PHRASES, mainLanguageOf, speechLanguageOf, speechLanguageInstruction, languageNeedsTranslation } from '../src/languages.js';
import { DEFAULTS, CONFIG_GROUP, validateConfigPatch } from '../src/config.js';
import { SoftVoiceWorld } from '../src/world.js';
import { translateText } from '../src/translate.js';

const world = (opts = {}) => {
  const w = new SoftVoiceWorld({ cfg: {}, dataDir: '.', persist: () => {}, ...opts });
  w.active = true; w.accepting = true; w.speechEnabled = true; w.blocked = false; w.speaking = false; w.queue = [];
  w.writeSettings = settings => { w.settings = settings; };
  return w;
};

test('main language and speech language default to Chinese and are configurable', () => {
  assert.equal(DEFAULTS.mainLanguage, 'Chinese');
  assert.equal(DEFAULTS.speechLanguage, 'Chinese');
  assert.equal(DEFAULTS.translateEndpoint, '');
  assert.equal(DEFAULTS.translateApiKeySecret, '');
  assert.equal(DEFAULTS.translateModel, '');
  const props = CONFIG_GROUP.schema.properties;
  assert.deepEqual([...props['worlds.soft-voice.mainLanguage'].enum], SPEECH_LANGUAGE_VALUES);
  assert.deepEqual([...props['worlds.soft-voice.speechLanguage'].enum], SPEECH_LANGUAGE_VALUES);
  assert.deepEqual(validateConfigPatch({ mainLanguage: 'Chinese', speechLanguage: 'English' }), { mainLanguage: 'Chinese', speechLanguage: 'English' });
  assert.deepEqual(validateConfigPatch({ translateEndpoint: 'https://api.deepseek.com/v1', translateModel: 'deepseek-chat', translateApiKeySecret: 'DEEPSEEK_API_KEY' }),
    { translateEndpoint: 'https://api.deepseek.com/v1', translateModel: 'deepseek-chat', translateApiKeySecret: 'DEEPSEEK_API_KEY' });
  assert.throws(() => validateConfigPatch({ speechLanguage: 'Cantonese' }), /语音语言/);
  assert.throws(() => validateConfigPatch({ mainLanguage: 'Cantonese' }), /主语言/);
});

test('translation is needed only when the voice language differs from the main language', () => {
  assert.equal(languageNeedsTranslation({ mainLanguage: 'Chinese', speechLanguage: 'Chinese' }), false);
  assert.equal(languageNeedsTranslation({ mainLanguage: 'Chinese', speechLanguage: 'English' }), true);
  assert.equal(languageNeedsTranslation({ mainLanguage: 'Japanese', speechLanguage: 'Japanese' }), false);
  assert.equal(mainLanguageOf({ mainLanguage: 'Klingon' }), 'Chinese');
  assert.equal(speechLanguageOf({ speechLanguage: 'Klingon' }), 'Chinese');
});

test('every language has a test phrase written in it', () => {
  for (const { value } of SPEECH_LANGUAGES) {
    assert.equal(typeof TEST_PHRASES[value], 'string');
    assert.ok(TEST_PHRASES[value].length > 0);
  }
  assert.deepEqual(Object.keys(TEST_PHRASES).sort(), [...SPEECH_LANGUAGE_VALUES].sort());
});

test('env prompt instruction keeps the bubble in the main language and explains translation', () => {
  const same = speechLanguageInstruction({ mainLanguage: 'Chinese', speechLanguage: 'Chinese' });
  assert.match(same, /主语言与语音语言都是 中文/);
  assert.doesNotMatch(same, /翻译/);
  const notReady = speechLanguageInstruction({ mainLanguage: 'Chinese', speechLanguage: 'English' }, { translationReady: false });
  assert.match(notReady, /主语言：中文/);
  assert.match(notReady, /语音语言：English/);
  assert.match(notReady, /还没配置好/);
  assert.doesNotMatch(notReady, /不要为了语音语言改写/);
  const ready = speechLanguageInstruction({ mainLanguage: 'Chinese', speechLanguage: 'English' }, { translationReady: true });
  assert.match(ready, /翻译成 English 再念/);
  assert.match(ready, /气泡仍显示你写的主语言台词/);
  assert.match(ready, /不要为了语音语言改写 pet_say 的台词/);
});

test('saving the languages updates the env prompt and persists the choice', () => {
  const persisted = [];
  const w = new SoftVoiceWorld({ cfg: {}, dataDir: '.', persist: patch => persisted.push(patch) });
  w.writeSettings = settings => { w.settings = settings; };
  assert.match(w.envPromptVars()['softVoice.language'], /主语言与语音语言都是 中文/);
  const out = w.saveConfig({ speechLanguage: 'Japanese' });
  assert.equal(out.values.speechLanguage, 'Japanese');
  assert.deepEqual(persisted, [{ speechLanguage: 'Japanese' }]);
  assert.match(w.envPromptVars()['softVoice.language'], /语音语言：日本語/);
  w.translationConfig = { endpoint: 'https://example.invalid/v1', model: 'x', apiKey: '' };
  assert.match(w.envPromptVars()['softVoice.language'], /翻译成 日本語 再念/);
  w.saveConfig({ mainLanguage: 'English', speechLanguage: 'English' });
  assert.equal(w.settings.config.mainLanguage, 'English');
  assert.match(w.envPromptVars()['softVoice.language'], /主语言与语音语言都是 English/);
});

test('speechPlan translates the main-language text and switches the voice language', async () => {
  const calls = [];
  const fetchStub = async (url, options) => {
    const body = JSON.parse(options.body);
    calls.push({ url, body, auth: options.headers.Authorization });
    return { ok: true, json: async () => ({ choices: [{ message: { content: 'Hello, I am here with you.' } }] }) };
  };
  const w = world({ secret: name => (name === 'MY_KEY' ? 'secret-value' : ''), translateFetch: fetchStub });
  w.saveConfig({ speechLanguage: 'English', translateEndpoint: 'https://api.deepseek.com/v1/', translateModel: 'deepseek-chat', translateApiKeySecret: 'MY_KEY' });
  await w.resolveTranslation();
  const plan = await w.speechPlan('我在这里陪你呀。');
  assert.deepEqual(plan, { text: 'Hello, I am here with you.', language: 'English', translated: true });
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, 'https://api.deepseek.com/v1/chat/completions');
  assert.equal(calls[0].auth, 'Bearer secret-value');
  assert.equal(calls[0].body.model, 'deepseek-chat');
  assert.equal(calls[0].body.messages[1].content, '我在这里陪你呀。');
  assert.match(calls[0].body.messages[0].content, /翻译成English/);
  // Same text again is served from the translation cache.
  await w.speechPlan('我在这里陪你呀。');
  assert.equal(calls.length, 1);
  // Same languages: no translation call at all.
  w.saveConfig({ speechLanguage: 'Chinese' });
  const direct = await w.speechPlan('我在这里陪你呀。');
  assert.deepEqual(direct, { text: '我在这里陪你呀。', language: 'Chinese', translated: false });
  assert.equal(calls.length, 1);
});

test('speechPlan falls back to the main-language voice when translation is unavailable', async () => {
  const failing = async () => ({ ok: false, status: 503 });
  const w = world({ translateFetch: failing });
  // Different languages but no translation endpoint configured.
  w.saveConfig({ speechLanguage: 'English' });
  assert.deepEqual(await w.speechPlan('我在这里陪你呀。'), { text: '我在这里陪你呀。', language: 'Chinese', translated: false });
  // Configured but the endpoint failed: still fall back instead of speaking Chinese in an English voice.
  w.saveConfig({ translateEndpoint: 'https://api.example.invalid/v1', translateModel: 'm' });
  await w.resolveTranslation();
  assert.deepEqual(await w.speechPlan('我在这里陪你呀。'), { text: '我在这里陪你呀。', language: 'Chinese', translated: false });
  // A missing deployment secret disables translation.
  w.saveConfig({ translateApiKeySecret: 'MISSING_KEY' });
  await w.resolveTranslation();
  assert.equal(w.translationConfig, null);
});

test('the audition button runs the same translation plan as a real utterance', async () => {
  const spoken = [];
  const w = world({ translateFetch: async () => ({ ok: true, json: async () => ({ choices: [{ message: { content: 'Hello from the audition.' } }] }) }) });
  w.runtime = { status: () => ({ phase: 'ready' }), speak: async (text, meta) => { spoken.push({ text, language: meta?.language }); }, root: '.' };
  const ui = w.webUi('zh');
  w.saveConfig({ speechLanguage: 'English', translateEndpoint: 'https://api.deepseek.com/v1', translateModel: 'deepseek-chat' });
  await w.resolveTranslation();
  await ui.invoke('controls', 'test', []);
  assert.deepEqual(spoken[0], { text: 'Hello from the audition.', language: 'English' });
  await w.draining;
  w.saveConfig({ mainLanguage: 'Korean', speechLanguage: 'Korean' });
  await ui.invoke('controls', 'test', []);
  assert.deepEqual(spoken[1], { text: TEST_PHRASES.Korean, language: 'Korean' });
  await w.draining;
});

test('translateText returns null on any failure instead of throwing', async () => {
  const ok = await translateText('你好', 'English', { endpoint: 'https://x/v1', model: 'm', fetchImpl: async () => ({ ok: true, json: async () => ({ choices: [{ message: { content: '  Hello  ' } }] }) }) });
  assert.equal(ok, 'Hello');
  assert.equal(await translateText('你好', 'English', { endpoint: '', model: 'm' }), null);
  assert.equal(await translateText('你好', 'English', { endpoint: 'https://x/v1', model: 'm', fetchImpl: async () => { throw new Error('network down'); } }), null);
  assert.equal(await translateText('你好', 'English', { endpoint: 'https://x/v1', model: 'm', fetchImpl: async () => ({ ok: true, json: async () => ({ choices: [] }) }) }), null);
});

test('saving a language asks the local web API to reload the session prefix (best effort)', async () => {
  const { mkdtempSync, writeFileSync, rmSync } = await import('node:fs');
  const { tmpdir } = await import('node:os');
  const { join } = await import('node:path');
  const dir = mkdtempSync(join(tmpdir(), 'soft-voice-prefix-'));
  writeFileSync(join(dir, 'config.json'), JSON.stringify({ web: { port: 12345 } }));
  const calls = [];
  const original = globalThis.fetch;
  globalThis.fetch = async (url, opts) => { calls.push([String(url), opts?.method]); return { ok: true }; };
  try {
    const w = new SoftVoiceWorld({ cfg: {}, dataDir: dir, botDir: dir, persist: () => {} });
    w.writeSettings = settings => { w.settings = settings; };
    w.saveConfig({ volume: 70 });
    await new Promise(resolve => setTimeout(resolve, 30));
    assert.equal(calls.length, 0, 'unrelated settings must not reload the prefix');
    w.saveConfig({ speechLanguage: 'Japanese' });
    await new Promise(resolve => setTimeout(resolve, 30));
    assert.deepEqual(calls, [['http://127.0.0.1:12345/api/session/reload-prefix', 'POST']]);
  } finally { globalThis.fetch = original; rmSync(dir, { recursive: true, force: true }); }
});
