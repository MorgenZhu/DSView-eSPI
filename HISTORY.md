# 变更历史（HISTORY）

本文档记录 `V1.0` 标签（提交 `e988d75`）之后的所有改动。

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

### 兼容性说明

- 仅修改 eSPI 解码器及文档，未修改 DSView 程序（`DSView.exe` 保持原版）。
- 保持 6 列协议结果表布局、12 个有效 STS 位逐行展开、CRC 独立列、`eSPI_Bus bits` 波形行标题等既有格式。
