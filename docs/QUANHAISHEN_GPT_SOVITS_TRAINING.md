# 泉海参 · GPT-SoVITS 声音克隆训练记录（含经验技巧）

> 2026-12-26 ~ 2026-12-27。本文记录用 GPT-SoVITS（v2Pro）训练泉海参声音克隆的全流程、实测数字与踩坑经验。
> 配套文件：本地工作目录 `E:\GPT-SoVITS-data\`、`E:\GPT-SoVITS-data\PROGRESS.md`（逐轮日志）、`E:\作业\交付\`（各轮试听与交付包）。
> 注意：音色素材来自公开直播，仅个人学习娱乐；角色/声优/作品权利归权利方，不得商用、冒充或诈骗。

## 0. 一句话结论

- **数据**：干净长句 **214 条（3–10 秒）** 是最佳 SoVITS 训练集；加新片段（267）或加短句（346）都会变差，**短句（<3 秒）拖后腿**。
- **训练**：SoVITS 最优 e12–e16（e20 过拟合，相似度掉到 0.79–0.83）；GPT 最优 e12–e18（e20 略降）。
- **生成**：GPT `quanhaishen_sp_fix2-e12`（校对文本版）+ **SoVITS soup（e12+e16 权重平均，低噪）** 最稳；采样 0.6/0.6/20，另备 0.45/0.75/30 与 0.8/0.8/30 进候选池。
- **听感优先**：挑选标准以“像她 + 语气/口音对 + 不嘈杂”为主，**错字率（CER）只做底线过滤**，不要追“清晰播音腔”。主播原声特点就是吐字略糊、软软萌萌。
- **评估**：除了 CER / 说话人相似度，**谐波比（HPSS）**能反映“嘈杂/气声/失真”；多 roll（30+ 次生成）+ 多参考 + 逐条挑选是最稳的提升手段；最终以用户听感为准。

## 1. 环境

| 项 | 值 |
|---|---|
| GPU | NVIDIA RTX 4050 Laptop，6 GB 显存（同时运行其他程序只剩约 4.5–5 GB 可用） |
| 代码 | `D:\GPT-SoVITS\src`（GPT-SoVITS v2Pro，B 站 RVC-Boss 官方仓库） |
| venv | `D:\GPT-SoVITS\venv`（Python 3.12，torch 2.7.1+cu118） |
| 数据/输出 | `E:\GPT-SoVITS-data\`（**全部训练输出、权重、临时目录放 E 盘，避开 D 盘写满**） |
| 预处理脚本 | `E:\GPT-SoVITS-data\scripts\prepare_full.sh` |
| 训练脚本 | `train_s1_*.sh` / `train_s2_*.sh`（在 `E:\GPT-SoVITS-data\scripts\`） |
| 评测 | `scripts/eval_audio.py`（SenseVoice CER + ERes2NetV2 相似度 + F0/语速/谐波比） |
| 挑选 | `scripts/best_of_auditions.py`（多 roll 逐条评测挑选） |
| 自由试听 | `scripts/free_try.py` + 交付包里的 `自由试听.bat` |

**通用环境变量**：`PYTHONUTF8=1`；`TMP/TEMP/TMPDIR` 指向 `E:\GPT-SoVITS-data\tmp`（**目录要先创建**）；`OMP_NUM_THREADS=4 MKL_NUM_THREADS=4`；`PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`。

## 2. 数据：从直播到训练集

### 2.1 流程
1. 录屏 mp4 → `ffmpeg` 提取 44.1k 单声道 wav。
2. 人声分离：UVR5 `HP2_all_vocals`（RVC runtime 里的 `tools.uvr5.webui.uvr`；**整段 30 分钟会 OOM**，按 240 秒分块；CPU 模式 `uvrweb.config.device="cpu", is_half=False`；`inp_root` 只能放 wav，混入 .py 会报 `...wav.reformatted.wav` FileNotFoundError）。
3. “仅语音拼接” / 能量 VAD 切片段（-40/-45 dB 门限、间隔≤0.4–1.0s 合并、目标 1–10 秒，**最终 s2 只取 3–10 秒长句**），32 kHz 单声道 PCM16。
4. 训练清单格式：`绝对路径|quanhaishen|ZH|文本`。

### 2.2 数据集版本与结论

| 版本 | 条数 | 时长 | 结论 |
|---|---|---|---|
| `quanhaishen`（旧） | 618 clips / 535 可用（143 条≥3s） | 24.72 min | 太短、文本错，第一版效果差 |
| `quanhaishen_full` | 741 → 728（26.06 min） | 26.47 min | 全量可用；但 80% <3s，不是最优 |
| `quanhaishen_spliced` clean | **214 条（3–10 秒）** | **24.08 min** | **s2 最优训练集** |
| `sp2`（sp_fix 212 + 新 55） | 267 | — | s2 略降 |
| `spfull`（spliced 全量含短句） | 346 | — | s2 更差（短句拉低相似度） |

**经验**：训练数据不是越多越好；**长句干净集 > 全量含短句集**。加新素材时先只选 3–10 秒、语音完整、文本对的片段。

### 2.3 ASR 与文本

- 主要 ASR：`faster-whisper large-v3`（GPU float16，beam 5，language=zh，**不要 initial_prompt**，`condition_on_previous_text=False`）；失败/幻觉片段用 SenseVoiceSmall ONNX 回退或重试。
- Whisper 常见幻觉：`字幕由 Amara.org 社群提供`、`请使用简体中文转写`——**必须过滤掉**（当时有 2 条混进训练集，后删除）。
- 别用“热词/游戏背景提示”重转写：实测反而变慢变差（CER 0.097–0.111、语速 3.6 cps）。
- **人工/高置信度校对有效**：`fix2` 修了 ~30 处明显转写错误（输出←叔叔、减益←简易、物攻←悟功、贷款←爱款、行动力←行动链、伤害←上海、自助餐←蜘蛛餐、开心←天生、提升大闪避、识别的延迟、无人岛、就我说完话、吃了、然后说、瀑布、大招、超级霸王电影弹、触手、有打折、贷款、必中、蓝色血液、专门做直播、命中率、灾龙、物攻 等）。
- 文本错字对 GPT 的“语气/口音”影响大——训练文本尽量准确。

## 3. 特征预处理

```bash
cd /e/GPT-SoVITS-data
bash scripts/prepare_full.sh 'E:\GPT-SoVITS-data\quanhaishen_sp_fix2.list' quanhaishen_sp_fix2 'E:\GPT-SoVITS-data\quanhaishen_sp_fix2'
```
四步：`1-get-text`（text/bert/phoneme）、`2-get-hubert-wav32k`、`2-get-sv`、`3-get-semantic`，最后合并 `6-name2semantic.tsv`。
- `opt_dir` 用绝对路径（指到 E 盘）。
- 输出的特征目录里 `2-name2text.txt`、`6-name2semantic.tsv` 行数应等于清单条数（212/214 等）。

## 4. 训练

### 4.1 SoVITS（s2，v2Pro）
配置（`s2_v2Pro_quanhaishen_sp.json` 等）：`exp_dir`、`s2_ckpt_dir` 指 `E:/GPT-SoVITS-data/quanhaishen_sp`（或新实验目录）；`save_weight_dir=E:/GPT-SoVITS-data/weights/SoVITS_weights_v2Pro`；`batch_size=1`；`segment_size=20480`；`lora_rank=32`；`save_every_epoch=1`；`pretrained_s2G/s2D=GPT_SoVITS/pretrained_models/v2Pro/s2Gv2Pro.pth` / `s2Dv2Pro.pth`。

- 首次训练从预训练底模起跑；**续训**：把上次 `logs_s2_v2Pro/G_233333333333.pth`、`D_...pth` 拷到新实验目录（或直接同目录再加 epochs），脚本会打印 `start training from epoch X`。`epochs` 要设成大于当前 epoch。
- 每轮步数 = 条数（bs=1）；214 条约 3 分钟/轮；267 条约 3.2 分钟/轮；346 条约 4.5 分钟/轮。
- **6 GB 显存稳定配置**：bs=1，`num_workers=2`、`prefetch_factor=1`、`OMP/MKL_NUM_THREADS=4`、`PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`；训练前关掉占显存的程序（桌面、浏览器、另一个模型）。
- 曾遇 `CUDNN_STATUS_INTERNAL_ERROR` / `CUDNN_STATUS_EXECUTION_FAILED`，在 `s2_train.py` 里 `torch.backends.cudnn.enabled = False` 后才暴露真正原因是 `CUDA error: out of memory`；另有 `cuDNN error` 可用“改 bs=1 + 清显存”解决。
- 遇到保存出错（`unexpected pos`、`No space left on device`）：D 盘被写满/接近满；**输出全部改 E 盘 + 清旧 `logs`（G/D 文件 800MB+）**；`TMP` 目录提前创建（`tempfile.gettempdir()` 不会用不存在的目录）。
- **轮次上限**：e12–e16 最好；e20 过拟合（recon/情绪集相似度 0.79–0.83）；e18/e19 介于。**最终用 soup（e12+e16 平均）**。

### 4.2 GPT（s1）
配置（`s1_v2Pro_quanhaishen_sp_fix2.yaml`）：`epochs=12`（可 20）、`batch_size=4`、`save_every_n_epoch=2`、`half_weights_save_dir=E:/GPT-SoVITS-data/weights/GPT_weights_v2Pro`、`train_semantic_path`/`train_phoneme_path` 指向特征目录、`output_dir` 指实验 `logs_s1_v2Pro`；`pretrained_s1=GPT_SoVITS/pretrained_models/s1v3.ckpt`。
- 训练快（8 it/s 左右；12 轮约 2–4 分钟）。
- 最优 e12–e18；e20 略过拟合。`quanhaishen_sp_fix-e18.ckpt` 与 `quanhaishen_sp_fix2-e12.ckpt` 都可用。

### 4.3 权重格式与 Soup（踩坑）
- **v2Pro SoVITS 的 `.pth` 文件头带 `\\x05` 版本字节**，直接 `torch.load` 报 `unpickling stack underflow` → 必须用 `GPT_SoVITS.process_ckpt.load_sovits_new(path)` 读、`my_save2(obj, path, 'v2Pro')` 写。
- GPT 权重是普通 `torch.save({'weight':OrderedDict, 'config':..., 'info':...})`（权重 float16），`torch.load(..., weights_only=False)` 直接读。
- 权重平均（model soup）：读两个检查点的 `weight` dict，逐张量 `(a.float()+b.float())/2` 再 `.half()` 保存。实测 soup 生成更干净（谐波比 0.49→0.574），相似度最高。
  - 已产出：`quanhaishen_sp_soup_e12e16.pth`、`quanhaishen_sp_fix_soup_e12e18.ckpt`。

## 5. 推理与生成

- 入口：`GPT_SoVITS/inference_webui.py` 的 `change_gpt_weights`、`change_sovits_weights`、`get_tts_wav`；**`change_sovits_weights` 返回 generator，必须消费完**，否则权重不切换。批量脚本：`D:\GPT-SoVITS\scripts\audition_batch.py`、`E:\GPT-SoVITS-data\scripts\run_audition_full.py`、`free_try.py`。
- **采样默认 0.6 / 0.6 / 20**（temperature / top_p / top_k）；候选池另跑 0.45/0.75/30 与 0.8/0.8/30。**温度 0.30/0.50/10 明显更差**（CER 0.168）。
- 参考音频：3–10 秒、干净、文本与音频一致、语速自然、**保留原始切片**（去静音+响度归一会掉相似度）；高 F0 起伏的“高表现力参考”可作额外候选但单次质量差。
- **参考审计**：`scripts/audit_refs.py` 用 VAD 查所有 manifest 参考的 lead/trail 非语音；曾发现 `qhs_full_0125.wav` 前 2.58 秒是非语音背景 → 生成的 tone10 混入游戏背景音。修复：裁纯语音段（`refs/clean_tease_pad.wav`，补静音到 3.4 秒）重生成；并建干净参考库 `E:\GPT-SoVITS-data\refs_clean\tone_*.wav`。
- **长句**：默认 `how_to_cut="不切"` 整句生成；长句易出现中途停顿/失真 → **按逗号分句分别生成，段间 0.28 秒拼接**（实测 CER 0.003 / sv 0.858 / 谐波比 0.47）。拼接时注意：`get_tts_wav` 返回的是 **int16 量级**数组，直接 `sf.write(..., dtype float32)` 会削波（sv 掉到 0.24、rms -0.6dB）→ 要先 `/32768.0`。
- **多 roll + 逐条挑选**：每句生成 30+ 候选（不同参考、参数、权重组合），用 `eval_audio.py` 算指标后 `best_of_auditions.py` 逐条按规则挑；但最终以用户听感为准。用户明确的偏好：**软萌、吐字略糊、口音/语气像她；讨厌“清晰播音腔”和“失真/嘈杂”**。
- **拼接融合**（听感挑选后）：可把同一句两次生成的“句首好的 A + 句尾好的 B”在静音边界拼接（0.22 秒间隔），实测 4.43 秒、谐波比 0.653。

## 6. 评测与诊断

| 指标 | 工具 | 说明 |
|---|---|---|
| CER | SenseVoiceSmall ONNX | 识别文本 vs 目标文本的编辑距离；**只做底线** |
| 说话人相似度 | ERes2NetV2（`eval_audio.py` 的 `SV` 类） | 对 60 条真实 clip 质心（sv_centroid）、对参考（sv_ref）各一个余弦相似度 |
| F0 | librosa.pyin | 均值/std/range/voiced；用来对比“语气起伏” |
| 语速 | 字数/时长 | |
| **谐波比** | librosa HPSS | **越高越干净；生成语音嘈杂/失真的核心指标** |
| 最长内部停顿 | -45 dB 能量阈值的连续静音段 | 找“突然停顿住了” |

**原句重建对照法（用户提出）**：取最清晰的原句（原台词原样），用自参考重建一遍，和原句逐项比：
- 相似度 0.9+、F0 轮廓相关 0.77–0.97、时长接近 → 音色/轮廓可对上；
- **谐波比明显偏低**（原句 0.58–0.74 vs 旧 s2 e12 生成 0.36–0.59）→ 定位“嘈杂/失真”的根因在旧 s2 检查点；
- 检查点对比（同 GPT/同 3 句）：e8 谐波比 .607；e12 .490；e16 .560；**soup .574 且 sv .848 最高**；sp2_e22 .663（最干净但相似度 .800）；spfull_e24 .470；e17 .618；e19 .564。→ 用 soup。

**逐轮里程碑（情绪 16 条，30+ roll 候选池挑选）：**

| 轮次 | CER | 相似度(质心) | 相似度(参考) | F0std |
|---|---|---|---|---|
| 第2轮 `emo_e4`（旧 535 数据 GPT+SoVITS e4） | 0.046 | 0.801 | 0.790 | 39.6 |
| 第23轮（38 roll） | 0.012 | 0.877 | 0.851 | 43.0 |
| 第26轮相似度优先版 | 0.027 | 0.882 | 0.849 | 43.3 |

新台词 12 条：CER 0.004 / 相似度 0.849（11 roll 精选）。

## 7. 踩坑清单

1. `python -I` 忽略 `PYTHONUNBUFFERED`，日志不刷新 → 加 `-u`（RVC 启动脚本）。
2. `webui.py` import 会启动 WebUI → 训练/推理用子进程或直接 import `inference_webui`，别 import webui。
3. SoVITS 预训练底模用 `assets/pretrained_v2/f0G40k.pth`（不是无 f0 版本）——早期 RVC 训练坑（此处 GPT-SoVITS 用 v2Pro 的 `s2Gv2Pro/s2Dv2Pro`）。
4. 训练/预处理一定要 `cd D:\\GPT-SoVITS\\src` + 用 venv 的 python。
5. `s2_train.py` 保存时 `RuntimeError: unexpected pos` 多半是磁盘/临时目录问题 → 输出与 TMP 全放 E 盘、清 D 盘。
6. `TMP` 设在 D 盘但目录不存在时 `tempfile.gettempdir()` 仍回 C 盘 → 先 `mkdir`。
7. 采样的 `speed` 一直用 1.0；语速靠参考与参数调节。
8. 生成 `.mp3` 用 ffmpeg `-q:a 2`；合并条目间默认 400ms（run_audition_full `--gap-ms`）。
9. `eval_audio.py` 用 torchaudio CPU + ERes2NetV2 权重（`D:\GPT-SoVITS\src\GPT_SoVITS\pretrained_models\sv\pretrained_eres2netv2w24s4ep4.ckpt`）；`resampy` 等缺失按报错安装。
10. 音频文件 int16→float 必须 /32768 再拼接，否则削波失真（sv 0.24、rms -0.6）。
11. 直播录屏里大量游戏术语/人名，ASR 会胡写；**不要为了“清晰/错字少”把她软萌的吐字特点修掉**；训练文本校对只需修明显错误。
12. 磁盘：C 盘 1.8G→紧张；E 盘 100G 余量安全；D 盘 29G。所有大数据放 E。
13. 参考音频里若有非语音背景（如 0125 前 2.58s）会带进生成音 → 用 `audit_refs.py` VAD 审计；`refs_clean/` 已固化 10 组干净参考。
14. 测试的“听感”反馈最可靠：用户听完的反馈（哪些像/哪些不像/句首句尾差异）直接决定挑选与拼接策略。

## 8. 复现要点（最短路径）

```bash
# 1) 数据准备（示例：212 条校对文本）
cd /e/GPT-SoVITS-data
bash scripts/prepare_full.sh 'E:\GPT-SoVITS-data\quanhaishen_sp_fix2.list' quanhaishen_sp_fix2 'E:\GPT-SoVITS-data\quanhaishen_sp_fix2'

