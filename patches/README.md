# 构建时补丁说明

`cron_patch.json` 保存 IPTV-API 面板与 Cron 定时更新的最小改动，`apply_patches.py` 在 `Dockerfile.panel` 构建镜像时把它们应用到上游源码上。这样仓库中的上游文件可以保持干净，后续合并 `Guovin/iptv-api` 更新时冲突更少。

包含的改动（修改自 IPTV-API，GNU AGPL-3.0）：

- `utils/cron_schedule.py`：5 段 Cron 表达式解析与下次时间计算（独立新增文件）。
- `main.py`：定时任务新增 `update_mode = cron` 分支，按 Cron 表达式等待并触发更新。
- `utils/config.py`：新增 `update_cron` 配置项及校验。
- `panel/config_meta.py`：面板识别 `cron` 模式并在缺省配置里补 `update_cron`。
- `panel/static/app.js`：选择 `cron` 模式时只显示 Cron 输入框，隐藏间隔/时间点字段。
- `panel/static/index.html`：底部说明改为面板与 M3U 共用 21029 端口。
