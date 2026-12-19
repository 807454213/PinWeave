# 把自己的两块板接入线序镜

准备两块板的原理图、实际线束端子表、接口定义和器件资料。用 A 表示固定端、B 表示可改线的一端。以下命令在源码根目录执行。示例中的 `tmp` 是本地试验目录，已从本仓库的 Git 跟踪中排除。

## 1. 获得两个端口

### 已有网表

导出**原理图**的 JLCEDA JSON 网表。完整导出和 `capture` 生成的精简网表都可用。先在样例上确认位号与针号。

```sh
python -m pinweave inspect examples/netlists/Host33.json
python -m pinweave inspect examples/netlists/NodeB.json --ref J1
```

第一条列出元件位号、引脚数和型号。第二条输出 J1 各针的网络和同网端点。网表中用 `components.*.props.Designator` 找元件，按 `pinInfoMap` 的 `number` 定位针号。缺少 `number` 时取该条目的键。`01` 与 `1` 可以是不同针号。不会拿元件内部 ID、引脚功能名或图上的上下顺序充当针号。

### 已有桌面工程

在嘉立创 EDA 专业版中保存本地文件夹工程，保留索引及其相邻的 `sch` 等目录。确认桌面客户端已经启动，命令行和客户端版本匹配。以下读取命令不会切换编辑器模式。若机器上有多个客户端版本，请加 `--eda` 指向目标版本的可执行文件。

```sh
lceda-pro doctor
lceda-pro mode query
python -m pinweave capture examples/eda/PinWeave-Node/PinWeave-Node.eprj3
python -m pinweave capture examples/eda/PinWeave-Host-A/PinWeave-Host-A.eprj3 -s Host33 -o tmp/host.json
python -m pinweave capture examples/eda/PinWeave-Node/PinWeave-Node.eprj3 -s NodeB -o tmp/node.json
```

没有 `-s` 时列出工程里的原理图名称。`NodeB` 是原理图名，`P1` 是图页名。输出文件需使用新名字。完整的实时读取逻辑在 [bridge.py](../pinweave/bridge.py) 和 [read_eda.js](../pinweave/read_eda.js) 中。

1. 查客户端连接、版本和当前模式。只在 `HALF_OFFLINE` 或 `OFFLINE` 下继续。
2. 把已保存的工程资料复制到独立临时目录。发现链接或复制期间发生变化会停止。
3. 以 `open --headless true` 打开副本。等待工程就绪，定位唯一的原理图名称，打开该图的首个图页，等待图页就绪和全图一致性检查。
4. 通过 `eda.sch_ManufactureData.getNetlistFile("PinWeave", "JLCEDA")` 取数。两次导出的位号、引脚、连接与型号应一致。
5. 只关闭工具自己取得的临时会话。未保存的界面修改没有进入磁盘副本。工程间没有跨文件事务，采集期间请勿另行改版。

样例仅验证了本地文件夹工程和每份原理图一张图页。分层、多图页、复用块和变体选择应先用桌面导出对照验证。若有重复位号、多个引脚共享同一个实际编号，程序会拒绝合并，避免追溯到错误端点。

## 2. 建一份有证据的接口约定

```sh
python -m pinweave init tmp/host.json tmp/node.json --left-ref J1 --right-ref J1 -o tmp/cable.json
python -m pinweave check tmp/cable.json
```

这个草案故意留空接口声明，只按两端共有的针号建立暂定直通线。在例子中六根线都应是 REVIEW。请按线束厂的端子表或通断测量修改 `cables`，按接口定义和器件资料补充 `contracts`。看完整样例可打开 [harness.json](../examples/harness.json)。

