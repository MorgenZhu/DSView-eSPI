# 变更历史（HISTORY）

本文档记录 `V1.0` 标签（提交 `e988d75`）之后的所有改动。

## 2026-12-23

### Details 寄存器字段与 STS 位行改为从高到低显示

- 将 `Details` 中 9 个配置寄存器的字段显示顺序改为按 bit 序号从高到低（MSB → LSB），例如 `008h` 从 `CRC_ChkEn(BIT31)` 到 `Channels: PC(BIT0)`；同时将 `STS` 列的 12 个有效位行改为 `STS[13]`、`STS[12]`、`STS[9]` … `STS[0]` 从高到低显示（仍保留原始 `0xXXXX` 主行，`compact` 档位仍只显示主行）。
- 字段内容、位域标注、枚举值以及解析/CRC/告警规则均未改变；README 同步更新寄存器字段顺序和 STS 位行顺序说明。

### 配置寄存器 Details 字段改为按 bit 序号升序显示

- `GET_CONFIGURATION` / `SET_CONFIGURATION` 的 `Details` 解码行改为按 bit 序号从小到大（LSB → MSB）排列，与 `STS` 列的位顺序（`STS[0]` → 高位）一致；字段内容、位域标注 `(BITx)` / `(BITx:y)`、枚举值以及解析/告警规则不变。
- 涉及 `004h`、`008h`、`010h`、`020h`、`030h`、`040h`、`044h`、`048h`、`04Ch` 全部 9 个已解码配置寄存器；README 寄存器字段列表同步按低 bit 到高 bit 排列并说明该顺序。

### 内存/解析性能优化：紧凑显示档位与 Python 热路径优化

- 新增解码器选项 `display_profile`（`compact` / `full`，默认 `compact`）：
  - `compact`：STS 列只保留原始 `0xXXXX` 主行，不再为 12 个状态位各生成一行；Details 省略默认值的 `RSP Mod=`、`RSP RSV=`、`RSP WAIT_STATE=`、`RSP Delay=` 行；波形 `eSPI_Bus bits` 的 Data 块按每 8 字节一个注解合并；`Data` / `ASCII` 列仍完整保留（与 Data 行共用行数，不额外增加注解数）。
  - `full`：保持此前全部显示内容（STS 12 位逐行展开、完整 Details、逐字节波形 Data）。
  - 所有档位下协议解析、CRC 校验、错误/告警判定和错误标注规则完全一致。
- Python 热路径优化：auto 模式已确定 I/O 模式且无告警/错误/备注时跳过逐帧完整评分；缓存空白单元格注解列表；表格与波形输出直接走无缓冲快速路径，减少热循环中的 Python 函数调用；紧凑档位下跳过 STS 位行字符串生成和逐字节波形标签生成。
- 使用日志 `S3-E2510-SAF-PowerOnFail-009-261221-103957.dsl` 统计验证：全量注解数由 `12,134,282` 降为 `4,422,368`（约减少 63.5%）；离线日志 009 解析耗时由约 13.7 s 降到 9.6 s（约减少 30%，DSView 中因省去 C++ 注解对象创建和表格行，收益更大）；`full` 档位注解总数与优化前完全一致（`12,134,282`），错误/告警输出一致。实际 DSView 切片验证 `compact` 行数由 45 降到 16，`espiErr=0`，无告警。README 同步说明。

### auto 模式 I/O 自动识别与 CS# 短毛刺合并

- `auto` 模式不再只依赖 `SET_CONFIGURATION`：当尚未确定 I/O 模式时，分别按 Single / Dual / Quad 试解析当前帧，并选择结构有效的模式（命令 Opcode 已知、命令 CRC 正确、响应完整且响应 CRC 正确；Quad 需要绑定 `IO[2]`/`IO[3]`），随后记住该模式直接解码后续帧；仍继续跟随 `SET_CONFIGURATION` 模式切换。In-band RESET、`RESET#` 或结构解析失败后重新进入自动识别，由下一帧恢复模式跟踪。
- 探测过程通过输出缓冲比较候选模式，仅输出选中模式的结果，不产生重复注解；已确定模式后正常帧直接解码，不额外进行候选模式探测。
- CS# 无效（撤销）脉冲宽度不超过 100 ns（例如 50 MHz 采样下 1 个采样点的 CS# 高毛刺）按噪声合并回同一帧继续采样，不再把一笔有效事务拆成多个碎片帧；若毛刺同时导致时钟/数据确实缺失，仍按实际内容报告 `ERR:CRC missing` / `ERR:STS missing` 等错误。
- 使用日志 `S3-E2510-SAF-PowerOnFail-009-261221-103957.dsl` 验证：`auto` 模式首帧即识别为 Quad；808 次单采样 CS# 高毛刺合并后，758 笔原本被拆分的有效事务正常解码，仅余 17 笔伴随时钟缺失的真实损坏帧报错；README 同步说明。

