# 测试分级

## V2.2.1 精简包

发布前从签名 ZIP 重新解压到独立目录。精简包界面检查的第二个参数可传解压根目录（里面包含 MontageStudio），保留对 ZIP 文件清单与解压目录严格相等的要求。不要清理已有安装的 data 来通过测试。

- `python -B tests/studio/lean_smoke.py 新目录名` 核对主 ZIP 与实际发行目录、静态资源、敏感文件排除和离线功能缺失提示。保留第三方许可。tests/studio/test_lean.py 检查 Windows 互斥、扩展缺失与签名校验。
- 主包使用 --studio-test、--self-test、--screenshot 及下方工作台、批处理回归。原 --quick-test、--history-test 和 --banner-test 等 Qt 诊断只在源码环境使用。工作台测试实际覆盖重复导出、历史和内嵌横幅。
- 在隔离目录解压两个 ZIP，启动内层测试服务，用合成中文语音跑语音转字幕、SRT 导入和烧录，查看帧并试听。不要往正式发行目录安装测试扩展。

## V2.2 工作台

- 在工程根目录使用隔离的 TEMP、TMP、MONTAGE_DATA_DIR。先跑 `python -B scripts/check_structure.py` 和 `python -B -m pytest -q`。tests/studio/test_v22.py 覆盖规则校验、模板增删、输出尺寸与第 51 条任务翻页。
- `python -B tests/studio/v22_smoke.py 新目录名 release/LAN-2.2.0/MontageStudio/StudioCore/MontageStudio.exe` 使用测试服务、Chrome 和合成片，目录名必须未使用。省略最后一个参数可测源码。检查保存模板后重载页面，混剪、横幅和批量复用模板，九个标签切换、两份输出、队列回看、字段增减排序和分隔符。对四条成片逐一检查文件名、宽高、音轨并完整解码。
- 另跑原有工作台、横幅、批量、历史和一键兼容性测试。查看打包版截图、抽帧并试听。增量升级只使用本机回环和可丢弃副本。

## V2.1 批量处理

- `python -B -m pytest -q tests/batch` 使用本地合成视频、音频、图片和字幕，覆盖复合效果、时间与音轨、静音区间、并行、取消、无覆盖导出、预览隔离、字幕和封面。不要使用真实业务目录。
- 新建独立试验目录名，运行 `python -B tests/batch/smoke.py 试验目录名`，可在最后追加内层 EXE 的路径。临时目录和浏览器缓存指向本项目 .tmp，MONTAGE_DATA_DIR 指向隔离目录。默认用现有 Chrome，设置单次环境变量 BATCH_BROWSER 为 msedge 可测 Edge。全程使用 --studio-test 生成合成素材和独立数据目录。
- 检查 900 和 1320 宽布局、原生选片、右键与横竖转换、去水印框选和文字预览、两份并行导出、转场合并、超长裁切错误、输出数和全部视频解码。另检查抽帧与实际声音、字幕文字和时序。不要将合成短视频结果推及真实长片或其他显卡。

## V2.0 图标与版本

- `python -B -m pytest -q tests/studio/test_workspace.py` 检查图标、主界面标识、来源限制及版本展示。打包后执行工作台验收，核对窗口标题、右上角版本与图标地址。
- 在 Windows 桌面独立启动应用，核对左上角、任务栏和页头的绿色双箭头。浏览器页面截图无法覆盖系统标题栏和任务栏。最后核对两个 EXE 的产品版本以及 ZIP 内图标与资源清单。

## 1.0.17 选片和命名

- `python -B tests/studio/cloud_smoke.py` 在模拟公开库中检查未下载视频时显示封面、缺图回退、搜索复用和 31 条列表跳滚加载。测试使用合成数据，不读取公司素材。
- `python -B tests/studio/smoke.py ui117_source` 检查两个改名按钮的位置、日期校验、独立设置、恢复默认和三个真实输出文件的名称与解码。第二个参数可传打包后内层 EXE。另运行 `python -B tests/banner/ui_smoke.py` 验证两条批量编号。
- `python -B -m pytest -q` 覆盖飞书视图与附件匹配、权限拒绝、图片损坏、缓存、导出前校验与任务重开。真实飞书抽查需要明确授权，不能把临时地址、密钥、原图或业务目录写进报告。

## 1.0.16 一键工作台

- `python -B tests/studio/cloud_smoke.py` 使用模拟飞书接口和真实浏览器，验证连接、搜索、勾选、只下载选中的前贴、混剪和缓存复用。
- Windows 桌面测试要求交互会话。smoke.py 会点击“选择视频”，仅操作本次测试进程创建的 MediaPicker 窗口，核对原始路径，然后从浏览器文件输入框添加另一条视频。保留测试窗口到操作结束。