| 配置 | 含义 |
| --- | --- |
| `version`、`title` | 格式固定为整数 1，标题用于离线报告 |
| `ports` | 每个端口的名称、网表、连接器位号和所用接口约定。`eda` 是供显式 `--live` 使用的工程来源 |
| `contracts` | 第一层为约定名，第二层是网表中的确切网络名，值为信号规则 |
| `cables` | 线束名对应一组 `id`、`a`、`b` 和可选 `locked`。线号应稳定且不重复 |
| `cases` | 每个案例引用 A 端、B 端与线束，`baseline` 可引用一个旧版案例 |

一条主控发送信号可以写成下面这样。`via` 的所有端点必须在**同一张板上**与该接口针脚同网。它不会沿电阻、电容等器件继续推断另一侧的网络。

```json
{
  "HOST_TX": {
    "role": "out",
    "signal": "UART1",
    "via": ["H1.3"],
    "drive": [3.1, 3.5]
  }
}
```

另一端的名字可以是 `UART_RX`。`signal` 表示双方约定的同一通道，需完全一致。如果同一总线有多种功能，请像 `I2C.SCL` 与 `I2C.SDA` 一样分别命名。

```json
{
  "UART_RX": {
    "role": "in",
    "signal": "UART1",
    "via": ["H1.3"],
    "accept": [3.0, 3.6]
  }
}
```

| role | 可配对角色 | 范围（单位 V） |
| --- | --- | --- |
| `supply` / `load` | 供电 ↔ 受电 | 供电方声明 `drive`，受电方声明 `accept` |
| `out` / `in` | 输出 ↔ 输入 | 输出方声明 `drive`，输入方声明 `accept` |
| `ground` | 地 ↔ 地 | 不声明电压范围，仍需标明同一 `signal` 域 |
| `bus` | 双向总线 ↔ 双向总线 | 用于一个上拉源的总线。两端声明 `accept`，有外接上拉的一端声明 `drive` |

电压区间是闭区间。这里的数字信号约定只核对提供的电压域是否完全落在允许域内，不能推断高低电平门限。两个区间只是部分重叠也报错。总线没有声明上拉源，或两端都声明上拉源时，需要复核。未知网络、缺少通道、孤立端点和一组网络占本接口多个针脚也不能直接给出通过结论。

线号与实际端子的例子如下。锁定只约束换线求解，`locked` 为真的线也要接受原始规则检查。

```json
[
  {"id": "W03", "a": "3", "b": "4", "locked": true},
  {"id": "W04", "a": "4", "b": "3"}
]
```

上面仅摘出两根线。配置时请列出整个接口。路径需在配置文件所在目录之内，不能用绝对路径或 `..`。精简网表未带账号和项目 ID，但仍含位号、网络名和型号。报告内嵌网表摘要、端点、约定及配对结果，分享真实项目前请自行检查商业信息。

## 3. 进行改版回归

先给新旧版本各保留一份输入。让两个案例引用同一条物理线束，用 `baseline` 指向旧版。下面节选自案例部分。

```json
{
  "straight": {"a": "Host33", "b": "NodeA", "cable": "direct"},
  "revision": {"a": "Host33", "b": "NodeB", "cable": "direct", "baseline": "straight"}
}
```

```sh
python -m pinweave check examples/harness.json -c straight -c revision -o out/compare
python -m pinweave check examples/harness.json -c revision --json
```

离线只读 `netlist`。如需实时取数，为每一个参与检查的端口及对照端口声明 `eda`。以下是一个完整端口的例子。命令行加 `--live`，不会执行配置文件提供的任意脚本，客户端程序只能从 PATH 或命令行参数选取。

```json
{
  "title": "外设板 · Rev B",
  "ref": "J1",
  "contract": "node",
  "netlist": "netlists/NodeB.json",
  "eda": {
    "project": "eda/PinWeave-Node/PinWeave-Node.eprj3",
    "schematic": "NodeB"
  }
}
```

### 从结论追溯到证据

