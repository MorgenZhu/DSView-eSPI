# eSPI 解码器协议支持矩阵

- 依据规范：Intel **eSPI Base Specification R1.5**（文档号 327432-005，2022-05）
- 分析对象：`eSPI/pd.py`（DSView `api_version = 3`，兼容 Python 3.6）
- 范围说明：以下均为**仅修改解码器、未修改 DSView 程序**前提下的能力。

图例：✅ 支持　◐ 部分支持 / 仅原始显示或告警　❌ 不支持

## 1. 总览

| 项目 | 支持情况 |
|---|---|
| 命令 Opcode | ✅ Table 3 全部标准命令（16 个固定 Opcode + Short 命令 4 类有效编码） |
| 目标寄存器 | ✅ R1.5 定义的 9 个寄存器全部做字段解码（`004h`、`008h`、`010h`、`020h`、`030h`、`040h`、`044h`、`048h`、`04Ch`） |
| 其他寄存器/平台寄存器 | ◐ 仅显示原始 32 位值，不做字段解析 |
| 链路层 | ✅ Single / Dual / Quad I/O、TAR、WAIT_STATE、CRC-8、NO_RESPONSE、In-band RESET、auto 模式跟踪 |
| 响应与状态 | ✅ ACCEPT / DEFER / NON_FATAL_ERROR / FATAL_ERROR / NO_RESPONSE、Response Modifier、RSP RSV、16 位 STS 定义位 |
| 通道 | ✅ Peripheral、Virtual Wire、OOB（SMBus block write）、Flash Access（含 RPMC 1/2 与 Target/Controller Attached 完成包） |
| 保留/平台特定协议扩展 | ❌ 不解析，遇到未知 Opcode/Cycle Type 会告警并停止当前帧 |

## 2. 链路层与帧级解析

| 功能 | 状态 | 说明 |
|---|---|---|
| Command Phase / Response Phase | ✅ | 命令、响应、TAR、WAIT_STATE、Status、CRC 全流程解析 |
| Single / Dual / Quad I/O | ✅ | 三种模式的位序、字节重组、双/四线数据相位；Quad 需要绑定 `IO[2]`、`IO[3]`，否则报错 |
| TAR | ✅ | 固定 2 个串行时钟（与 I/O 模式无关） |
| WAIT_STATE | ✅ | 支持连续多个 `0F`；不参与响应 CRC；逐行显示并统计次数 |
| CRC-8（多项式 07h、初值 00h、MSB 先） | ✅ | 命令与响应均计算并校验；不匹配在 `Memo` 告警；`CRC` 列只显示数值 |
| 响应码 | ✅ | `ACCEPT(8)`、`DEFER(1)`、`NON_FATAL_ERROR(2)`、`FATAL_ERROR(3)`、`WAIT_STATE(F)`、`NO_RESPONSE(FF)`；其他低 4 位值显示为 `RESERVED_CODE_0xX` |
| Response Modifier（RSP[7:6]） | ✅ | 对 GET_STATUS+ACCEPT 解析 0=No append、1=Peripheral completion、2=VW packet、3=Flash completion；非法使用给出告警 |
| RSP RSV（RSP[5:4]） | ✅ | 显示并在非 0 时告警 |
| Status（STS，16 位） | ✅ | 定义位 BIT0–9、BIT12、BIT13 全部逐位显示（0/1 都显示）；保留位 BIT10/11/14/15 不占行显示，但置位时在 `Memo` 告警 |
| NO_RESPONSE | ✅ | 支持全 `FF` 字节及数据线保持高电平的无响应判定；不解析 Status/CRC |
| In-band RESET（`FFh`） | ◐ | 识别命令、统计 16 时钟保持阶段并检查时钟数（≠16 告警）、不解析 CRC/响应；不校验保持阶段 I/O 是否全为高电平 |
| `ALERT#` / `RESET#` 可选通道 | ✅ | 记录 Alert/Reset 事件；Single 模式下 CS# 有效时 `IO[1]` 为低也会标注 Alert；`RESET#` 或 In-band RESET 在 auto 模式下恢复 Single |
| auto I/O 模式跟踪 | ✅ | 从 Single 开始，依据 SET_CONFIGURATION 偏移 `008h` 的 `I/O Mode Select[27:26]` 在 CS# 撤销后切换；Quad 缺通道时不切换并告警 |
| 起始/结束异常 | ◐ | 从帧中间开始、帧提前结束、TAR/响应缺失、响应 CRC 后多余时钟等会给出 Warning/解析停止提示 |

