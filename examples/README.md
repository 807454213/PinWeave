# 两个可编辑的嘉立创 EDA 工程

这组接口转接板供线序复核使用。两个工程各有两份独立的原理图。请选择表中的**原理图名称**，图页名都叫 P1。

| 目录下的工程 | 原理图 | J1 的 1 → 6 脚 | 用途 |
| --- | --- | --- | --- |
| [PinWeave-Host-A](eda/PinWeave-Host-A) | Host33 | BUS_3V3 · GND · HOST_TX · HOST_RX · I2C_SCL · I2C_SDA | 主控参考 |
| 同上 | Host50 | BUS_5V · GND · HOST_TX · HOST_RX · I2C_SCL · I2C_SDA | 模拟换成 5 V 供电和总线上拉 |
| [PinWeave-Node](eda/PinWeave-Node) | NodeA | VIN · DGND · UART_RX · UART_TX · CLK · DATA | 外设原版 |
| 同上 | NodeB | VIN · DGND · UART_TX · UART_RX · CLK · DATA | 外设改版，H1 不变 |

## 复核路径

1. 用嘉立创 EDA 专业版打开对应目录中与目录同名的 `.eprj3` 文件。应保留整个目录结构。
2. 打开指定的原理图和图页，定位 J1。J1 是线束侧的六针 XH 连接器，H1 是本地排针。按针号核对同名网络，不按屏幕左右顺序推断方向。
3. 从原理图导出 JLCEDA 格式网表，与 [netlists](netlists) 下的文件比对。比较依据为位号、实际脚号和网络。工程标识、属性顺序等会随环境变化。
4. 特别检查 NodeB，J1.3 应与 H1.4 同网，J1.4 应与 H1.3 同网。Host50 中 R1.1 和 R2.1 应连接 BUS_5V。

这些工程在嘉立创 EDA 专业版 4.1.128 中新建，使用系统器件 C144397、C124380、C14663 和 C25900。器件库中的符号、封装及制造商资料归各自权利人。原理图中的器件用于展示接口连接，未设计 PCB 布线。默认空 PCB、面板不参与检查。不要把电压反例接上实物。

`netlists` 为桌面客户端实际导出的 JLCEDA 2.0.0 网表，按 JSON 排版存储。电压、信号方向和用途由外部接口约定提供，网表只能证明连通关系。
