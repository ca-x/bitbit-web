<p align="center"><img src="public/bitbit.png" width="96" height="96" alt="私屿网盘（Bitbit）"></p>

# 私屿网盘（Bitbit）

私屿是一款自托管网盘。把文件存放在自己的 NAS 或服务器上，在浏览器里编辑和分享文件，用 Windows、macOS 或 Linux 原生客户端同步目录。

[中文官网](https://ca-x.github.io/bitbit-web/) · [English](https://ca-x.github.io/bitbit-web/en/) · [版本与价格](https://ca-x.github.io/bitbit-web/#plans) · [部署与下载](https://ca-x.github.io/bitbit-web/#download) · [CA-X 软件目录](https://ca-x.github.io/)

![私屿网盘网页版：「我的文件」列表、上传按钮和远程挂载入口](public/images/files.webp)

## 分发与安装

**[下载桌面客户端](https://ca-x.github.io/bitbit-web/#download)** · 已有网盘账号，想同步电脑上的目录？按操作系统选择安装包。Intel / AMD 选 x64，Apple 芯片及其他 64 位 ARM 处理器选 ARM64。对照同一行 `SHA256SUMS` 中对应文件的 SHA-256 校验后再解压。

| 系统 | 启动方式 |
| --- | --- |
| Windows | 将 ZIP 解压到固定目录，运行 `bitbit-client.exe`。 |
| macOS 13+ | 解压 ZIP，将 `Bitbit.app` 拖入「应用程序」。 |
| Linux | 解压 tar.gz，运行 `./bitbit-client`。需要 GTK ≥ 4.14、glibc ≥ 2.39 和桌面环境，如 Ubuntu 24.04。 |

Windows 和 macOS 包没有发布者签名或 Apple 公证，系统可能阻止打开。输入网盘 HTTPS 地址（不加 `/api`）并登录，可仅上传、仅下载或双向同步。未变更的文件不重复传输，两端冲突保留副本，不传播删除。同步不能代替备份。

**[部署服务端](https://ca-x.github.io/bitbit-web/#server)** · Linux amd64 离线包 `bitbit-<版本>-linux-amd64.tar.gz` 内含服务端镜像、同版 Linux 客户端、Compose、许可和运维手册。在空目录用同版 `SHA256SUMS` 校验归档，解包后再校验内部文件。GitHub 自动生成的 Source code 仅包含官网和发行工具。服务端内嵌 Web，默认使用 SQLite。启动后从服务器本机打开 `http://127.0.0.1:8080`，按向导设置管理员。首次启动也能通过环境变量指定账号、密码和数据库连接。跨设备登录请先配置 HTTPS。

## 日常使用

| 限次分享 | 原生目录同步 |
| --- | --- |
| <img src="public/images/claim-coded.webp" width="360" alt="需要六位提取码的限次文本"> | <img src="public/images/sync.webp" width="360" alt="私屿 Linux 客户端完成双向同步，上传和下载各一个文件"> |

- 分享文件或短文本时，可用公开链接、链接加六位提取码，或指定成员。打开链接和输错码不扣次数。最后一次发放会移除文本的现行记录，不能收回截图、已保存的副本或备份。
- 标准版可用于非商业自托管，支持 heiyu.space 下的子域名。专业版可按套餐提供配额、域名绑定、WebDAV 和 S3；旗舰版还可按套餐提供 SMB 3、NFSv3 和个人远程挂载。协议端口需单独配置，NFS 仅适用于隔离的可信网络。
- 个人挂载默认仅本人可见，专业版可选、旗舰版默认支持。另有旗舰版组织挂载（需同时获授 1003、3002、3004），可分别指定读者和连接管理员。
- 专业版和旗舰版如含格式插件（3001），可预览文档、图表和视频。AnyDoc 文档转 Markdown 也属于这项授权，在浏览器本地完成转换，不向第三方上传文档。
- 标准版保留基础搜索，可按文件名和路径查找文件。高级文件索引是专业版和旗舰版的独立可选功能，仅加速本地文件名与路径搜索。是否包含此功能，以实际授权为准。
- 仅当旗舰版获得组织与部门共享（1003）授权，且管理员手动创建组织后，成员才能向组织或部门授予文件的只读或可编辑权限。未加入组织的用户看不到组织分享选项，但管理员仍可管理组织。组织和部门的授权可以重叠，移出部门不影响独立授予的权限。
- 官网按樱桃商店的在售套餐展示新购和续费报价，不代为下单。同版本、同期限的套餐可包含不同功能，新购以具体套餐为准；续期只延长原授权，不增加功能。管理员可在网盘的「关于」中查看可购选项或导入授权。付费授权须绑定具体主机名或 IPv4 地址，不支持通配符。暂未上架和网络暂不可用均不代表免费。

## 旗舰版可选功能

标准版和专业版均不含这两项功能。请在购买前核对具体套餐中列明的功能。两项功能须在授权中逐项列明，互不依赖，也无需创建或加入组织。旧授权不会自动获得新功能，续期也不增加功能。

- **文件历史版本（1004）**：仅适用于本地普通文件。只有文件所有者可以下载或恢复旧版本。文件历史不是回收站，删除文件会一并删除历史版本。
- **多人实时协作（1005）**：仅限 Web 文本编辑器。站点获授 1005 后，有文件编辑权限的普通成员即可同时修改同一份文本，无需管理员身份。直接授予个人编辑权限不需要 1003；通过组织或部门授予编辑权限才需要 1003。1003 和 1005 不会相互附送。

## 软件许可

[私屿网盘软件许可](public/license.txt)适用于随附这些条款的软件。原 AGPLv3 授权和第三方许可不变。另见[第三方组件与源码获取](THIRD_PARTY.md)。本站字体 [Manrope](public/manrope-license.txt) 采用 SIL OFL 1.1。

## 国内镜像发布

- 稳定版以 `ghcr.io/ca-x/bitbit:X.Y.Z` 为准。发布完成后将同一摘要的完整镜像（linux/amd64）同步至 `docker.cnb.cool/dot-me/ca-x/bitbit:X.Y.Z`，不修改 `latest`。同版摘要冲突或权限错误直接停止。
- 在 GitHub 组织允许本仓库读取 Actions secret `CNB_TOKEN`，仅授予指定 CNB 仓库镜像读写权限，并允许公开匿名拉取。同步不依赖私有源码凭据。上传后先匿名核对摘要、架构并实际拉取，再刷新 Pages；官网构建还会重新核对，不通过则隐藏国内地址。
- 失败时无需重发二进制，在 main 上重新运行 `gh workflow run cnb.yml -R ca-x/bitbit-web --ref main -f version=0.1.3`（替换为已发布的目标版本）。本地匿名检查：`bash .github/ci/cnb.sh verify 0.1.3`。仅在 Linux amd64 使用已固定校验值的 regctl。
