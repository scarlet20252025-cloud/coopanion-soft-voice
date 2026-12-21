// Speech languages the pinned native Qwen3-TTS engine accepts (Params.lang).
// Verified by real synthesis on 0.5.8: the same fixed reference voice reads them.
// The value is also the native language name, so it is passed to the worker as is.
export const SPEECH_LANGUAGES = Object.freeze([
  { value: 'Chinese', label: '中文' },
  { value: 'English', label: 'English' },
  { value: 'Japanese', label: '日本語' },
  { value: 'Korean', label: '한국어' },
  { value: 'German', label: 'Deutsch' },
  { value: 'French', label: 'Français' },
  { value: 'Spanish', label: 'Español' },
  { value: 'Italian', label: 'Italiano' },
  { value: 'Russian', label: 'Русский' },
  { value: 'Portuguese', label: 'Português' },
]);

export const SPEECH_LANGUAGE_VALUES = SPEECH_LANGUAGES.map(item => item.value);
export const DEFAULT_SPEECH_LANGUAGE = 'Chinese';

// The draft shown by the "试听一句" button, written in the main language so the
// audition also checks pronunciation and voice similarity of the chosen voice.
export const TEST_PHRASES = Object.freeze({
  Chinese: '我在这里陪你呀，慢慢来，不着急。',
  English: 'I am here with you. Take your time, there is no rush.',
  Japanese: 'ここにいるよ。ゆっくりでいいから、焦らないでね。',
  Korean: '여기 있어. 천천히 해도 괜찮아. 서두르지 마.',
  German: 'Ich bin bei dir. Lass dir Zeit, es eilt nicht.',
  French: 'Je suis là avec toi. Prends ton temps, rien ne presse.',
  Spanish: 'Estoy aquí contigo. Tómate tu tiempo, sin prisa.',
  Italian: 'Sono qui con te. Prenditi il tuo tempo, senza fretta.',
  Russian: 'Я здесь, рядом с тобой. Не спеши, всё успеется.',
  Portuguese: 'Estou aqui com você. Vá com calma, sem pressa.',
});

function normalized(value) {
  return SPEECH_LANGUAGE_VALUES.includes(value) ? value : DEFAULT_SPEECH_LANGUAGE;
}

/** Language of the pet_say text and the bubble (what the model writes). */
export function mainLanguageOf(cfg) {
  return normalized(cfg?.mainLanguage);
}

/** Language the fixed voice speaks in. */
export function speechLanguageOf(cfg) {
  return normalized(cfg?.speechLanguage);
}

export function speechLanguageLabel(value) {
  const item = SPEECH_LANGUAGES.find(entry => entry.value === normalized(value));
  return item ? item.label : DEFAULT_SPEECH_LANGUAGE;
}

/** Speech gets a translated copy only when the voice language differs from the main language. */
export function languageNeedsTranslation(cfg) {
  return mainLanguageOf(cfg) !== speechLanguageOf(cfg);
}

// Label for the model-facing env prompt. The bubble keeps the main language;
// the voice reads the translated text when the two languages differ.
export function speechLanguageInstruction(cfg, { translationReady = false } = {}) {
  const main = mainLanguageOf(cfg);
  const speech = speechLanguageOf(cfg);
  const mainLabel = speechLanguageLabel(main);
  const speechLabel = speechLanguageLabel(speech);
  if (main === speech) {
    return `主语言与语音语言都是 ${mainLabel}：pet_say 的台词直接用 ${mainLabel} 写，语音照读。`;
  }
  const how = translationReady
    ? `语音会先把台词翻译成 ${speechLabel} 再念，气泡仍显示你写的主语言台词——不要为了语音语言改写 pet_say 的台词。`
    : `翻译接口还没配置好：目前仍按原文用 ${mainLabel} 的声音念，不会翻译。`;
  return `主语言：${mainLabel}（pet_say 的台词与气泡用 ${mainLabel} 写）。语音语言：${speechLabel}（${how}）`;
}
