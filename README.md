# Keyboard GIF Maker

Codex 在本地制作键盘屏幕视频和循环 GIF。四款键盘的新制人物 GIF 默认用本地引擎制作 Spine 式分层骨骼动画，用户可以指定其他动作、构图和时长。生成、重试、转码都在本地完成，无需外部视频生成服务。

| 键盘 | 技能 | 宽×高 | 最大帧数 | 每帧时长 |
|---|---|---|---|---|
| EPOMAKER RT100 Pro | [generating-rt100pro-gifs](skills/generating-rt100pro-gifs/SKILL.md) | 240×240 | 55 | 100 ms |
| EPOMAKER RT85 | [generating-rt85-gifs](skills/generating-rt85-gifs/SKILL.md) | 320×172 横屏 | 51 | 100–120 ms |
| Qwertykeys QK100 Mk2 | [generating-qk100-gifs](skills/generating-qk100-gifs/SKILL.md) | 135×240 竖屏 | 128 | 100 ms |
| Qwertykeys QK65 Mk3 | [generating-qk65-gifs](skills/generating-qk65-gifs/SKILL.md) | 172×320 竖屏 | 128 | 100 ms |

## 使用

[安装对应的技能](skills/README.md) 后，向 Codex 提供参考图片或视频，说明键盘型号。例如「用这张图做 QK65 Mk3 的 6 秒待机 GIF，保留弓和飘带」。

- 从图片新制动画时，先[适配参考图](skills/shared/local-animation.md#参考图适配)。比例不符时裁剪多余背景，裁剪会损失主体或动作空间时扩展画布并重绘。按屏幕原生尺寸检查满屏效果后再拆层和绑定。
- 新制视频默认联合使用 `create-avatar` 与 `imgtoavatar`，共用本机 Mesh Avatar Studio。技能缺失、不适合素材或效果不足时，Codex 会自行编程补充或替代。
- 已有循环视频可直接转码。默认在 `output/rt100pro/`、`output/rt85/`、`output/qk100/` 或 `output/qk65/` 下交付，新制角色动画保留 MP4、GIF 和分层骨骼工程 ZIP，直转只输出 GIF。
- 编码后按机型检查尺寸、帧数、播放时长、无限循环和接缝，在目标尺寸逐人复查头颈、躯干、手臂、腰髋和腿脚的自然联动与支撑点稳定性。超出硬件时长范围时说明实际播放时长。

`tools/` 包含打包脚本和早期 RT100 Pro 辅助工具，`docs/` 保留历史设计笔记。

## 动作控制

空手待机也使用独立图层、父子骨骼、网格蒙皮和弹簧阻尼。持物或扶靠时锁定接触点。同图可从工程副本调参重渲染，换图可复用《红月女王》的动作节奏，按新图重新拆层和绑定。详见 [分层与渲染指南](skills/shared/skeletal-motion.md)。
