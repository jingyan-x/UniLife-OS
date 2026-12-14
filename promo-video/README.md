# UniLife-OS 发布短片

Remotion 动画工程独立安装，截图直接读取 `../docs/assets/`。缺失截图时，分镜会显示由 React 和 CSS 绘制的替代界面。视频为 1920 × 1080、30 fps、76 秒，共 2280 帧。字幕内嵌，加入了低音量纯音乐和随画面触发的短音效。

```sh
cd promo-video
npm ci
npm run dev
```

编辑 [中英字幕](src/subtitles.ts)，或在 [分镜](src/scenes/) 中调整动画。保存后可在 Remotion Studio 预览，从同一目录渲染并导出 README 动图。

```sh
npm run typecheck
npm run render
npm run gif
```

- MP4 在 `out/unilife-os-promo.mp4`，渲染文件与预览均由本目录的 `.gitignore` 忽略。
- GIF 在 `../docs/assets/demo.gif`，是第 15–25 秒的 Chat 联动选段，宽 960 像素，限制 5 MB。
- [时间线](src/timeline.json) 同时供分镜、音效与 GIF 导出读取。前半段结合工作台截图演示操作，后半段用动画展示负载推演、填表、提交检查、组会回填和赶路估算。奶茶记账与查余额沿用答辩页的示例，随后展示训练记录、待办与旅行清单。
- 片中的教务记录和通知均为演示样本。教务登录由本人在系统浏览器完成，导入记录本机保存。使用外部模型时，所选模型服务仍会收到完成对话所需的上下文。

## 音乐与音效

《Between Classes》是为这段演示编写的纯音乐，采用切分电钢琴、拨弦和轻鼓点。旋律、和弦和鼓点在 `scripts/score.mjs` 中合成，点击、打字和确认音由 `scripts/mix-audio.mjs` 按分镜定位。Studio 和渲染共用 `assets/promo-soundtrack.m4a`。

```sh
npm run mix-audio
npm run render
```

技术参考 [Remotion 的 Tailwind CSS 集成](https://www.remotion.dev/docs/tailwind) · [spring 动画](https://www.remotion.dev/docs/spring)。
