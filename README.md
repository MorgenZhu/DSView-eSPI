# DSView eSPI 协议解码器

基于 Intel eSPI Base Specification R1.5（文档号 327432-005，2022-05）实现的 DSView 协议解码器。

## 文件

- `__init__.py`：DSView 解码器模块入口（`from .pd import Decoder`）。
- `pd.py`：解码器实现（`api_version = 3`，兼容 DSView 内置 Python 3.6）。
- `README.md`：本说明。

## 安装与使用

1. 将整个 `eSPI` 文件夹复制到 DSView 安装目录的 `decoders` 目录下（Windows 默认 `C:\Program Files\DSView\decoders\eSPI`，需要管理员权限写入）。
2. 重启 DSView，在“解码”面板中搜索 `espi`（解码器 id）并添加。
3. 绑定通道并设置参数，然后在波形/协议列表查看解码结果。

> 说明：DSView 列表查看器会把列标题固定格式化为 `<解码器 name>: <行标题>`。
> 为避免每个列标题都带上冗余的 `eSPI: ` 前缀，本解码器将显示名 `name` 置为空字符串，
> 因此列标题显示为 `: OpCode/Response`、`: Details`、`: Memo`（剩余的一个 `: ` 是 DSView 固定添加的分隔符，解码器无法去掉）。
> 解码器在协议选择列表中请通过 id `espi` 搜索添加；预置的 `.dsl` 测试波形不受影响。

### 通道

| 通道 | 必选 | 说明 |
|---|---|---|
| `CLK` | 是 | eSPI 串行时钟（在 CS# 有效期间的上升沿采样） |
| `CS#` | 是 | 片选信号（默认低有效，可配置） |
| `IO[0]` | 是 | 数据线 I/O[0]（Single 模式命令/COTI） |
| `IO[1]` | 是 | 数据线 I/O[1]（Single 模式响应/CITO，空闲时可作 Alert） |
| `IO[2]` | 否 | Quad I/O 必需 |
| `IO[3]` | 否 | Quad I/O 必需 |
| `ALERT#` | 否 | Alert 引脚（低有效），用于标注 Alert 事件 |
| `RESET#` | 否 | eSPI Reset 引脚（低有效），用于标注复位事件并在 auto 模式下恢复 Single |

### 参数

| 参数 | 取值 | 默认 | 说明 |
|---|---|---|---|
| `io_mode` | `single` / `dual` / `quad` / `auto` | `single` | 固定 I/O 模式，或 `auto`：从 Single 开始，跟随 SET_CONFIGURATION（偏移 008h，位 27:26）在 CS# 撤销后切换；In-band RESET 或 RESET# 后回到 Single |
| `cs_polarity` | `active-low` / `active-high` | `active-low` | 片选有效电平 |

### 输出显示

**协议列表查看器（解码结果表）**使用 6 列结构，每列职责明确：

| 列 | 内容 |
|---|---|
| `OpCode/Response` | 命令操作码（如 `GET_CONFIGURATION(21)`、`PUT_VWIRE(04)`）与响应码（如 `ACCEPT(08)`、`DEFER(01)`、`NO_RESPONSE(FF)`、`WAIT_STATE(0F)`） |
| `Details` | 每行只显示一个属性：响应字段（`RSP Mod=...`、`RSP RSV=...`、`RSP WAIT_STATE=...`）、`CycleType=...`、`Tag=...`、`LEN=...`（原始值 + 实际字节数，000 表示 4096 字节）、`Address=...`、`SC=...`（含 P1P0），以及寄存器字段、Message/LTR、Virtual Wire、SMBus、Flash Erase 等逐属性解码行 |
| `Data` | 原始数据字节；主行显示 `00~07: ...`，超过 8 字节的部分以 `08~15: ...`、`16~23: ...` 续行显示；字节序号固定补零为两位（`XX~YY:`），每行最多 8 字节，保证各行数据列对齐；续行只占用 `Data` 列 |
| `STS` | 响应主行显示原始 `0xXXXX` 值；从主行下一行开始，按位逐行显示全部 12 个有效 STS 字段（`STS[0] PC_FREE=1` … `STS[9] FLASH_NP_FREE=0`、`STS[12] FLASH_C_AVAIL=0`、`STS[13] FLASH_NP_AVAIL=0`）；保留位 BIT10/11/14/15 不显示以节省行数；全部 STS 行显示完成后才开始下一条命令的表格行 |
| `CRC` | 只显示当前行的 CRC 值（两位十六进制，如 `3F`、`A7`）：命令主行显示命令 CRC，响应主行显示响应 CRC；其他明细行为空；CRC 不匹配时在 `Memo` 告警 |
| `Memo` | 告警与备注（CRC 不匹配、保留位非 0、长度不一致等） |

