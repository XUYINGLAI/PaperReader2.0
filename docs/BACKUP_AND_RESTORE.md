# 备份和恢复

业务目录包括 `database`、`uploads`、`outputs`、`config`。备份同时保存这四项，SQLite 的论文路径相对于数据目录。先等正在运行的翻译结束，再停止对应服务。环境配置和凭据由本人在新机器重新配置。

## Windows 原生实例

以下示例假设使用默认的 `data`。如已修改 `PAPER_READER_DATA_DIR`，请以实际路径为准。先在后端终端按 Ctrl+C。以下示例从项目根目录运行：

```powershell
$stamp = Get-Date -Format yyyyMMdd-HHmmss
tar.exe -czf "../paper-reader-data-$stamp.tgz" -C data database uploads outputs config
tar.exe -tzf "../paper-reader-data-$stamp.tgz" | Select-Object -First 12
```

恢复时优先解压至新的目录，保留原备份和原数据。把示例中的文件名替换成实际备份：

```powershell
New-Item -ItemType Directory data-restored
tar.exe -xzf ../paper-reader-data-20261211-120000.tgz -C data-restored
$env:PAPER_READER_DATA_DIR='data-restored'
uv run --no-sync uvicorn --app-dir backend paper_reader.main:app --host 127.0.0.1 --port 8018 --workers 1
```

## Docker 命名卷

备份含账号记录和论文，需单独妥善保存。先确认示例备份文件名和临时容器名未被占用，避免覆盖其他备份。使用本地镜像中的 tar，通过 `docker cp` 传出文件，兼容 PowerShell 二进制处理。以下命令跨 Windows PowerShell 与 Ubuntu Bash 可用：

```text
docker compose stop frontend backend
docker compose run --name paper-reader-backup --no-deps backend tar -czf /tmp/paper-reader-data.tgz -C /data database uploads outputs config
docker cp paper-reader-backup:/tmp/paper-reader-data.tgz ./paper-reader-data.tgz
docker rm paper-reader-backup
docker compose up -d --wait
```

恢复到新的 Compose 项目，其数据卷与原实例分开。先确保恢复项目具备匹配版本的镜像（可使用 `docker compose -p paper-reader-restored build` 在本机构建）。源文件为当前目录的 `paper-reader-data.tgz`。只有该名称的新项目没有数据时执行：

```text
docker compose -p paper-reader-restored run -d --name paper-reader-restore --no-deps backend sleep 600
docker cp ./paper-reader-data.tgz paper-reader-restore:/tmp/paper-reader-data.tgz
docker exec paper-reader-restore tar -tzf /tmp/paper-reader-data.tgz
docker exec paper-reader-restore tar -xzf /tmp/paper-reader-data.tgz -C /data
docker rm -f paper-reader-restore
docker compose stop frontend backend
docker compose -p paper-reader-restored up -d --wait
```

验收还原后的论文、译文文件和单词复习记录。恢复环境与原实例默认使用同一端口。切回时先执行 `docker compose -p paper-reader-restored stop` 停止恢复环境，再执行 `docker compose up -d --wait` 启动原实例。