## 3. 命令 Opcode（Table 3）

| 命令 | Opcode 编码 | 状态 | 解析内容 |
|---|---|---|---|
| `PUT_PC` | `00h` | ✅ | 命令携带 Peripheral Channel 数据包（写请求、Message、Completion 等）；响应无负载 |
| `GET_PC` | `01h` | ✅ | 命令无负载；响应解析 Peripheral Channel 数据包 |
| `PUT_NP` | `02h` | ✅ | 命令携带 Peripheral Channel 非投递请求；ACCEPT 视为 connected completion 并解析响应包 |
| `GET_NP` | `03h` | ✅ | 命令无负载；响应解析 Peripheral Channel 数据包 |
| `PUT_IORD_SHORT` | `40h–43h`（`C1C0` = `00`/`01`/`11`） | ✅ | 1/2/4 字节 Short I/O Read；16 位地址；响应数据；`C1C0=10b` 为保留编码，告警并停止帧 |
| `PUT_IOWR_SHORT` | `44h–47h` | ✅ | 1/2/4 字节 Short I/O Write；16 位地址 + 写数据 |
| `PUT_MEMRD32_SHORT` | `48h–4Bh` | ✅ | 1/2/4 字节 Short Memory Read 32；32 位地址；响应数据 |
| `PUT_MEMWR32_SHORT` | `4Ch–4Fh` | ✅ | 1/2/4 字节 Short Memory Write 32；32 位地址 + 写数据 |
| `PUT_VWIRE` | `04h` | ✅ | Virtual Wire 包解析（Count、Index/Data 各组） |
| `GET_VWIRE` | `05h` | ✅ | 命令无负载；响应解析 Virtual Wire 包 |
| `PUT_OOB` | `06h` | ✅ | OOB（Tunneled SMBus）消息解析 |
| `GET_OOB` | `07h` | ✅ | 命令无负载；响应解析 OOB 消息 |
| `PUT_FLASH_C` | `08h` | ✅ | 命令携带 Flash Access Completion 包（Controller Attached 模式） |
| `GET_FLASH_NP` | `09h` | ✅ | 命令无负载；响应解析 Flash Access 请求包（Controller Attached 模式） |
| `PUT_FLASH_NP` | `0Ah` | ✅ | 命令携带 Flash Access 请求包（Target Attached 模式）；ACCEPT 时解析响应中的 completion |
| `GET_FLASH_C` | `0Bh` | ✅ | 命令无负载；响应解析 Flash Access Completion（Target Attached 模式） |
| `GET_STATUS` | `25h` | ✅ | 响应解析 Status；ACCEPT + Response Modifier 1/2/3 时解析追加的 PC Completion / VW 包 / Flash Completion |
| `SET_CONFIGURATION` | `22h` | ✅ | 16 位寄存器地址 + 1 DW 写数据；寄存器字段解码；auto 模式更新 I/O Mode |
| `GET_CONFIGURATION` | `21h` | ✅ | 16 位寄存器地址；响应读取 1 DW 并寄存器字段解码 |
| `RESET` | `FFh` | ✅ | In-band RESET（见第 2 节） |
| 其他保留/未定义 Opcode | — | ❌ | 告警 `Unsupported/unknown command opcode` 并停止该帧解析 |

## 4. Peripheral Channel（Channel 0）

| Cycle Type | 编码 | 状态 | 解析内容 / 限制 |
|---|---|---|---|
| Memory Read 32 | `00h` | ✅ | Cycle Type、Tag、Length（0 解析为 4096 字节）、32 位 Address |
| Memory Write 32 | `01h` | ✅ | Cycle Type、Tag、Length、32 位 Address、全部写数据 |
| Memory Read 64 | `02h` | ✅ | Cycle Type、Tag、Length、64 位 Address；未校验地址高 32 位不得全 0 的规范约束 |
| Memory Write 64 | `03h` | ✅ | Cycle Type、Tag、Length、64 位 Address、全部写数据；同一规范约束未校验 |
| Message | `10h`/`12h`…（`0001r2r1r0 0`） | ◐ | 解析 Routing（非 0 告警）、Tag、Length、Message Code、4 个 Message Specific Byte；定义的消息码 LTR（`01h`）完整解析 RQ/RSV/LS/LV/延迟/保留字节；其他 Message Code 标注 Reserved 并显示 4 个 Specific 原始字节，无进一步语义 |
| Message with Data | `11h`/`13h`…（`0001r2r1r0 1`） | ◐ | 同上，并解析 Message Length 指定的全部 Data 载荷 |
| Successful Completion Without Data | `06h` | ✅ | Cycle Type、SC=ONLY、Tag、Length（必须 0，否则告警） |
| Successful Completion With Data | `09h/0Bh/0Dh/0Fh` | ✅ | Split P1P0（MIDDLE/FIRST/LAST/ONLY）、Tag、Length、全部 Data；`0` 长度解析为 4096 字节 |
| Unsuccessful Completion Without Data | `08h/0Ah/0Ch/0Eh` | ✅ | Split P1P0、Tag、Length（必须 0）；P1=0 的保留编码告警 |
| 其他 Peripheral Cycle Type | — | ❌ | 告警 `Unknown Peripheral channel cycle type` 并停止该帧 |

