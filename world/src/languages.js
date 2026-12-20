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

// The draft shown by the "试听一句" button, written in each language so the
// audition also checks pronunciation and voice similarity of that language.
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

export function speechLanguageOf(cfg) {
  return SPEECH_LANGUAGE_VALUES.includes(cfg?.speechLanguage) ? cfg.speechLanguage : DEFAULT_SPEECH_LANGUAGE;
}

export function speechLanguageLabel(value) {
  const item = SPEECH_LANGUAGES.find(entry => entry.value === speechLanguageOf({ speechLanguage: value }));
  return item ? item.label : DEFAULT_SPEECH_LANGUAGE;
}

// Label for the model-facing env prompt: make the writing language explicit.
export function speechLanguageInstruction(value) {
  const native = speechLanguageOf({ speechLanguage: value });
  if (native === 'Chinese') return '中文（用中文写 pet_say 的台词）';
  return `${native} / ${speechLanguageLabel(native)}（pet_say 的台词必须用这种语言书写，语音会按这种语言朗读；不要用中文写台词）`;
}