### 协议结果表新增 `ASCII` 列

- 在协议结果表 `eSPI: Data` 后新增 `eSPI: ASCII` 列，位于 `Data` 与 `STS` 之间；协议结果表由 6 列变为 7 列：`OpCode/Response | Details | Data | ASCII | STS | CRC | ERROR/WARING`。
- `ASCII` 列与 `Data` 列逐行对应，将同一行最多 8 字节转换为可打印 ASCII 字符：`20h–7Eh` 原样显示，其余字节显示为 `.`（例如 `24 43 50 44 20 00 00 00` 显示为 `$CPD ...`）；单元格首尾保留与其他非 `Data` 列相同的 2 个空格，无数据行为空。
- 新增注解类 `ANN_ASCII_COL`（索引 33）与内部列 `COL_ASCII`；`place_table_data()` 为主数据行和后续续行同步生成 ASCII 内容，`_emit_aligned_rows()` 按行索引与 `Data`、`Details`、`STS` 对齐。
- 列标题使用 `ASCII`，不包含 DSView 自动隐藏规则中的 `warning` 或 `bit`，可正常显示；README 同步更新列布局、说明与注解行/眼睛开关数量。

## 2026-12-21

### 协议结果表紧凑显示（提交 `7b2b5de`）

- 压缩协议结果表 `Details`、`Response`、`Cycle Type`、Virtual Wire、Message/LTR、SMBus、Flash Erase 等文本，避免在 DSView 的 200 px 列宽内自动换行，使每行保持单行并显示更多行。
- 配置寄存器短名称显示在地址行（如 `Address=0008 (General)`），移除 `General:`、`Alert/Freq:`、`CycleType=` 等冗余前缀。
- 较长的寄存器字段/枚举使用紧凑写法：`MaxRdReq`、`MaxPldSel`、`MaxPldSup`、`ShareCap`、`ShareMode`、`EraseBlkSz`、`EraseBlks`、`RPMC_Cnts`、`D2/D3/D4` 等；Virtual Wire System Event 长信号名缩写为 `TGT_BOOT_DONE`、`TGT_BOOT_STAT`、`ERR_NONFATAL`。
- `Data` 列改为 `00~07:AA BB ...` 格式（冒号后不留空格、单元格不加首尾空格），保证每行最多 8 字节保持单行显示；其他列保留首尾各 2 个空格的间隔。
- README 补充紧凑显示格式和缩写说明。

### CS# 无 CLK 杂波告警合并与 ALERT 抑制（提交 `7b2b5de`、`e6f1434`）

- 仅有 CS# 拉低而没有 CLK 的脉冲按杂波处理，整次解码只输出一条 Warning：
  `Warning: CS# low without CLK (ignored as noise; further occurrences suppressed)`。
- 无 CLK 的杂波不再生成 `ALERT(IO1)`、`ALERT#`、`RESET#` 事件行，避免大量无效行影响结果查看。
- 正常带 CLK 的帧如果在 CS# 拉低期间 IO1 为低，仍正常显示 `ALERT(IO1)`。
- README 同步说明。

### Flash / OOB 异常 payload 容错与波形错误提示

- `GET_FLASH_C` 响应负载不符合 Flash Completion 格式时，不再中止整帧解析：仍正常解析 `Response`、`STS`、`CRC`（CRC 校验继续生效），并在 `Memo` 显示错误原因及 TAR 之后的原始字节（`After TAR: ...`）。
- 在波形区 `eSPI_Bus bits` 行，无法解析的 Flash payload 位置以红色块显示 `ERR:Flash payload size invalid`。
- OOB Channel 增加同类错误提示：
  - 未知 OOB Cycle Type：红色块 `ERR:OOB cycle type invalid`；
  - OOB Length 超出帧、OOB 数据不足 SMBus 头或 SMBus Byte Count 数据截断：红色块 `ERR:OOB payload size invalid`。
