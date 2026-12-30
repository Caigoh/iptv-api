# 构建时补丁说明

`cron_patch.json` 保存 IPTV-API 面板定制的最小改动（共 22 条操作），`apply_patches.py` 在 `Dockerfile.panel` 构建镜像时把它们应用到上游源码上。这样仓库中的上游文件可以保持干净，后续合并 `Guovin/iptv-api` 更新时冲突更少。

包含的改动（修改自 IPTV-API，GNU AGPL-3.0）：

- `utils/cron_schedule.py`：5 段 Cron 表达式解析与下次时间计算（独立新增文件）。
- `main.py`：定时任务新增 `update_mode = cron` 分支，按 Cron 表达式等待并触发更新。
- `utils/config.py`：新增 `update_cron` 配置项及校验。
- `panel/config_meta.py`：面板识别 `cron` 模式并在缺省配置里补 `update_cron`。
- `panel/static/app.js`：选择 `cron` 模式时只显示 Cron 输入框；新增「央视频」进程名与标签页切换；概览进程列表只渲染当前存在的进程。
- `panel/static/index.html`：面板与 M3U 共用 21029 端口说明；新增「央视频」标签页、`ysp.css` 与 `ysp.js`。
- `panel/ysp.py`：新增央视频网关只读状态接口（`/api/ysp/overview`、`/api/ysp/diag`、`/api/ysp/check`），由 `panel/web.py` 在登录鉴权后注册。
- `panel/procs.py`：`YSP_ENABLED=1` 且脚本存在时，以 `nobody`（65534）启动并守护央视频网关子进程，与主服务、nginx、面板同容器运行；支持通过 `YSP_ZAP_DEBOUNCE` 传入 `--zap-debounce`（默认 0，首播直接走高码率协议引擎，避免空闲后首次起播的 10 秒换台防抖导致电视超时）。
- `panel/static/ysp.js`、`panel/static/ysp.css`：「央视频」标签页前端，支持状态总览、频道搜索与筛选、单频道实测、复制地址、最近事件与原始诊断。

> 央视频网关的闭源运行时脚本（`ysp-live.py`、`ysp-engine.js`）不提交到本仓库；`Dockerfile.panel` 不会打包它们，部署单容器时需按 `docker-compose.h68k.yml` 顶部说明把文件注入 `/opt/ysp/`。
