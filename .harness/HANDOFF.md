## V2.0 窗口和任务栏图标（2026-12-28）

目标是让 Windows 标题栏、任务栏与工作台使用同一绿色双箭头，标题和右上角显示 V2.0。master 验证基线 1f44775，开工时工作区和暂存区干净。本轮差异限于标识、版本、构建资源、测试和文档。

### 已完成与验证

- 移除工作台和横幅页的空图标，复用本机受 Host 限制的图标地址。PNG 与七种尺寸的 ICO 均由 scripts/make_brand.py 生成。界面显示 V2.0，签名更新沿用三段版本号 2.0.0。没有更改数据库、素材或导出规则。
- Python 编译、node --check、python -B scripts/check_structure.py 通过。144 个文件，最长 286 行，0 警告和错误。python -B -m pytest -q 通过 47 项，见 logs/regression20.log。
- PyInstaller 重建并用 scripts/package_lan.py 签名打包。logs/build20.log 中仍有可选 ONNX、SciPy、pycparser 和 TBB 警告。已核对内外两个 EXE 的产品版本、图标及 ZIP 中的资源，见 logs/brand-artifacts20.log。
- 通过 tests/studio/smoke.py、--quick-test、--history-test 和 tests/banner/desktop_smoke.py。test_results/lan20_* 四份报告对应最终程序。已查看合成成片抽帧并试听两段测试音。打包程序实机窗口和任务栏截图见 test_results/ui20_finalwindow/window.png 和 taskbar-logo.png。
- scripts/verify_lan.py 验证签名错误、下载截断和断网处理。scripts/verify_local_upgrade.py 分别从 1.0.14 和 1.0.17 在本机回环升级，见 docs/DELIVERY.md。

### 待办和限制

- 本机 Windows 与 Chrome 通过，未测 Edge、第二台实体机和多人同时升级。增量更新仅替换 StudioCore，原外层启动器文件及其快捷方式可能保留旧图标。下载完整包可获得新版启动器。
- 无本地交付阻塞。57 只读核对为 1.0.14，未发布 V2.0 或推送 Git。保留旧包、旧构建归档和本机数据。沿用上一版飞书账号模式的缩略图限制。若旧 Qt 主题检查复发，记录断言和焦点。
- 下一条安全命令为 `python -B scripts/check_structure.py`，预期 144 个文件、0 警告、0 错误。