- `result.lines` 依线号列出 `state` 与所有 `issues`。`result.unwired` 单列两端未占用的针脚。整条线束不能只看单线冲突数量。
- `a.contacts` 和 `b.contacts` 提供针号、网络、同网端点和实际使用的规则。`digest` 取所有元件的位号、针号、网络规范化后的 SHA-256，便于区分两次导出是否连通关系相同。
- `delta.pins` 对比实际针号，保留变化前后的资料。`delta.wires` 用稳定的线号追溯原始接线及结论变化。两者都以输入的原始线束为准。
- `plan.candidate.moves` 和 `recheck` 是建议的变更清单和完整复验。`alternative` 表示另一份相同代价的方案。`fingerprint` 是包含案例输入、差异、结果与候选的内容摘要，不是数字签名。
- `matrix` 是结构正常时才生成的逐针配对结果，供离线手动互换使用。更改接口约定或更换网表后需要重新生成报告。

### 为什么有时不给换线方案

1. 先查线束是否一一对应。有错误针号、重复或遗漏时停止求解。
2. 每根线保留 A 端，只允许把 B 端移到配对判定为 PASS 的位置。已锁定的端子只能留在原位。
3. 保持原位的代价为 0，改变针位为 1。用匈牙利算法找总代价最小的一一分配，最坏时间复杂度为 O(n³)。计数单位是移动的端子，一个两线互换记作 2。
4. 以同一套规则重跑整条候选线束。用零约化成本边中的交替环检测同优解，若有则额外列出一例。不能据此断言任一解可满足插头机械和工艺约束。
5. 找不到全通过的分配时，仅在诊断阶段暂时放宽 REVIEW。若有解，提示补资料，不发布候选。若仍无解，返回一组线号及它们能用的 B 端针位，后者的数量严格更少。例如锁死在冲突针位的 W03 没有任何可用位置。

[求解器测试](../tests/test_matching.py) 对全部 512 个三阶布尔矩阵及每个矩阵的 6 种原接线排列逐一穷举，并对 200 个带固定随机种子的额外样例比较最优性、多解性和无解证据。测试到 128 针的接口上限。

## 4. 用一条命令重跑验收

```sh
python tools/acceptance.py
python tools/acceptance.py --live
python tools/verify_eda.py
python -m unittest discover -v
```

第一条无需桌面客户端。第二条增加真实工程对照。第三条比较两份工程中全部元件的型号和引脚网络，同时核对运行前后的工程文件摘要。第四条运行单元测试和命令行集成测试。可为验收脚本添加 `--log out/my-run.json`，父目录须存在，文件名须为新的。

### 常见异常

| 现象 | 检查方法 |
| --- | --- |
| 找不到位号 | 去掉 `--ref` 列出所有位号，确认选对工程、原理图和连接器 |
| 一整条线束都是 REVIEW | 检查初始约定是否为空，网络名、通道名、同网端点和电压是否齐全 |
| 旧版对照不能还原 | 确认保存了原先那一版的原理图或网表，没有用新数据覆盖旧输入 |
| 采集失败或等待超时 | 核对客户端版本、当前运行模式、文件夹完整性和原理图名称。解决后重跑，不要把旧报告当作本次结果 |
| 线序图显示交叉 | 核对端子针号与线号。图形按针号排序，不表达插头朝向或实际走线长度 |

### 客户端超时后的处理

本项目实测中，客户端完成多次取数后曾出现 `open` 超时，随后 `doctor` 和 `session list` 也无法及时应答。上述成功记录来自客户端正常响应时的实际运行。同一环境中，`python tools/acceptance.py` 可独立核对归档网表。离线结论只适用于对应的归档版本。

出现超时，程序返回 2，不把上次生成的报告当成本次检查结果。客户端可能仍在执行已发出的命令。先确认客户端有无等待处理的对话框，保存工作。恢复连接后，使用 `lceda-pro session list` 核实是否有未关闭的本次临时副本。工具不会凭名称猜测会话归属，也不会自动批量关闭窗口或重启客户端。
