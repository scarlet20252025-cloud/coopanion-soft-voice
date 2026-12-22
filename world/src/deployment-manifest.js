// Pinned, verified bootstrap resources. Mirrors must serve identical bytes.
// The World package is published separately from the full installer, so this
// manifest can only point at an already frozen release (v0.5.9, World 0.4.13).
export const BUNDLE = {
  "file": "coopanion-local-voice-0.5.9-windows-x64.zip",
  "bytes": 1169783318,
  "sha256": "3ad8a1767717fe695c459a70d4934fccfd4efc103ecb2669359415e57183d03a",
  "author": "Asryto",
  "version": "0.5.9",
  "worldVersion": "0.4.13",
  "url": "https://github.com/scarlet20252025-cloud/coopanion-soft-voice/releases/download/v0.5.9/coopanion-local-voice-0.5.9-windows-x64.zip",
  "sources": [
    {
      "id": "domestic",
      "label": "魔搭国内镜像",
      "url": "https://modelscope.cn/models/Asryto/QingHe-Qwen3-TTS/resolve/master/coopanion-local-voice-0.5.9-windows-x64.zip"
    },
    {
      "id": "github",
      "label": "GitHub 官方发布",
      "url": "https://github.com/scarlet20252025-cloud/coopanion-soft-voice/releases/download/v0.5.9/coopanion-local-voice-0.5.9-windows-x64.zip"
    }
  ]
};
