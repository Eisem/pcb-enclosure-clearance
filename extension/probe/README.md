# 装得上 · 离线与 CLI 自检 0.3.0

独立开发包，与 v0.2.2 共存。仅提供只读器件查询与 WASM 加法自检。正式扩展接入同名接口前需停用自检包，避免命名冲突。

## 使用

开发者在仓库根目录执行 `python build_probe.py`，只用 Python 标准库。将 `artifacts/plugin/clearance-probe.eext` 导入专业版，保持外部交互关闭。使用时不需要 Python、Node 或计算服务。可在 PCB 页通过「高级 → 装得上自检 → 运行环境」查看窗口和 Worker 的结果。Agent 无需点菜单。

在已打开目标 PCB 的官方 CLI 会话内执行以下 JavaScript。传入 pcbId 只校验当前板，不切换工程。未指定位号时使用唯一选中器件。

```js
return await external.clearance.inspect({designator:'J2'})
```

从 PowerShell 7 在仓库根目录调用时，把下方会话 ID 替换为目标会话。新会话请使用 [verify.js](verify.js) 等待自动注册，最多等待 15 秒。

```powershell
$cli = "$env:LOCALAPPDATA\Programs\lceda-pro\lceda-pro.exe"
$session = '<会话 ID>'
& $cli invoke --session $session --code-file (Resolve-Path extension/probe/verify.js).Path --args '{"designator":"J2"}' --timeout 25000
```

CLI 外层 `ok` 表示脚本执行成功。另查 `value.ok`、`value.capabilities.runtime` 与 `value.inspection`。可用 `eda.sys_Help.help('external')` 发现接口。无文档和无选择分别返回 `NO_PCB` 和 `NO_SELECTION`，错误 PCB 返回 `PCB_MISMATCH`，不存在或重复的位号返回 `NOT_FOUND` 或 `AMBIGUOUS`。

## Windows 专业版 4.1.128 实测

| 场景 | 结果 |
| --- | --- |
| 安装后未打开自检菜单 | Help 列出 capabilities 和 inspect。选中 J2 时显式查询 J3 得到 90°，默认查询仍为 J2 |
| 新隐藏会话 | 立即调用可遇到未注册错误。两次等待就绪分别用时 1243 ms、1082 ms，无需菜单操作 |
| 隐藏会话新测试板 | 不选器件得到 NO_SELECTION。指定 PCB 与 J2 得到 3 个器件、顶层、0°、X 71.120 mm、Y 25.400 mm |
| 扩展后台 | 读取 41 字节包内资源，19 + 23 得 42。Worker 未定义 |
| 扩展窗口与其 Worker | 窗口读取包内二进制并执行得到 42，转移 ArrayBuffer 至 Worker 后也得到 42 |

测试期间未为自检包开启外部交互。未关闭系统网络，旧版服务仍在运行。包内不含 HTTP 桥接或配对密钥。尚未证明大型 OCCT 模块能在后台运行，下一轮需独立评估装载耗时、内存与 STEP 精度。
