# 更新记录

## 2026-12-30

- 定时更新简化为 Cron：面板 `update_mode = cron`，支持 5 段 Cron 表达式；当前使用 `0 6,18 * * *`。
- 面板与 M3U 统一使用 21029 端口，容器名统一为 `IPTV-API`。
- H68K 部署改为在 `Dockerfile.panel` 构建时应用 `patches/cron_patch.json`，不再通过 compose 逐个挂载源码文件。
- 仓库清理：重写项目说明，移除捐赠/赞助入口与上游推广徽章，移除默认密码写死逻辑，面板密码只通过 `PANEL_PASSWORD` 环境变量注入。

## 上游版本

上游功能与历史变更请查看 [Guovin/iptv-api](https://github.com/Guovin/iptv-api) 仓库。
