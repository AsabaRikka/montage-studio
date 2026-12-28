# 混剪工坊（Montage Studio）

混剪工坊 V2.2.1 是 Windows 本机视频批量制作工具。支持飞书公开前贴库封面预览。混剪、横幅和批量组合编辑可设置画面比例、分辨率，查看右侧任务队列，复用本机命名模板。

顶部「批量处理」独立编辑本机视频，支持组合效果、预览、合并和 16 个快捷工具。详见[批量处理使用说明](docs/BATCH.md)。

**连接云端 → 勾选前贴 → 选择主视频 → 混剪**

默认导出所有可用组合，也可以直接改条数。新混剪只拼接画面并保留原声。完成后在同一个窗口预览成片或换横幅。具体步骤见 [使用说明](docs/使用说明.md)。

## 使用便携版

电脑需要 Chrome 或 Edge，首次使用请完整解压，双击最外层 MontageStudio.exe。程序只在本机回环地址提供编辑服务。使用独立临时浏览器资料目录，关闭窗口后释放服务。保留本机 data，勿把含个人数据的文件夹发给同事。

## 局域网安装与更新

V2.2.1 主包已发布到 [公司局域网下载页](http://192.168.110.57:8798/)，本地归档为 `release/LAN-2.2.1/MontageStudio-2.2.1.zip`，约 309 MB。离线扩展单独分发。

自动识别语音或恢复需要音频分离的旧任务时，另解压 `release/Offline-2.2.1/OfflineTools-2.2.1.zip`，让 OfflineTools 和 StudioCore 文件夹并列，重开软件。无需联网下载模型。已有 SRT 字幕和普通剪辑只用主包。

从 [57 下载页](http://192.168.110.57:8798/) 获取完整包。使用 Windows 10/11 x64 和 .NET Framework 4.8，完整解压到本机可写的短路径。双击最外层 `MontageStudio.exe`，启动时检查更新。从 1.0.13 起，启动器核验签名清单并在本机复制未变化的文件，仅下载新增、变更或损坏的文件。所有文件校验通过后才切换，保留上一版。请预留约 4 GB 本机空间，首次更新时扫描和复制文件可能比下载更耗时。局域网不可达时继续使用已安装版本，失败原因见同目录 `update.log`。直接启动内层程序会跳过更新。

已安装 1.0.12 的用户直接重开原来的外层程序即可，首次会自动下载约 30 KB 的过渡包。请保留整个安装目录。

1.0.11 及更早版本需首次手动换包。退出旧程序，保留旧目录，备份本机历史页显示的实际数据目录，将整个 `data` 复制到新版外层启动程序旁，避免覆盖已有数据。首次打开旧库会先生成 `before_history_112_*.sqlite3` 备份，再升级历史表。回退到旧版请使用原文件夹和升级前数据，勿共用数据库。素材路径保持原位，跨电脑需重新定位。不要将个人 data 发给同事。

## 在浏览器使用

运行 `python -m montage.web`，打开 [本机工作台](http://127.0.0.1:17865/)。源代码 Web 入口与便携版共用简版界面，独立保存数据到 data-web/workbench，使用浏览器文件选择器导入副本。桌面入口支持直接引用本机素材和修改输出目录。

## 从源码运行

需要 Windows、Python 3.14 和项目依赖。二进制依赖、字体和模型不放进 Git，按 [docs/THIRD_PARTY.md](docs/THIRD_PARTY.md) 与 [docs/ASSETS_MANIFEST.json](docs/ASSETS_MANIFEST.json) 准备。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

目录和依赖边界见 [工程维护说明](docs/ARCHITECTURE.md)。运行测试时会自动检查结构。

```powershell
python -m pytest -q
python scripts/check_structure.py
python -B tests/studio/smoke.py studio_local_01
```

浏览器实测需要已安装的 Python Playwright 和 Chrome。便携包需要 PyInstaller 和完整资源，步骤见 [交付说明](docs/DELIVERY.md) 和 `MontageStudio.spec`。测试产物、用户 `data`、发布包、模型和大型二进制文件默认被 `.gitignore` 排除。

## 数据与隐私边界

- 源视频、音频、任务、历史、缓存和导出结果默认保存在本机 `data` 或 `%LOCALAPPDATA%\\MontageStudio`。
- 混剪与横幅在本机处理，普通操作界面不调用在线 AI。
- 飞书公开模式使用临时匿名会话读取目录和可见区域附近的封面。点击预览或混剪时才下载对应的视频，不写回表格。
- 不要把真实用户 `data`、公司素材、账号凭据或模型文件提交到源码仓库。

## 项目文档

- [使用说明](docs/使用说明.md)：面向实际使用者的完整操作说明
- [产品范围](docs/PRODUCT.md)：已实现能力、边界和不做事项
- [开发进度](docs/PROGRESS.md)：版本、验证证据和未验证项目
- [交接记录](HANDOFF.md)：维护入口、发布记录和已知限制
- [第三方组件与许可](docs/THIRD_PARTY.md)：FFmpeg、Qt、模型和字体来源

## 许可

源码按 [GPL-3.0](LICENSE) 发布。第三方组件遵循各自许可，来源和许可原文见 `docs/THIRD_PARTY.md`。
