# 隐藏会话中的 STEP 检查

v0.5.0 将 `external.clearance.check`、三维窗口和 OCCT WASM 打入同一个 `artifacts/plugin/clearance-step.eext`。安装会升级同 UUID 的 v0.3.0 自检包，保留独立的 v0.2.2 服务版。离线版无需启动本机计算服务。

## 在 PowerShell 7 调用

在仓库根目录运行。目标会话需已激活测试 PCB，未选中器件时也可按位号查询。请使用 `session list` 中的目标会话 ID。推荐用 `-PcbId` 限定当前 PCB，避免对错误文档执行检查。

```powershell
$cli = "$env:LOCALAPPDATA\Programs\lceda-pro\lceda-pro.exe"
& $cli session list
$params = @{
  Session = '<目标会话 ID>'
  Designator = 'J2'
  Rules = 'step-demo/rules.json'
  Alignment = 'step-demo/alignment.json'
}
./check-step.ps1 @params -TestBuild -Shell step-demo/housing-v1.step
./check-step.ps1 @params -TestBuild -Shell step-demo/housing-v1.step,step-demo/j2-rib.step
```

- `-TestBuild` 仅在独立开发会话对可信的本地构建使用。脚本读取 `artifacts/plugin/clearance-step.eext`，在 CLI 内加载原始入口，临时注册独立命名空间，用 CLI 文件 API 读取从包中解出的 WASM。调用结束注销临时接口并清理临时 WASM 文件。无需前台安装、HTTP 端口或 Python 服务。
- 已安装 v0.5.0 时去掉 `-TestBuild` 即调用正式命名空间。v0.3.0 只能使用 `-ValidateInput` 核对传输，不支持实体求交。
- STEP 总量不超过 512 KiB 时，脚本经标准输入直接传递文件内容。超过此阈值时，CLI 脚本需要能读取显式指定的本机路径，插件收到的仍是内容。开发版接受最多 64 个文件，合计上限 16 MiB。不保证所有设备或所有大小的文件都能成功。客户端脚本本身上限 1 MiB。
- 输出为官方 CLI 的 JSON。先检查外层 `ok` 和 `value.ok`。有效检查的 `value.check.status` 为 `clear` 或 `blocked`，两者退出码均为 0。调用失败返回非零，查看 `error` 或 `value.error`。不要将失败当作通过。

## 安装版验收（2026-12-18）

专业版 4.1.128 半离线模式，覆盖 v0.3.0，保留 v0.2.2。v0.5.0 已启用，「允许外部交互」未勾选。新建隐藏会话后无需先点菜单，直接调用正式 API，未使用 `-TestBuild`。

| 场景 | 观察结果 |
| --- | --- |
| J2 原壳，+X 20 mm | 15 个实体，通过，CLI 返回 305 ms |
| J2 原壳加挡筋，+X 20 mm | 16 个实体，仅途中受阻，交集 13.6 mm³，含回放 132 ms |
| 客户端菜单 | 读取当前板 3 个器件及选中的 J2。内置挡筋示例定位到红色交集，体积与 CLI 一致。行程改为 2 mm 后旧结果失效，重算通过 |

升级前已打开的隐藏会话曾显示新版本号，却只注册了旧方法，调用返回 `EXTENSION_NOT_READY`。请在保存工作后释放占用测试板的旧会话，用 `lceda-pro open --headless` 新建会话并重新打开 PCB，更新 `-Session`。如果得到 `NO_PCB`，请核对目标会话的活动文档，确认同一测试板没有在其他窗口占用。以上测试未重启整个客户端或断开系统网络。耗时为单次观察。

## 三维检查与回放

安装后在 PCB 的「高级 → 装得上 · 离线 → 三维净空检查」打开窗口。可先对照内置 J2 原壳和加挡筋示例。检查当前 PCB 时，导入外壳 STEP，确认坐标系或填写对应基准点，预览后核对位号、方向、行程与插头包络。点击「检查插拔路径」，再选「干涉区」查看红色交集。移动器件后需重新导入预览。窗口的「导出 JSON」保存检查报告。

要回放 Agent 的检查，沿用上文的 `$params`，仅保存返回值中的 `value.replay`，然后在窗口中打开该 JSON。

```powershell
$raw = ./check-step.ps1 @params -TestBuild -IncludeScene -Shell step-demo/housing-v1.step,step-demo/j2-rib.step
$reply = $raw | ConvertFrom-Json
if (!$reply.ok -or !$reply.value.ok -or !$reply.value.replay) { throw 'Missing replay scene' }
$reply.value.replay | ConvertTo-Json -Depth 30 -Compress | Set-Content -Encoding utf8 scene.json
```

直接调用 API 时设置 `includeScene: true`。回放包含目标器件、外壳及交集网格，记录检查当时的位置。大模型会显著增加输出体积，批量检查建议保留默认摘要和碰撞明细。回放文件包含设计几何，分享前请核对内容。

## 输入与计算约定

直接调用时传入 `{pcbId, rule, alignment, files}`。其中 pcbId 可省略，rule 为 [checks](../../step-demo/rules.json) 中的一条，alignment 为[基准点配置](../../step-demo/alignment.json)，files 为若干 `{name, base64}`，base64 只包含 STEP 原始字节的编码。

基准点用于刚体配准，所有对应点都要满足公差。插件使用当前 PCB 器件的 XY 坐标，核对层和角度。插头包络相对器件原点，按 PCB 全局轴给出，支持沿 ±X、±Y、±Z 单轴直线运动。按就位、外端、全程扫掠盒分别与每个 STEP 实体求交。交集体积大于 1e-7 mm³ 计为受阻。结果按实体报告，不合并重叠实体的体积。当前模型不覆盖任意旋转插拔或真实插头曲面。

## 构建和验证

开发机使用 Python 标准库、npm 和 Node.js 22 或更新版本。下载依赖仅发生在构建阶段。

```powershell
npm install --prefix artifacts/occt --ignore-scripts --no-audit --no-fund replicad-opencascadejs@1.2.1
python build_step.py
python -m pytest -q test_probe.py
```

构建器按 SHA-256 核对固定版本的 JavaScript 和 WASM，将 Embind 动态函数改为静态调用，并保留包内许可文件。变更内核版本时需重新审核生成代码、许可和分发要求，并重新执行回归。构建产物仅供开发测试。

专业版 4.1.128 隐藏会话实测使用 J2 顶层、0°、X 71.120 mm、Y 25.400 mm，沿 +X 移动 20 mm，四组基准点最大偏差为零。

| 输入 | 实体 | 结果 | 本次 CLI 返回耗时 |
| --- | ---: | --- | ---: |
| housing-v1.step | 15 | 通过 | 954 ms |
| 同一外壳加 j2-rib.step | 16 | 仅途中受阻，交集从 [80,24,3] 到 [82,27.4,5] mm，体积 13.6 mm³ | 614 ms |

错误 PCB 标识返回 `PCB_MISMATCH`。另用五份文件触发大文件路径，得到 34 个实体。自动化测试用快照模拟 PCB，运行打包后的真实 WASM，对照九组参考结果并验证异常输入、并发拒绝和失败恢复。以上耗时为单次观察，不能作为性能承诺。
