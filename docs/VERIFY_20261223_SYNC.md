# 0.4.14 / 0.5.10 起声同步与更新链路的真实验证（2026-12-23）

本页记录本次修复依据的官方结论、源码机制核对和本机真实运行数据，避免把推测当成结论。

## 1. 官方结论（只读核对）

- [Coopanion #538](https://github.com/Pal-AI-Lab/Coopanion/issues/538)：官方建议由语音扩展提供「说出来」工具，提示词要求 Coo **在同一次回复里先调用语音工具、紧接着调用 `pet_say`，不要等语音工具回执**；语音工具等这一句的第一块音频写进声卡才返回，并设 3 秒等待上限。官方特别提醒：工具说明不要写成「返回时声音已开始」，否则模型会拆成两次回复。Coopanion 不改。
- [Coopanion #925](https://github.com/Pal-AI-Lab/Coopanion/issues/925)：官方明确 **不实现「气泡停到外部语音念完」**，不向扩展开放气泡时序接口；给出用户侧办法：习惯 → 气泡 → 气泡速度调到 50%（自动停留加倍），或台词停留时间设为固定 1–60 秒；鼠标悬停也可让气泡停留。
- [cortico-extensions #1449](https://github.com/Pal-AI-Lab/cortico-extensions/issues/1449)：官方拆包复核 0.4.13 后解除拉黑（catalog 已同步到 0.4.13），要求下一版改两处：一键部署清单 0.5.3 → 0.5.9；去掉按路径读部署 `config.json` 找端口并调用控制台 `reload-prefix` 的代码。
- [本项目 issue #25](https://github.com/scarlet20252025-cloud/coopanion-soft-voice/issues/25)：0.4.13 只对齐起声；长句/译文比气泡停留长时气泡先消失；模型常只调 `pet_say` 未调 `softvoice_speak`。

## 2. 源码机制核对（Coopanion 0.2.30 安装内源码）

- `build/cortico/src/core/loop.ts` 的 `EagerDispatch`：同一回复中的工具调用按流中闭合顺序串行执行（`this.chain.then(...)`）；只要模型把两个调用放在同一次回复，`softvoice_speak` 的 handler 先执行，解析后紧接着执行 `pet_say`。
- `build/cortico/src/worlds/desktop-pet` / `cortico-world-desktop-pet@0.2.30` 的 `stepDialog` 与 `estimateSeconds`：气泡寿命由桌宠按主语言文字长度/气泡速度/固定停留时间计算；没有任何可被其它 World 调用的「延长气泡」接口。
- 因此 0.4.13 的内部提示词「`pet_say` 的可朗读文字会自动合成并播放」与「若某次没有调用 `softvoice_speak` 仍会尽量朗读」会诱导模型只调用 `pet_say`；0.4.14 删除这两类表述，并统一为官方 #538 的半句顺序。
- `PCMPlayer` 原先在 `push()`/`start_playback()` 时触发 `on_start`（音频只是进入队列/开始播放），并未等输出设备回调真正写入第一帧。0.5.10 改为在 `_callback` 第一次 `written>0` 时置位事件，由独立线程回调 `on_start`（音频回调线程不执行扩展代码）。

## 3. 本机真实数据

环境：Windows 11 x64，Coopanion **0.2.30**（隔离数据目录 `CORTICO_COMPANION_DATA`），World **0.4.14** 开发包，引擎 **0.5.10** 代码，Vulkan 设备 `AMD Radeon(TM) Graphics`（核显），固定音色 `soft-child-design-2`。

### 3.1 真实音频合成（不经过 Electron）

直接调用 `playback.speak`（stream 模式，短句「我在这里陪你呀，慢慢来，不着急。」）：

```
STAGE {"args":["playing","流式连续播放"],"kw":{"id":"verify-start","synthesisMs":8088}}
DONE {"wallMs":11709,"firstDeviceCallbackMs":8088,"firstChunkMs":8088,"seconds":3.52}
```

`playing` 阶段时间与 `firstDeviceCallbackMs` 同为 8088 ms（旧实现是在音频入队时提前触发）。

### 3.2 完整 Coopanion 0.2.30 实例（真实桌宠窗口 + 真实音频设备）

本机 DeepSeek 余额不足（402），无法用真实大模型复测模型遵从度；因此用本地确定性 mock Responses 服务在同一次回复中返回两个工具调用（`softvoice_speak` → `pet_say`），验证 **Coopanion 真实主循环 + 真实 World + 真实引擎** 的执行顺序与时序（不证明模型主观遵从度）。

- 发送控制台消息后，`toolcalls.jsonl`：
  - `softvoice_speak` 完成于 `03:23:03.347`，`durMs 1668`，回执「正在说。」
  - 45 ms 后 `pet_say` 完成于 `03:23:03.392`，`durMs 41`，回执「已开始显示,这段约 3 秒。」
- 同句真实合成指标 `cache/last-stream-metrics.json`：
  - `engineVersion 0.5.10`、`seconds 2.16`、`firstChunkMs 1662`、`firstDeviceCallbackMs 1662`、`totalSynthesisMs 2386`、`realTimeFactor 1.105`、`smoothPlayback true`。
- 结论：`softvoice_speak` 在首块音频写入输出设备后约 6 ms 返回，紧随其后的 `pet_say` 在约 45 ms 后执行；起声与气泡显示起点基本对齐。未修改任何宿主文件、未替换宿主方法、未写入其它扩展配置。

### 3.3 不能声称的部分

- **结束对齐未实现**：官方 #925 明确拒绝该接口；扩展无法延迟 `pet_say` 气泡关闭。长句或译文语音超过默认停留时，需要用户在桌宠「习惯 → 气泡」调慢速度或设固定停留。WebUI 已加入该提示与「语言设置等下次前缀重建生效」的说明。
- 本机未能用真实 LLM 复测 prompt 遵从度（可用模型 API 余额不足）；已用确定性 mock 验证协议/工具顺序与声卡时序，并清理了旧提示词中自相矛盾的自动朗读表述。
- 未重新录制真人听感；音色、种子、采样参数、模型未改。

## 4. 更新链路（官方 #1449 两项）

- `world/src/deployment-manifest.js` 已从 0.5.3 改为 **0.5.9**（`1169783318` 字节，SHA256 `3ad8a1767717fe695c459a70d4934fccfd4efc103ecb2669359415e57183d03a`，GitHub v0.5.9 与魔搭同名文件）。0.5.3 的旧文件保留在魔搭不覆盖，使用旧清单的用户校验不受影响。
- `world/src/world.js` 删除 `requestPrefixReload`（不再读部署 `config.json`、不再 POST `/api/session/reload-prefix`）；语言/翻译设置保存后语音立即按新设置合成，模型语言说明等下次前缀重建；`world/test/languages.test.js` 改为断言不发出任何控制台请求。
- 新版本号：引擎 0.5.10 / World 0.4.14；发布后需用 `updates.py check/apply` 在真实运行时副本上验证 0.5.9 → 0.5.10 的代码热更新与完整包下载清单。
