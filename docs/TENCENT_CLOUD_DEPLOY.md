# 腾讯云 Ubuntu 24.04 迁移准备

此文仅供手动部署参考。[低内存测试](PERFORMANCE.md) 在本地 Docker 中完成，尚未在目标服务器上验证当前源码。先核对 Ubuntu 版本、CPU 架构和 Docker 环境。服务器的默认访问方式为绑定回环地址，通过 SSH 隧道使用。

## 1. 在后续目标机安装 Docker

在目标机 Ubuntu 执行 Docker 官方仓库安装命令：

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
. /etc/os-release
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: ${UBUNTU_CODENAME:-$VERSION_CODENAME}
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo docker compose version
```

依据 [Docker Engine Ubuntu 安装文档](https://docs.docker.com/engine/install/ubuntu/) 核对发行版和软件源。

## 2. 迁移项目和启动

从已核对的 Git 提交生成私有迁移包。请先按 [仓库维护](REPOSITORY.md) 确认引擎源码已入库，且提交中没有密钥、论文或数据库。以下命令只包含已提交的版本，忽略尚未提交的改动：

```powershell
git archive --format=tar.gz --output=../paper-reader-2.0.tgz HEAD
```

项目包只在自己的设备之间传输。通过腾讯云控制台将管理端口限制到本人来源地址。将 `USER@SERVER` 换成你的 SSH 用户和服务器 IP：

```powershell
scp ../paper-reader-2.0.tgz USER@SERVER:~/
```

未来登录服务器后执行：

```bash
mkdir -p ~/paper-reader
tar -xzf ~/paper-reader-2.0.tgz -C ~/paper-reader
cd ~/paper-reader
cp -n .env.example .env
chmod 600 .env
nano .env
sudo docker compose config --quiet
sudo docker compose build
sudo docker compose up -d --wait
sudo docker compose ps
curl -f http://127.0.0.1:8088/api/health
```

在上述编辑步骤中设置 `PAPER_READER_REGISTRATION_CODE` 和按需使用的 `DEEPSEEK_API_KEY`，资源紧张时启用 `PAPER_READER_LOW_MEMORY=1`，保留 `PAPER_READER_BIND=127.0.0.1`。如需迁移 Windows 中的论文或单词，按 [备份恢复](BACKUP_AND_RESTORE.md) 导入业务卷后启动。

## 3. 从 Windows 访问

```powershell
ssh -N -L 18088:127.0.0.1:8088 USER@SERVER
```

打开 [本地隧道](http://127.0.0.1:18088/)。此方式通过 SSH 加密，无需购买域名或放行应用端口。以后若改为公网访问，使用支持 TLS 的入口并为 HTTPS 设置 `PAPER_READER_SECURE_LOGIN_COOKIE=1`，按 [腾讯云轻量服务器防火墙文档](https://cloud.tencent.com/document/product/1207/44577) 限制入站来源。应用后端 8018 在容器网络内。

## 4. 查看资源使用情况

```bash
free -m
sudo docker stats
sudo docker compose logs --tail=100 backend
```

`free -m` 查看主机内存，`docker stats` 查看容器实时占用，最后一条命令查看最近的后端日志。网页按整篇处理，首次验证可选择一份允许发送给模型服务的短论文，并留意 API 费用。主机还需要为操作系统和其他服务保留内存。如需启用 4 GB 主机的资源限额，请参考 [Docker 指南](DOCKER_SETUP.md)，构建和启动时同时指定基础文件和覆盖文件。