主要显示规则：

- **Details 每属性一行**：DSView 表格单元格为单行且不会因 `\n` 自动增加行高，因此解码器把每个属性输出为 `Details` 列中的独立表格行：主行仍同时显示 `OpCode/Response`、`Data` 首组、`STS` 原始值、`CRC` 值和 `Memo`，后续属性依次另起表格行，`Details` 列不再使用 ` | ` 或逗号把多个属性拼在同一行。
- **列对齐**：同一帧命令或响应的后续行按行号对齐到各列：`Details` 属性、`Data` 续行和 `STS` 字段可共享同一表格行；所有列都显示完毕后才会输出下一条命令/响应的主行，避免 STS 行与下一条命令交叉。
- **响应字段**：响应码在 `OpCode/Response` 列（如 `ACCEPT(08)`），`Details` 列逐行显示 `RSP Mod=0 (No append)`、`RSP RSV=0`、`RSP WAIT_STATE=3` 解析 RSP[7:6] Response Modifier、RSP[5:4] RSV 以及 WAIT_STATE 次数；`WAIT_STATE(0F)` 行逐行显示 `RSP Mod=0`、`RSP RSV=0`、`RSP Delay=+1 byte-time`。
- **STS（Status）全字段**：每个响应主行在 `STS` 列显示原始 `0xXXXX`；从**主行下一行**开始，在 `STS` 列每行显示一个有效字段，共 12 行（BIT0–BIT9、BIT12、BIT13，如 `STS[0] PC_FREE=...`、`STS[9] FLASH_NP_FREE=...`、`STS[12] FLASH_C_AVAIL=...`、`STS[13] FLASH_NP_AVAIL=...`）；保留位 BIT10/BIT11/BIT14/BIT15 不显示以节省行数；STS 行与同一响应的 Details/Data 续行并排对齐，12 行全部显示完成后才开始下一条命令。保留位非 0 时仍在 `Memo` 给出告警。
- **CRC**：`CRC` 列位于 `STS` 之后、`Memo` 之前；只显示当前命令或应答的 CRC 十六进制值（如 `3F`、`A7`），不附加 `!`、`OK` 或计算值；CRC 不匹配时在 `Memo` 列给出 `Warning: ... CRC mismatch ...`。
- **Data 原始数据**：所有原始数据字节全部显示，按每行最多 8 字节拆分：主行 `Data` 列显示 `00~07: ...`，超过 8 字节的部分以 `08~15: ...`、`16~23: ...`、`24~31: ...` 等续行显示，不再截断；字节范围标签固定宽度（两位补零 + `~`），使各行字节数据起点对齐；SMBus 的 `SMBus Data` 也在 `Details` 列按每行最多 8 字节显示。
- **命令/响应负载字段**：GET/SET_CONFIGURATION 寄存器每个字段一行，并在字段名后用 `(BITx)` / `(BITx:y)` 注明位域（如 `General: CRC_ChkEn(BIT31)=0`、`General: IOMode(BIT27:26)=Dual(1)`、`Channels: PC(BIT0)=1` 等）；Message 逐行显示 `Message: Routing=...`、`Message: Code=...`、`Message: Specific=...`；LTR 逐行显示 `LTR: RQ=...`、`LTR: RSV=...`、`LTR: LS=...`、`LTR: LV=...`、`LTR: Latency=...`、`LTR: RSV_Bytes=...`；SMBus 逐行显示 `SMBus: Addr=...`、`SMBus: Addr7=...`、`SMBus: R/W#=...`、`SMBus: Cmd=...`、`SMBus: ByteCount=...`、`SMBus: PEC=...`；Flash Erase 逐行显示 `Flash Erase: SizeCode=...`、`Flash Erase: Target=...`、`Flash Erase: Controller=...`；RPMC 设备索引直接包含在 `CycleType=...` 中（如 `CycleType=RPMC Op.1 Dev0(03)`）。

