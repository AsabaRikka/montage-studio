## V2.2.1 已发布（2026-12-28）

用户授权发布到 57。master 基线 dde3ba1，开工工作区与索引干净。目标为上线精简主包并核实下载与增量。改动涉及发布检查、精简包验证根目录及文档，不改签名发行物。初次检查发现本地程序旁已有 data，未触碰该目录。改为从签名 ZIP 在隔离目录解压验收。

python -B scripts/publish_lan.py 成功，57 从 1.0.14 切换至 2.2.1，保留 1.0.12.1 桥接。下载页 http://192.168.110.57:8798/ 。证据见 logs/publish221clean.log、test_results/publish-2.2.1-7rte4rcs/checked.json 与 logs/live221.log。主包经 HTTP 下载摘要正确，1.0.14 隔离副本连接 57 实测更新 33 文件，9726967 字节，325 文件哈希全部一致。88 项回归通过。下一条安全检查为 python -B scripts/check_structure.py，预期 178 文件，零警告和错误。不要重发相同版本。

### 发布前基线

目标为保留 Web 工作台、历史、签名增量和离线能力，减少日常下载。master 基线 d49f1a8，开工索引、工作区干净，无用户改动待保护。本轮差异为打包配置、原生单实例锁、离线组件、诊断、回归及说明。没有改库结构或升级协议。

### 已完成

- 主包约 309 MB，独立扩展约 652 MB。入口和 SHA-256 见 ../docs/DELIVERY.md。原版旧包保留。离线扩展不随增量自动安装，不自动联网下载。旧界面 Qt 检查只在源码中运行。
- python -B -m pytest -q 通过 88 项，见 logs/reg221.log。python -B scripts/check_structure.py 通过，178 个文件，最长 286 行。打包版通过 tests/batch/smoke.py、tests/studio/smoke.py、tests/studio/v22_smoke.py 和 tests/studio/lean_smoke.py，见 test_results/lan221_*。--self-test 覆盖原声、字幕、转场、暂停恢复与历史。
- 已核对两个 ZIP 和扩展签名，合成语音实际识别及烧录，已查看画面和试听。单独调用扩展完成合成音轨分离，未实测真实旧分离任务续跑。scripts/verify_lan.py 与 scripts/verify_local_upgrade.py 对 2.2.0、1.0.14 的本机回环升级通过。
- 下一条安全检查为 python -B scripts/check_structure.py，预期 178 文件，零错误和警告。

### 遗留与边界

离线扩展未上线，未推送 Git。未操作公司数据。扩展构建有 pycparser 和 SciPy 可选导入警告。未测多人同时更新、真实长片、Intel 或 AMD 编码。旧外层启动器图标和回退目录仍按原协议保留。批量会话不持久化，横幅裁切可能影响标题，原软件子菜单差异见 ../docs/BATCH.md。
