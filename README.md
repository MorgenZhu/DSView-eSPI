# DSView eSPI 协议解码器

基于 Intel **eSPI Base Specification R1.5** 实现的 DSView 协议解码器。仅修改解码器本身，不修改 DSView 程序。

## 文件

- `__init__.py`：DSView 解码器模块入口（`from .pd import Decoder`）。
- `pd.py`：解码器实现（`api_version = 3`，兼容 DSView 内置 Python 3.6）。
- `README.md`：本说明。
- `HISTORY.md`：`V1.0` 之后的变更历史记录。

## 兼容的 DSView 版本

- 已在 **DSView 1.3.2（Windows）** 上测试通过。
- 使用 DSView 标准协议解码器接口 `api_version = 3`，面向内置 Python 3.6 环境。
- 不依赖任何 DSView 补丁或修改；适用于支持该解码器接口的标准 DSView。

## 安装

1. 将整个 `eSPI` 文件夹复制到 DSView 安装目录的 `decoders` 目录下。
   - Windows 默认路径：`C:\Program Files\DSView\decoders\eSPI`（需要管理员权限写入）。
2. 重启 DSView。
3. 在“解码”面板中搜索 `eSPI`（或 id `espi`）并添加。

## 使用

### 通道

| 通道 | 必选 | 说明 |
|---|---|---|
| `CLK` | 是 | eSPI 串行时钟（在 CS# 有效期间的上升沿采样） |
| `CS#` | 是 | 片选信号（默认低有效，可配置） |
| `IO[0]` | 是 | 数据线 I/O[0]（Single 模式命令/COTI） |
| `IO[1]` | 是 | 数据线 I/O[1]（Single 模式响应/CITO，空闲时可作 Alert） |
| `IO[2]` | 否 | Quad I/O 必需 |
| `IO[3]` | 否 | Quad I/O 必需 |
| `ALERT#` | 否 | Alert 引脚（低有效），标注 Alert 事件 |
| `RESET#` | 否 | eSPI Reset 引脚（低有效），标注复位事件并在 auto 模式下清除已识别模式（后续帧重新自动识别） |

### 参数

| 参数 | 取值 | 默认 | 说明 |
|---|---|---|---|
| `io_mode` | `single` / `dual` / `quad` / `auto` | `single` | 固定 I/O 模式；`auto` 在尚未确定模式时按帧自动识别 Single/Dual/Quad（选择命令 Opcode 已知、命令 CRC 正确、响应完整且响应 CRC 正确的模式），也跟随 `SET_CONFIGURATION`（偏移 `008h`，位 `[27:26]`）在 CS# 撤销后切换；In-band RESET 或 `RESET#` 后清除模式，后续帧重新自动识别 |
| `cs_polarity` | `active-low` / `active-high` | `active-low` | 片选有效电平 |
| `display_profile` | `compact` / `full` | `compact` | 显示档位。`compact`：STS 只保留 `0xXXXX` 主行、Details 省略默认 `RSP Mod/RSV/WAIT_STATE/Delay` 行、波形 Data 按 8 字节块标注，大幅减少协议表行数和注解数；`full`：保持全部明细（STS 12 位逐行展开、逐字节波形 Data 等） |

### 结果查看

解码结果可在 **协议列表查看器** 和波形区的 `eSPI_Bus bits` 行查看：

