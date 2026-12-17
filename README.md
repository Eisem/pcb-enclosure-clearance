# 装得上 · 嘉立创 EDA 装配净空回归

`#嘉立创EDA AI生态热身赛`

将嘉立创 EDA 的连接器坐标和外壳 STEP 实体放在同一次回归中检查。PCB 移动接口或外壳添加挡筋后，工具会标出新增干涉的接口，并输出离线 HTML 和 JSON。

- [STEP 改版对比](step-demo/report.html) · [机器可读结果](step-demo/report.json) · [提交验收表](ACCEPTANCE.md)

## 在本机查看三维干涉

使用 Python 3.13 和支持 WebGL 2 的浏览器。在仓库根目录运行以下命令，依赖安装后可离线使用。

```powershell
python -m pip install -r requirements-step.txt
python -B viewer.py
```

默认打开 [本机检查页面](http://127.0.0.1:8765/)。按 Ctrl+C 停止。首屏展示 LibreVNA 增加挡筋后的 J4。切换到原版查看差异，或选择 Key Ripper、Freya Terra 的其他状态。[自有工程导入与复跑说明](viewer/README.md)

![Key Ripper 底面 U2 移动 3 mm 后，红色交集出现在开口侧壁](viewer/key-ripper.png)

## 离线三维检查与 Agent 调用（v0.5.0 开发包）

[隐藏会话调用与构建说明](extension/probe/STEP.md) · [开发计划](ROADMAP.md)

Agent 可以传入 STEP、位号、基准点和插拔规则。三维窗口与 CLI 共用包内 OpenCascade WASM 计算实体交集，无需 Python 服务。专业版 4.1.128 隐藏会话实测 J2 原壳通过，加挡筋后仅途中受阻。加上 `-IncludeScene` 可导出带网格的回放。安装版已在关闭外部交互的情况下通过新建隐藏会话和客户端三维菜单验收。升级前的会话可能保留旧接口，请重新打开测试板并更新会话 ID。

## 嘉立创 EDA 专业版三维扩展（v0.2.2）

以下是带三维窗口的旧版流程。

安装上述 Python 依赖后运行 `python extension_server.py`。将生成的 `artifacts/plugin/clearance-v0.2.2.eext` 导入本机扩展管理器。扩展包包含与本机服务配对的密钥，请勿公开分发该包或同目录的 `.pairing`。仅需离线回放时可用 `python extension_server.py --build-only`。

在 PCB 编辑页只选一个连接器本体，从「装得上」菜单读取接口、定位原生 3D 预览或打开「三维净空检查」。

- **本机计算**需要保持服务运行并允许扩展外部交互。窗口读取打开时的 PCB 快照，导入 STEP 后按[对齐说明](viewer/README.md)设置基准和插拔规则。修改 PCB 后请重新打开窗口。服务监听 `127.0.0.1:8777`，按 Ctrl+C 停止。
- **离线回放**可在检查窗口保存 PCB 快照，用下方命令生成三维报告，再从窗口的「离线三维报告」选择 `scene.json`。使用自己的快照时需替换位号、外壳、基准和规则。回放会重新读取选中接口，核对 PCB、图元、位号、位置、角度和层。其他器件和外壳的变化不会自动检测。

以下示例使用仓库中的 J2 快照。仅加载 housing-v1.step 时通过，增加挡筋后仅在途中受阻，扫掠体与挡筋的交集为 13.6 mm³。

在专业版 4.1.128 中复现时，选中测试板 J2，打开「高级 → 装得上 → 三维净空检查」。在外壳选择框中先进入 `step-demo` 目录，按住 Ctrl 选中 `housing-v1.step` 和 `j2-rib.step`。规则选 `rules.json`，基准点选 `alignment.json`。点击「导入并预览」，确认显示 16 个实体，核对 J2 沿 +X 拔出 20 mm 后点击「检查插拔路径」。导出的 JSON 可复用检查规则，离线三维回放则需要下方命令依据当前板快照生成的 `scene.json`。

```powershell
python eda_selected.py --snapshot side-demo/before.json --ref J2 --shell step-demo/housing-v1.step step-demo/j2-rib.step --alignment step-demo/alignment.json --rules step-demo/rules.json --out artifacts/replay-check
```

## 公开 PCB 与 STEP 装配回归

| 项目 | 回归结果 |
| --- | --- |
| LibreVNA 射频仪器 | EAGLE 原板与两片配套铝壳，六个接口在原版均通过。给顶壳加挡筋后只有 J4 USB-C 受阻。 [对比报告](public-step-demo/report.html) |
| Key Ripper 键盘 | KiCad 原板、原壳和脚垫。底面 USB-C 原位通过，只移动 U2 后击中原外壳开口边缘。 [对比报告](open-benchmarks/key-ripper/report.html) |
| Freya Terra Sensor | KiCad 原板与九件 STEP 装配，沿用 PCB 内保存的 3D 模型变换。内部 J1 在封闭时受阻，打开并把 PCB 置于维修位置后通过。 [对比报告](open-benchmarks/freya-terra/report.html) |

[公开工程来源、离线命令和对齐依据](open-benchmarks/README.md)

## LibreVNA 第三方原板与配套外壳

[前后对比报告](public-step-demo/report.html) · [机器可读结果](public-step-demo/report.json) · [输入和复现说明](public-step-demo/README.md)

从 LibreVNA 作者公开的 EAGLE 板文件直接读出 590 个元件，并导入同一提交的上下两片外壳 STEP。用三对安装孔对齐后核验上下壳共 42 个孔轴，最大残差为 0.100 mm。基准版六个接口的数字包络均通过。改版保留 PCB 和两片原始外壳，在 USB-C 开口加入一条测试挡筋，只有 J4 受阻。

安装本页的 STEP 依赖后，可以运行 `python -B public_step_clearance.py --out artifacts/librevna` 离线生成报告。

## 外壳 STEP 与 PCB 对齐

使用第二块数字板的[基准坐标](side-demo/before.json)和[移动 J2 后的坐标](side-demo/blocked.json)。基准外壳包含 15 个实体，包括带圆孔的侧壁。新版外壳保留这些实体并增加一条挡筋。两版 STEP 均由 `generate_step_fixture.py` 生成，可直接导入 CAD 查看。

| 回归输入 | J1 `+Z` | J2 `+X` | J3 `-Y` |
| --- | --- | --- | --- |
| 基准 PCB + [基准外壳](step-demo/housing-v1.step) | 通过 | 通过 | 通过 |
| 改版 PCB + 基准外壳 | 通过 | 中途受阻 | 通过 |
| 基准 PCB + [新增挡筋的外壳](step-demo/housing-v2.step) | 通过 | 通过 | 中途受阻 |

在本目录使用 Python 3.13 安装 STEP 依赖。依赖装好后，检查和报告可完全离线复跑，无需启动嘉立创 EDA。

```powershell
python -m pip install -r requirements-step.txt pytest
python -B step_clearance.py --verify-demo --out artifacts/step
python -B -m pytest -q -p no:cacheprovider
```

外壳导入后，由 [基准点配置](step-demo/alignment.json) 将 CAD 坐标刚性变换到 PCB 坐标。前三对点确定变换，第四对点复核，残差超过设定容限就终止。导入对齐后的 STEP 闭合实体与插头扫掠体做布尔相交。基准态的 J3 穿过圆孔，其路径包围盒虽与侧壁包围盒重叠，实体相交体积为零。

替换输入时用 `--pcb-before`、`--pcb-after` 指定同一 PCB 的两个坐标快照，以 `--shell-before`、`--shell-after` 指定使用同一 CAD 坐标系的两版 STEP。`--alignment` 提供 CAD 与 PCB 的对应点，`--rules` 提供插头的[包络尺寸、方向和行程](step-demo/rules.json)。自定义输入可省略 `--verify-demo`，该选项用于严格验证上表的固定测试结果。当前规则覆盖与 PCB X、Y、Z 平行的直线行程，插头采用矩形包络。

## 一条命令复现演示

以下命令在本目录执行，使用 Python 3.10 及以上版本。

```powershell
# 评委离线复跑，Python 标准库即可
python -B run_clearance.py replay --out artifacts

# 在装有嘉立创 EDA 专业版桌面客户端的 Windows 上重新采集并生成报告
python -B run_clearance.py live --out live-artifacts

# 自动化测试
python -m pip install pytest
python -B -m pytest -q -p no:cacheprovider
```

离线复跑读取 `demo/` 下的四份输入和同次采集保存的夹具。现场模式通过 CLI 启动隐藏会话，创建独立的 `clearance-demo-*` 工程，然后依次读回、移动、读回、恢复、再读回。资料缺失案例通过删除采集快照的 `yMil` 字段构造。工具关闭自己的会话。嘉立创 CLI 路径可用 `--cli` 指定。

对于已打开并已加载的 PCB，也可以用只读模式采集。`--pcb` 是目标 PCB 文档 ID，`--session` 是其 EDA 会话 ID，`--baseline` 是同一 PCB、同一器件的可信旧快照。退出码分别为当前版本通过 `0`、受阻 `1`、无法判定或取数出错 `2`。当前验证覆盖在同一工程内连续改版，另起隐藏会话载入任意已有工程仍受客户端行为影响。

```powershell
python -B run_clearance.py capture --session <会话ID> --pcb <PCB文档ID> --baseline <旧快照.json> --out capture-artifacts
```

录屏顺序可按一个闭环走。先展示 `live` 命令和四个状态，再打开 HTML 报告展示起点、终点都通过却发生中途碰撞的案例。最后执行 `replay`，展示同一批 JSON 可以在无需 EDA 的环境下得出同样判定。

## 多接口与独立复杂工程

| 验证输入 | 规模及工程来源 | 可复现的结果 |
| --- | --- | --- |
| [第二块数字测试板](side-demo/clearance-side-7234c6c3b0/clearance-side-7234c6c3b0.eprj3) · [对比报告](side-demo/report.html) | 嘉立创 CLI 实际创建和读回 51 个器件。数字壳体使用 14 个障碍体建模，包含开孔、挡筋、安装柱和桥接结构。 | `J1` 顶插、`J2` 东侧插拔、`J3` 南侧插拔。只移动 `J2` 后，仅 `J2` 的路径中段受阻。恢复位置后全部通过。 |
| [官方 X86-PC 样例](https://github.com/easyeda/easyeda-viewer/tree/main/samples/X86-PC-eprj3) · [对比报告](reference-demo/report.html) | 从公开工程的 38.9 MB `.epcb2` 原文件读出 1,066 个器件与 4,542 个过孔记录。原始工程包含 36 个原理图页文件。 | PCB 保持原样，在由 18 个实体组成的虚拟壳体上增加一条挡筋。五个接口中只有 `USB1` 受阻，移除该挡筋后复验通过。 |

```powershell
# 纯离线复跑两块复杂度不同的板卡
python -B multi_clearance.py replay --verify-demo --out artifacts/side
python -B multi_clearance.py reference --out artifacts/reference

# 用真实嘉立创桌面 CLI 重新生成第二块测试板，读回三阶段位置
python -B multi_clearance.py live --out live-side

# 只读采集已打开 PCB 的全部器件，输出可用作前后快照的 JSON
python -B multi_clearance.py capture --session <会话ID> --pcb <PCB文档ID> --out board.json
```

每个规则绑定一个位号，声明板坐标中的包络、预期旋转角以及拔出方向。支持沿 X、Y、Z 的六个直线方向。报告同时列出器件变化、新增阻挡和修复清单。位号缺失、重复，或实际旋转与规则不符，对应规则显示“无法判定”，其他接口仍可独立检查。

复杂样例使用官方仓库的公开工程作为独立输入。仓库内保存的是可复跑的坐标提取数据、来源和虚拟夹具，相关许可见[上游授权](reference-demo/LICENSE-APACHE-2.0.txt)。如果已下载官方工程，可以用 `python -B multi_clearance.py reference --pcb <解包目录/pcb/PCB.epcb2> --out artifacts/reference-from-source` 从原文件重新验证。方向、包络和障碍体由用例声明，报告结论适用于这些数字模型。

## 最初的 CLI 可行性测试

嘉立创 EDA 专业版 4.1.128 已通过 `doctor`，本地桥接已连接且版本匹配。测试在 CLI 创建的隐藏编辑器会话中完成，使用数字板框和系统库中的双针连接器 `C158012`。测试对象在工程的 `PCB2` 文档中。

| 读取 | X (mil) | Y (mil) | X (mm) | Y (mm) |
| --- | ---: | ---: | ---: | ---: |
| 放置后 | 500 | 800 | 12.70 | 20.32 |
| 移动后 | 900 | 650 | 22.86 | 16.51 |
| 关闭会话后检查保存文件 | 900 | 650 | 22.86 | 16.51 |

两次 CLI 读取的器件 ID 都是 `324d6f465b15d78c`，位号为 J1，旋转角度为 0°，位于顶层。另起隐藏会话重开工程时，客户端未成功激活 PCB 文档。第三行来自独立解析关闭会话后保存的 `PCB2.epcb2`，用于核对坐标已写入文件。

- [数字测试工程](codex-j1-probe-20261216/codex-j1-probe-20261216.eprj3)
- [移动前读回](before.json) · [移动后读回](after.json) · [差异核验](verification.json)
- [保存文件核验](disk-verification.json)

重新校验交付文件时，在此目录执行：

```powershell
python .\run-probe.py --mode verify-disk --pcb-file .\codex-j1-probe-20261216\pcb\PCB2.epcb2
```

`board-probe.js` 通过 EDA API 创建独立本地工程、绘制板框、放置和移动 J1。`run-probe.py` 的 `exercise` 模式在同一会话内分三次发出读、写、读请求，并核对坐标、器件 ID 与未修改的属性。复跑初始定位和移动时使用新建的测试工程；交付工程保留已移动后的坐标。

## 离线装配净空原型

从工作区根目录执行：

```powershell
python -B eda-cli-probe/clearance_probe.py
python -B -m pytest -q -p no:cacheprovider eda-cli-probe/test_clearance_probe.py
```

第一条命令使用 Python 标准库读取保存的 `before.json`、`after.json` 和 `clearance-fixture.json`，输出最初原型的两状态检查报告。第二条命令用 pytest 自动核对初始原型和四阶段工作流，无需启动嘉立创 EDA。也可用 `--before`、`--after`、`--fixture` 指定输入，用 `--output` 保存 JSON。

本案例以 J1 的 PCB 坐标为插头的 XY 参考点，把 mil 转成 mm。插头沿 −Z 插入，沿 +Z 拔出。插头和挡筋是尺寸明确的虚拟长方体，挡筋位置相对于板坐标固定。只计算三轴都有正长度交集的重叠，面接触按本案例约定视为零体积。报告判定适用于声明的几何和固定直线路径。

初始版本的 J1 全程畅通。移动后的 J1 在起点和插合终点均畅通，但中途扫掠体与 `virtual-rib` 重叠。删除虚拟挡筋后，同一组移动后坐标恢复通过。[本次离线报告](clearance-verification.json)
