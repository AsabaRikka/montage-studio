## 1.0.15 工程整理与本机验收（2026-12-28）

目标为按功能组织源码、消除主窗口反向依赖、规范工作目录并保持原有导出、历史和更新行为。master 验证基线 7865e8c。本次改动包括源码、测试、构建校验、忽略规则和维护文档。模块地图见 docs/ARCHITECTURE.md。

### 已完成

- 原 gui.py、web.py、core.py、editing.py 和 Web 素材界面按职责拆分。Qt 主窗口装配页面，播放器与控件独立。开发测试留在 tests，随包的自检位于 montage/diagnostics。窗口与页面仍共享状态。保持启动命令、数据库、外层更新程序和更新协议。外部 Python 脚本如引用原平铺模块需调整导入。
- 34 个根目录日志归入 logs/legacy-v101-v111。13 份 build-copies.json 核对通过，移除旧临时和验收副本中 36,094 个与保留发行版相同的程序文件，共 23,248,867,742 字节。旧临时文件归入 .tmp/archive-112-114，旧验收目录原处保留报告、数据、不同文件和恢复清单。旧测试程序副本需按维护说明还原后才能重跑。自动审批拒绝批量递归删除临时目录，另行归档构建中间文件和本轮草稿于 .tmp/archive-115，约 2.10 GiB。两处临时及测试目录总量从约 22.31 降至 2.62 GiB。
- 保护原有本机 .harness/project.json、PROJECT_* 和 sessions_export，保留原路径并从版本库排除。未处理个人素材、业务库、发布密钥文件或旧发行包。未推送，未向 57 发布。只读查询 57 的 delta.txt 确认为 1.0.14。

### 验证证据

- Python py_compile、node --check、python -B scripts/check_structure.py 均通过。123 个源码、界面和脚本文件，最长 286 行，未发现静态循环依赖。python -B -m pytest -q 由基线 34 项增至 37 项通过，见 logs/regression115.log。
- python -B tests/web_smoke.py 通过空文件拒绝、导入、计划、同一组合两次导出和两条历史。python -B tests/banner/ui_smoke.py 两条成功，非法输入的 HTTP 400 符合预期。见 logs/web115.log 和 logs/banner-ui115.log。
- PyInstaller 新目录构建、python -B scripts/package_lan.py 及签名校验通过。release/LAN-1.0.15/MontageStudio-1.0.15.zip 共 1,207,173,902 字节，SHA-256 A10A93B7F25506A22C939909E319A8D75FFE0F751124DBD66190C944DF686B99。包内核心 EXE 与一键、历史、横幅验收报告哈希相同。构建仍有可选 ONNX、SciPy、pycparser 与 TBB 警告，见 logs/build115.log。
- 打包 EXE 的 quick、history、banner、layout、naming、player、subtitle、sound、self 自检通过，含离线字幕启动、暂停恢复和实际解码。界面首轮主题检查失败，保留 test_results/lan115_ui。相同 EXE 在两个新目录 lan115_ui_native、lan115_ui_repeat 重测均 9/9 通过，首次断言未记录细节，原因未确认。已查看升级后界面、历史页、横幅导出以及合成视频抽帧并试听测试音。未使用真实业务素材。
- python -B scripts/verify_lan.py 通过签名错误、截断和离线回退。python -B scripts/verify_local_upgrade.py 1.0.14 在本机用仅替换服务地址的测试启动器和真实签名包完成升级。验证 2,783 个文件，复用 2,780，差异 3 个共 35,733,795 字节，清单另计 132,092 字节。保留上一版和两条合成历史，二次启动只请求 delta.txt。详见 test_results/upgrade-1.0.15-0e2n6oq8/upgrade.json。

### 待办和限制

工程整理与本机验收无阻塞。未覆盖第二台实体机、飞书在线访问、旧跨机素材路径反馈与真实视频质量。发布 1.0.15 需另行授权。后续若主题检查再次失败，在诊断报告记录明确断言位置与窗口焦点。下一条安全命令为 `python -B scripts/check_structure.py`，本次预期 123 个文件，0 警告，0 错误。