### 4.1 Message / LTR 字段

| 字段 | 状态 | 说明 |
|---|---|---|
| Routing `r2r1r0` | ✅ | 0 为 Local；非 0 告警 Reserved |
| Message Code | ✅ | `01h` = LTR；其他显示为 Reserved |
| LTR Requirement（RQ） | ✅ | BIT7 |
| LTR Reserved（RSV） | ✅ | BIT6:5，非 0 告警 |
| LTR Latency Scale（LS） | ✅ | BIT4:2；比例值 1/32/1024/32768/1048576/33554432 ns |
| LTR Latency Value（LV） | ✅ | LV[9:8] 在 BIT1:0 + 下一字节 LV[7:0] |
| LTR 计算延迟 | ✅ | LV × LS；RQ=0 显示 N/A |
| LTR Reserved Bytes | ✅ | 最后两字节，非 0 告警 |

## 5. Virtual Wire Channel（Channel 1）

| 项目 | 状态 | 解析内容 / 限制 |
|---|---|---|
| PUT_VWIRE / GET_VWIRE 包 | ✅ | Tag/Length 不适用于 VW 包；解析 Virtual Wire Count[5:0] 与 reserved[7:6]（非 0 告警）；组数 = Count+1 |
| Index `0–1`（Interrupt） | ✅ | IRQ 线号（Index×128 + Data[6:0]）、Level（Data[7]，assert/deassert）、原始 Data |
| Index `2–7`（System Event） | ✅ | Valid[7:4] / Level[3:0] 及每个有效信号名与值：SLP_S3#/S4#/S5#、SUS_STAT#/PLTRST#/OOB_RST_WARN、OOB_RST_ACK/WAKE#/PME#、TARGET_BOOT_LOAD_DONE/ERROR_FATAL/ERROR_NONFATAL/TARGET_BOOT_LOAD_STATUS、SCI#/SMI#/RCIN#/HOST_RST_ACK、HOST_RST_WARN/SMIOUT#/NMIOUT# |
| Index `8–63`（Reserved） | ◐ | 显示为 Reserved 和原始 Data，不做语义解析 |
| Index `64–127`（Platform specific） | ◐ | 显示为 Platform-specific 和原始 Data；规范未定义具体格式 |
| Index `128–255`（GPIO Expander） | ✅ | Valid[7:4] / Level[3:0]，逐位显示有效 GPIO0–GPIO3 名称和值 |
| 原始字节显示 | ✅ | Count + 所有 Index/Data 字节完整显示在 `Data` 列，最多 8 字节/行 |
| 跨帧状态/Timing 事件 | ❌ | 不维护各虚拟线的历史状态，不做 Virtual Wire 时序事件推断 |

## 6. OOB（Tunneled SMBus）Channel（Channel 2）

| 项目 | 状态 | 解析内容 / 限制 |
|---|---|---|
| OOB Cycle Type | ✅ | 仅支持规范定义的 `21h`（OOB Tunneled SMBus Message）；其他值告警并停止帧 |
| Tag / Length | ✅ | 解析 Tag、Length（0→4096 字节） |
| SMBus Target Address | ✅ | 地址字节 `[7:1]` 7-bit 地址、BIT0 R/W#；BIT0 非 0 告警 |
| SMBus Command | ✅ | `0Fh` 标注为 MCTP，其他标注 Generic SMBus block write，并显示命令字节 |
| SMBus Byte Count | ✅ | 解析计数字节；与 OOB Length 一致性检查 |
| SMBus Data | ✅ | 按 Byte Count 解析，原始数据在 `Data` 列完整显示，同时在 `Details` 显示 `SMBus Data`（每行最多 8 字节） |
| Optional PEC | ◐ | 按 Length 与 Byte Count 推断并显示 PEC 值；**不校验 PEC 正确性** |
| Length/截断/多余字节告警 | ✅ | OOB Length 不匹配、SMBus payload 截断、payload 后多余字节均告警 |
| MCTP 协议载荷 | ❌ | 未解析 MCTP Header/Endpoint/Message Type 等字段；仅将 Command `0Fh` 标记为 MCTP |
| 非 Block Write SMBus | ❌ | 规范只隧道 SMBus block write；解码器也只按该格式解析 |

