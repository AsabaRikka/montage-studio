## V2.2 工作台交接（2026-12-28）

目标为浅色极简界面、右侧任务队列、明确的输出尺寸、可保存六字段命名模板、批量左预览中操作右队列。master 基线 e96442d，开工时工作区和索引干净，无用户改动待保护。本次差异为工作台、共享命名与尺寸、签名发行物版本及品牌、测试和说明。数据库结构和更新协议不变。

### 已完成

- 入口为 release/LAN-2.2.0/MontageStudio/MontageStudio.exe。发布包及回环增量记录见 ../docs/DELIVERY.md。操作说明见 ../docs/使用说明.md。旧版和历史发行物保留。
- Python 编译、node --check 和 python -B scripts/check_structure.py 通过，171 个文件，最长 286 行，零警告和错误。python -B -m pytest -q 通过 85 项，见 logs/reg22final.log。
- tests/studio/v22_smoke.py 覆盖模板保存、重载复用、字段重排、九个标签、右侧队列回看与四条真实合成片完整解码。打包版证据在 test_results/lan22_v22。跨进程读回模板成功，已查看横幅抽帧并试听原声测试音。源码批量 Edge、打包 Chrome、原生窗口选片与批量六条成片检查通过。
- 本机构建使用 PyInstaller 新目录和 scripts/package_lan.py。打包的一键、历史、横幅与工作台通过，见 logs/audit22.log。scripts/verify_lan.py 通过异常签名、截断与离线回退。

### 限制和待办

- 未操作公司数据、未发布 57、未推送远程。外层老启动器图标在增量升级时保持原样。未验证第二台电脑、真实长片、Intel 或 AMD 编码及多人并发更新。仍有 ONNX、SciPy、pycparser、TBB 可选构建警告。
- 批量处理按会话管理，横幅裁切可能影响标题。原软件注册功能、非空菜单与部分子设置未核实，同名覆盖与插帧封面等差异见 ../docs/BATCH.md。账号模式封面、离线字幕同音字等既有限制仍在。
- 下一条安全验证命令为 `python -B scripts/check_structure.py`，预期 171 个文件，0 警告，0 错误。