- 协议列表列：`eSPI: OpCode/Response | eSPI: Details | eSPI: Data | eSPI: ASCII | eSPI: STS | eSPI: CRC | eSPI: ERROR/WARING`（DSView 会固定加上 `<解码器 name>: ` 前缀）
- `Details` 每个属性单独占一行，寄存器字段名后带 `(BITx)` / `(BITx:y)` 位域标注。`compact` 档位下省略仅表示默认状态的 `RSP Mod=`、`RSP RSV=`、`RSP WAIT_STATE=`、`RSP Delay=` 行；`full` 档位显示全部行。协议解析、CRC 校验和错误告警规则在所有档位下完全相同。
- 默认 `display_profile=compact` 用于降低内存占用和解析耗时：`Data` / `ASCII` 列仍完整保留（它们与 `Data` 行共用行数，不额外增加行数）；波形区 `eSPI_Bus bits` 的 Data 数据块按每 8 字节一个注解显示（`Data[0..7]` 等），不再逐字节标注；需要逐位 STS 和逐字节波形时切换到 `full`。
- `Data` 显示全部原始字节，每行最多 8 字节：`00~07:AA BB ...`、`08~15:...`、`16~23:...` 等（冒号后不留空格以适配列宽，保证 8 字节单行显示）。
- `ASCII` 列与 `Data` 列逐行对应，把同一行最多 8 字节转换为可打印 ASCII 字符：`20h–7Eh` 原样显示，其余字节显示为 `.`（例如 `24 43 50 44 20 00 00 00` 显示为 `$CPD ...`）；单元格首尾保留与其他非 `Data` 列相同的 2 个空格。没有数据的行显示为空。
- `STS` 响应主行显示 `0xXXXX`；`display_profile=full` 时从下一行起按 bit 序号从高到低显示 12 个有效状态位（`STS[13]`、`STS[12]`、`STS[9]` … `STS[0]`；BIT10/11/14/15 为保留位不显示）；`compact`（默认）只保留 `0xXXXX` 主行，不展开位行。保留位被置位时两种档位都会在 `ERROR/WARING` 列告警。
- `CRC` 列只显示当前命令或响应的 CRC 十六进制值（如 `3F`、`A7`）；不匹配时在 `ERROR/WARING` 列告警。
- `ERROR/WARING`（原 `Memo` 列）显示告警、错误和备注。列名使用 `WARING` 而非 `WARNING`，是因为 DSView 会自动隐藏标题包含 `warning`（不区分大小写）或 `bit` 的注解行，完整拼写 `ERROR/WARNING` 会使该列从协议结果表中消失。
- 波形区显示单行 `eSPI_Bus bits` 彩色字段块（命令、地址、数据、CRC、TAR、响应、STS、事件等）。
- **解码结果搜索（DSView 1.3.2 的行为）**：协议表底部的 `查找` 框只搜索当前“过滤列”，不会跨列搜索。过滤列默认为第一列 `eSPI: OpCode/Response`；单击表格中任意其他列的单元格后，过滤列会静默切换为该列（例如点击 `Details` / `STS` / `ERROR/WARING` 列后再搜索 `GET_FLASH_C` 会得到 0 条匹配）。正确用法：先单击目标列中的任意单元格，再单击 `查找` 输入内容并按 Enter 提交，然后点击输入框两侧的 `<` / `>` 按钮执行搜索和跳转（仅按 Enter 只会把匹配数显示为 `...`，不会立即执行搜索）。`eSPI_Bus bits` 是仅波形显示行，不参与表格搜索，因此波形上的红色 `ERR:...` 标签无法在表格中直接搜到，应改搜对应列的表格文本（如 `ERROR/WARING` 列的 `Flash payload invalid` 或 `After TAR`）。跨列/全表搜索需要修改 DSView 本身。

### 解码器选项

- 注解行共 8 个：`OpCode/Response`、`Details`、`Data`、`ASCII`、`STS`、`CRC`、`ERROR/WARING`、`eSPI_Bus bits`，加上最上方整个解码器的显示开关，共 9 个眼睛开关。
- 第一个眼睛开关是整个解码器在波形区的显示开关，标签为 `eSPI`（解码器 `name = 'eSPI'`，同时用于在解码器列表中显示和搜索）。
- 信号通道选择和参数设置位于这些开关之后。
- `eSPI_Bus bits` 标题含 `bit`，DSView 默认将其仅作为波形显示行，不加入协议结果表列。

## 支持的解码功能

### 链路层与帧级

