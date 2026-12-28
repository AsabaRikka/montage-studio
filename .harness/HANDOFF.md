## 1.0.16 一键混剪与内嵌横幅（2026-12-28）

目标为接入云端、选前贴、选主视频后直接混剪，减少日常操作并保留升级兼容性。master 验证基线 cb8f11c，开工时工作区和索引干净。本次差异包括工作台、独立文件选择器、横幅嵌入、构建、验收和文档。

### 已完成

- 外层 Windows 启动器不变。桌面通过本机 Chrome 或 Edge 应用窗口打开 montage/studio。横幅与成片记录可在同一窗口切换。旧 Qt 页面仅用于诊断。保留桌面与独立 Web 各自的数据目录，未改历史表和更新协议。
- 默认组合全部选中素材，数量可改。新混剪直接拼接为 720 × 1280、30 帧，保留两段原声，无新增字幕、配乐或声音处理。旧任务恢复时沿用原配方。重复成功导出逐条记录，只有未完成任务仍占用组合。大文件优先使用 Windows 选择按钮，拖入文件会在本机保留副本。
- 本地签名包见 release/LAN-1.0.16。只读核对 57 的 delta.txt 仍为 1.0.14。未发布、未推送、未操作真实素材和历史库。

### 验证证据

- Python 编译和 node --check 通过。python -B scripts/check_structure.py 检查 140 个文件，最长 286 行，0 警告，0 错误。python -B -m pytest -q 通过 42 项。tests/studio/cloud_smoke.py 用模拟飞书接口验证连接、筛选、按勾选下载及重复导出复用缓存。见 logs/regression116final.log 和 logs/cloud116final.log。
- 首次打包的 Qt 选片子进程崩溃，改用独立 .NET 文件选择器并用全新目录重建。最终 EXE 通过 tests/studio/smoke.py，覆盖两种尺寸、无效文件、目录取消、原生选片、两次混剪和内嵌横幅导出。3 条成片完整解码，已查看截图、合成样片抽帧并试听两段测试音。独立窗口启动和退出见 logs/lan116_window_final.log。
- 旧版兼容验收曾误用同一临时库，历史条数断言失败，原报告保留在 test_results/lan116_shared_test_data。相同 EXE 分别在新目录复测通过。test_results/lan116_quick、lan116_history、lan116_banner、lan116_studio 均通过，四份报告的 EXE 哈希一致。发布检查新增原生窗口与数据隔离要求。
- 构建日志 logs/build116clean.log 仍有可选 ONNX、SciPy、pycparser 与 TBB 警告。签名验证首次早于清单生成，完成打包后重新运行 scripts/verify_lan.py，错误签名、下载截断及离线回退均通过。两个旧版增量升级通过，详细结果见 docs/DELIVERY.md。

### 待办和限制

- 本机验收完成。未用真实飞书、公司素材、第二台实体机或多人同时下载测试。未实测 Edge。发布新版到 57 需要对应授权。上一轮旧 Qt 主题检查若再失败，补记断言及焦点。
- 自动审批拒绝递归删除本次旧构建，首轮包和中间文件已隔离至 .tmp/archive-116/initial，约 4.96 GB，不能用于发布。保留原有本机档案和历史发行包。
- 下一条安全命令为 `python -B scripts/check_structure.py`，预期 140 个文件、0 警告、0 错误。