- `GET_OOB` 响应负载格式无效时继续解析 `Response`、`STS`、`CRC`，并在 `Memo` 保留 TAR 之后的原始字节。
- README 同步说明，并新增本 `HISTORY.md`。

### 通用响应错误容错与尾部/Opcode 错误标记

- 统一捕获所有已接受响应的 payload 解析异常（不再只限于 Flash/OOB）：PC、Virtual Wire、Flash、OOB、Config、Short 等字段格式或长度错误时不再中止整帧解析，保留并继续解析前面的 TAR、Response 以及帧尾的 STS、CRC；只在波形区 `eSPI_Bus bits` 行对应出错字段或负载位置显示红色错误块，并在 `Memo` 记录错误原因与 TAR 之后的原始字节（`<Kind> payload invalid (...); After TAR: ...`）。
- 波形红色错误标签细化如下：
  - PC：`ERR:PC cycle type invalid`、`ERR:PC payload size invalid`；
  - Virtual Wire：`ERR:VW payload size invalid`（读取 Count 后先校验剩余时钟是否满足 `(2*n+3)` 字节，其中包含 2 字节 STS 和 1 字节 CRC，避免把 STS/CRC 误当作 VW 数据）；
  - Flash：`ERR:Flash cycle type invalid`、`ERR:Flash payload size invalid`；
  - OOB：`ERR:OOB cycle type invalid`、`ERR:OOB payload size invalid`；
  - 其他：`ERR:Config payload size invalid`、`ERR:Short payload size invalid`、`ERR:opcode invalid`。
- PC/Flash 未知 Cycle Type 不再只告警并中止：Cycle Type 原始值保留在协议表，未知 Cycle Type 字段本身标红，后续 Response、STS、CRC 仍按帧尾解析。
- 响应尾部字段缺失或截断不再用通用 `Frame error` 覆盖整段：STS 不完整时标记 `ERR:STS missing`；CRC 不完整时保留 TAR、Response、payload 及已完整解析的 STS，只标记 `ERR:CRC missing`。
- 未知命令 Opcode 只把 Opcode 字节标红为 `ERR:opcode invalid` 并记录告警，不再绘制覆盖整帧的通用 `Frame error`。
- 使用日志 `S3-E2510-SAF-PowerOnFail-006-261221-103957.dsl` 及合成用例回归：完整帧不再出现通用 `Frame error`，异常帧仍展示 TAR、Response、STS、CRC；日志 006 中 Flash Write（地址 `0x0043A006`，LEN=12）及最后异常 `GET_FLASH_C`（`After TAR: 08 00 00 00 0F 03 85`）均正常显示。
- README 同步说明。

### 文档补充：解码结果搜索说明（DSView 1.3.2 行为）

- 说明协议表底部 `查找` 框只搜索当前过滤列（默认为 `OpCode/Response`，单击其他列单元格后会切换为该列），需单击 `<` / `>` 才执行搜索；仅波形显示的 `eSPI_Bus bits` 行（如红色 `ERR:...` 标签）不参与表格搜索。该限制属于 DSView 自身，解码器无法修改；已在 `README.md` 记录用法与替代搜索关键字。

### 协议表列名调整：`Memo` → `ERROR/WARING`

- 按界面显示要求，将协议结果表的最后一列标题由 `eSPI: Memo` 改为 `eSPI: ERROR/WARING`（DSView 自动加上 `eSPI: ` 前缀）；列内容仍为告警、错误说明和备注。
- 使用 `WARING` 而非完整单词 `WARNING` 的原因：DSView 在 `DecoderStack::build_row()` 中会自动隐藏标题包含 `warning`（不区分大小写）或 `bit` 的注解行，完整拼写会导致该列从协议结果表中消失；`ERROR/WARING` 不包含 `warning` 子串，可正常显示。
- 仅修改 `annotation_rows` 的显示标题，内部注解类名、列索引 `COL_MEMO` 和波形行保持不变，不影响解码或错误标注；README 同步更新。

### 兼容性说明

- 仅修改 eSPI 解码器及文档，未修改 DSView 程序（`DSView.exe` 保持原版）。
- 协议结果表在原有 6 列基础上新增 `ASCII` 列（共 7 列）；12 个有效 STS 位逐行展开、CRC 独立列、`eSPI_Bus bits` 波形行标题等既有格式保持不变。
