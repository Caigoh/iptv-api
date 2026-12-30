# IPTV-API（个人定制版）

这是一个基于 [Guovin/iptv-api](https://github.com/Guovin/iptv-api) 的公开 fork，遵循 **GNU AGPL-3.0** 许可证。本仓库只放 IPTV-API 服务端、管理面板、H68K/iStoreOS 部署模板和构建时补丁；**不包含**电视端播放器代码，也**不包含**闭源的央视频网关脚本。

## 本仓库的定制

- **面板与 M3U 同端口**：在 21029 端口上同时提供管理面板和播放接口，由 `panel-overlay/nginx.conf.template` 分流。
- **Cron 定时更新**：`update_mode = cron`，`update_cron` 使用标准 5 段 Cron 表达式（分 时 日 月 周），例如 `0 6,18 * * *` 表示每天 06:00、18:00 各更新一次。面板选择 `cron` 后只显示 Cron 输入框。
- **中文管理面板**：面板包含概览、配置、源与模板、日志、设置五个页面，支持登录密码、配置校验与快照。
- **H68K 资源限制模板**：`docker-compose.h68k.yml` 限制 1 核 CPU、768MB 内存，日志不落盘，输出与临时目录走内存盘。
- **可复现构建**：本地定制通过 `patches/cron_patch.json` 在构建镜像时应用（见 `patches/README.md`），不污染上游源文件，方便以后合并上游更新。

> 频道源筛选、6 个分类、央视频优先线路等属于运行时配置，保存在部署机器的 `config/` 目录；仓库里的 `config/` 是早期示例快照，不含任何面板密码。

## H68K 部署

仓库不保存面板密码，部署时通过环境变量 `PANEL_PASSWORD` 注入：

```bash
export PANEL_PASSWORD='改成你的面板密码'
docker compose -f docker-compose.h68k.yml up -d --build
```

默认挂载配置目录 `/mnt/mmcblk1p4/Configs/IPTV-API/config`，容器名 `IPTV-API`：

- 管理面板：`http://192.168.2.1:21029/`
- M3U 播放接口：`http://192.168.2.1:21029/m3u`
- EPG：`http://192.168.2.1:21029/epg/epg.gz`

## 面板定时更新

在面板「配置 → 定时模式」选择 `cron`，填写 5 段 Cron 表达式即可。当前部署使用：

```cron
0 6,18 * * *
```

其他部署方式请求见上游文档，或参考 `docs/IPTV直播源与央视频M3U接口说明.md`。

## 相关文档

- [IPTV 直播源与央视频 M3U 接口说明](./docs/IPTV直播源与央视频M3U接口说明.md)
- [文档中心](./docs/README.md)
- [构建时补丁说明](./patches/README.md)
- [更新记录](./CHANGELOG.md)

## 许可证与第三方边界

- 许可证：[GNU AGPL-3.0](./LICENSE)。本仓库对上游的修改已在相关文件/补丁说明中注明；若把修改后的程序作为网络服务运行，请按 AGPL-3.0 向使用者提供对应源码。
- 央视频网关为独立运行的第三方闭源程序，不在本仓库中分发，仅通过局域网 HTTP 接口为 IPTV-API 提供直播线路。
- 本项目不提供任何受版权保护的直播源；请自行确认所使用数据源与播放行为的合法合规性。