对于 GET_CONFIGURATION / SET_CONFIGURATION，`008h` 寄存器在 `Details` 列逐行展开为例如：`General: CRC_ChkEn(BIT31)=0`、`General: RespModEn(BIT30)=0`、`General: RTC_BMC(BIT29)=1`、`General: AlertMode(BIT28)=Alert#pin(1)`、`General: IOMode(BIT27:26)=Dual(1)`、`General: IOSupport(BIT25:24)=Single(0)`、`Alert/Freq: OD_AlertSel(BIT23)=0(driven)`、`Alert/Freq: OpFreq(BIT22:20)=20MHz(0)`、`Alert/Freq: OD_AlertSup(BIT19)=0`、`Alert/Freq: MaxFreq(BIT18:16)=20MHz(0)`、`General: WAIT_Max(BIT15:12)=16`、`Channels: PC(BIT0)=1` … 每个属性独立一行且带 BIT 位域标注。

已支持的寄存器位域展开：`004h` Device Identification、`008h` General Capabilities and Configurations、`010h` Channel 0、`020h` Channel 1、`030h` Channel 2、`040h` Channel 3、`044h`/`048h`/`04Ch` Channel 3 Capabilities and Configurations 2/3/4。

**波形显示行 `eSPI_Bus bits`**：原 `Waveform bits` 行已改名为 `eSPI_Bus bits`；名称保留 `bit` 关键字，使标准 DSView 只把它作为波形显示行而不加入协议结果表列（DSView 仅对标题含 `bit`/`warning` 的行默认隐藏表格列）。保持紧凑的彩色字段色块，与波形逐字节/逐字段对齐。受标准 DSView 固定 16 色调色板限制，解码器使用最接近的调色板颜色：命令 `#FCAE3E`、地址 `#64D1D2`、CRC `#4EDC44`、RESP `#D476C4`、TAR `#AD7FA8`、Data `#729FCF`、STS `#55D795`；事件色块等沿用原调色板。

> 兼容性说明：本解码器面向**未经修改的标准 DSView** 发布。以下显示效果需要修改 DSView 程序，因此暂不实现：
> - 仅将解码行设为 2 倍高度而保持逻辑信号行 1X（标准 DSView 所有可见行共用统一行高，仅 `Max Height` 可整体调整）；
> - 精确自定义 RGB 色值（含 TAR 纯黑）；解码器只能引用 DSView 固定的 16 色调色板；
> - 字段改为长方形相邻、纯黑虚线分隔及固定像素间隙（标准 DSView 原生绘制带尖角字段块，间隙会随缩放变化）。

### 解码器选项

- 注解行共 7 个：`OpCode/Response`、`Details`、`Data`、`STS`、`CRC`、`Memo`、`eSPI_Bus bits`，加上最上方整个解码器的显示开关，共 8 个眼睛开关。
- 第一行没有文字的眼睛开关是**整个解码器在波形区的显示开关**；由于解码器 `name` 为空以保持协议表头无 `eSPI:` 前缀，该行标签为空。
- 信号通道选择（`CLK`、`CS#`、`IO[0]`、`IO[1]` 及可选通道 `IO[2]`、`IO[3]`、`ALERT#`、`RESET#`）和参数（`io_mode`、`cs_polarity`）紧随这 8 行开关之后显示。
- `eSPI_Bus bits` 是波形显示行名称；因标题包含 `bit`，标准 DSView 默认不把它作为协议表列显示。