## 7. Flash Access Channel（Channel 3）

| Cycle Type | 编码 | 状态 | 解析内容 / 限制 |
|---|---|---|---|
| Flash Read | `00h` | ✅ | Tag、Length、32 位 Address；读取大小为 Length（0→4096）；数据在 completion 中解析 |
| Flash Write | `01h` | ✅ | Tag、Length、32 位 Address、全部写数据 |
| Flash Erase | `02h` | ✅ | Tag、LEN（含 LEN[2:0] 块大小编码）、32 位 Address；同时解码 Target Attached 与 Controller Attached 两种块大小映射；未校验 LEN 高位/地址对齐 |
| RPMC Op.1 | `0R1R0_00011`（设备 1–4 对应编码） | ◐ | 解码设备索引（1–4）、Tag、Length、全部 Data（原始字节）；不解析 RPMC Opcode / 计数字段 / 扩展状态语义 |
| RPMC Op.2 | `0R1R0_00100`（设备 1–4 对应编码） | ◐ | 解码设备索引、Tag、Length（必须 0，否则告警）；无数据；不解析 RPMC 语义 |
| Successful Completion Without Data | `06h` | ✅ | Flash/通用 Completion 解析：SC=ONLY、Tag、Length（必须 0） |
| Successful Completion With Data | `09h/0Bh/0Dh/0Fh` | ✅ | Split P1P0、Tag、Length、全部 Data |
| Unsuccessful Completion Without Data | `08h/0Ah/0Ch/0Eh` | ✅ | Split P1P0、Tag、Length（必须 0）；P1=0 的保留编码告警 |
| Flash Erase 块大小编码 | `LEN[2:0]` | ✅ | Target Attached：0=4KB、1=32KB、2=64KB、3=128KB；Controller Attached：1=4KB、2=64KB、4=128KB、5=256KB；其余标注 Reserved |
| Reserved Flash Cycle Types | `05h`、`07h`、`09h–2Fh` | ❌ | 规范保留/命令相关；解码器告警 `Unknown Flash cycle type` 并停止该帧 |
| Platform-Specific Flash Cycle Types | `30h–3Fh` | ❌ | 规范留给平台定义；解码器告警并停止该帧 |
| RPMC Completion 语义 | — | ◐ | 只按通用 Completion 显示 Tag/Length/Data；不解析 RPMC 完成包中的 Extended Status、RPMC Opcode 等字段语义 |

## 8. 目标寄存器解码（GET_CONFIGURATION / SET_CONFIGURATION）

地址按 DWord 偏移解码；表中位域为规范定义字段。寄存器字段在结果表 `Details` 列按属性逐行显示，字段名后标注 `(BITx)` / `(BITx:y)`。

