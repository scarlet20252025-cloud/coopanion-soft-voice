/** Model-facing speech tool. Calling it before pet_say lines the bubble up with the voice. */
export const SPEAK_TOOL = {
  name: 'softvoice_speak',
  description: 'Say a line aloud in your fixed voice with the local light-core TTS, after any line still playing. Emit it in the same reply as the pet_say that shows the same line, immediately followed by that pet_say, without waiting for this result: tools run in order, so the bubble appears when the voice begins. Bubble markup (【…】 and <…>) is skipped, so the text can be the pet_say script verbatim.',
  tags: ['speak'],
  parameters: {
    type: 'object',
    additionalProperties: false,
    properties: {
      text: { type: 'string', maxLength: 2000, description: 'The line to say.' },
    },
    required: ['text'],
  },
  summary: {
    zh: '用轻核语音把一句台词念出来，排在没念完的句子后面。',
    en: 'Says a line aloud with the local light-core voice, after any line still playing.',
  },
};
