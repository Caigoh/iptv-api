# panel-overlay

这里只保留 H68K 部署需要的 nginx 分流模板 `nginx.conf.template`：同一个 `21029` 端口上，面板路径（`/`、`/api/`、`/static/`、`/favicon.ico`）转发到面板服务 `127.0.0.1:8081`，其余路径（`/m3u`、`/epg/` 等）转发到 IPTV-API `127.0.0.1:5180`。

以前通过挂载覆盖的 `main.py`、`utils/config.py`、`panel/*` 等定制，现已收进 `patches/cron_patch.json`，由 `Dockerfile.panel` 在构建镜像时自动应用，不再需要在 compose 里逐个挂载。
