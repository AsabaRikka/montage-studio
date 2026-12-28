# 混剪工坊维护地图

## V2.1 独立批量处理

- 主窗口通过同源 iframe 加载 `montage/studio/ui/batch/`。batch.js 管队列和预览，editor.js 和 quick.js 负责两种模式，表单组件在 forms.js。
- `montage/studio/host.py` 保留原有来源检查，批处理接口使用会话编号。`montage/batch/session.py` 负责原生选片、临时上传、批次、停止、进度和文件落盘。原片路径由选片端确定。组合编辑的参数先经 options.py 验证。render.py 编排 FFmpeg，timing.py 处理音频与字幕时序，picture.py 和 effects.py 处理画面，tools.py 提供独立任务。
- 沿用 runtime、editing.process、subtitles.captions 与 server.media。没有增加第三方依赖、数据库字段或持久化任务格式。界面文件随既有 spec 递归收集。参见[操作说明](BATCH.md)。

## 1.0.17 封面与命名

- `montage/cloud/covers.py` 使用现有飞书公开视图会话，仅请求当前视图授权的附件封面。每批最多 8 条，同时最多取 3 张，校验后缩放并重新编码。保留 160 条会话内缓存，刷新目录后重置。封面请求和视频下载相互独立，账号模式不转用匿名服务。
- `montage/studio/ui/covers.js` 按列表可见范围加载。签名链接和临时解码信息留在本机服务进程内。无图、超时或校验失败只影响对应封面。浏览器收到的是 JPEG 数据。
- `montage/banner/ui/naming.js` 和同目录 naming.css 由两页共用，页面各自维护临时规则。后端复用 `montage/banner/media/naming.py`。混剪创建任务前校验命名参数，使用原有每条任务的 output_name 保存文件名。未启用时走原来的 b_a 规则。数据库和更新协议未变。

## 1.0.16 日常入口

- `main.py` 调用 `montage/studio/desktop.py`。复用本机 Chrome 或 Edge 的应用窗口，单独配置临时资料目录，退出后释放 app.lock。截图模式调用同一前端。
- `montage/studio/picker.py` 调用独立的 Windows 选择窗口。构建时使用系统 .NET Framework 编译 `src/MediaPicker.cs` 到包内。源码模式首次选片时编译到会话临时目录。每次只通过临时文件传递所选路径，取消时返回空列表。
- `montage/studio/host.py` 在回环地址服务主界面、素材预览和内嵌横幅。仅同源页面可嵌入，写请求检查 Host、Origin 与自定义请求头。浏览器传递素材编号，服务端查找本次会话授予的路径。
- `montage/studio/catalog.py` 读取旧 session、云端目录与本机素材。桌面选择直接引用文件，拖入和独立 Web 导入副本。保留旧设置和音乐列表，新的导出配方从固定默认值生成。
- `montage/studio/jobs.py` 负责勾选、下载、后台导出、暂停和恢复。成功写入原历史库。云端同步失败会中止本批，不会用缺失素材生成部分组合。
- `montage/studio/ui/` 中 app.js 负责页面切换、任务状态和成片记录，sources.js 负责素材选择，common.js 封装通用交互。横幅编辑器通过同源 iframe 加载，票据只在当前进程内有效。
- `python -m montage.web` 复用同一前端和独立 Web 数据目录。旧 `montage/ui/`、`web/` 和旧服务保留用于既有诊断与回归。其入口与功能描述以下按 1.0.15 基线保存。

从 1.0.15 开始按功能组织源码。启动桌面用 `python main.py`，启动本地 Web 用 `python -m montage.web`。桌面、Web 和便携包继续使用各自的数据目录。旧版内部 Python 导入路径已调整，外部维护脚本如直接导入旧模块，请按下表更新。

## 修改功能时从哪里开始

