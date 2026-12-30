# IPTV-API（个人定制版）

这是一个基于 [Guovin/iptv-api](https://github.com/Guovin/iptv-api) 的公开 fork，遵循 **GNU AGPL-3.0** 许可证。本仓库放 IPTV-API 服务端、管理面板、H68K/iStoreOS 单容器部署模板和构建时补丁；**不包含**电视端播放器代码，也**不包含**闭源的央视频网关运行时脚本。

## 本仓库的定制

- **面板与 M3U 同端口**：在 21029 端口上同时提供管理面板和播放接口，由 `panel-overlay/nginx.conf.template` 分流。
- **单容器运行**：`IPTV-API` 一个容器内同时运行管理面板（gunicorn/nginx）、更新进程 `main.py` 和央视频网关子进程，不再需要独立的 `IPTV-API-CCTV` 容器。
- **央视频网关面板**：管理面板新增「央视频」标签页，提供网关健康状态、64 路频道状态与搜索筛选、单频道首分片实测、地址复制、最近事件和原始诊断；后端接口为 `/api/ysp/overview`、`/api/ysp/diag`、`/api/ysp/check`。
- **Cron 定时更新**：`update_mode = cron`，`update_cron` 使用标准 5 段 Cron 表达式（分 时 日 月 周），例如 `0 6,18 * * *` 表示每天 06:00、18:00 各更新一次。面板选择 `cron` 后只显示 Cron 输入框。
- **中文管理面板**：包含概览、配置、源与模板、央视频、日志、设置六个标签页，支持登录密码、配置校验与快照。
- **H68K 资源限制模板**：`docker-compose.h68k.yml` 限制 1.5 核 CPU、1GB 内存，日志不落盘，输出与临时目录走内存盘。
- **可复现补丁**：本地定制通过 `patches/cron_patch.json` 在构建镜像时应用（见 `patches/README.md`），不污染上游源文件，方便以后合并上游更新。

> 频道源筛选、6 个分类、央视频优先线路等属于运行时配置，保存在部署机器的 `config/` 目录；仓库里的 `config/` 是早期示例快照，不含任何面板密码。

## H68K 单容器部署

仓库不保存面板密码，部署时通过环境变量 `PANEL_PASSWORD` 注入：

```bash
export PANEL_PASSWORD='改成你的面板密码'
docker compose -f docker-compose.h68k.yml up -d --build
```

默认挂载配置目录 `/mnt/mmcblk1p4/Configs/IPTV-API/config` 和央视频数据目录 `/mnt/mmcblk1p4/Configs/IPTV-API/ysp-live/data`，容器名 `IPTV-API`：

- 管理面板：`http://192.168.2.1:21029/`（登录后可见「央视频」标签页）
- M3U 播放接口：`http://192.168.2.1:21029/m3u`
- EPG：`http://192.168.2.1:21029/epg/epg.gz`
- 央视频网关（同容器第二端口）：`http://192.168.2.1:8768/all.m3u`、`/health`、`/diag`

### 央视频网关脚本说明

央视频网关的闭源运行时脚本 `ysp-live.py`、`ysp-engine.js` 不在本仓库分发。`Dockerfile.panel` 可构建主服务与面板；如需构建带央视频网关的单容器镜像，请按 `docker-compose.h68k.yml` 顶部说明把两个脚本放到构建上下文并注入 `/opt/ysp/`，同时确认 compose 中 `YSP_ENABLED=1`。没有脚本时面板会记录「未找到央视频网关脚本，已跳过启动」，其余功能仍可正常运行。

## 面板定时更新

在面板「配置 → 定时模式」选择 `cron`，填写 5 段 Cron 表达式即可。当前部署使用：

```cron
0 6,18 * * *
```

## 目录结构

- `panel/`：面板后端、进程管理、央视频状态接口与前端静态文件。
- `patches/`：构建时应用到上游源码的补丁清单与应用脚本。
- `panel-overlay/`：面板与 M3U 共端口的 nginx 配置模板。
- `docker-compose.h68k.yml`：H68K 单容器部署模板（环境变量注入密码）。
- `docs/`：接口说明、部署说明与文档索引。

## 相关文档

- [IPTV 直播源与央视频 M3U 接口说明](./docs/IPTV直播源与央视频M3U接口说明.md)
- [文档中心](./docs/README.md)
- [构建时补丁说明](./patches/README.md)
- [更新记录](./CHANGELOG.md)

## 许可证与第三方边界

- 许可证：[GNU AGPL-3.0](./LICENSE)。本仓库对上游的修改已在相关文件/补丁说明中注明；若把修改后的程序作为网络服务运行，请按 AGPL-3.0 向使用者提供对应源码。
- 央视频网关为第三方闭源程序，不在本仓库中分发；本仓库只包含其进程管理、状态 API 和面板展示代码。
- 本项目不提供任何受版权保护的直播源；请自行确认所使用数据源与播放行为的合法合规性。