# 2) 训练 SoVITS（从预训练底模，8–16 轮）；或拷贝已有 G_/D_233333333333.pth 续训
bash scripts/train_s2_sp.sh    # 需先把 s2 json 的 exp_dir/epochs/name 改成目标值
# 3) 训练 GPT（12–18 轮）
bash scripts/train_s1_sp_fix2.sh

# 4) 批量试听 + 评测 + 逐条挑选
bash scripts/run_audition_full.sh --gpt <gpt.ckpt> --sovits <sovits.pth> --manifest <manifest.json> --tag <tag> --outdir E:/GPT-SoVITS-data/out_audition --device gpu
PYTHONUTF8=1 /d/GPT-SoVITS/venv/Scripts/python.exe scripts/eval_audio.py --manifest <manifest.json> --wavdir <out_audition/tag/wav> --out <eval_metrics.json>
PYTHONUTF8=1 /d/GPT-SoVITS/venv/Scripts/python.exe scripts/best_of_auditions.py --manifest <manifest.json> --tags t1,t2,t3 --outdir <best_dir> --base E:/GPT-SoVITS-data/out_audition

# 5) 自由试听（任意台词）
D:\\GPT-SoVITS\\venv\\Scripts\\python.exe E:\\GPT-SoVITS-data\\scripts\\free_try.py --text "..." --out out.wav --emotion 2
```

权重路径：
- GPT：`E:\GPT-SoVITS-data\weights\GPT_weights_v2Pro\quanhaishen_sp_fix-e18.ckpt`、`quanhaishen_sp_fix2-e12.ckpt`
- SoVITS：`...\SoVITS_weights_v2Pro\quanhaishen_sp_e12_s2568.pth`、`quanhaishen_sp_e16_s3424.pth`、`quanhaishen_sp_soup_e12e16.pth`

## 9. 版权与用途

- 所有模型来自公开直播录音的自训练/语音分离，仅供个人娱乐与学习；角色、声优、作品与直播内容权利归权利方。
- 不得商用、冒充本人、诈骗或违反平台规则。

