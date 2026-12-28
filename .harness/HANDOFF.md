## V2.1 本机批量处理（2026-12-28）

目标是把本机 CR VideoMate 1.7.5.1 的视频操作放进现有 Web 工作台，保留一键混剪的原声和简单流程。master 验证基线 0db2f56，开工时无工作区或暂存区差异。本次差异为版本、主工作台入口、独立批量模块、测试和文档。

### 已完成

- 查阅本机九个标签、空队列右键菜单、选项和更多效果，对照作者公开说明。组合编辑和 16 个快捷工具见 [批量处理说明](../docs/BATCH.md)。本机选片、预览、按份导出与处理记录使用独立会话。保留历史、原包与签名更新协议。
- Python 编译、node --check、python -B scripts/check_structure.py 通过。160 个文件，最长 286 行，0 警告和错误。python -B -m pytest -q 通过 74 项，见 logs/regression21all.log。最初的循环输入叠加片尾卡住问题已修复并复验。
- tests/batch/smoke.py 通过源码 Edge 与打包 Chrome 检查，见 test_results/batch21_edge 与 test_results/lan21_batch。实际原生选片、右键、框选、预览、并行导出、错误提示、6 条视频完整解码通过。另测 43 种转场、离线识别、NVIDIA 编码，见 logs/matrix21.log 与 logs/voice21.log。已查看合成画面和试听语音、转场测试音。
- PyInstaller 新目录构建，scripts/package_lan.py 本机签名。新包一键、成片记录、横幅和工作台通过，见 logs/audit21.log。scripts/verify_lan.py 通过签名异常、下载截断、离线回退。增量和包校验详见 ../docs/DELIVERY.md。

### 未完成与限制

- 未确认有素材时才可用的原软件菜单、注册版及所有子设置。未复刻同名覆盖和按帧插封面。预设位置需按画面校正。语音转字幕有同音字错误，须人工校对。批量页记录仅当前会话有效。
- 构建仍提示可选 ONNX、SciPy、pycparser、TBB 警告。未测 Intel、AMD 编码、真实长片、第二台电脑或多人并发升级。飞书账号缩略图和旧版启动器图标限制仍在。未操作真实业务数据，未发布 57，未推送 Git。
- 下一条安全检查为 `python -B scripts/check_structure.py`，预期 160 个文件、0 警告、0 错误。
