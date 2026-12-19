# PinWeave 线序镜

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Python 标准库读取网表并生成单文件 HTML。浏览器内用原生 JavaScript 和 SVG 展示线路，整份报告可离线携带。

## Users

联调两块板的硬件工程师、复核改版的同事和需要复现实例的评审人员。

## Product Purpose

从实际网表和接口约定检查一条点对点线束。每个判断都应能回溯到位号、引脚、同网端点和声明的电压或功能。

## Operating Context

检查者手边有主控与外设原理图、旧线束的针脚对应关系和器件参数。先复查原始线束，再决定能否换位，最后按实物复核。工具不会下单、连设备或修改用户电路。

## Evidence on Hand

两个 .eprj3 文件夹工程、四张原理图与四份 JLCEDA 网表位于 examples 目录。九种情况覆盖改版、资料不全、换线无解和结构错误等场景。

## Product Principles

- 把原始输入、可验证的候选、手动试验分开。
- 端点没有证据时保留疑问。
- 提供能用命令行复现的结果。
- 冲突不能只用颜色表达。
