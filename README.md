<p align="center"><img src="public/bitbit.png" width="96" height="96" alt="私屿网盘（Bitbit）"></p>

# 私屿网盘（Bitbit）

私屿是一款自托管网盘。把文件存放在自己的 NAS 或服务器上，在浏览器里编辑和分享文件，用 Linux 原生客户端同步目录。

[中文官网](https://ca-x.github.io/bitbit-web/) · [English](https://ca-x.github.io/bitbit-web/en/) · [版本与价格](https://ca-x.github.io/bitbit-web/#plans) · [部署与下载](https://ca-x.github.io/bitbit-web/#download) · [CA-X 软件目录](https://ca-x.github.io/)

![私屿网盘网页版：「我的文件」列表、上传按钮和远程挂载入口](public/images/files.webp)

## 分发与安装

**首个正式版尚未发布。** 请以[正式发行页](https://github.com/ca-x/bitbit-web/releases)和官网公布的版本为准。本站上线、界面截图和自动化测试通过都不代表软件已可下载。

- Linux amd64 离线包将包含服务端镜像、桌面客户端 `bitbit-client`、Compose、许可和运维手册。下载时先在空目录用同版 `SHA256SUMS` 校验归档，解包后再校验内部文件。不要把不同版本的镜像和客户端混用。
- 服务端内嵌 Web，默认使用 SQLite。启动后从服务器本机打开 `http://127.0.0.1:8080`，按向导设置管理员。首次启动也能通过环境变量指定账号、密码和数据库连接。跨设备登录请先配置 HTTPS。
- Linux 客户端目标为 Ubuntu 24.04 x86_64（GTK 4.14、glibc 2.39）。支持仅上传、仅下载和双向同步。按文件跳过未变更内容，出现两端冲突时保留副本，不传播删除。同步不能代替备份。

## 日常使用

| 限次分享 | 原生目录同步 |
| --- | --- |
| <img src="public/images/claim-coded.webp" width="360" alt="需要六位提取码的限次文本"> | <img src="public/images/sync.webp" width="360" alt="私屿 Linux 客户端完成双向同步，上传和下载各一个文件"> |

- 分享文件或短文本时，可用公开链接、链接加六位提取码，或指定成员。打开链接和输错码不扣次数。最后一次发放会移除文本的现行记录，不能收回截图、已保存的副本或备份。
- 标准版可用于非商业自托管。专业版增加配额、域名绑定、WebDAV、S3 和文档、图表、视频预览；旗舰版另提供 SMB 3、NFSv3 和个人远程挂载。协议端口需单独配置，NFS 仅适用于隔离的可信网络。
- 标准版保留基础搜索，可按文件名和路径查找文件。高级文件索引是专业版和旗舰版的独立可选功能，仅加速本地文件名与路径搜索。是否包含此功能，以实际授权为准。
- 仅当旗舰版获得相应授权，且管理员手动创建组织后，成员才能向组织或部门授予文件的只读或可编辑权限。
- 官网直接读取樱桃商店在售规格、价格与续费金额，不代为下单。管理员可在网盘的「设置 → 版本与授权」中查看可购选项或导入授权。暂未上架和网络暂不可用均不代表免费。

[私屿网盘软件许可](public/license.txt)适用于随附这些条款的软件。原 AGPLv3 授权和第三方许可不变。本站字体 [Manrope](public/manrope-license.txt) 采用 SIL OFL 1.1。
