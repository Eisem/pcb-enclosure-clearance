# 公开 PCB 与 STEP 装配回归

这组回归从固定版本的公开工程读取原始 PCB 和外壳 STEP。两套新样例补充了已验证的 [LibreVNA](../public-step-demo/README.md)。原版 PCB、STEP 和许可证放在各样例的 `upstream/`，复跑前按 `case.json` 中的 Git blob 标识检查文件内容。

| 公开工程 | 输入 | 自动回归结果 |
| --- | --- | --- |
| [Key Ripper](https://github.com/bschwind/key-ripper/tree/c7212f1dcad33ca91587b04982b3897250711855) | 原始 KiCad PCB 含 218 个封装、1,563 段走线、220 个过孔。STEP 输入包括键盘壳和四个脚垫。 | 原装 U2 的 USB-C 直线行程通过。数字改版只把 U2 沿 X 轴移动 3 mm，原外壳开口边缘与插头扫掠体重叠约 3.815 mm³。 [HTML](key-ripper/report.html) · [JSON](key-ripper/report.json) |
| [Freya Terra Sensor](https://github.com/Freya-Vivariums/Freya-Terra-Sensor/tree/2cfd1336cca915309418387d4d580f529078c4ae) | 原始 KiCad PCB 含 23 个封装。装配 STEP 含 9 个命名实体，另导入单独发布的两个端盖 STEP 并核对实体体积。 | 封闭时 J1 的直线插拔受阻。移除顶端组件后，内部支架 `Center` 仍挡住路径。把 PCB 置于相对外壳滑出 15 mm 的维修位置，J1 恢复通过。 [HTML](freya-terra/report.html) · [JSON](freya-terra/report.json) |

## 离线复跑

在仓库根目录使用 Python 3.13。依赖装好后，原始工程和检查都可离线运行。

```powershell
python -m pip install -r requirements-step.txt pytest
python -B open_benchmarks.py --out artifacts/open-benchmarks
python -B -m pytest -q -p no:cacheprovider test_open_benchmarks.py
```

## 对齐与判定依据

- Key Ripper 从四个原板安装孔和壳体螺孔圆柱轴配对。前三对确定坐标变换，第四对校验。板厚和顶面原点采用作者 CAD 定义。U2 是底面连接器，插头包络位于板顶面下方。3 mm 位移是在测试时对 U2 的数值改动，原 PCB 和 STEP 文件保持原样。 [作者外壳 CAD 源码](https://github.com/bschwind/opencascade-rs/blob/2eefc2c0322c1cb65bd3279fbedeba416aef8858/examples/src/keyboard_case.rs)
- Freya Terra 的原 PCB 在 J1 上关联了 `Enclosure.step`。工具直接读取这个关联的封装坐标、欧拉角和偏移，计算 CAD 到 PCB 的变换，并用 PCB 轮廓及原支架位置复核。使用 STEP 产品名选择顶端零件。模拟维修位置用于检验接头在该姿态的直线行程，PCB 抽出的完整运动过程在本次检查范围之外。 [KiCad 3D 放置规则](https://docs.kicad.org/doxygen/step__pcb__model_8cpp_source.html)

原文件按上游版本保留。Key Ripper 随附原项目的 [Apache-2.0](key-ripper/upstream/LICENSE-APACHE)、[MIT](key-ripper/upstream/LICENSE-MIT) 和 [Zlib](key-ripper/upstream/LICENSE-ZLIB) 许可证文件。Freya Terra 作者将 PCB 和外壳发布于 [CERN-OHL-W v2](freya-terra/upstream/LICENSE.txt)，原始 FreeCAD 文件可在[上游机械目录](https://github.com/Freya-Vivariums/Freya-Terra-Sensor/tree/2cfd1336cca915309418387d4d580f529078c4ae/Enclosure)获取。
