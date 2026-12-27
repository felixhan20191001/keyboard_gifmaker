# Codex 键盘 GIF 技能

| 机型 | 独立安装包 |
|---|---|
| RT100 Pro · 240×240 | [generating-rt100pro-gifs.zip](packages/generating-rt100pro-gifs.zip) |
| RT85 · 320×172 | [generating-rt85-gifs.zip](packages/generating-rt85-gifs.zip) |
| QK100 Mk2 · 135×240 | [generating-qk100-gifs.zip](packages/generating-qk100-gifs.zip) |
| QK65 Mk3 · 172×320 | [generating-qk65-gifs.zip](packages/generating-qk65-gifs.zip) |

解压所需安装包至 `~/.codex/skills/`，确认 `~/.codex/skills/<技能名>/SKILL.md` 可读。也可将项目内的整个机型目录软链接到该位置，保留项目中的 `shared/`。直接复制目录时需展开软链接。

新制人物 GIF 默认用本地引擎制作 Spine 式分层骨骼动画，按姿势设计并逐部位验收[全身动作](shared/skeletal-motion.md#全身动作)，保留可复用的本地工程。安装包内含 [本地动画指南](shared/local-animation.md)、逐帧渲染器、GIF 编码器和机型验证器。视频生成优先配合本地 `create-avatar`、`imgtoavatar` 与 Mesh Avatar Studio 的 Node 环境使用，这些独立依赖未打入 ZIP。无法使用时由 Codex 自主编程完成。已有循环视频直转只需 FFmpeg、FFprobe、Python 3 和 Pillow。

从项目根目录运行 `python3 tools/package_keyboard_skills.py` 可更新四份 ZIP，脚本将共用文件展开成普通文件，不会修改本机技能安装目录。

## 骨骼动画

每个安装包都包含 [动作控制与场景格式](shared/skeletal-motion.md)、`render_motion.py`、`skeleton.py` 和可运行的 `motion_example.py`。分层渲染需安装 NumPy 与 OpenCV。安装包已展开共享文件，可独立使用。既有循环视频直转的依赖保持不变。

在项目根目录运行 `python3 tests/test_keyboard_motion.py` 可验证控制方式选择、握持约束、局部权重、循环曲线和物理链。同一张图可复用工程副本，换图可用 `skeleton.idle_profile(seconds)` 复用节奏，按新图重建分层和绑定。
