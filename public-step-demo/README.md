# LibreVNA 第三方配套工程回归

[`report.html`](report.html) 展示原始外壳和加入测试挡筋后的六个接口状态。[`report.json`](report.json) 保存每个接口的检测、孔位核验、输入指纹和干涉坐标。

## 输入和复跑

| 输入 | 来源与用途 |
| --- | --- |
| [`VNA.brd`](upstream/VNA.brd) | 作者公开的 EAGLE XML 原板，590 个元件、4,717 段走线、2,853 条过孔记录。 |
| [`TopShield.step`](upstream/TopShield.step) 与 [`BottomShield.step`](upstream/BottomShield.step) | 同一上游提交的原始上下壳，均作为闭合实体参与求交。 |
| [`UsbPortRib.step`](UsbPortRib.step) | 本回归添加的单独 STEP 实体。它与上壳搭接，伸入 J4 开口的净新增体积为 2.607 mm³。改版取三个实体的并集范围作为外壳。 |
| [`case.json`](case.json) | 原文件的 Git blob 标识、安装孔配对、数字容限、插拔方向及包络尺寸。 |

原文件固定于 LibreVNA 的提交 `b282c4cd4013e26d8566828a3c194f533ce7b878`，附有[上游 GPL-3.0 许可证](upstream/LICENSE.txt)。离线运行会核对随附的原始文件是否与固定版本一致。 [上游工程](https://github.com/jankae/LibreVNA/tree/b282c4cd4013e26d8566828a3c194f533ce7b878/Hardware) · [作者关于 PCB 与外壳版本的说明](https://github.com/jankae/LibreVNA/issues/3)

从 `eda-cli-probe` 目录用 Python 3.13 执行。几何依赖安装后，报告和自动测试均可离线生成。

```powershell
python -m pip install -r requirements-step.txt pytest
python -B public_step_clearance.py --out artifacts/librevna
python -B -m pytest -q -p no:cacheprovider test_public_step_clearance.py
```

需要重新导出挡筋时，可运行 `python -B public_step_clearance.py --generate-rib artifacts/librevna/UsbPortRib.step`。回归读取本目录随附的固定 STEP 文件。生成命令的目标目录需要已存在。

## 对齐和验证结果

PCB 的安装孔从直径为 3.2 mm 的钻孔记录读取。CAD 的对应孔中心由上下壳 STEP 的圆柱面提取。先用三对上壳安装孔确定变换，再在同一变换下核验两个壳的全部孔轴。PCB 顶面定义为 Z = 0，变换为 `(0, 0, −1.569)` mm 的平移。板上 `(119.5, 0.5)` mm 的孔，两片 STEP 的对应轴心均为 `(119.5, 0.6)` mm。其余孔轴在报告精度内吻合。本回归采用 0.15 mm 的数字对齐容限，单独测试确认将容限收紧到 0.05 mm 时会拒绝出具判定。

| 接口 | 原始上下壳 | 加入挡筋 |
| --- | --- | --- |
| J2、J3 前侧 SMA | 通过 | 通过 |
| J1 直流电源 | 通过 | 通过 |
| J4 USB-C | 通过 | 插到底受阻 |
| X1 参考输入、X2 参考输出 | 通过 | 通过 |

J4 的安装位在 `(64.00, 88.10)` mm。封装图给出的前缘在 Y = 96 mm，回归使用显式声明的 8.25 × 2.40 mm USB-C 插头鼻部矩形包络与 15 mm 拔出行程。挡筋与扫掠体在 PCB 坐标中相交于 X `63–65`、Y `94–95.5`、Z `2.331–2.750` mm，重叠体积为 1.257 mm³，完全拔出时无干涉。其他接口使用各自声明的直线数字包络。结论覆盖这些包络在外壳中的净空，装配过程全程使用数字文件。
