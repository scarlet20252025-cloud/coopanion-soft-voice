# 主语言 / 语音语言（同一音色说多种语言）

轻核语音的固定参考音色可以朗读多种语言：**同一副声线**（同一参考音频、同一份已确认的音色特征、同样的种子与采样参数），只切换「要它说哪种语言」。不换模型、不换音色、不下载任何额外权重。

有两个语言选项（世界 → 轻核语音 → 配置）：

| 配置项 | 含义 | 默认 |
| --- | --- | --- |
| `mainLanguage` 主语言 | Coo 写 `pet_say` 台词与**气泡**用的语言 | `Chinese` |
| `speechLanguage` 语音语言 | **念出来**的语言 | `Chinese` |

- **两者相同**：台词直接照读，和旧版完全一样。
- **两者不同**：气泡照旧显示主语言原文；语音先把这句台词**翻译**成语音语言再念（需要配置翻译模型，见下）。Coo 不需要、也不应该为了语音语言改写台词。

可选值（原生语言名，也是配置值）：`Chinese` 中文、`English`、`Japanese` 日本語、`Korean` 한국어、`German` Deutsch、`French` Français、`Spanish` Español、`Italian` Italiano、`Russian` Русский、`Portuguese` Português。

## 翻译模型（主语言 ≠ 语音语言时）

在「配置」页填三项，OpenAI 兼容 `POST {endpoint}/chat/completions`：

| 配置项 | 示例 | 说明 |
| --- | --- | --- |
| `translateEndpoint` 翻译模型地址 | `https://api.deepseek.com/v1` | 留空则不翻译 |
| `translateModel` 翻译模型名称 | `deepseek-chat` |  |
| `translateApiKeySecret` 翻译模型密钥变量名 | `DEEPSEEK_API_KEY` | 部署 `.env` 里的**变量名**，不是密钥本身；留空表示接口不需要鉴权。经 World 的 `ctx.secret(name)` 读取 |

- 地址、模型名（需要时再加密钥变量名）凑齐才启用；密钥变量在 `.env` 里不存在时也不启用，并在日志里提示。
- 译文按 `语音语言 + 原文` 缓存（最多 200 条），重复的台词不重复请求。
- 任一步失败（未配置、网络错误、HTTP 错误、空译文）→ 回退用**主语言的声音念原文**（仍是可听懂的原文，不会用外语嗓音硬读中文），并记一条警告日志。
- 环境提示词 `{{softVoice.language}}` 会写明主语言 / 语音语言 / 是否已配置翻译；未配置时提示里直接说明「目前仍按原文用主语言的声音念」。

## 引擎侧行为

- world `runtime.speak()` 每条请求带 `language`（翻译成功时是语音语言，回退时是主语言）；worker 设 `engine.language`，原生调用 `Params.lang`。
- 「试听一句」与真实说话走**同一条** `speechPlan`：主语言试听句 → （需要时）翻译 → 用对应语言念。
- 断句：中文 / 日文沿用原来的 32 字符上限、24 字符目标；用空格分词的语言（英、韩、德、法、西、意、俄、葡）按句子标点、逗号、空格切分，单段 ≤ 60 字符且**不切断单词**。
- PCM 缓存键为 `(conditioningSignature, language, text)`，同一句话在不同语言下不会串用音频；回执里额外回报 `speechLanguage`。
- 音色、种子、采样参数、内存保护线都未改动。

## 未支持 / 边界

- 粤语等不在原生语言名表里的值：`normalize_language` 先抛 `ValueError: Unsupported speech language: …`；原生库对未知名字（`Cantonese`）也会返回 `unknown language`。
- 音色包（ZIP）仍按既有校验只接受 `language: Chinese` 的参考音频（那是「参考音频说的是什么语言」，与本设置是两件事）。
- GPU/PyTorch 的 `StreamEngine` 旧路径未改（仍是 `Chinese`）；本功能用于默认的原生 Vulkan 引擎。
- 双语对照气泡（主语言 + 译文两行同时显示）尚未实现（作者建议过，可作为下一步）。

## 验证（2026-12-20，本机 RTX 5060 Laptop 8GB，原生运行时 0.5.8）

- 逐个真实合成：英、日、韩、德、法、西、意、俄、葡均成功，时长、峰值正常；`Cantonese` 被原生库拒绝；主人试听确认音色符合。
- 集成：132 字符英文 → 4 段（26/40/19/44）→ 9.44 秒；日文 41 字符 → 2 段；韩文 53 字符 → 1 段；缓存隔离 en→zh 不串音。
- 翻译接口：用部署 `.env` 的 `DEEPSEEK_USAGE_MAIN_KEY` 调 `deepseek-chat`，中→英译文正常返回。
- 单元测试：`tests/test_languages.py`、`world/test/languages.test.js`。
