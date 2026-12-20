# 语音语言（同一音色说多种语言）

轻核语音的固定参考音色可以朗读多种语言：**同一副声线**（同一参考音频、同一份已确认的音色特征、同样的种子与采样参数），只切换「要它说哪种语言」。不换模型、不换音色、不下载任何额外权重。

## 设置

world 配置项 `worlds.soft-voice.speechLanguage`（世界 → 轻核语音 → 配置 → **语音语言**），默认 `Chinese`。值就是原生引擎的语言名，也是环境提示词会告诉模型要用的书写语言。

| 配置值（原生语言名） | 显示 |
| --- | --- |
| `Chinese` | 中文（默认，行为与旧版完全一致） |
| `English` | English |
| `Japanese` | 日本語 |
| `Korean` | 한국어 |
| `German` | Deutsch |
| `French` | Français |
| `Spanish` | Español |
| `Italian` | Italiano |
| `Russian` | Русский |
| `Portuguese` | Português |

## 行为

- 改完下一句生效：`runtime.speak()` 把 `language` 随每条请求发给 worker；worker 设 `engine.language`，原生调用 `Params.lang`。
- 环境提示词新增 `{{softVoice.language}}`：非中文时告诉模型用该语言**直接写 `pet_say` 的台词**（气泡文字与语音一致），不要再让引擎拿中文文本去读外语。
- 「试听一句」按所选语言用对应的试听句；界面配置页的下拉会回显当前值。
- 断句：中文 / 日文沿用原来的 32 字符上限、24 字符目标；用空格分词的语言（英、韩、德、法、西、意、俄、葡）按句子标点、逗号、空格切分，单段 ≤ 60 字符且**不切断单词**。
- 缓存：PCM 缓存的键为 `(conditioningSignature, language, text)`，同一句话在不同语言下不会串用音频；`last_cache_hit` / `pieceCount` 等回执字段照旧，另回报 `speechLanguage`。
- 音色、种子、采样参数、内存保护线都未改动。

## 未支持 / 边界

- 粤语等不在原生语言名表里的值：`normalize_language` 先抛 `ValueError: Unsupported speech language: …`，不会唤起原生库；原生库对未知名字（`Cantonese`）本来也会返回 `unknown language`。
- 音色包（ZIP）仍按既有校验只接受 `language: Chinese` 的参考音频（那是「参考音频说的是什么语言」，与本设置「要说哪种语言」是两件事；跨语言使用中文参考音频已经实测可读）。
- GPU/PyTorch 的 `StreamEngine` 旧路径未改（仍是 `Chinese`）；本功能用于默认的原生 Vulkan 引擎。

## 验证（2026-12-20，本机 RTX 5060 Laptop 8GB，原生运行时 0.5.8）

- 逐个真实合成：英、日、韩、德、法、西、意、俄、葡均成功，时长、峰值正常；`Cantonese` 被原生库拒绝。
- 主人用耳朵试听中文基线 + 英/日/韩四段，确认「很符合」原音色。
- 集成：132 字符英文 → 4 段（26/40/19/44 字符）→ 9.44 秒音频；日文 41 字符 → 2 段；韩文 53 字符 → 1 段。
- 缓存隔离：英文 `Okay.` 首句未命中；切中文同句仍未命中（没有复用英文 PCM）；切回英文命中缓存。
- 单元测试：`tests/test_languages.py`、`world/test/languages.test.js`。