| 范围 | 入口与依赖方向 |
| --- | --- |
| 桌面启动和窗口 | `main.py` 分发命令，`montage/ui/window.py` 装配窗口、导航、线程和关闭流程 |
| 页面和主题 | `ui/pages/` 下的 materials、settings、plan、queue、history 通过混入类共享窗口状态。cloud 是独立面板。样式在 `ui/theme.py` |
| 通用控件 | `ui/components/` 提供画布、素材网格、表格和控件。弹窗在 `ui/dialogs/`，播放器在 `ui/player.py`，后台工作线程在 `ui/worker.py` |
| 导入与云端 | `materials/thumbnails.py` 管缩略图，`export/service.py` 扫描素材，`cloud/library.py` 与 `cloud/public.py` 提供云端适配 |
| 规则和容量 | `planning/rules.py` 生成配对，`planning/capacity.py` 计算可用量。Web 批量上限由 `server/workbench.py` 单独定义 |
| 导出与命名 | `export/service.py` 执行批次，`export/naming.py` 生成文件名，`history/store.py` 管任务、占用和历史，`history/cache.py` 只处理可清理缓存 |
| 视频和声音 | `editing/process.py` 封装 FFmpeg、探测及取消，`editing/filters.py` 负责滤镜和预览，`editing/engine.py` 与 `editing/media.py` 执行渲染。人声分离在 `audio/`，字幕在 `subtitles/` |
| 横幅 | `banner/desktop.py` 衔接桌面，`banner/app.py` 提供本机服务，`banner/ui/` 编辑，`banner/banners/` 与 `banner/media/` 渲染 |
| 独立 Web | `montage/web.py` 处理启动和锁，`server/http.py` 校验请求和路由，`server/workbench.py` 编排任务，`server/media.py` 处理媒体。根目录 `web/app.js` 绑定流程，`web/library.js` 管素材、预览和上传 |
| 升级 | `src/Launcher.cs` 负责校验、增量和切换。`scripts/package_lan.py` 打包，`scripts/verify_lan.py` 和 `scripts/verify_local_upgrade.py` 本机验证。发布步骤见 [交付说明](DELIVERY.md) |

表内无前缀的 Python 子目录均属于 `montage/`。已删除旧的平铺入口，如 `montage.gui`、`montage.core` 和 `montage.store`。本机资源根目录由 `montage/runtime.py` 统一解析，不跟随业务模块层级改变。

## 开发约束

- 新增业务放入对应目录。UI 可以依赖业务，业务层不导入桌面层。页面需要公共组件时从组件或播放器模块导入，避免回引主窗口。
- 桌面公共状态归主窗口。页面之间仍共享选择、计划和任务状态，修改共享字段要运行桌面交互自检。
- `tests/` 放开发期用例。需要在 EXE 内运行的合成素材验证留在 `montage/diagnostics/`，只通过命令入口加载，避免从业务代码调用。
- `python scripts/check_structure.py` 检查目录、物理行数、静态 Python 导入、前端相对模块导入和依赖环。超过 300 行提示复核，超过 400 行失败。动态导入和跨语言调用仍需集成测试。
- `python -m pytest -q` 包含结构回归。`python tests/web_smoke.py` 使用现有 Chrome 测试空文件、A/B 导入、生成计划、同一组合两次导出和两条历史。只使用临时生成的素材。

## 本机目录

| 路径 | 保留规则 |
| --- | --- |
| `data/`、`data-web/`、各便携包内的 data | 保留数据库、会话、横幅和素材，不提交、不随升级切换 |
| `assets/`、`.signing/` | 保留模型、工具、字体和本机发布身份，签名材料不入库 |
| `release/LAN-版本/` | 保留正式程序、ZIP、清单和回退版本。升级验收只复制干净的 StudioCore |
| `test_results/` | 保留报告、截图和合成素材。新升级测试在临时目录内运行，结束后只留下报告与截图 |
| `logs/`、`.tmp/` | 运行日志和旧根目录日志分别归档。构建中间文件、临时脚本和测试工作目录不入库 |
| `PROJECT_*`、`sessions_export/`、`.harness/project.json` | 本机 Harness 档案，维持路径，排除版本库和交付包 |

旧验证目录遇到 `build-copies.json` 表示已移除与发行版完全相同的程序文件。键为相对路径，值为版本末段和 SHA-256。需要还原时从对应 `release/LAN-1.0.版本末段/MontageStudio/StudioCore/` 按相对路径复制，核验哈希，不覆盖已有文件。
