# 目标验收表

工具生态赛道 · `#嘉立创EDA AI生态热身赛`

在仓库根目录运行 `python -B run_clearance.py replay --out artifacts`。完整结果见 [JSON 报告](demo/report.json) 和 [可视化报告](demo/report.html)。现场取数通过 Windows 嘉立创 EDA 专业版 4.1.128 完成，使用数字 PCB 与声明的虚拟夹具。

| 目标 | 可复现输入 | 通过标准 |
| --- | --- | --- |
| 正常位置 | [初始实采](demo/before.json)与[虚拟夹具](demo/fixture.json) | J1 为 `(12.70, 20.32)` mm，起点、终点和路径均畅通。 |
| 识别中段阻挡 | [移动后实采](demo/blocked.json)与同一夹具 | J1 为 `(22.86, 16.51)` mm，起点和终点畅通，中段与 `virtual-rib` 相交。报告给出 X、Y、Z 交集范围。 |
| 改版修复 | [恢复后实采](demo/repaired.json)与同一夹具 | 同一器件回到初始坐标，整条路径重新通过。 |
| 资料不足 | [缺失 Y 坐标](demo/missing.json)与同一夹具 | 状态为 `unknown`，报告定位到 `EDA.yMil`。此输入由采集快照删除该字段得到。 |
| 现场与离线一致 | `python -B run_clearance.py live --out live-artifacts`，随后 `python -B run_clearance.py replay --snapshots live-artifacts --out artifacts` | 自动完成真实 CLI 读回。两份报告的 `cases` 一致，HTML 支持离线打开。 |

用 `python -B -m pytest -q -p no:cacheprovider` 复验。测试还覆盖恰好接触、移除挡筋和前后快照器件不一致的情况。[官方提交要求](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)

## 通用性回归

| 目标 | 复现命令 | 通过标准 |
| --- | --- | --- |
| 多接口局部改版 | `python -B multi_clearance.py replay --verify-demo --out artifacts/side` | 读回 51 个器件，夹具含 14 个障碍体。器件差异只有 `J2`，新增和修复清单也都只包含 `J2`。另外两个方向的规则结论一致。 |
| 复杂公开工程 | `python -B multi_clearance.py reference --out artifacts/reference` | 同一引擎加载 1,066 个器件，检查五个位号。PCB 坐标保持一致，壳体增加一个虚拟挡筋时只有 `USB1` 的路径中段被挡。 |
| 方向及输入异常 | `python -B -m pytest -q -p no:cacheprovider test_multi_clearance.py` | 六个方向均可识别仅中途受阻。位号丢失、重复时，只有涉及该位号的规则转为无法判定。第二块板落盘文件的 51 个器件坐标与实际 CLI 的修复快照一致。 |

## STEP 实体自动回归

安装 `requirements-step.txt` 后运行 `python -B step_clearance.py --verify-demo --out artifacts/step`。交付结果见 [HTML](step-demo/report.html) 和 [JSON](step-demo/report.json)。

| 目标 | 通过标准 |
| --- | --- |
| CAD 与 PCB 对齐 | CAD 使用不同原点和轴向，按四对基准点对齐，最大残差不超过 0.02 mm。第四点偏差超限时拒绝对齐。 |
| 只移动 PCB 的 J2 | 使用同一份外壳 STEP。J2 沿 Y 移动 6.35 mm，只有 J2 新增干涉，扫掠体与已有挡筋相交 30 mm³。 |
| 只修改外壳 | 使用同一份 PCB 基准快照。原有 15 个实体的位置和几何体积保持一致。新挡筋只阻挡 J3，与其扫掠体相交 21.66 mm³。 |
| 实体开孔判定 | 基准 J3 路径进入圆孔侧壁的包围盒，STEP 实体相交体积为零，通过检查。两项退化均只发生在运动中途。 |

`python -B -m pytest -q -p no:cacheprovider test_step_clearance.py` 还验证仅接触的零体积边界及位号缺失时的独立判定。

## 第三方配套工程回归

`python -B public_step_clearance.py --out artifacts/librevna` 直接读取 LibreVNA 的公开 EAGLE 板和配套上下壳 STEP，核对上游文件标识并生成 [HTML](public-step-demo/report.html) 和 [JSON](public-step-demo/report.json)。原始 PCB 保持 590 个元件。基准六个接口通过。加入挡筋后，只有 J4 的 USB-C 插头包络与其相交，扫掠相交体积为 1.257 mm³。42 个孔轴对应点的最大残差为 0.100 mm。当容限收紧到 0.05 mm，自动回归确认工具会拒绝对齐。

`python -B open_benchmarks.py --out artifacts/open-benchmarks` 验证另外两组原版 KiCad PCB 与 STEP。Key Ripper 用四个螺孔轴校准，基准 U2 通过，沿 X 移动 3 mm 后只和原壳相交。Freya Terra 读取原工程的模型变换并导入九个命名零件，验证拆下顶端后支架仍挡住 J1，以及 PCB 位于滑出 15 mm 的维修位置时 J1 恢复通过。[公开样例及回归报告](open-benchmarks/README.md)
