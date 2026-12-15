# 更新和回滚

更新前先 [备份业务数据](BACKUP_AND_RESTORE.md)，记录两个镜像的 ID。以下命令适用于默认 Compose 项目和 `latest` 标签，先用 `docker compose images` 核对实际名称。保留当前项目及两个旧镜像标签。以下从项目根目录执行：

```text
docker compose images
docker image tag paper-reader-backend:latest paper-reader-backend:before-update
docker image tag paper-reader-frontend:latest paper-reader-frontend:before-update
docker compose config --quiet
docker compose build
docker compose up -d --wait
docker compose ps
```

更新后打开论文库，下载一份已有译文，并检查单词本和复习。如果无法启动，使用原版本的 Compose 文件，并恢复本地镜像标签：

```text
docker image tag paper-reader-backend:before-update paper-reader-backend:latest
docker image tag paper-reader-frontend:before-update paper-reader-frontend:latest
docker compose up -d --no-build --force-recreate --wait
```

跨数据库结构版本升级时，使用对应版本的备份与恢复步骤。应用启动时会检查数据表并执行必要的结构更新。仅回退镜像不会还原数据库，切换版本时请先核对数据兼容性。安装依赖时保留 `uv.lock` 和 `frontend/package-lock.json`。