- Single / Dual / Quad I/O 模式，Dual/Quad 下 TAR 仍固定为 2 个串行时钟。
- `auto` I/O 模式跟踪（`SET_CONFIGURATION` 偏移 `008h` 的 `I/O Mode Select[27:26]`）。
- CS# 帧边界、Command Phase、TAR、Response Phase。
- WAIT_STATE（可连续多个，不参与响应 CRC）。
- CRC-8 校验（多项式 `07h`、初值 `00h`、MSB 先）；命令和响应的 CRC 均计算并检查，不匹配在 `ERROR/WARING` 列告警。
- 响应码：`ACCEPT(8)`、`DEFER(1)`、`NON_FATAL_ERROR(2)`、`FATAL_ERROR(3)`、`WAIT_STATE(F)`、`NO_RESPONSE(FF)`。
- Response Modifier（`RSP[7:6]`）和 RSV（`RSP[5:4]`）解析；GET_STATUS + ACCEPT 时支持追加的 Peripheral Completion / Virtual Wire / Flash Completion。
- Status（STS）16 位字段：解析并显示 BIT0–BIT9、BIT12、BIT13 共 12 个有效位；BIT10/11/14/15 保留位检查告警。
- NO_RESPONSE（全 `FF` 或响应阶段数据线保持高电平）。
- In-band RESET（`FFh`）：不计 CRC/响应，检查 16 时钟保持阶段。
- 可选 `ALERT#` / `RESET#` 事件；Single 模式下 CS# 有效时 `IO[1]` 为低标注 Alert。
- 帧从中间开始、响应缺失、尾部多余时钟等异常会给出告警；单帧解析错误只终止当前 CS# 帧，后续帧继续解析。

### 支持的命令

| 命令 | 编码 | 说明 |
|---|---|---|
| `PUT_PC` | `00h` | Peripheral Channel 数据包（写请求、Message、Completion 等） |
| `GET_PC` | `01h` | 响应解析 Peripheral Channel 数据包 |
| `PUT_NP` | `02h` | Peripheral Channel 非投递请求；ACCEPT 响应解析 connected completion |
| `GET_NP` | `03h` | 响应解析 Peripheral Channel 数据包 |
| `PUT_IORD_SHORT` | `40h–43h` | Short I/O Read，长度 1/2/4 字节，16 位地址 |
| `PUT_IOWR_SHORT` | `44h–47h` | Short I/O Write，长度 1/2/4 字节，16 位地址 + 数据 |
| `PUT_MEMRD32_SHORT` | `48h–4Bh` | Short Memory Read 32，长度 1/2/4 字节，32 位地址 |
| `PUT_MEMWR32_SHORT` | `4Ch–4Fh` | Short Memory Write 32，长度 1/2/4 字节，32 位地址 + 数据 |
| `PUT_VWIRE` | `04h` | Virtual Wire 包 |
| `GET_VWIRE` | `05h` | 响应解析 Virtual Wire 包 |
| `PUT_OOB` | `06h` | OOB（Tunneled SMBus）消息 |
| `GET_OOB` | `07h` | 响应解析 OOB 消息 |
| `PUT_FLASH_C` | `08h` | Flash Access Completion（Controller Attached 模式） |
| `GET_FLASH_NP` | `09h` | 响应解析 Flash Access 请求（Controller Attached 模式） |
| `PUT_FLASH_NP` | `0Ah` | Flash Access 请求（Target Attached 模式），ACCEPT 响应解析 completion |
| `GET_FLASH_C` | `0Bh` | 响应解析 Flash Access Completion（Target Attached 模式） |
| `GET_STATUS` | `25h` | 读取 Status；支持 Response Modifier 追加数据包 |
| `GET_CONFIGURATION` | `21h` | 读取目标配置寄存器（16 位地址 + 1 DW） |
| `SET_CONFIGURATION` | `22h` | 写入目标配置寄存器（16 位地址 + 1 DW） |
| `RESET` | `FFh` | In-band RESET |

### Peripheral Channel（Channel 0）

- Memory Read 32 / Memory Write 32 / Memory Read 64 / Memory Write 64。
  - 解析 Cycle Type、Tag、Length（`0` 解析为 4096 字节）、32/64 位 Address；写请求解析全部写数据。
- Message / Message with Data（`10h–1Fh` 的编码范围）。
  - 解析 Routing、Message Code、4 个 Message Specific Byte；LTR（Message Code `01h`）进一步解析 RQ、RSV、Latency Scale、Latency Value、计算延迟和保留字节；Message with Data 解析全部载荷。
  - 其他 Message Code 显示为 Reserved 和原始 Specific 字节，不提供进一步语义。