- `python -B -m pytest -q` 包含云端选片、下载失败、已占用组合、旧设置隔离、批量抽样和本机服务边界。
- `python -B tests/studio/smoke.py studio_source_01` 启动隔离服务。第二个参数可指定打包后内层 EXE。输出目录必须是 test_results 内尚不存在的名称。使用合成素材和模拟云端缓存，检查两种尺寸、预览、选片、重复导出、内嵌横幅、解码、历史与原声配方，不能替代真实飞书测试。
- `python -B main.py --screenshot test_results/studio_home.png` 使用与正式窗口相同的前端。单独启动正式窗口还应检查关闭时浏览器和 app.lock 的释放。
- 1.0.15 及之前的 Qt 检查与旧 Web 用例只覆盖兼容层。发布需同时验证新工作台的 verified.json 与最终 EXE 哈希。
- 启动 quick 和 history 前确保当前进程没有设置 MONTAGE_DATA_DIR，两份报告的 data_directory 必须各自位于对应验收目录下的 diagnostic_data。启动窗口测试时若指定过路径，另开干净的子进程运行验收。

## 1.0.15 起的结构与升级验证

1. 在项目根目录运行 `python scripts/check_structure.py` 和 `python -B -m pytest -q`。检查新增目录、单文件行数、业务模块与 UI 的依赖方向和循环导入。规则见 [工程维护说明](ARCHITECTURE.md)。
2. 运行 `python -B tests/web_smoke.py` 与 `python -B tests/banner/ui_smoke.py`。用本机 Chrome 和生成素材验证浏览器交互。横幅测试将每轮截图单独保存在 test_results 下。
3. 用新构建的内层 EXE 和全新输出目录分别运行 `--ui-test`、`--self-test`、`--player-test`、`--subtitle-test`、`--sound-test`，以及 [交付说明](DELIVERY.md) 中的一键、历史和横幅检查。仅在隔离目录运行，避免使用指向业务库的 MONTAGE_DATA_DIR。桌面测试顺序执行，保留失败报告。
4. 打包后运行 `python -B scripts/verify_lan.py` 检查签名失败、截断和离线回退，再运行 `python -B scripts/verify_local_upgrade.py 1.0.14`。参数为已保留的上一版，测试会独立复制旧版程序、构造两条重复历史并在回环地址执行升级。最终截图和结果保存至 test_results/upgrade-版本-随机目录。无需访问 57。

## 旧版专项检查

命名小更新用 `python main.py --quick-test test_results/naming_<版本> --naming-only`：独立合成媒体、旧云端标签描述显示、真实右键菜单/改名输入、共用规则设置、三种命名的实际720p一键导出及完整解码、高级计划命名快照、Qt播放解码、会话重开/恢复描述/历史身份保护。约半分钟；另跑 `tests/test_naming.py` 和相关云端纯逻辑/规则单测。发布只对最终EXE运行命名及数秒布局检查，不重复声音、字幕、网络下载或压力测试。报告必须全部通过且版本/EXE哈希一致，首轮失败报告保留并明确排除。

纯素材布局修复使用 `python main.py --quick-test test_results/layout_<版本> --layout-only`，只检查隔离合成卡片、三种窗口尺寸、A/B/云端真实鼠标勾选、末尾素材滚动、短窗口整页滚动、链接展开和保存位置窗口。源码检查约数秒；发布时对最终 EXE 再运行该入口。布局不涉及媒体处理时不重复云端下载、字幕识别、音频分离或长视频测试。小修复可交付独立完整文件夹与基于指定旧版的小补丁，避免再次压缩全部依赖；必须记录补丁基线、文件哈希并验证补丁应用后的 EXE。

小改动按风险运行必要检查，不把每次源码修改都当作发布门禁。规则或缓存纯逻辑修改运行对应的 pytest 文件；素材页、一键流程或历史缓存按钮修改，运行对应的 Qt 验证和相关单元测试；媒体引擎、数据库迁移、云端访问、PyInstaller 或发布文件修改，才运行隔离的媒体/便携验证与 ZIP 门禁。

例如一键流程和缓存改动的快速检查：

```powershell
$env:MONTAGE_DATA_DIR = "$pwd/test_results/fast_data"
python -m pytest tests/test_safety.py tests/test_rules.py tests/test_workflow.py -q
```

快速检查不能证明最终 EXE、真实长视频、云端接口或第二台电脑可用。准备发布版本时仍须使用独立数据目录运行相应的源码验证、冻结 EXE 验证和交付包审计；项目根目录 `data` 不用于测试。