测试波形 `.dsl` 的 `show` 配置默认只在波形中显示 `eSPI_Bus bits` 行、隐藏 `OpCode/Response`、`Details`、`Data`、`STS`、`CRC`、`Memo` 表格行；在 DSView 中手动添加解码器时，可通过行显示设置隐藏/显示所需行。

## 解码范围

完整的命令/寄存器/字段支持矩阵及不支持项见 [PROTOCOL_SUPPORT.md](PROTOCOL_SUPPORT.md)。

- **链路/握手**：CS# 帧、Command Phase、2 时钟 TAR、WAIT_STATE（可多个，不参与 CRC）、Response Phase、NO_RESPONSE、In-band RESET（FFh，无 CRC/响应，16 时钟保持）、CRC-8（多项式 07h、初值 00h，按字节 MSB 先）。
- **I/O 模式**：Single / Dual / Quad 位序与字节重组；Dual/Quad 下 TAR 仍固定为 2 个串行时钟。
- **通道无关命令**：GET_STATUS（含 Response Modifier 追加的 Peripheral Completion / Virtual Wire / Flash Completion）、GET_CONFIGURATION、SET_CONFIGURATION。
- **Peripheral Channel**：PUT_PC / GET_PC / PUT_NP / GET_NP；Memory Read/Write 32/64；Message 与 Message with Data（LTR）；Short I/O Read/Write（1/2/4 字节）；Short Memory Read/Write 32（1/2/4 字节）；Completion With/Without Data（First/Middle/Last/Only）；Unsuccessful Completion；连接/延迟完成（ACCEPT+completion、DEFER、错误响应）；CRC 校验。
- **Virtual Wire Channel**：PUT_VWIRE / GET_VWIRE；Count 与多组 Index/Data；Index 0–1 IRQ、Index 2–7 系统事件（逐位 Valid/Level 名称）、Index 128–255 GPIO Expander、Index 64–127 平台自定义、Index 8–63 保留。
- **OOB Channel**：PUT_OOB / GET_OOB；Cycle Type 21h；SMBus Target Address、Command（0Fh 标注 MCTP）、Byte Count、Data、可选 PEC；长度一致性告警。
- **Flash Channel**：PUT_FLASH_C / GET_FLASH_NP / PUT_FLASH_NP / GET_FLASH_C；Flash Read/Write/Erase；RPMC Op.1/Op.2（4 个设备选择）；读/写/擦除完成包与 RPMC 完成包；成功/不成功完成与分片 P1P0。
- **其他**：可选通道未绑定时的降级处理；捕获从帧中间开始时的部分帧告警。

## 已知限制

- 单个解码器实例使用一个 CS# 通道；多目标总线可分别添加多个解码器实例或只解码其中一路片选。
- DSView 原生表格单元格不支持多行文本换行显示，因此 `Details` 列每个属性占一个独立表格行；长抓包的表格行数会明显增加。
- 为了完整解析 STS，每个响应在 `STS` 列逐位产生 12 行有效字段（从响应主行下一行开始，与 Details/Data 续行并排对齐；保留位 BIT10/11/14/15 不显示）；长抓包（数万帧）协议列表行数和 DSView 解码时间会相应增加。
- Virtual Wire 的平台自定义和保留索引按原始数据展示。
- 所有解码注解使用英文，与 DSView 内置解码器风格一致。

## 测试

已使用 DSView v1.3.2 加载本解码器并解码按协议规范生成的合成抓包（覆盖 Single / Dual / Quad / Auto 模式、全部四类通道消息、WAIT_STATE、Alert、NO_RESPONSE、In-band RESET、CRC 错误及多种异常帧）。测试确认解码器可被 DSView 正确识别、所有采样被处理且输出结果与预期一致。