- Successful Completion Without Data（`06h`）。
- Successful Completion With Data（`09h/0Bh/0Dh/0Fh`）：解析 Split P1P0（MIDDLE/FIRST/LAST/ONLY）、Tag、Length、全部数据。
- Unsuccessful Completion Without Data（`08h/0Ah/0Ch/0Eh`）：解析 Split P1P0、Tag、Length，保留编码和非法 Length 给出告警。

### Virtual Wire Channel（Channel 1）

- Virtual Wire Count（6 位 Count + 保留位 `[7:6]` 检查）；组数 = Count + 1。
- Index `0–1`：Interrupt，解析 IRQ 号（0–255）、Level（assert/deassert）和原始 Data。
- Index `2–7`：System Event，解析 Valid/Level 及有效信号名：
  - `SLP_S3#` / `SLP_S4#` / `SLP_S5#`
  - `SUS_STAT#` / `PLTRST#` / `OOB_RST_WARN`
  - `OOB_RST_ACK` / `WAKE#` / `PME#`
  - `TARGET_BOOT_LOAD_DONE` / `ERROR_FATAL` / `ERROR_NONFATAL` / `TARGET_BOOT_LOAD_STATUS`
  - `SCI#` / `SMI#` / `RCIN#` / `HOST_RST_ACK`
  - `HOST_RST_WARN` / `SMIOUT#` / `NMIOUT#`
- Index `8–63`：Reserved，显示原始 Data。
- Index `64–127`：Platform-specific，显示原始 Data。
- Index `128–255`：GPIO Expander，解析 Valid/Level 和有效 GPIO0–GPIO3 名称与值。
- 原始字节完整显示在 `Data` 列（每行最多 8 字节），并在相邻 `ASCII` 列显示对应的可打印字符。

### OOB Channel（Channel 2）

- Cycle Type `21h`（OOB Tunneled SMBus Message）。
- 解析 Tag、Length、原始数据。
- SMBus block write 字段：Target Address（7-bit 地址、R/W#）、Command（`0Fh` 标注 MCTP，其余标记 Generic SMBus block write）、Byte Count、Data（每行最多 8 字节）、可选 PEC 的显示。
- Length/Byte Count 一致性、payload 截断、payload 后多余字节、地址 R/W# 位异常均给出告警。

### Flash Access Channel（Channel 3）

- Flash Read（`00h`）：Tag、Length、32 位 Address。
- Flash Write（`01h`）：Tag、Length、32 位 Address、全部写数据。
- Flash Erase（`02h`）：Tag、LEN、32 位 Address，并解码 `LEN[2:0]` 块大小（同时给出 Target Attached 与 Controller Attached 映射）。
- RPMC Op.1 / Op.2（4 个设备选择）：解析设备索引、Tag、Length 和原始数据；Op.2 检查 Length 应为 0。
- Flash/通用 Completion：Successful Completion Without Data（`06h`）、Successful Completion With Data（`09h/0Bh/0Dh/0Fh`）、Unsuccessful Completion Without Data（`08h/0Ah/0Ch/0Eh`）。

### 目标配置寄存器解码

支持 `GET_CONFIGURATION` / `SET_CONFIGURATION` 对以下 9 个寄存器做字段解码，字段名后标注 `(BITx)` / `(BITx:y)`。`Details` 中的寄存器字段按 bit 序号从高到低（MSB → LSB）逐行显示，与 `STS` 列的位顺序一致：

