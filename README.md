# 线序镜 PinWeave

**两块板各自没问题，外设换了版本，旧线束还能用吗？**

线序镜把两端的嘉立创 EDA 网表、实际线序和接口约定放在一起核对。它会定位到具体线号，展示针脚证据，在有解时计算**最少需要移动的 B 端端子**，并重新检查完整接法。适合多板联调、外设改版和小批试制前的设计评审。

[观看演示视频（约 3 分钟）](https://807454213.github.io/PinWeave/) · [在线试接](https://807454213.github.io/PinWeave/demo.html) · [验收表](#目标验收表) · [两个可编辑的 EDA 工程](examples/README.md) · [接入自己的工程](docs/guide.md) · [实测记录](docs/evidence/acceptance.json)

> **#嘉立创EDA AI生态热身赛**　[工具生态赛道](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)
> 程序运行不调用大模型，不需要模型密钥。判定来自可审查的规则、实际网表和工程师声明。

[![线序镜演示封面。外设换版，旧线还能用吗？点击观看演示视频。](docs/media/cover.jpg)](https://807454213.github.io/PinWeave/)

**直接试一次**　打开[交互报告](https://807454213.github.io/PinWeave/demo.html)，选“手动试接”，保留默认的 W03 和 W04，点“互换 B 端”。应从 2 根冲突变为 6 根通过。点“原始接线”可以回看故障现场。

## 一个可复核的改版问题

从 [外设 A 版](docs/evidence/NodeA.png) 切到 [外设 B 版](docs/evidence/NodeB.png)，本地排针 H1 不变，线束端 J1 的 3、4 脚交换。旧线束同号直通时，W03 连接两个输出，W04 连接两个输入。

| 线号 | 主控 A 端 | 外设 B 端旧接法 | B 端改接后 | 复验 |
| --- | --- | --- | --- | --- |
| W03 | J1.3 · HOST_TX | J1.3 · UART_TX | J1.4 · UART_RX，连 H1.3 | 通过 |
| W04 | J1.4 · HOST_RX | J1.4 · UART_RX | J1.3 · UART_TX，连 H1.4 | 通过 |

只需互换两根端子，另外四根保持原位。把 [3.3 V 主控](docs/evidence/Host33.png) 换成 [5 V 反例](docs/evidence/Host50.png) 后，W01、W05、W06 的电压超出声明范围，换位无解。**反例只用于网表检查，请勿按反例给实物上电。**

## 安装与第一次使用

1. 离线查看时，可[下载单文件 HTML](https://github.com/807454213/PinWeave/raw/refs/heads/main/docs/demo.html) 或打开源码内的 `docs/demo.html`。选“换线复验”，图上的针号随接法变化，右上角可以导出当前接线。若视频页加载缓慢，完整源码中的 `docs/media/PinWeave.mp4` 也可直接播放。[中文字幕](docs/media/PinWeave.zh.vtt) 和[视频简介](https://807454213.github.io/PinWeave/)随片提供。
2. 运行程序需 Python 3.10 或更高版本，仅用标准库。可下载 [源码 ZIP](https://github.com/807454213/PinWeave/archive/refs/heads/main.zip) 并解压，进入包含 `pinweave` 和 `examples` 的根目录。也可以用 Git 取得源码。

```sh
git clone https://github.com/807454213/PinWeave.git
cd PinWeave
python --version
python -m pinweave demo
```

3. 打开 `out/index.html`。Windows 如只有 `py` 启动器，可将命令中的 `python` 换成 `py -3`。macOS 或 Linux 常用 `python3`。演示中包含故意设置的故障，`demo` 返回 0 表示报告生成成功。自动化检查请用 `check`。

### 先看结果，再看依据

```sh
python -m pinweave inspect examples/netlists/NodeB.json --ref J1
python -m pinweave check examples/harness.json -c revision -o out/revision
python -m pinweave check examples/harness.json -c repaired -o out/repaired
```

第一条可查到 `J1.3  UART_TX  H1.4`。第二条应返回 1，并列出以下关键信息。第三条独立检查已换位的线束，返回 0。

```text
FAIL    revision    外设换版，沿用旧线束   通过 4   冲突 2   待核 0   空位 0
  W03  J1.3 → J1.3   DRIVE_CLASH  两个输出直接相连，存在驱动冲突
  W04  J1.4 → J1.4   NO_DRIVER  两端均为输入，缺少驱动源
  对照 straight   2 个针位变化   2 根线有变化
    B.3  UART_RX → UART_TX  同网端点变化
    B.4  UART_TX → UART_RX  同网端点变化
  只需移动 B 端 2 根线。候选已逐线复验，实际接线前仍须核对针号。
  W03 B.3 → B.4  W04 B.4 → B.3   复验 PASS
```

`-o` 指定的目录包含三个文件。重复运行会替换这三个同名报告，建议使用专门的输出目录。

| 文件 | 用途 |
| --- | --- |
| `index.html` | 可离线打开的单文件，含线序图、同网端点、原始与候选接法、改版对照、手动试接和打印 |
| `wiring.csv` | 带 UTF-8 BOM 的接线表。原始接线、候选和未接针位分别列出 |
| `report.json` | 案例、输入摘要、逐线规则、针位变化、候选复验和试接矩阵。加 `--json` 也能将结果送到标准输出 |

## 九个可运行的测试案例

下表每一行都可在源码根目录独立运行。退出码始终对应**输入的原始线束**。0 通过，1 存在冲突，2 输入或采集错误，3 资料不足须复核。多个案例同时检查时，冲突优先于待核。

| 命令 | 预期结果与退出码 | 核对重点 |
| --- | --- | --- |
| `python -m pinweave check examples/harness.json -c straight` | PASS · 0 | 直通六根均通过，无需换位 |
| `python -m pinweave check examples/harness.json -c revision` | FAIL · 1 | B.3、B.4 改版。W03 输出冲突、W04 无驱动，互换两根后复验 PASS |
| `python -m pinweave check examples/harness.json -c repaired` | PASS · 0 | 独立输入交叉线束，与上行候选的复验一致 |
| `python -m pinweave check examples/harness.json -c power` | FAIL · 1 | W01、W02 均报 POWER_GND，交换后复验 PASS |
| `python -m pinweave check examples/harness.json -c voltage` | FAIL · 1 | W01、W05、W06 报 VOLTAGE，无兼容换位 |
| `python -m pinweave check examples/harness.json -c missing` | FAIL · 1 | 两端 6 脚漏接，五根已接的线均通过，整例仍失败 |
| `python -m pinweave check examples/harness.json -c duplicate` | FAIL · 1 | W05、W06 重占 B.5，B.6 空缺，暂停换位 |
| `python -m pinweave check examples/harness.json -c unknown` | REVIEW · 3 | W05 缺少外设 CLK 声明，不出具通过结论 |
| `python -m pinweave check examples/harness.json -c locked` | FAIL · 1 | W03 锁定在 B.3，当前约束无解 |

异常输入可运行 `python -m pinweave inspect examples/netlists/NodeB.json --ref J99`，应返回 2 并列出可用位号。用以下命令批量核对预期结果，成功时两条命令均返回 0。

```sh
python tools/acceptance.py
python -m unittest discover -v
```

## 直接使用嘉立创 EDA 专业版

实时路径在 Windows 和嘉立创 EDA 专业版 **4.1.128** 上实测。请保存工程，启动匹配版本的桌面客户端，使用可打开本地工程的半离线或全离线模式，确认 `lceda-pro` 位于 PATH。也可在采集命令末尾加 `--eda "客户端可执行文件路径"`。只做离线复现时不需要 EDA。

```sh
lceda-pro doctor
python -m pinweave check examples/harness.json -c revision --live -o out/live
python tools/verify_eda.py
python tools/acceptance.py --live
```

`--live` 打开已保存的工程副本，连同对照版一起采集。上面第二条仍应返回 1。后两条分别核对 **4 张图、64 个元件引脚**，以及 **9 个案例** 实时与离线的差异，均应返回 0。采集失败会停止检查，不会回退到历史网表。

## 目标验收表

| 立项目标 | 实现与实测 | 证据 |
| --- | --- | --- |
| 接入 .eprj3 与 JLCEDA 网表 | 两个自建工程，四份独立原理图。取数前等待就绪，双读取，逐脚比对 64/64 一致 | [CLI 读取代码](pinweave/read_eda.js) · [复核记录](docs/evidence/eda.json) |
| 逐线可追溯 | 位号、实际针号、网名、同网端点和人工约定同屏呈现。可搜索、定位和导出 | [网表解析](pinweave/netlist.py) · [接口约定](examples/harness.json) |
| 发现电源、地、方向、功能、电压及拓扑风险 | 直通、极性、换脚、过压、漏接、重复、资料不完整及锁脚的结论符合样例 | [规则](pinweave/rules.py) · [逐项记录](docs/evidence/acceptance.json) |
| 改版回归及最少移动端子 | 改动 B.3 与 B.4。两根端子移动后全线复验，结果等于独立线束。无解时给出证据，有同优解时列两例 | [比较与复验](pinweave/engine.py) · [穷举对照测试](tests/test_matching.py) |
| 复现与交付 | 中文文档、离线报告、CSV、JSON、四种退出码、批量验收脚本 | [命令行测试](tests/test_cli.py) · [验收脚本](tools/acceptance.py) · [开发记录](https://github.com/807454213/PinWeave/commits/main/) |
| 项目演示 | 00:16 原理图取数，00:53 冲突定位，01:29 换位复验，01:49 手动试接，02:00 反例，02:37 验收与限制 | [分章节播放](https://807454213.github.io/PinWeave/) · [原始 MP4](docs/media/PinWeave.mp4) · [在线试接](https://807454213.github.io/PinWeave/demo.html) |

## 适用边界

当前检查两端点对点、同针数、要求全接的一条线束，每个接口最多 128 针。示例为原理图级接口转接板，未做 PCB 布线或实物打样。缺少资料会降为待核，多针同网需人工复核。换位以 A 端不动、只改变 B 端为前提。图示按针号排列，不表示插头的观察方向。

电压区间是用户给出的接口约定。工具不推断器件额定值，不检查门限、电流、绝缘、阻抗、时序、连接器机械兼容性和线材规格，也不替代实物通断与极性检查。参见 [使用指南](docs/guide.md) 和 [示例工程说明](examples/README.md)。

原创程序采用 [MIT](LICENSE) 许可。演示资料、器件库和厂商资料的范围见 [NOTICE](NOTICE.md)。
