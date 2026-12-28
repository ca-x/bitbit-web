# 私屿网盘 0.1.0 / 0.1.1 / 0.1.2 · 第三方组件与源码获取

第三方组件保留各自的版权、许可及免责声明。私屿网盘的软件许可不限制第三方许可授予的权利。以下链接指向上游项目，不是网盘服务端或客户端的源码。GitHub 自动生成的 **Source code** 仅包含本网站及发行工具。

## 查看随包声明

在[正式发行记录](https://github.com/ca-x/bitbit-web/releases)下载对应版本的离线包与校验文件，按发行页说明核验并解压。`notices/Web.txt`、`notices/Rust.txt`、`notices/System.txt` 分别列出 Web、Rust 和系统组件的声明；另见 `LICENSE-VouchKit`。这些文件也位于服务器镜像根目录的对应位置。`notices/WEB.md` 和 `notices/RUST.md` 说明清单的范围和复核限制。

独立桌面客户端请查阅同包内的 `LICENSE` 和 `notices/Desktop.txt`。声明保守覆盖 Windows、macOS、Linux 两种架构的依赖及 Linux 服务端，列出组件不表示包内一定含有该组件。

## 源码下载

下列链接可直接访问，不需要网盘账号或付费授权。GitHub 项目页可通过 **Code → Download ZIP** 下载。JAR 源码包可用 ZIP 工具解压。

- 流程图：[Mermaid 12.4.1](https://github.com/mermaid-js/mermaid/tree/9667c1be1b0735890aa3d2663b4bc3a9cd5be613)、[elkjs 0.12.0 源码压缩包](https://github.com/kieler/elkjs/archive/ff5771d7165445c42c408bb8a090c8035272218c.tar.gz)、[构建脚本](https://github.com/kieler/elkjs/blob/ff5771d7165445c42c408bb8a090c8035272218c/build.gradle)、[web-worker 1.4.1](https://github.com/developit/web-worker/tree/1fda46ca4529fd40274c1e5bbe899a138a158f10)。
- Eclipse Layout Kernel：[ELK 0.12.0 源码压缩包](https://github.com/eclipse-elk/elk/archive/323312916048544e4e594eab3303cdb0d01e2929.tar.gz)、[许可](https://github.com/eclipse-elk/elk/blob/323312916048544e4e594eab3303cdb0d01e2929/LICENSE.md)、[项目声明](https://github.com/eclipse-elk/elk/blob/323312916048544e4e594eab3303cdb0d01e2929/NOTICE.md)。EMF GWT 2.12.4 源码包：[Common](https://repo.maven.apache.org/maven2/com/genmymodel/emf/gwt/emf-common/2.12.4/emf-common-2.12.4-sources.jar)、[Ecore](https://repo.maven.apache.org/maven2/com/genmymodel/emf/gwt/emf-ecore/2.12.4/emf-ecore-2.12.4-sources.jar)。参见 [EPL 2.0](https://www.eclipse.org/legal/epl-2.0/) 与 [EPL 1.0](https://www.eclipse.org/legal/epl-v10.html)。
- 文档转 Markdown：[AnyDoc 0.2.5](https://github.com/firecrawl/anydoc/tree/0a6a4fd29e5c0315972de348fa63de8e767f632e)、[pdf-inspector 1.14.2](https://github.com/firecrawl/pdf-inspector/tree/4bee4f993ba28bd6a3334fa55e699b318663fba3)、[Adobe CMap 资料](https://github.com/adobe-type-tools/cmap-resources/tree/f5cf3bca7fdfeaceb77aa82847e974f2306c20b4)。
- PDF 预览：[PDF.js 6.5.438](https://github.com/mozilla/pdf.js/tree/0a4153349dc473ba950fc17941c5ca7eda43c1de)、[内容处理代码的上游来源](https://github.com/Rob--W/open-in-browser/blob/9b789d9b3bb8e7992635627341a88dcf19f2dc42/extension/content-disposition.js)。

elkjs 发布包内 12 个文件与上述 elkjs 提交逐字节相符。ELK Java 版本依据 [elkjs 发布说明](https://github.com/kieler/elkjs/releases/tag/0.12.0) 列出，不能据此确定生成其布局 Worker 的确切 Java 提交或 MELK 快照。上述清单不是预编译 Worker 和 WebAssembly 的完整构建记录。

若链接失效、需要获取第三方源码或发现版本、署名有误，请在[发行仓提交问题](https://github.com/ca-x/bitbit-web/issues/new)，注明私屿版本、组件名及相关路径。请勿附上授权码、账号密码或私人文件。