| 偏移 | 寄存器 | 解码字段（按 bit 序号从高到低） |
|---|---|---|
| `004h` | Device Identification | `RSV[31:8]`、`VersionID[7:0]` |
| `008h` | General Capabilities and Configurations | `CRC_ChkEn[31]`、`RespModEn[30]`、`RTC_BMC[29]`、`AlertMode[28]`、`IOMode[27:26]`、`IOSupport[25:24]`、`OD_AlertSel[23]`、`OpFreq[22:20]`、`OD_AlertSup[19]`、`MaxFreq[18:16]`、`WAIT_Max[15:12]`、`RSV[11:8]`、`Channels RSV[7:4]`、`Channels Flash[3]`、`Channels OOB[2]`、`Channels VW[1]`、`Channels PC[0]` |
| `010h` | Channel 0 Capabilities and Configurations (Peripheral) | `MaxReadReq[14:12]`、`MaxPayloadSel[10:8]`、`MaxPayloadSup[6:4]`、`BusMaster[2]`、`Ready[1]`、`Enable[0]` |
| `020h` | Channel 1 Capabilities and Configurations (Virtual Wire) | `OpMaxCount[21:16]`、`MaxCountSup[13:8]`、`Ready[1]`、`Enable[0]` |
| `030h` | Channel 2 Capabilities and Configurations (OOB) | `MaxPayloadSel[10:8]`、`MaxPayloadSup[6:4]`、`Ready[1]`、`Enable[0]` |
| `040h` | Channel 3 Capabilities and Configurations (Flash) | `RPMC_Op1[31:24]`、`RPMC_Cnt[23:20]`、`SharingCap[17:16]`、`MaxReadReq[14:12]`、`SharingMode[11]`、`MaxPayloadSel[10:8]`、`MaxPayloadSup[7:5]`、`EraseBlockSize[4:2]`、`Ready[1]`、`Enable[0]` |
| `044h` | Channel 3 Capabilities and Configurations 2 | `RPMC_Devices[23:22]`、`RPMC_Counters[21:16]`、`EraseBlocks[15:8]`、`MaxReadReq[2:0]` |
| `048h` | Channel 3 Capabilities and Configurations 3 | `Dev2 RPMC_Op1[31:24]`、`Dev2 RPMC_Cnt[23:20]` |
| `04Ch` | Channel 3 Capabilities and Configurations 4 | `Dev4 RPMC_Op1[31:24]`、`Dev4 RPMC_Cnt[23:20]`、`Dev3 RPMC_Op1[15:8]`、`Dev3 RPMC_Cnt[7:4]` |

其他保留区间（`000h–003h`、`00Ch–00Fh`、`014h–01Fh`、`024h–02Fh`、`034h–03Fh`、`050h–7FFh`）和平台自定义区间（`800h–FFFh`）仅显示 `Register 0xNNN=0xXXXXXXXX` 原始值，不做字段解析。

> 为适配 DSView 协议表最多 200 px 的列宽并避免自动换行（使每行保持单行、同屏显示更多行），表格文本采用紧凑显示：寄存器名显示在 `Address=... (General)` 等中，`MaxReadReq` / `MaxPayloadSel` / `MaxPayloadSup` 显示为 `MaxRdReq` / `MaxPldSel` / `MaxPldSup`，`SharingCap` / `SharingMode` 显示为 `ShareCap` / `ShareMode`，`EraseBlockSize` / `EraseBlocks` 显示为 `EraseBlkSz` / `EraseBlks`，`RPMC_Counters` 显示为 `RPMC_Cnts`，`Dev2/Dev3/Dev4` 显示为 `D2/D3/D4`；带名称的枚举只显示可读名称（`OpMaxCount` / `MaxCountSup` 显示原始 Count 值，group 数 = Count + 1），原始字节仍完整显示在 `Data` 列。Virtual Wire System Event 长信号名在表格中缩写为 `TGT_BOOT_DONE` / `TGT_BOOT_STAT` / `ERR_NONFATAL`。
>
> DSView 的协议表最小行高由 DSView 字体/样式决定，解码器无法修改；紧凑格式用于避免文字自动换行造成行高增加。如需进一步降低行高，可在 DSView 设置中调小字号。

## 注意事项

