/**
 * Speech translation: when the voice language differs from the main language
 * (the language of pet_say text and the bubble), the spoken copy is translated
 * before synthesis. The bubble is never touched.
 *
 * Uses an OpenAI-compatible `POST {endpoint}/chat/completions`, the same shape
 * as other Coopanion voice worlds. Any failure returns null; the caller then
 * speaks the original text in the main-language voice.
 */
const TRANSLATE_TIMEOUT_MS = 20000;

export async function translateText(text, targetName, { endpoint, apiKey = '', model, log, fetchImpl = fetch, timeoutMs = TRANSLATE_TIMEOUT_MS } = {}) {
  const base = String(endpoint || '').trim().replace(/\/+$/, '');
  if (!base || !model) return null;
  const url = `${base}/chat/completions`;
  try {
    const res = await fetchImpl(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(apiKey ? { Authorization: `Bearer ${apiKey}` } : {}),
      },
      body: JSON.stringify({
        model,
        temperature: 0,
        stream: false,
        messages: [
          { role: 'system', content: `你是语音合成前的翻译引擎。把用户输入翻译成${targetName}：只输出译文本身，不要解释、引号或注音；口语自然，适合朗读。` },
          { role: 'user', content: text },
        ],
      }),
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (!res.ok) {
      log?.warn?.(`翻译模型返回错误（${res.status}），按主语言原文朗读`);
      return null;
    }
    const data = await res.json();
    const out = String(data?.choices?.[0]?.message?.content ?? '').trim();
    return out || null;
  } catch (err) {
    log?.warn?.(`翻译失败，按主语言原文朗读: ${err}`);
    return null;
  }
}