| 偏移 | 寄存器名称 | 状态 | 已解码字段（BIT） | 未解码 / 说明 |
|---|---|---|---|---|
| `004h` | Device Identification | ✅ | `VersionID[7:0]`、`RSV[31:8]` | 不校验 VersionID 是否符合 R1.5 规定值 |
| `008h` | General Capabilities and Configurations | ✅ | `CRC_ChkEn[31]`、`RespModEn[30]`、`RTC_BMC[29]`、`AlertMode[28]`、`IOMode[27:26]`、`IOSupport[25:24]`、`OD_AlertSel[23]`、`OpFreq[22:20]`、`OD_AlertSup[19]`、`MaxFreq[18:16]`、`WAIT_Max[15:12]`、`Channels PC/VW/OOB/Flash[3:0]`、`RSV[7:4]`、`RSV[11:8]` | 不检查保留位是否为 0 |
| `010h` | Channel 0 Capabilities and Configurations (Peripheral) | ✅ | `MaxReadReq[14:12]`、`MaxPayloadSel[10:8]`、`MaxPayloadSup[6:4]`、`BusMaster[2]`、`Ready[1]`、`Enable[0]` | 保留位 `[31:15]/[11]/[7]/[3]` 不显示、不校验 |
| `020h` | Channel 1 Capabilities and Configurations (Virtual Wire) | ✅ | `OpMaxCount[21:16]`（含 groups 换算）、`MaxCountSup[13:8]`（含 groups 换算）、`Ready[1]`、`Enable[0]` | 保留位不显示、不校验 |
| `030h` | Channel 2 Capabilities and Configurations (OOB) | ✅ | `MaxPayloadSel[10:8]`、`MaxPayloadSup[6:4]`、`Ready[1]`、`Enable[0]` | 保留位不显示、不校验 |
| `040h` | Channel 3 Capabilities and Configurations (Flash) | ✅ | `RPMC_Op1[31:24]`、`RPMC_Cnt[23:20]`、`SharingCap[17:16]`、`MaxReadReq[14:12]`、`SharingMode[11]`、`MaxPayloadSel[10:8]`、`MaxPayloadSup[7:5]`、`EraseBlockSize[4:2]`、`Ready[1]`、`Enable[0]` | 保留位不显示、不校验；不验证 SharingMode 与 SharingCap 的组合 |
| `044h` | Channel 3 Capabilities and Configurations 2 | ✅ | `RPMC_Devices[23:22]`（+1 设备数）、`RPMC_Counters[21:16]`、`EraseBlocks[15:8]`（4KB/32KB/64KB/128KB 位图）、`MaxReadReq[2:0]` | 保留位不显示、不校验 |
| `048h` | Channel 3 Capabilities and Configurations 3 | ✅ | `Dev2 RPMC_Op1[31:24]`、`Dev2 RPMC_Cnt[23:20]` | 保留位 `[19:0]` 不显示、不校验 |
| `04Ch` | Channel 3 Capabilities and Configurations 4 | ✅ | `Dev4 RPMC_Op1[31:24]`、`Dev4 RPMC_Cnt[23:20]`、`Dev3 RPMC_Op1[15:8]`、`Dev3 RPMC_Cnt[7:4]` | 保留位不显示、不校验 |
| `000h–003h`、`00Ch–00Fh`、`014h–01Fh`、`024h–02Fh`、`034h–03Fh`、`050h–7FFh` | Reserved 区间 | ◐ | 仅显示 `Register 0xNNN=0xXXXXXXXX` 原始值 | 不做字段解析、不校验保留位 |
| `800h–FFFh` | Platform Specific 区间 | ◐ | 仅显示原始 32 位值 | 规范未定义具体字段 |

> 地址处理说明：解码器使用 `addr & 0x0FFC` 作为寄存器偏移（DWord 粒度）。未对地址低 2 位非对齐或高 4 位（`[15:12]`）做告警或拒绝。

## 9. 响应字段与状态位细节

### 9.1 响应字段

| 字段 | 状态 | 说明 |
|---|---|---|
| Response Code（RSP[3:0]） | ✅ | ACCEPT(`8`)/DEFER(`1`)/NON_FATAL_ERROR(`2`)/FATAL_ERROR(`3`)/WAIT_STATE(`F`)/NO_RESPONSE(`FF`)；其他值显示保留编码 |
| Response Modifier（RSP[7:6]） | ✅ | GET_STATUS+ACCEPT 下解析 0–3 的含义；其他命令非 0 告警 |
| Reserved（RSP[5:4]） | ✅ | 显示并在非 0 时告警 |
| WAIT_STATE 数量 | ✅ | 逐字节显示 `WAIT_STATE(0F)` 行并在最终响应行汇总次数 |
| Appended payload | ✅ | GET_STATUS 的 modifier 1/2/3 分别解析 Peripheral Completion / Virtual Wire / Flash Completion |
| Response CRC | ✅ | 校验并告警；`CRC` 列只显示值 |

### 9.2 Status（STS）位

| BIT | 名称 | 状态 |
|---:|---|---|
| 0 | `PC_FREE` | ✅ 显示 0/1 |
| 1 | `NP_FREE` | ✅ 显示 0/1 |
| 2 | `VWIRE_FREE` | ✅ 显示 0/1 |
| 3 | `OOB_FREE` | ✅ 显示 0/1 |
| 4 | `PC_AVAIL` | ✅ 显示 0/1 |
| 5 | `NP_AVAIL` | ✅ 显示 0/1 |
| 6 | `VWIRE_AVAIL` | ✅ 显示 0/1 |
| 7 | `OOB_AVAIL` | ✅ 显示 0/1 |
| 8 | `FLASH_C_FREE` | ✅ 显示 0/1 |
| 9 | `FLASH_NP_FREE` | ✅ 显示 0/1 |
| 10 | Reserved | ❌ 不占表行显示；置位时 `Memo` 告警 |
| 11 | Reserved | ❌ 不占表行显示；置位时 `Memo` 告警 |
| 12 | `FLASH_C_AVAIL` | ✅ 显示 0/1 |
| 13 | `FLASH_NP_AVAIL` | ✅ 显示 0/1 |
| 14 | Reserved | ❌ 不占表行显示；置位时 `Memo` 告警 |
| 15 | Reserved | ❌ 不占表行显示；置位时 `Memo` 告警 |

