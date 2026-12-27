#!/bin/sh
set -e

APP_WORKDIR="${APP_WORKDIR:-/iptv-api}"

# 与上游 entrypoint 一致：把镜像内默认配置复制到挂载目录里缺失的文件
for file in /iptv-api-config/*; do
  [ -e "$file" ] || continue
  filename=$(basename "$file")
  target_file="$APP_WORKDIR/config/$filename"
  if [ ! -e "$target_file" ]; then
    cp -r "$file" "$target_file"
  fi
done

export PYTHONUNBUFFERED=1
export PYTHONIOENCODING=utf-8
export IPTV_API_PLAIN_OUTPUT=1
export IPTV_API_SKIP_VERSION_CHECK=1

exec python -u "$APP_WORKDIR/panel/manager.py"