- **仅修改解码器，不修改 DSView**。
- 单帧解析失败（未知命令/未知 Cycle Type/响应不完整等）会显示错误并停止当前 CS# 帧解析，后续 CS# 帧会继续解析。
- 仅有 CS# 拉低而没有 CLK 的脉冲按杂波处理，不生成 `ALERT(IO1)` / `ALERT#` / `RESET#` 事件行；整个解码过程只显示一条 Warning，后续同类脉冲不再重复提示。
- `auto` 模式下，若日志从运行中途开始（没有捕捉到前面的 `SET_CONFIGURATION`），解码器会在首帧按帧试探 Single/Dual/Quad，选择命令 Opcode 已知、命令 CRC 正确、响应阶段完整且响应 CRC 正确的模式并记住；之后正常帧直接按该模式解码，仍跟随后续 `SET_CONFIGURATION` 切换。In-band RESET、`RESET#` 或结构解析失败的帧会使自动识别重新生效，由下一帧重新确定模式。`quad` 候选需要已绑定 `IO[2]`/`IO[3]` 通道。
- CS# 无效（撤销）脉冲宽度不超过 100 ns 时按短毛刺处理（例如 50 MHz 采样下 1 个采样点的 CS# 高毛刺）：不拆帧，合并回同一帧继续采样，避免一笔有效事务被分成多个碎片帧报错。若毛刺同时造成时钟/数据缺失，则仍按实际帧内容报告错误（如 `ERR:CRC missing`、`ERR:STS missing`）。
- 若 `GET_FLASH_C` 响应负载不符合 Flash Completion 数据帧格式，但 TAR、Response、STS、CRC 本身完整有效，则不中止整帧解析：仍正常解析 Response、STS 和 CRC，并在 `ERROR/WARING` 列显示格式错误说明及 TAR 之后的原始字节（如 `Flash payload invalid (...); After TAR: 08 00 00 00 0F 03 85`）；同时波形区 `eSPI_Bus bits` 行在对应 payload 位置用红色块标注 `ERR:Flash payload size invalid`。
- OOB Channel 负载无法解析时同样在波形区对应 payload 位置显示红色错误块：未知 OOB Cycle Type 显示 `ERR:OOB cycle type invalid`；OOB Length 超出帧、OOB 数据不足 SMBus 头或 SMBus ByteCount 数据截断时显示 `ERR:OOB payload size invalid`。其中 `GET_OOB` 响应负载格式无效时仍继续解析 Response、STS 和 CRC，并在 `ERROR/WARING` 列保留 TAR 之后的原始字节。
- 其他响应负载字段无法解析时同样只标记出错字段/负载区域并继续解析 TAR、Response、STS、CRC：`ERR:PC cycle type invalid`、`ERR:PC payload size invalid`、`ERR:VW payload size invalid`、`ERR:Flash cycle type invalid`、`ERR:Config payload size invalid`、`ERR:Short payload size invalid`、`ERR:opcode invalid`；`ERROR/WARING` 列保留错误原因及 TAR 之后的原始字节。响应尾部的 STS/CRC 字段缺失或截断时同样只标记缺失字段（`ERR:STS missing` / `ERR:CRC missing`），保留已解析的 TAR、Response、payload 以及完整的 STS，不再用通用 `Frame error` 覆盖整段。
- Quad I/O 模式必须绑定 `IO[2]`、`IO[3]` 通道，否则解码器无法启动。
- 以下内容仅做原始显示或未解析：
  - 保留/未定义 Opcode、Short 命令保留长度编码 `C1C0=10b`：告警并停止当前帧。
  - Flash 保留/平台自定义 Cycle Type（`05h`、`07h`、`09h–2Fh`、`30h–3Fh`）：告警并停止当前帧。
  - 非 LTR Message Code：显示为 Reserved 和原始字节。
  - OOB MCTP 载荷不解析（仅识别 Command `0Fh` 为 MCTP）；PEC 只显示不校验。
  - RPMC 请求/完成包只解析设备、Tag、Length、原始数据/通用 Completion，不解析内部 RPMC 语义。
  - Virtual Wire 不维护跨帧状态，不推断时序事件。
  - 保留/平台特定寄存器只显示原始值。
  - 不做完整规范一致性校验（如流控 AVAIL/FREE、MPS/MRRS、4KB 边界、64 位地址高 32 位、Maximum WAIT_STATE、事务排序等）；CRC 始终计算并检查，不依据 `CRC Checking Enable` 配置位关闭。
- 所有解码注解使用英文，与 DSView 内置解码器风格一致。