## 10. 明确不支持 / 未实现的功能

### 10.1 协议内容

- **保留/未定义命令 Opcode**：告警并停止当前帧解析。
- **Short 命令保留长度编码 `C1C0 = 10b`**：告警并停止当前帧解析。
- **保留/平台特定 Flash Cycle Type**：`05h`、`07h`、`09h–2Fh`、`30h–3Fh` 不解析，告警并停止该帧。
- **Peripheral 保留/平台特定 Cycle Type**：未在 Table 6 定义的编码告警并停止该帧。
- **OOB 非 `21h` Cycle Type**：告警并停止该帧。
- **OOB MCTP 协议层**：仅识别 SMBus Command `0Fh` 为 MCTP，不解析 MCTP Endpoint ID、Message Type、SOM/EOM、Packet Seq、IC 等 MCTP 字段。
- **OOB PEC 校验**：显示 PEC 字节但不校验 SMBus PEC 正确性。
- **非 LTR Message Code**：按 Reserved 显示 Message Code 和 4 个 Message Specific 原始字节，不提供其他 Message 语义（R1.5 也只定义了 LTR）。
- **RPMC 内部语义**：RPMC Op.1/Op.2 的请求载荷与 RPMC Completion 的扩展状态/RPMC 字段仅作为原始数据或通用 Completion 显示，不逐字段解析。
- **Virtual Wire 时序事件与状态保持**：只逐帧解析 Valid/Level/Data，不跟踪跨帧电平状态，不推断脉冲/时序事件。
- **保留/平台特定目标寄存器**：仅原始值显示，不解析寄存器字段。

### 10.2 规范约束 / 一致性校验未实现

以下规范要求/错误条件**不会**被解码器完整校验（解码器主要做字段解析和少量帧内一致性告警）：

- 不校验目标队列流控语义（GET 时无 AVAIL、PUT 时无 FREE、GET_STATUS 后队列状态变化等）。
- 不校验缓冲/事务大小约束：MPS/MRRS 限制、4 KB 边界、自然对齐、Maximum WAIT STATE 次数限制等。
- 不校验 Short I/O 与 Short Memory 不得跨越 DWord 地址边界的约束。
- 不校验 64 位 Memory Read/Write 的高 32 位地址不得全 0 的约束。
- 不校验 Flash Erase 地址按块大小对齐、`Length` 高位是否有效等约束。
- 不校验 `CRC Checking Enable` 配置位对 CRC 校验的开关作用；解码器始终计算并比较 CRC 并在不匹配时告警。
- 不校验 `GET_CONFIGURATION` / `SET_CONFIGURATION` 访问保留寄存器、读写属性（RO/RW）或保留位必须为 0 等约束。
- 不校验 Response Code / Response Modifier / Reserved 位组合在特定命令下是否合法的所有情形（部分组合有告警）。
- 不校验事务排序规则（Posted/Non-Posted 顺序）、Tag 重用/匹配关系、拆分 Completion 的分片完整性。
- 不做电气/时序参数测量（建立/保持时间、tSLAZ、tSHQZ 等），仅采样 CLK 上升沿并进行协议字段解码。
- In-band RESET 只检查保持阶段时钟数量（预期 16），不校验保持阶段 I/O 数据线是否全高。

## 11. 与标准 DSView 的兼容性限制

以下属于 DSView 宿主程序限制，解码器未修改 DSView，因此当前保持如下行为：

- 波形行名称为 `eSPI_Bus bits`（保留 `bit` 关键字，避免被 DSView 作为协议表列显示）。
- 协议结果表为 6 列：`OpCode/Response | Details | Data | STS | CRC | Memo`；`Details` 每个属性独立占一行，单元格不支持多行换行。
- 波形 `eSPI_Bus bits` 字段颜色只能使用 DSView 固定 16 色调色板近似色；精确自定义 RGB、仅解码行 2x 高度、长方形+固定虚线段等效果需要修改 DSView 程序，当前未实现。
