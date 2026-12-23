##
## eSPI protocol decoder for DSView (libsigrokdecode4DSL)
##
## Based on Intel Enhanced Serial Peripheral Interface (eSPI)
## Interface Base Specification, Revision 1.5 (May 2022), document 327432-005.
##
## Outputs:
##   * A structured protocol table (OpCode/Response, Details, Data, ASCII,
##     STS, CRC, ERROR/WARING) with decoded command/response fields, complete
##     16-bit Status (STS) breakdown in its own column after Data, register/
##     VW/LTR/SMBus/Flash field decode, CRC value only, all raw Data bytes
##     shown in lines of at most 8 bytes, and an ASCII view aligned with each
##     Data row.
##   * A compact coloured field-block row ("eSPI_Bus bits") for the waveform.
##
## This program is free software; you can redistribute it and/or modify
## it under the terms of the GNU General Public License as published by
## the Free Software Foundation; either version 2 of the License, or
## (at your option) any later version.
##

import sigrokdecode as srd


class ChannelError(Exception):
    pass


class ParseError(Exception):
    pass


class PayloadFormatError(ParseError):
    """Valid transport frame, but the channel payload cannot be decoded."""

    def __init__(self, message, kind='Payload',
                 wave_label='ERR:Payload invalid',
                 mark_pos=None, mark_end_pos=None):
        ParseError.__init__(self, message)
        self.kind = kind
        self.wave_label = wave_label
        self.mark_pos = mark_pos
        self.mark_end_pos = mark_end_pos


class FlashFormatError(PayloadFormatError):
    def __init__(self, message, mark_pos=None):
        PayloadFormatError.__init__(
            self, message, kind='Flash',
            wave_label='ERR:Flash payload size invalid',
            mark_pos=mark_pos)


class OobFormatError(PayloadFormatError):
    def __init__(self, message, wave_label='ERR:OOB payload invalid',
                 mark_pos=None, mark_end_pos=None):
        PayloadFormatError.__init__(
            self, message, kind='OOB', wave_label=wave_label,
            mark_pos=mark_pos, mark_end_pos=mark_end_pos)


# ---------------------------------------------------------------- annotations
# Table column classes (indices 0..19)
ANN_OPCODE = 0
ANN_RESPONSE = 1
ANN_CYCTYPE = 2
ANN_TAG = 3
ANN_LEN = 4
ANN_ADDRESS = 5
ANN_D0 = 6
ANN_D1 = 7
ANN_D2 = 8
ANN_D3 = 9
ANN_D4 = 10
ANN_D5 = 11
ANN_D6 = 12
ANN_D7 = 13
ANN_SC = 14
ANN_STATUS = 15
ANN_CRC_OK = 16
ANN_CRC_ERR = 17
ANN_MEMO = 18
ANN_WARN = 19

# Waveform row classes (indices 20..30)
W_OPCODE = 20
W_HEADER = 21
W_ADDR = 22
W_DATA = 23
W_CRC = 24
W_CRC_ERR = 25
W_TAR = 26
W_RESP = 27
W_STATUS = 28
W_EVENT = 29
W_WARN = 30

# Dedicated table column annotation classes
ANN_DATA_COL = 31
ANN_STS_COL = 32
ANN_ASCII_COL = 33

# Table columns
COL_OPCODE = 0
COL_CYCTYPE = 1
COL_TAG = 2
COL_LEN = 3
COL_ADDRESS = 4
COL_D0 = 5
COL_D1 = 6
COL_D2 = 7
COL_D3 = 8
COL_D4 = 9
COL_D5 = 10
COL_D6 = 11
COL_D7 = 12
COL_SC = 13
COL_STATUS = 14
COL_CRC = 15
COL_MEMO = 16
NUM_COLS = 17
# Internal helper cell: pre-formatted response-field summary prepended to the
# Details text of the response row (not an annotation class of its own).
COL_INFO = 17
COL_DATA = 18
COL_STS = 19
COL_ASCII = 20

COL_PRIMARY = (
    ANN_OPCODE, ANN_CYCTYPE, ANN_TAG, ANN_LEN, ANN_ADDRESS,
    ANN_D0, ANN_D1, ANN_D2, ANN_D3, ANN_D4, ANN_D5, ANN_D6, ANN_D7,
    ANN_SC, ANN_STATUS, ANN_CRC_OK, ANN_MEMO,
)

D_COL_CLASSES = (ANN_D0, ANN_D1, ANN_D2, ANN_D3, ANN_D4, ANN_D5, ANN_D6, ANN_D7)


# Channel indices inside the wait() tuple:
#   (clk, cs_n, io0, io1, io2, io3, alert_n, reset_n)
CH_CLK = 0
CH_CS = 1
CH_IO0 = 2
CH_IO1 = 3
CH_IO2 = 4
CH_IO3 = 5
CH_ALERT = 6
CH_RESET = 7


OPCODE_NAMES = {
    0x00: 'PUT_PC',
    0x01: 'GET_PC',
    0x02: 'PUT_NP',
    0x03: 'GET_NP',
    0x04: 'PUT_VWIRE',
    0x05: 'GET_VWIRE',
    0x06: 'PUT_OOB',
    0x07: 'GET_OOB',
    0x08: 'PUT_FLASH_C',
    0x09: 'GET_FLASH_NP',
    0x0A: 'PUT_FLASH_NP',
    0x0B: 'GET_FLASH_C',
    0x21: 'GET_CONFIGURATION',
    0x22: 'SET_CONFIGURATION',
    0x25: 'GET_STATUS',
    0xFF: 'RESET',
}

OPCODE_SHORT = {
    'GET_CONFIGURATION': 'GET_CONFIG',
    'SET_CONFIGURATION': 'SET_CONFIG',
}

OPCODE_ABBR = {
    'GET_CONFIG': 'GET_CFG',
    'SET_CONFIG': 'SET_CFG',
    'GET_STATUS': 'GET_STAT',
    'PUT_VWIRE': 'P_VWIRE',
    'GET_VWIRE': 'G_VWIRE',
    'PUT_FLASH_C': 'PFLASH_C',
    'GET_FLASH_NP': 'GFL_NP',
    'PUT_FLASH_NP': 'PFL_NP',
    'GET_FLASH_C': 'GFL_C',
    'PUT_OOB': 'P_OOB',
    'GET_OOB': 'G_OOB',
}

SHORT_OPCODES = {
    0x40: 'PUT_IORD_SHORT',
    0x44: 'PUT_IOWR_SHORT',
    0x48: 'PUT_MEMRD32_SHORT',
    0x4C: 'PUT_MEMWR32_SHORT',
}

SHORT_LEN = {0: 1, 1: 2, 3: 4}

RESPONSE_CODES = {
    0x8: 'ACCEPT',
    0x1: 'DEFER',
    0x2: 'NON_FATAL_ERROR',
    0x3: 'FATAL_ERROR',
}

SPLIT_NAMES = {0: 'MIDDLE', 1: 'FIRST', 2: 'LAST', 3: 'ONLY'}

PC_CYCLE_NAMES = {
    0x00: 'Memory Read 32',
    0x01: 'Memory Write 32',
    0x02: 'Memory Read 64',
    0x03: 'Memory Write 64',
}

PC_CYCLE_TOKENS = {
    0x00: ('MEM_RD32', 'RD32'),
    0x01: ('MEM_WR32', 'WR32'),
    0x02: ('MEM_RD64', 'RD64'),
    0x03: ('MEM_WR64', 'WR64'),
}

# Complete 16-bit Status (STS) register definition, eSPI Base Spec R1.5
# Table 5 (Section 4.4.2). Bits 10, 11, 14 and 15 are reserved.
STATUS_BIT_NAMES = {
    0: 'PC_FREE',
    1: 'NP_FREE',
    2: 'VWIRE_FREE',
    3: 'OOB_FREE',
    4: 'PC_AVAIL',
    5: 'NP_AVAIL',
    6: 'VWIRE_AVAIL',
    7: 'OOB_AVAIL',
    8: 'FLASH_C_FREE',
    9: 'FLASH_NP_FREE',
    10: 'Reserved',
    11: 'Reserved',
    12: 'FLASH_C_AVAIL',
    13: 'FLASH_NP_AVAIL',
    14: 'Reserved',
    15: 'Reserved',
}

# Reserved STS bits 10, 11, 14 and 15 are not displayed in the table;
# they are still checked and reported in Memo if set. Displayed from
# highest bit to lowest bit (MSB -> LSB), matching the register fields.
STATUS_DISPLAY_BITS = (13, 12, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0)

STATUS_RESERVED_MASK = 0xCC00

# Flash Erase block size encodings (eSPI Base Spec R1.5 Table 17, LEN[2:0]).
FLASH_ERASE_TARGET_ATTACHED = {
    0: '4 KB',
    1: '32 KB',
    2: '64 KB',
    3: '128 KB',
}
FLASH_ERASE_CONTROLLER_ATTACHED = {
    1: '4 KB',
    2: '64 KB',
    4: '128 KB',
    5: '256 KB',
}

VW_SYSTEM_EVENTS = {
    2: ('SLP_S3#', 'SLP_S4#', 'SLP_S5#', 'RSV'),
    3: ('SUS_STAT#', 'PLTRST#', 'OOB_RST_WARN', 'RSV'),
    4: ('OOB_RST_ACK', 'RSV', 'WAKE#', 'PME#'),
    5: ('TARGET_BOOT_LOAD_DONE', 'ERROR_FATAL', 'ERROR_NONFATAL',
        'TARGET_BOOT_LOAD_STATUS'),
    6: ('SCI#', 'SMI#', 'RCIN#', 'HOST_RST_ACK'),
    7: ('HOST_RST_WARN', 'SMIOUT#', 'NMIOUT#', 'RSV'),
}

# Long system-event signal names are shortened only in the table cell so
# the line fits one row; waveform labels keep the full spec names.
VW_SYSTEM_EVENT_TABLE = {
    'TARGET_BOOT_LOAD_DONE': 'TGT_BOOT_DONE',
    'TARGET_BOOT_LOAD_STATUS': 'TGT_BOOT_STAT',
    'ERROR_NONFATAL': 'ERR_NONFATAL',
}

LTR_SCALES = {0: 1, 1: 32, 2: 1024, 3: 32768, 4: 1048576, 5: 33554432}

IOR_MODE_SELECT = {0: 'Single', 1: 'Dual', 2: 'Quad', 3: 'Rsvd'}
IOR_MODE_SUPPORT = {0: 'Single', 1: 'S/D', 2: 'S/Q', 3: 'S/D/Q'}
FREQ_NAMES = {0: '20MHz', 1: '25MHz', 2: '33MHz', 3: '50MHz', 4: '66MHz'}
MPS_NAMES = {1: '64B', 2: '128B', 3: '256B'}
MRRS_NAMES = {1: '64B', 2: '128B', 3: '256B', 4: '512B',
              5: '1KB', 6: '2KB', 7: '4KB'}
FLASH_SHARING_CAP = {0: 'CtrlAtt', 1: 'CtrlAtt', 2: 'TgtAtt',
                     3: 'Ctrl+Tgt'}
# Short register tags shown next to the config address in Details.
CONFIG_REG_SHORT = {
    0x004: 'DeviceID',
    0x008: 'General',
    0x010: 'Ch0 PC',
    0x020: 'Ch1 VW',
    0x030: 'Ch2 OOB',
    0x040: 'Ch3 Flash',
    0x044: 'Ch3 Cap2',
    0x048: 'Ch3 Cap3',
    0x04C: 'Ch3 Cap4',
}


def _freq(v):
    return FREQ_NAMES.get(v, 'Rsvd')


def _mps(v):
    return MPS_NAMES.get(v, 'Rsvd')


def _mrrs(v):
    return MRRS_NAMES.get(v, 'Rsvd')


def _config_reg_suffix(addr):
    name = CONFIG_REG_SHORT.get(addr & 0x0FFC)
    return (' (%s)' % name) if name else ''


def decode_config_reg(addr, value):
    """Decode eSPI target configuration registers; one compact line per field.

    Tables are compact so each line fits the 200 px DSView column width
    without wrapping (which would make rows taller and show fewer rows).
    """
    off = addr & 0x0FFC
    v = value & 0xFFFFFFFF
    lines = []

    if off == 0x004:
        lines.append('RSV(BIT31:8)=0x%06X' % ((v >> 8) & 0xFFFFFF))
        lines.append('VersionID(BIT7:0)=0x%02X' % (v & 0xFF))

    elif off == 0x008:
        am = (v >> 28) & 1
        ms = (v >> 26) & 3
        msup = (v >> 24) & 3
        od = (v >> 23) & 1
        of = (v >> 20) & 7
        mf = (v >> 16) & 7
        mw = (v >> 12) & 0xF
        ch = v & 0xFF
        # Fields are listed from highest bit to lowest bit (MSB -> LSB),
        # matching the STS bit-row order shown in the STS column.
        lines.append('CRC_ChkEn(BIT31)=%d' % ((v >> 31) & 1))
        lines.append('RespModEn(BIT30)=%d' % ((v >> 30) & 1))
        lines.append('RTC_BMC(BIT29)=%d' % ((v >> 29) & 1))
        lines.append('AlertMode(BIT28)=%s'
                     % ('Alert#pin' if am else 'I/O[1]pin'))
        lines.append('IOMode(BIT27:26)=%s' % IOR_MODE_SELECT[ms])
        lines.append('IOSupport(BIT25:24)=%s' % IOR_MODE_SUPPORT[msup])
        lines.append('OD_AlertSel(BIT23)=%d(%s)'
                     % (od, 'OD' if od else 'driven'))
        lines.append('OpFreq(BIT22:20)=%s' % _freq(of))
        lines.append('OD_AlertSup(BIT19)=%d' % ((v >> 19) & 1))
        lines.append('MaxFreq(BIT18:16)=%s' % _freq(mf))
        lines.append('WAIT_Max(BIT15:12)=%d' % (16 if mw == 0 else mw))
        lines.append('RSV(BIT11:8)=0x%X' % ((v >> 8) & 0xF))
        lines.append('Channels: RSV(BIT7:4)=0x%X' % ((ch >> 4) & 0xF))
        lines.append('Channels: Flash(BIT3)=%d' % ((ch >> 3) & 1))
        lines.append('Channels: OOB(BIT2)=%d' % ((ch >> 2) & 1))
        lines.append('Channels: VW(BIT1)=%d' % ((ch >> 1) & 1))
        lines.append('Channels: PC(BIT0)=%d' % ((ch >> 0) & 1))

    elif off == 0x010:
        lines.append('MaxRdReq(BIT14:12)=%s' % _mrrs((v >> 12) & 7))
        lines.append('MaxPldSel(BIT10:8)=%s' % _mps((v >> 8) & 7))
        lines.append('MaxPldSup(BIT6:4)=%s' % _mps((v >> 4) & 7))
        lines.append('BusMaster(BIT2)=%d' % ((v >> 2) & 1))
        lines.append('Ready(BIT1)=%d' % ((v >> 1) & 1))
        lines.append('Enable(BIT0)=%d' % (v & 1))

    elif off == 0x020:
        om = (v >> 16) & 0x3F
        ms = (v >> 8) & 0x3F
        lines.append('OpMaxCount(BIT21:16)=%d' % om)
        lines.append('MaxCountSup(BIT13:8)=%d' % ms)
        lines.append('Ready(BIT1)=%d' % ((v >> 1) & 1))
        lines.append('Enable(BIT0)=%d' % (v & 1))

    elif off == 0x030:
        lines.append('MaxPldSel(BIT10:8)=%s' % _mps((v >> 8) & 7))
        lines.append('MaxPldSup(BIT6:4)=%s' % _mps((v >> 4) & 7))
        lines.append('Ready(BIT1)=%d' % ((v >> 1) & 1))
        lines.append('Enable(BIT0)=%d' % (v & 1))

    elif off == 0x040:
        fsc = (v >> 16) & 3
        fm = (v >> 11) & 1
        es = (v >> 2) & 7
        es_names = {0: 'Rsvd', 1: '4K', 2: '64K',
                    3: '4K&64K', 4: '128K', 5: '256K'}
        lines.append('RPMC_Op1(BIT31:24)=0x%02X' % ((v >> 24) & 0xFF))
        lines.append('RPMC_Cnt(BIT23:20)=%d' % (((v >> 20) & 0xF) + 1))
        lines.append('ShareCap(BIT17:16)=%s' % FLASH_SHARING_CAP[fsc])
        lines.append('MaxRdReq(BIT14:12)=%s' % _mrrs((v >> 12) & 7))
        lines.append('ShareMode(BIT11)=%s'
                     % ('TgtAtt' if fm else 'CtrlAtt'))
        lines.append('MaxPldSel(BIT10:8)=%s' % _mps((v >> 8) & 7))
        lines.append('MaxPldSup(BIT7:5)=%s' % _mps((v >> 5) & 7))
        lines.append('EraseBlkSz(BIT4:2)=%s' % es_names.get(es, 'Rsvd'))
        lines.append('Ready(BIT1)=%d' % ((v >> 1) & 1))
        lines.append('Enable(BIT0)=%d' % (v & 1))

    elif off == 0x044:
        ebs = (v >> 8) & 0xFF
        names = []
        if ebs & 0x04:
            names.append('4K')
        if ebs & 0x20:
            names.append('32K')
        if ebs & 0x40:
            names.append('64K')
        if ebs & 0x80:
            names.append('128K')
        if len(names) == 4:
            names = ['all']
        r = v & 7
        rname = {0: '64B', 1: '64B', 2: '128B', 3: '256B',
                 4: '512B', 5: '1KB', 6: '2KB', 7: '4KB'}[r]
        lines.append('RPMC_Devices(BIT23:22)=%d' % (((v >> 22) & 3) + 1))
        lines.append('RPMC_Cnts(BIT21:16)=%d' % ((v >> 16) & 0x3F))
        lines.append('EraseBlks(BIT15:8)=0x%02X[%s]'
                     % (ebs, ','.join(names) if names else 'none'))
        lines.append('MaxRdReq(BIT2:0)=%s' % rname)

    elif off == 0x048:
        lines.append('D2 RPMC_Op1(BIT31:24)=%02X' % ((v >> 24) & 0xFF))
        lines.append('D2 RPMC_Cnt(BIT23:20)=%d' % (((v >> 20) & 0xF) + 1))

    elif off == 0x04C:
        lines.append('D4 RPMC_Op1(BIT31:24)=%02X' % ((v >> 24) & 0xFF))
        lines.append('D4 RPMC_Cnt(BIT23:20)=%d' % (((v >> 20) & 0xF) + 1))
        lines.append('D3 RPMC_Op1(BIT15:8)=%02X' % ((v >> 8) & 0xFF))
        lines.append('D3 RPMC_Cnt(BIT7:4)=%d' % (((v >> 4) & 0xF) + 1))

    else:
        lines.append('Register 0x%03X=0x%08X' % (off, v))

    return lines


class BitReader(object):
    """Reconstruct bytes from sampled eSPI clock slots."""

    def __init__(self, clocks, mode, phase, start=0, end=None):
        self.clocks = clocks
        self.mode = mode
        self.phase = phase
        self.start = start
        self.pos = start
        self.end = len(clocks) if end is None else end

    def remaining(self):
        return self.end - self.pos

    def clocks_per_byte(self):
        if self.mode == 'single':
            return 8
        if self.mode == 'dual':
            return 4
        return 2

    def read_byte(self):
        n = self.clocks_per_byte()
        if self.pos + n > self.end:
            return None
        val = 0
        if self.mode == 'single':
            lane = 2 if self.phase == 'rsp' else 1
            for k in range(8):
                c = self.clocks[self.pos + k]
                val = (val << 1) | (1 if c[lane] else 0)
        elif self.mode == 'dual':
            for k in range(4):
                c = self.clocks[self.pos + k]
                pair = (1 if c[1] else 0) | ((1 if c[2] else 0) << 1)
                val |= pair << (6 - 2 * k)
        else:
            for k in range(2):
                c = self.clocks[self.pos + k]
                nib = ((1 if c[1] else 0) |
                       ((1 if c[2] else 0) << 1) |
                       ((1 if c[3] else 0) << 2) |
                       ((1 if c[4] else 0) << 3))
                if k == 0:
                    val |= nib << 4
                else:
                    val |= nib
        p0 = self.pos
        self.pos += n
        p1 = self.pos - 1
        ss = self.clocks[p0][0]
        if self.pos < len(self.clocks):
            # End at the next field's first sample so adjacent waveform
            # rectangles touch exactly (no zoom-dependent sample gap).
            es = self.clocks[self.pos][0]
        else:
            es = self.clocks[p1][0] + 1
        return (val, p0, p1, ss, es)


class Decoder(srd.Decoder):
    api_version = 3
    id = 'espi'
    # DSView formats list-viewer column titles as "<name>: <row title>".
    # Standard DSView decoder name: must be non-empty so the decoder is
    # visible/searchable in the "Decoder" selection list (searches both
    # name and id; id is 'espi'). Table headers are prefixed with
    # "eSPI: " by DSView because this name is used for row titles.
    name = 'eSPI'
    longname = 'Enhanced Serial Peripheral Interface (eSPI)'
    desc = 'Intel eSPI bus (Base Specification R1.5).'
    license = 'gplv2+'
    inputs = ['logic']
    outputs = []
    tags = ['Embedded/industrial']

    channels = (
        {'id': 'clk', 'type': 0, 'name': 'CLK',
         'desc': 'eSPI serial clock', 'idn': 'dec_espi_chan_clk'},
        {'id': 'cs_n', 'type': -1, 'name': 'CS#',
         'desc': 'Chip select (active low)', 'idn': 'dec_espi_chan_cs'},
        {'id': 'io0', 'type': 1, 'name': 'IO[0]',
         'desc': 'eSPI data line I/O[0]', 'idn': 'dec_espi_chan_io0'},
        {'id': 'io1', 'type': 1, 'name': 'IO[1]',
         'desc': 'eSPI data line I/O[1]', 'idn': 'dec_espi_chan_io1'},
    )

    optional_channels = (
        {'id': 'io2', 'type': 1, 'name': 'IO[2]',
         'desc': 'eSPI data line I/O[2] (required for Quad I/O)',
         'idn': 'dec_espi_opt_chan_io2'},
        {'id': 'io3', 'type': 1, 'name': 'IO[3]',
         'desc': 'eSPI data line I/O[3] (required for Quad I/O)',
         'idn': 'dec_espi_opt_chan_io3'},
        {'id': 'alert_n', 'type': -1, 'name': 'ALERT#',
         'desc': 'Alert (active low)', 'idn': 'dec_espi_opt_chan_alert'},
        {'id': 'reset_n', 'type': -1, 'name': 'RESET#',
         'desc': 'eSPI Reset (active low)', 'idn': 'dec_espi_opt_chan_reset'},
    )

    options = (
        {'id': 'io_mode', 'desc': 'I/O mode (auto: detect from frames / follow SET_CONFIGURATION)',
         'default': 'single', 'values': ('single', 'dual', 'quad', 'auto'),
         'idn': 'dec_espi_opt_io_mode'},
        {'id': 'cs_polarity', 'desc': 'Chip select polarity',
         'default': 'active-low', 'values': ('active-low', 'active-high'),
         'idn': 'dec_espi_opt_cs_pol'},
        {'id': 'display_profile',
         'desc': 'Display profile (compact: fewer rows/annotations; full: all rows)',
         'default': 'compact', 'values': ('compact', 'full'),
         'idn': 'dec_espi_opt_display_profile'},
    )

    annotations = (
        # Table column annotations (3-tuples: colour type, name, description)
        ('2', 'opcode', 'Command opcode'),
        ('12', 'response', 'Response opcode'),
        ('3', 'cyctype', 'Cycle type / decoded field descriptions'),
        ('3', 'tag', 'Tag'),
        ('3', 'len', 'Length'),
        ('9', 'address', 'Address'),
        ('10', 'd0', 'Data byte D0'),
        ('10', 'd1', 'Data byte D1'),
        ('10', 'd2', 'Data byte D2'),
        ('10', 'd3', 'Data byte D3'),
        ('10', 'd4', 'Data byte D4'),
        ('10', 'd5', 'Data byte D5'),
        ('10', 'd6', 'Data byte D6'),
        ('10', 'd7', 'Data byte D7'),
        ('4', 'sc', 'Split completion'),
        ('5', 'status', 'Status'),
        ('6', 'crc', 'CRC'),
        ('0', 'crc-error', 'CRC error'),
        ('1', 'memo', 'Error/Warning notes'),
        ('0', 'warning', 'Warning'),
        # Waveform row annotations
        # Stock DSView uses a fixed 16-color palette; these indices select the
        # closest standard colors (decoder-only, no DSView patch):
        #   opcode   idx 2  #FCAE3E  ~ RGB(255,153,48)
        #   address  idx 9  #64D1D2  ~ RGB(204,255,255)
        #   data     idx 10 #729FCF  ~ RGB(153,204,255)
        #   crc      idx 7  #4EDC44  ~ RGB(0,255,0)
        #   tar      idx 13 #AD7FA8  ~ RGB(205,205,205)
        #   response idx 11 #D476C4  ~ RGB(204,153,255)
        #   status   idx 8  #55D795  ~ RGB(204,255,204)
        ('2', 'wave-opcode', 'Wave opcode'),
        ('3', 'wave-header', 'Wave header / control'),
        ('9', 'wave-address', 'Wave address'),
        ('10', 'wave-data', 'Wave data'),
        ('7', 'wave-crc', 'Wave CRC'),
        ('0', 'wave-crc-error', 'Wave CRC error'),
        ('13', 'wave-tar', 'Wave Turn-Around'),
        ('11', 'wave-response', 'Wave response'),
        ('8', 'wave-status', 'Wave status'),
        ('1', 'wave-event', 'Wave Alert/Reset event'),
        ('0', 'wave-warning', 'Wave warning'),
        # Dedicated protocol-table columns (appended to keep existing indices)
        ('10', 'data-col', 'Raw data bytes (max 8 per row)'),
        ('8', 'sts-col', 'Status (STS) fields'),
        ('10', 'ascii-col', 'ASCII view of raw data bytes'),
    )

    # Protocol table uses seven columns (plus the waveform row):
    #   OpCode/Response | Details | Data | ASCII | STS | CRC | ERROR/WARING
    # OpCode/Response = command/response opcode; Details = protocol &
    # decoded payload fields; Data = raw bytes (<= 8 bytes/row); ASCII =
    # printable ASCII view aligned with each Data row; STS = Status value
    # and defined-bit decode; CRC = command/response CRC value;
    # ERROR/WARING = warnings/errors/notes. DSView hides annotation rows
    # whose title contains "warning" or "bit", so the label uses WARING
    # (not the full word WARNING) to keep the column visible; the waveform
    # row title keeps "bit" so DSView hides it from the protocol table.
    annotation_rows = (
        ('opcode_response', 'OpCode/Response', (ANN_OPCODE, ANN_RESPONSE)),
        ('details', 'Details', (ANN_CYCTYPE,)),
        ('data', 'Data', (ANN_DATA_COL,)),
        ('ascii', 'ASCII', (ANN_ASCII_COL,)),
        ('sts', 'STS', (ANN_STS_COL,)),
        ('crc', 'CRC', (ANN_CRC_OK, ANN_CRC_ERR)),
        ('memo', 'ERROR/WARING', (ANN_MEMO, ANN_WARN)),
        ('wave', 'eSPI_Bus bits',
         (W_OPCODE, W_HEADER, W_ADDR, W_DATA, W_CRC, W_CRC_ERR,
          W_TAR, W_RESP, W_STATUS, W_EVENT, W_WARN)),
    )

    def __init__(self):
        self.reset()

    def reset(self):
        self.samplerate = None
        self.clocks = []
        self.auto_mode = False
        self.cur_mode = 'single'
        self.mode_opt = 'single'
        self.cs_polarity = 'active-low'
        self.display_profile = 'compact'
        self.compact = True
        self.cs_active_level = 0
        self.cs_assert_edge = 'f'
        self.cs_deassert_edge = 'r'
        self.have_io2 = False
        self.have_io3 = False
        self.have_alert = False
        self.have_reset = False
        self.alert_start = None
        self.reset_start = None
        self._cmd_cells = {}
        self._rsp_cells = {}
        self._active_cells = {}
        self._cmd_notes = []
        self._rsp_notes = []
        self._cmd_warnings = []
        self._rsp_warnings = []
        self._notes = []
        self._warnings = []
        self._detail_rows = []
        self._data_rows = []
        self._ascii_rows = []
        self._sts_rows = []
        self._cmd_span = (0, 0)
        self._rsp_span = (0, 0)
        self._frame_end_sample = 0
        self._txn_start = 0
        self._cmd_emitted = False
        self._rsp_started = False
        self._rsp_emitted = False
        # Suppress repeated "CS# low without CLK" noise warnings: emit one
        # warning row per decode run instead of one per glitch pulse.
        self._no_clk_warned = False
        # Auto-mode I/O detection and output buffering state.
        self._auto_verified = False
        self._out_buf = None
        self._empty_texts = ['']
        self._cs_glitch_samples = 0

    def start(self):
        self.out_ann = self.register(srd.OUTPUT_ANN)
        self.mode_opt = self.options['io_mode']
        self.auto_mode = (self.mode_opt == 'auto')
        self.cur_mode = 'single' if self.auto_mode else self.mode_opt
        self._auto_verified = not self.auto_mode
        self._out_buf = None
        self._empty_texts = ['']
        self.display_profile = self.options.get('display_profile', 'compact')
        if self.display_profile not in ('compact', 'full'):
            self.display_profile = 'compact'
        self.compact = (self.display_profile == 'compact')
        self.cs_polarity = self.options['cs_polarity']
        if self.cs_polarity == 'active-low':
            self.cs_active_level = 0
            self.cs_assert_edge = 'f'
            self.cs_deassert_edge = 'r'
        else:
            self.cs_active_level = 1
            self.cs_assert_edge = 'r'
            self.cs_deassert_edge = 'f'

    def metadata(self, key, value):
        if key == srd.SRD_CONF_SAMPLERATE:
            self.samplerate = value

    # ------------------------------------------------------ output primitives
    def tset(self, cells, col, text, ss=0, es=0, cls=None):
        cells[col] = (text, cls, ss, es)

    def _emit_ann(self, ss, es, cls, texts):
        if self._out_buf is not None:
            self._out_buf.append((ss, es, cls, texts))
        else:
            self.put(ss, es, self.out_ann, [cls, texts])

    def wave_put(self, wcls, ss, es, texts):
        if isinstance(texts, str):
            texts = [texts]
        texts = [t for t in texts if t]
        if not texts:
            return
        if len(texts) > 5:
            texts = texts[:5]
        if ss is None:
            ss = 0
        if es is None or es < ss:
            es = ss
        buf = self._out_buf
        if buf is None:
            self.put(ss, es, self.out_ann, [wcls, texts])
        else:
            buf.append((ss, es, wcls, texts))

    def _merge_memo(self, cells, notes, warnings, span):
        cells = dict(cells)
        memo_parts = []
        if notes:
            memo_parts.extend(notes)
        if warnings:
            memo_parts.extend(['Warning: ' + w for w in warnings])
        if memo_parts:
            old = cells.get(COL_MEMO)
            if old and old[0]:
                memo_parts.insert(0, old[0])
            cls = ANN_WARN if warnings else ANN_MEMO
            ss, es = span
            if ss is None:
                ss = 0
            if es is None or es < ss:
                es = ss
            cells[COL_MEMO] = ('; '.join(memo_parts), cls, ss, es)
        return cells

    # Table cells are single-line text; DSView draws no visible column
    # separators (showGrid is off). Pad each non-empty cell with spaces so
    # adjacent column contents leave a visual gutter; the column resize
    # boundary still lies between columns.
    def _pad_table_text(self, text):
        return '  ' + text + '  '

    def _put_col(self, cell, default_cls, prefix='', pad=True):
        buf = self._out_buf
        if cell is None or cell[0] in (None, ''):
            if buf is None:
                self.put(0, 0, self.out_ann,
                         [default_cls, self._empty_texts])
            else:
                buf.append((0, 0, default_cls, self._empty_texts))
            return
        text, cls, ss, es = cell
        if cls is None:
            cls = default_cls
        if ss is None:
            ss = 0
        if es is None or es < ss:
            es = ss
        if pad:
            text = self._pad_table_text(text)
        texts = [prefix + text]
        if buf is None:
            self.put(ss, es, self.out_ann, [cls, texts])
        else:
            buf.append((ss, es, cls, texts))

    def _collect_detail_items(self, cells):
        detail_items = []

        def add_detail(cell, prefix='', compact_skip_rsp=False):
            if cell is None or cell[0] in (None, ''):
                return
            txt, _cls, ss, es = cell
            if ss is None:
                ss = 0
            if es is None or es < ss:
                es = ss
            for line in txt.split('\n'):
                if line == '':
                    continue
                if compact_skip_rsp and self.compact and (
                        line.startswith('RSP Mod=') or
                        line.startswith('RSP RSV=') or
                        line.startswith('RSP WAIT_STATE=') or
                        line.startswith('RSP Delay=')):
                    continue
                detail_items.append((prefix + line, ss, es))

        add_detail(cells.get(COL_INFO), compact_skip_rsp=True)
        add_detail(cells.get(COL_CYCTYPE))
        add_detail(cells.get(COL_TAG), 'Tag=')
        add_detail(cells.get(COL_LEN), 'LEN=')
        add_detail(cells.get(COL_ADDRESS), 'Address=')
        add_detail(cells.get(COL_SC), 'SC=')
        return detail_items

    def _data_range_label(self, first, last):
        # Zero-padded fixed-width byte range, e.g. 00~07 / 08~15, so the
        # data bytes start at the same column on every Data row.
        return '%02d~%02d' % (first, last)

    def _main_data_cell(self, cells):
        data_cell = cells.get(COL_DATA)
        if data_cell is not None:
            return data_cell
        data_vals = []
        data_ss = None
        data_es = None
        for col in (COL_D0, COL_D1, COL_D2, COL_D3,
                    COL_D4, COL_D5, COL_D6, COL_D7):
            c = cells.get(col)
            if c is not None and c[0] not in (None, ''):
                data_vals.append(c[0])
                ss, es = c[2], c[3]
                if ss is None:
                    ss = 0
                if es is None or es < ss:
                    es = ss
                data_ss = ss if data_ss is None else min(data_ss, ss)
                data_es = es if data_es is None else max(data_es, es)
        if not data_vals:
            return None
        rng = self._data_range_label(0, len(data_vals) - 1)
        # No space after ':' so an 8-byte line fits the 200 px column.
        return ('%s:%s' % (rng, ' '.join(data_vals)), None, data_ss, data_es)

    def _main_ascii_cell(self, cells):
        ascii_cell = cells.get(COL_ASCII)
        if ascii_cell is not None:
            return ascii_cell
        data_vals = []
        data_ss = None
        data_es = None
        for col in (COL_D0, COL_D1, COL_D2, COL_D3,
                    COL_D4, COL_D5, COL_D6, COL_D7):
            c = cells.get(col)
            if c is not None and c[0] not in (None, ''):
                try:
                    data_vals.append(int(c[0], 16))
                except (TypeError, ValueError):
                    continue
                ss, es = c[2], c[3]
                if ss is None:
                    ss = 0
                if es is None or es < ss:
                    es = ss
                data_ss = ss if data_ss is None else min(data_ss, ss)
                data_es = es if data_es is None else max(data_es, es)
        if not data_vals:
            return None
        return (self._ascii_text(data_vals), None, data_ss, data_es)

    def _main_sts_cell(self, cells):
        sts_cell = cells.get(COL_STS)
        if sts_cell is not None:
            return sts_cell
        status_cell = cells.get(COL_STATUS)
        if status_cell is not None and status_cell[0] not in (None, ''):
            return ('0x' + status_cell[0], None,
                    status_cell[2], status_cell[3])
        return None

    def _main_crc_cell(self, cells):
        crc_cell = cells.get(COL_CRC)
        if crc_cell is None or crc_cell[0] in (None, ''):
            return None
        return crc_cell

    def _emit_cells_row(self, op_cell, detail_item, data_cell, ascii_cell,
                        sts_cell, crc_cell, memo_cell):
        # One table row: OpCode/Response | Details | Data | ASCII | STS | CRC
        # | ERROR/WARING
        self._put_col(op_cell, ANN_OPCODE)
        buf = self._out_buf
        if detail_item is not None:
            text, ss, es = detail_item
            texts = [self._pad_table_text(text)]
            if buf is None:
                self.put(ss, es, self.out_ann, [ANN_CYCTYPE, texts])
            else:
                buf.append((ss, es, ANN_CYCTYPE, texts))
        elif buf is None:
            self.put(0, 0, self.out_ann,
                     [ANN_CYCTYPE, self._empty_texts])
        else:
            buf.append((0, 0, ANN_CYCTYPE, self._empty_texts))
        # Data cells are not outer-padded: an 8-byte row already reaches the
        # 200 px column limit, and extra spaces would wrap it to two lines.
        self._put_col(data_cell, ANN_DATA_COL, pad=False)
        self._put_col(ascii_cell, ANN_ASCII_COL)
        self._put_col(sts_cell, ANN_STS_COL)
        self._put_col(crc_cell, ANN_CRC_OK)
        self._put_col(memo_cell, ANN_MEMO)

    def _emit_aligned_rows(self, op_cell, detail_items, data_rows, ascii_rows,
                           sts_rows, main_data_cell, main_ascii_cell,
                           main_sts_cell, main_crc_cell, memo_cell):
        # Table columns are aligned by row index: Details attribute i,
        # Data continuation i, ASCII continuation i and STS item i share the
        # same table row. Row 0 carries OpCode/Response + first Details item
        # + Data 00~07 + ASCII + raw STS value + CRC + ERROR/WARING;
        # continuation rows start right below it.
        start = self._txn_start
        op_ok = op_cell is not None and op_cell[0] not in (None, '')
        has_memo = memo_cell is not None and memo_cell[0] not in (None, '')
        data_cells = []
        ascii_cells = []
        if main_data_cell is not None:
            data_cells.append(main_data_cell)
            ascii_cells.append(main_ascii_cell)
        for i, text in enumerate(data_rows):
            data_cells.append((text, None, start, start))
            if i < len(ascii_rows) and ascii_rows[i] is not None:
                ascii_cells.append((ascii_rows[i], None, start, start))
            else:
                ascii_cells.append(None)
        sts_cells = []
        if main_sts_cell is not None:
            sts_cells.append(main_sts_cell)
        for text in sts_rows:
            sts_cells.append((text, None, start, start))
        if (not op_ok and not detail_items and not data_cells and
                not sts_cells and main_crc_cell is None and not has_memo):
            return
        nrows = max(1, len(detail_items), len(data_cells), len(sts_cells))
        for idx in range(nrows):
            self._emit_cells_row(
                op_cell if idx == 0 else None,
                detail_items[idx] if idx < len(detail_items) else None,
                data_cells[idx] if idx < len(data_cells) else None,
                ascii_cells[idx] if idx < len(ascii_cells) else None,
                sts_cells[idx] if idx < len(sts_cells) else None,
                main_crc_cell if idx == 0 else None,
                memo_cell if idx == 0 else None)

    def _flatten_detail_rows(self, start):
        """Split pending detail rows into Details lines and extra Memo rows."""
        details = []
        extras = []
        for row in self._detail_rows:
            if set(row.keys()) == set([COL_CYCTYPE]):
                val = row[COL_CYCTYPE]
                text, cls = val if isinstance(val, tuple) else (val, None)
                for line in text.split('\n'):
                    if line != '':
                        details.append((line, start, start))
            else:
                cells = {}
                for col, val in row.items():
                    if isinstance(val, tuple):
                        text, cls = val
                    else:
                        text, cls = val, None
                    cells[col] = (text, cls, start, start)
                extras.append(cells)
        return details, extras

    def emit_table_row(self, cells, notes=None, warnings=None, span=(0, 0)):
        """Emit a standalone multi-column row (no pending block rows)."""
        cells = self._merge_memo(cells, notes, warnings, span)
        op_cell = cells.get(COL_OPCODE)
        detail_items = self._collect_detail_items(cells)
        self._emit_aligned_rows(
            op_cell, detail_items, [], [], [],
            self._main_data_cell(cells), self._main_ascii_cell(cells),
            self._main_sts_cell(cells), self._main_crc_cell(cells),
            cells.get(COL_MEMO))

    def emit_table_block(self, cells, notes=None, warnings=None, span=(0, 0)):
        """Emit a frame/response block: all pending Details, Data, ASCII and
        STS rows are aligned in parallel columns and completed before the
        next command row starts."""
        cells = self._merge_memo(cells, notes, warnings, span)
        start = self._txn_start
        detail_items = self._collect_detail_items(cells)
        extra_details, extra_rows = self._flatten_detail_rows(start)
        detail_items.extend(extra_details)
        data_rows = list(self._data_rows)
        ascii_rows = list(self._ascii_rows)
        sts_rows = list(self._sts_rows)
        self._emit_aligned_rows(
            cells.get(COL_OPCODE), detail_items, data_rows, ascii_rows,
            sts_rows, self._main_data_cell(cells),
            self._main_ascii_cell(cells), self._main_sts_cell(cells),
            self._main_crc_cell(cells), cells.get(COL_MEMO))
        for row_cells in extra_rows:
            self.emit_table_row(row_cells)
        self._detail_rows = []
        self._data_rows = []
        self._ascii_rows = []
        self._sts_rows = []

    def add_note(self, text):
        if self._notes is not None:
            self._notes.append(text)

    def add_detail_line(self, text):
        self._detail_rows.append({COL_CYCTYPE: (text, None)})

    def add_detail_cells(self, items):
        """items: dict col -> (text, cls_or_None)"""
        self._detail_rows.append(dict(items))

    def add_data_row(self, text, ascii_text=None):
        self._data_rows.append(text)
        self._ascii_rows.append(ascii_text)

    def add_sts_row(self, text):
        self._sts_rows.append(text)

    def finish_details(self):
        # Normal command/response blocks consume all pending rows in
        # emit_table_block(); leftovers are late warning rows (e.g. auto I/O
        # mode warnings or parse-error warnings) and are emitted here.
        if self._detail_rows or self._data_rows or self._sts_rows:
            self.emit_table_block({})

    def warn(self, ss, es, text):
        if self._warnings is not None:
            self._warnings.append(text)
        else:
            self.emit_standalone_warning(ss, es, text)

    def emit_standalone_warning(self, ss, es, text):
        msg = text if text.startswith('Warning: ') else 'Warning: ' + text
        self.emit_table_row({COL_MEMO: (msg, ANN_WARN, ss, es)})
        if ss is not None and es is not None and es >= ss:
            self.wave_put(W_WARN, ss, es, [msg, 'Warning', 'WARN'])

    def emit_event_row(self, ss, es, table_text, wave_texts):
        self.emit_table_row({COL_OPCODE: (table_text, ANN_OPCODE, ss, es)})
        self.wave_put(W_EVENT, ss, es, wave_texts)

    def finish_cmd_row(self):
        if self._cmd_emitted:
            return
        self.emit_table_block(self._cmd_cells, self._cmd_notes,
                              self._cmd_warnings, self._cmd_span)
        self._cmd_emitted = True

    def finish_rsp_row(self):
        if self._rsp_emitted:
            return
        self.emit_table_block(self._rsp_cells, self._rsp_notes,
                              self._rsp_warnings, self._rsp_span)
        self._rsp_emitted = True

    # ------------------------------------------------------------------ utils
    def bit(self, v):
        return 1 if v else 0

    def cs_active(self, cs):
        return self.bit(cs) == self.cs_active_level

    def crc8(self, data):
        crc = 0
        for b in data:
            crc ^= b
            for _ in range(8):
                if crc & 0x80:
                    crc = ((crc << 1) ^ 0x07) & 0xFF
                else:
                    crc = (crc << 1) & 0xFF
        return crc

    def rb(self, rd, crc_list=None):
        b = rd.read_byte()
        if b is None:
            raise ParseError('frame ended before all expected bits were received')
        if crc_list is not None:
            crc_list.append(b[0])
        return b

    def pkt_end(self, rd):
        if rd.pos <= 0:
            return 0
        if rd.pos < len(rd.clocks):
            return rd.clocks[rd.pos][0] - 1
        return rd.clocks[len(rd.clocks) - 1][0] + 1

    def opcode_name(self, opcode):
        if opcode in OPCODE_NAMES:
            return OPCODE_NAMES[opcode]
        if 0x40 <= opcode <= 0x4F:
            return SHORT_OPCODES[opcode & 0xFC]
        return 'UNKNOWN_0x%02X' % opcode

    # -------------------------------------------------------- table emitters
    def emit_command_opcode(self, ob, opcode):
        opcode = ob[0]
        cells = self._active_cells
        if 0x40 <= opcode <= 0x4F:
            name = self.opcode_name(opcode)
            lc = opcode & 0x03
            ln = SHORT_LEN.get(lc)
            table = '%s(%02X)' % (name, opcode)
            base = SHORT_OPCODES[opcode & 0xFC].replace('_SHORT', '')
            abbr = base.replace('PUT_', '')
            if ln is not None:
                wave = ['%s len=%d (0x%02X)' % (name, ln, opcode),
                        '%s(%02X)' % (base, opcode),
                        '%s(%02X)' % (abbr, opcode), abbr]
            else:
                wave = ['%s (0x%02X)' % (name, opcode),
                        '%s(%02X)' % (base, opcode), abbr]
        else:
            name = self.opcode_name(opcode)
            if name.startswith('UNKNOWN_'):
                table = 'UNKNOWN(%02X)' % opcode
                wave = ['Unknown opcode (0x%02X)' % opcode,
                        'UNK(%02X)' % opcode, '?']
            else:
                table = '%s(%02X)' % (name, opcode)
                short = OPCODE_SHORT.get(name, name)
                wave = ['%s (0x%02X)' % (name, opcode),
                        '%s(%02X)' % (short, opcode), short]
                abbr = OPCODE_ABBR.get(short)
                if abbr:
                    wave.append(abbr)
        self.tset(cells, COL_OPCODE, table, ob[3], ob[4], ANN_OPCODE)
        self.wave_put(W_OPCODE, ob[3], ob[4], wave)

    def emit_cycle_type(self, ct_b, table_text, wave_texts):
        self.tset(self._active_cells, COL_CYCTYPE, table_text,
                  ct_b[3], ct_b[4], ANN_CYCTYPE)
        self.wave_put(W_HEADER, ct_b[3], ct_b[4], wave_texts)

    def parse_header_tl(self, rd, crc_list, zero_4096=True, erase=False):
        b1 = self.rb(rd, crc_list)
        b2 = self.rb(rd, crc_list)
        tag = (b1[0] >> 4) & 0x0F
        raw_len = ((b1[0] & 0x0F) << 8) | b2[0]
        self.tset(self._active_cells, COL_TAG, '%X' % tag, b1[3], b2[4], ANN_TAG)
        extra = ''
        if zero_4096:
            len_bytes = 4096 if raw_len == 0 else raw_len
            len_text = '%03X (%d bytes)' % (raw_len, len_bytes)
            full = 'TAG(0x%X) LEN(0x%03X) (%d bytes)' % (tag, raw_len, len_bytes)
            cands = [full,
                     'TAG(%X) LEN(%d)' % (tag, len_bytes),
                     'TAG(%X) L(%d)' % (tag, len_bytes),
                     'TAG(%X)' % tag]
        else:
            len_bytes = 0
            if erase:
                code = raw_len & 0x07
                extra = ' [block code %d]' % code
                len_text = '%03X (erase size code %d)' % (raw_len, code)
            else:
                len_text = '%03X' % raw_len
            full = 'TAG(0x%X) LEN(0x%03X)%s' % (tag, raw_len, extra)
            cands = [full,
                     'TAG(%X) LEN(%X)' % (tag, raw_len),
                     'TAG(%X) L(%X)' % (tag, raw_len),
                     'TAG(%X)' % tag]
        self.tset(self._active_cells, COL_LEN, len_text, b1[3], b2[4], ANN_LEN)
        self.wave_put(W_HEADER, b1[3], b2[4], cands)
        return tag, raw_len, len_bytes

    def _payload_error_info(self, exc, opcode, mod):
        """Return (kind, wave_label, mark_pos, mark_end_pos) for an error."""
        if isinstance(exc, PayloadFormatError):
            return (exc.kind, exc.wave_label,
                    exc.mark_pos, exc.mark_end_pos)
        msg = str(exc)
        kind = 'Payload'
        if opcode in (0x01, 0x02, 0x03) or (opcode == 0x25 and mod == 1):
            kind = 'PC'
        elif opcode == 0x05 or (opcode == 0x25 and mod == 2):
            kind = 'VW'
        elif opcode == 0x07:
            kind = 'OOB'
        elif opcode in (0x09, 0x0A, 0x0B) or (opcode == 0x25 and mod == 3):
            kind = 'Flash'
        elif opcode == 0x21:
            kind = 'Config'
        elif 0x40 <= opcode <= 0x4F:
            kind = 'Short'
        if 'frame ended before all expected bits' in msg or \
                'missing or incomplete response' in msg:
            reason = 'payload size invalid'
        elif 'unknown Peripheral cycle type' in msg:
            kind = 'PC'
            reason = 'cycle type invalid'
        elif 'unknown Flash cycle type' in msg:
            kind = 'Flash'
            reason = 'cycle type invalid'
        elif 'unknown OOB cycle type' in msg:
            kind = 'OOB'
            reason = 'cycle type invalid'
        else:
            reason = 'payload invalid'
        return kind, 'ERR:%s %s' % (kind, reason), None, None

    def _wave_error_texts(self, label):
        """Candidate labels for a red waveform error block."""
        if label == 'ERR:Flash payload size invalid':
            return [label, 'ERR:Flash payload', 'ERR:FLASH', 'ERR']
        if label.startswith('ERR:OOB'):
            short = label.rsplit(' ', 1)[0]
            return [label, short, 'ERR:OOB', 'ERR']
        short = label.rsplit(' ', 1)[0]
        return [label, short, 'ERR']

    def _raw_phase_bytes(self, rd, start, end):
        """Decode response-phase clock slots into raw byte values."""
        tmp = BitReader(rd.clocks, rd.mode, 'rsp', start=start, end=end)
        vals = []
        while tmp.remaining() >= tmp.clocks_per_byte():
            item = tmp.read_byte()
            if item is None:
                break
            vals.append(item[0])
        return vals

    def emit_address(self, bs, value, nbits, suffix=''):
        digits = nbits // 4
        self.tset(self._active_cells, COL_ADDRESS,
                  '%0*X%s' % (digits, value, suffix),
                  bs[0][3], bs[-1][4], ANN_ADDRESS)
        for b in bs:
            self.wave_put(W_ADDR, b[3], b[4],
                          ['ADDR(%02X)' % b[0], 'A(%02X)' % b[0]])

    def data_chunk_lines(self, bs, start=0, label='Data'):
        """Return text lines of at most 8 bytes each."""
        vals = [(b[0] if isinstance(b, tuple) else b) for b in bs]
        lines = []
        for off in range(0, len(vals), 8):
            chunk = vals[off:off + 8]
            first = start + off
            last = first + len(chunk) - 1
            rng = '[%d]' % first if first == last else '[%d..%d]' % (first, last)
            lines.append('%s%s=%s' % (label, rng,
                                      ' '.join('%02X' % v for v in chunk)))
        return lines

    def data_cell_lines(self, bs, start=0):
        """Return Data-column cells of at most 8 bytes each: '00~07:AA BB ...'."""
        vals = [(b[0] if isinstance(b, tuple) else b) for b in bs]
        lines = []
        for off in range(0, len(vals), 8):
            chunk = vals[off:off + 8]
            first = start + off
            last = first + len(chunk) - 1
            rng = self._data_range_label(first, last)
            lines.append('%s:%s' % (rng, ' '.join('%02X' % v for v in chunk)))
        return lines

    def _ascii_text(self, vals):
        """Printable ASCII view: 0x20..0x7E as-is, all other bytes as '.'."""
        return ''.join(
            chr(v) if 0x20 <= v <= 0x7E else '.' for v in vals)

    def ascii_cell_lines(self, bs):
        """Return ASCII-column cells aligned with data_cell_lines()."""
        vals = [(b[0] if isinstance(b, tuple) else b) for b in bs]
        return [self._ascii_text(vals[off:off + 8])
                for off in range(0, len(vals), 8)]

    def place_table_data(self, bs, cells=None):
        if cells is None:
            cells = self._active_cells
        for i, b in enumerate(bs):
            if i < 8:
                self.tset(cells, COL_D0 + i, '%02X' % b[0],
                          b[3], b[4], D_COL_CLASSES[i])
        if bs:
            first = bs[:8]
            self.tset(cells, COL_ASCII,
                      self._ascii_text([b[0] for b in first]),
                      first[0][3], first[-1][4], ANN_ASCII_COL)
        if len(bs) > 8:
            # Show all remaining raw bytes in the Data column, max 8 per row,
            # with a matching ASCII row in the adjacent column.
            data_lines = self.data_cell_lines(bs[8:], start=8)
            ascii_lines = self.ascii_cell_lines(bs[8:])
            for line, ascii_line in zip(data_lines, ascii_lines):
                self.add_data_row(line, ascii_line)

    def emit_data_bytes(self, bs, table=True, wave=True):
        if table:
            self.place_table_data(bs)
        if wave:
            if self.compact:
                # One waveform annotation per up-to-8-byte Data row instead
                # of one per byte, matching the protocol table Data rows.
                for off in range(0, len(bs), 8):
                    chunk = bs[off:off + 8]
                    if len(chunk) == 1:
                        v = chunk[0][0]
                        texts = ['Data(%02X)' % v,
                                 'D(%02X)' % v, 'D']
                    else:
                        rng = '[%d..%d]' % (off, off + len(chunk) - 1)
                        texts = ['Data' + rng, 'D' + rng, 'Data', 'D']
                    self.wave_put(W_DATA, chunk[0][3],
                                  chunk[-1][4], texts)
            else:
                for b in bs:
                    self.wave_put(W_DATA, b[3], b[4],
                                  ['Data(%02X)' % b[0],
                                   'D(%02X)' % b[0], 'D'])

    def read_data(self, rd, n, crc_list=None, table=True, wave=True):
        out = []
        for _ in range(n):
            out.append(self.rb(rd, crc_list))
        self.emit_data_bytes(out, table=table, wave=wave)
        return out

    def emit_crc(self, cells, b, ok, phase='', calc=None):
        val = b[0]
        # The result table only shows the CRC value itself (no OK/! suffix).
        # A mismatch is still reported in the Memo column by the caller.
        cls = ANN_CRC_OK if ok else ANN_CRC_ERR
        self.tset(cells, COL_CRC, '%02X' % val, b[3], b[4], cls)
        if ok:
            if phase:
                full = '%s CRC(0x%02X) OK' % (phase, val)
            else:
                full = 'CRC(0x%02X) OK' % val
            self.wave_put(W_CRC, b[3], b[4],
                          [full, 'CRC(%02X) OK' % val, 'CRC(%02X)' % val])
        else:
            full = '%s CRC(0x%02X) MISMATCH (calc 0x%02X)' % (phase, val, calc)
            self.wave_put(W_CRC_ERR, b[3], b[4],
                          [full, 'CRC!(%02X)' % val, 'CRC!'])

    def emit_rsp_opcode(self, b, val, table_text, wave_texts):
        self.tset(self._rsp_cells, COL_OPCODE, table_text, b[3], b[4], ANN_RESPONSE)
        self.wave_put(W_RESP, b[3], b[4], wave_texts)

    def emit_wait_row(self, b, val):
        self.emit_table_row({
            COL_OPCODE: ('WAIT_STATE(%02X)' % val, ANN_RESPONSE, b[3], b[4]),
            COL_INFO: ('RSP Mod=0\nRSP RSV=0\nRSP Delay=+1 byte-time',
                       None, b[3], b[4]),
        })
        self.wave_put(W_RESP, b[3], b[4],
                      ['WAIT_STATE (0x%02X)' % val, 'WAIT(%02X)' % val, 'WAIT'])

    # ------------------------------------------------------------ frame loop
    def decode(self):
        self.have_io2 = self.has_channel(CH_IO2)
        self.have_io3 = self.has_channel(CH_IO3)
        self.have_alert = self.has_channel(CH_ALERT)
        self.have_reset = self.has_channel(CH_RESET)
        self.alert_start = None
        self.reset_start = None

        # Ignore very short CS# inactive pulses as glitches and keep them in
        # the same frame. At 50 MHz a 100 ns window covers the single-sample
        # (20 ns) CS# high glitches seen during otherwise valid frames.
        self._cs_glitch_samples = 0
        if self.samplerate:
            glitch_samples = int(self.samplerate * 1e-7 + 0.5)
            if glitch_samples > 64:
                glitch_samples = 64
            self._cs_glitch_samples = glitch_samples

        if self.cur_mode == 'quad' and not (self.have_io2 and self.have_io3):
            raise ChannelError('Quad I/O mode requires the IO[2] and IO[3] channels.')

        # DSView's C wait() reuses one tuple; copy it immediately so its
        # refcount returns to 1 before the next wait() call.
        pins = list(self.wait({}))
        if self.have_alert and self.bit(pins[CH_ALERT]) == 0:
            self.alert_start = self.samplenum
        if self.have_reset and self.bit(pins[CH_RESET]) == 0:
            self.reset_start = self.samplenum
            if self.auto_mode:
                self.cur_mode = 'single'
                self._auto_verified = False
        if self.cs_active(pins[CH_CS]):
            self.collect_frame(pins)

        while True:
            conds = [{CH_CS: self.cs_assert_edge}]
            alert_idx = None
            reset_idx = None
            if self.have_alert:
                alert_idx = len(conds)
                conds.append({CH_ALERT: 'e'})
            if self.have_reset:
                reset_idx = len(conds)
                conds.append({CH_RESET: 'e'})

            pins = list(self.wait(conds))
            matched = self.matched

            if matched & (1 << 0):
                if self.alert_start is not None:
                    self.emit_event_row(self.alert_start, self.samplenum,
                                        'ALERT#', ['ALERT# asserted', 'ALERT#', 'ALT#'])
                    self.alert_start = None
                self.collect_frame(pins)
                continue

            if alert_idx is not None and (matched & (1 << alert_idx)):
                if self.bit(pins[CH_ALERT]) == 0:
                    self.alert_start = self.samplenum
                elif self.alert_start is not None:
                    self.emit_event_row(self.alert_start, self.samplenum,
                                        'ALERT#', ['ALERT# asserted', 'ALERT#', 'ALT#'])
                    self.alert_start = None

            if reset_idx is not None and (matched & (1 << reset_idx)):
                if self.bit(pins[CH_RESET]) == 0:
                    self.reset_start = self.samplenum
                    if self.auto_mode:
                        self.cur_mode = 'single'
                        self._auto_verified = False
                elif self.reset_start is not None:
                    self.emit_event_row(self.reset_start, self.samplenum,
                                        'RESET#', ['eSPI RESET# asserted', 'RESET#', 'RST#'])
                    self.reset_start = None

    def collect_frame(self, start_pins):
        cs_start = self.samplenum
        clocks = []
        prev_clk = self.bit(start_pins[CH_CLK])
        while True:
            pins = list(self.wait([{CH_CLK: 'r'}, {CH_CS: self.cs_deassert_edge}]))
            if self.cs_active(pins[CH_CS]):
                clocks.append((self.samplenum,
                               self.bit(pins[CH_IO0]),
                               self.bit(pins[CH_IO1]),
                               self.bit(pins[CH_IO2]),
                               self.bit(pins[CH_IO3])))
                prev_clk = self.bit(pins[CH_CLK])
                continue
            cs_end = self.samplenum
            prev_clk = self.bit(pins[CH_CLK])
            glitch = False
            if self._cs_glitch_samples > 0:
                gap = 0
                while gap < self._cs_glitch_samples:
                    try:
                        # Advance sample-by-sample to measure how long CS#
                        # stays inactive without delaying the frame output
                        # beyond the next frame start.
                        peek = list(self.wait({}))
                    except BaseException:
                        # End of capture while the frame just ended: emit
                        # the pending frame before ending the decode loop.
                        self.parse_frame(clocks, cs_start, cs_end,
                                         start_pins)
                        raise
                    gap += 1
                    cur_clk = self.bit(peek[CH_CLK])
                    if self.cs_active(peek[CH_CS]):
                        # Short inactive pulse: part of the same frame.
                        if cur_clk and not prev_clk:
                            clocks.append((self.samplenum,
                                           self.bit(peek[CH_IO0]),
                                           self.bit(peek[CH_IO1]),
                                           self.bit(peek[CH_IO2]),
                                           self.bit(peek[CH_IO3])))
                        prev_clk = cur_clk
                        glitch = True
                        break
                    prev_clk = cur_clk
            if glitch:
                continue
            self.parse_frame(clocks, cs_start, cs_end, start_pins)
            return

    # ------------------------------------------------------------- frame parse
    def parse_frame(self, clocks, cs_start, cs_end, start_pins):
        if self.auto_mode and not self._auto_verified and clocks:
            self._parse_frame_auto(clocks, cs_start, cs_end, start_pins)
            return
        self._parse_frame_impl(clocks, cs_start, cs_end, start_pins)
        if self.auto_mode and clocks and (
                self._cmd_warnings or self._rsp_warnings or
                self._cmd_notes or self._rsp_notes or
                not self._rsp_emitted):
            hard, _soft = self._parse_frame_score()
            if hard > 0:
                # Re-arm auto detection after a structurally failed frame so
                # a later untracked mode change can recover on the next valid
                # frame.
                self._auto_verified = False

    def _parse_frame_score(self):
        """Score the last _parse_frame_impl result for auto I/O mode."""
        hard = 0
        op = self._cmd_cells.get(COL_OPCODE)
        op_txt = op[0] if op is not None else ''
        is_reset = op_txt.startswith('RESET(')
        if not op_txt or op_txt.startswith('UNKNOWN'):
            hard += 1
        if not is_reset:
            crc = self._cmd_cells.get(COL_CRC)
            if crc is None or crc[1] != ANN_CRC_OK:
                hard += 1
            rsp = self._rsp_cells.get(COL_OPCODE)
            rsp_txt = rsp[0] if rsp is not None else ''
            if not self._rsp_emitted or not rsp_txt:
                hard += 1
            elif not rsp_txt.startswith('NO_RESPONSE'):
                rcrc = self._rsp_cells.get(COL_CRC)
                if rcrc is None or rcrc[1] != ANN_CRC_OK:
                    hard += 1
        for w in self._cmd_warnings:
            if w.startswith('Frame parse stopped') or 'CRC mismatch' in w:
                hard += 1
        for w in self._rsp_warnings:
            if w.startswith('Frame parse stopped') or 'CRC mismatch' in w:
                hard += 1
        for n in self._rsp_notes:
            if n.startswith('Response STS missing') or \
                    n.startswith('Response CRC missing'):
                hard += 1
        soft = (len(self._cmd_warnings) + len(self._rsp_warnings) +
                len(self._cmd_notes) + len(self._rsp_notes))
        return hard, soft

    def _parse_frame_auto(self, clocks, cs_start, cs_end, start_pins):
        """Try available I/O modes and keep the structurally valid one."""
        modes = [self.cur_mode]
        for m in ('single', 'dual', 'quad'):
            if m == self.cur_mode:
                continue
            if m == 'quad' and not (self.have_io2 and self.have_io3):
                continue
            modes.append(m)
        saved_mode = self.cur_mode
        saved_buf = self._out_buf
        results = []
        for m in modes:
            self.cur_mode = m
            self._out_buf = []
            try:
                self._parse_frame_impl(clocks, cs_start, cs_end,
                                       start_pins)
                score = self._parse_frame_score()
                end_mode = self.cur_mode
                buf = self._out_buf
            finally:
                self._out_buf = None
            results.append((m, end_mode, buf, score))
            self.cur_mode = saved_mode
        chosen = 0
        if results[0][3][0] > 0:
            best = 0
            for idx in range(1, len(results)):
                sc = results[idx][3]
                bsc = results[best][3]
                if (sc[0], sc[1]) < (bsc[0], bsc[1]):
                    best = idx
            if results[best][3][0] == 0:
                chosen = best
        _m, end_mode, buf, score = results[chosen]
        self.cur_mode = end_mode
        self._out_buf = saved_buf
        if score[0] == 0:
            self._auto_verified = True
        for ss, es, cls, texts in buf:
            self.put(ss, es, self.out_ann, [cls, texts])

    def _parse_frame_impl(self, clocks, cs_start, cs_end, start_pins):
        self.clocks = clocks
        self._frame_end_sample = cs_end
        first_sample = clocks[0][0] if clocks else cs_end

        self._cmd_cells = {}
        self._rsp_cells = {}
        self._cmd_notes = []
        self._rsp_notes = []
        self._cmd_warnings = []
        self._rsp_warnings = []
        self._detail_rows = []
        self._data_rows = []
        self._ascii_rows = []
        self._sts_rows = []
        self._notes = self._cmd_notes
        self._warnings = self._cmd_warnings
        self._active_cells = self._cmd_cells
        self._cmd_span = (first_sample, cs_end)
        self._rsp_span = (first_sample, cs_end)
        self._txn_start = first_sample
        self._cmd_emitted = False
        self._rsp_started = False
        self._rsp_emitted = False

        # A CS# low pulse without any CLK edge is noise, not a frame. Ignore
        # it completely (no ALERT(IO1)/ALERT#/RESET# event rows); emit only a
        # single warning for the whole decode run.
        if not clocks:
            if not self._no_clk_warned:
                self._no_clk_warned = True
                self.emit_standalone_warning(
                    cs_start, cs_end,
                    'CS# low without CLK (ignored as noise; '
                    'further occurrences suppressed)')
            return

        if self.cur_mode == 'single' and self.bit(start_pins[CH_IO1]) == 0:
            self.emit_event_row(cs_start, first_sample, 'ALERT(IO1)',
                                ['Alert via IO[1] (low at CS# assertion)',
                                 'ALERT(IO1)', 'ALERT'])
        if self.have_alert and self.bit(start_pins[CH_ALERT]) == 0:
            self.emit_event_row(cs_start, first_sample, 'ALERT#',
                                ['Alert active (ALERT# low at CS# assertion)',
                                 'ALERT#', 'ALT#'])
        if self.have_reset and self.bit(start_pins[CH_RESET]) == 0:
            self.emit_standalone_warning(cs_start, first_sample,
                                         'eSPI RESET# is low during frame')

        mode = self.cur_mode
        cmd_rd = BitReader(clocks, mode, 'cmd')
        cmd_bytes = []
        txn = {
            'opcode': None,
            'name': 'UNKNOWN',
            'cfg_addr': None,
            'cfg_data': None,
            'new_mode': None,
            'short_kind': None,
            'short_len': 0,
        }

        try:
            ob = self.rb(cmd_rd, cmd_bytes)
            opcode = ob[0]
            txn['opcode'] = opcode
            txn['name'] = self.opcode_name(opcode)
            self.emit_command_opcode(ob, opcode)

            if opcode == 0xFF:
                self.handle_reset_command(ob, cmd_rd, clocks, cs_start, cs_end)
                self._cmd_span = (ob[3], clocks[-1][0] + 1)
                self.finish_cmd_row()
                if self.auto_mode:
                    self.cur_mode = 'single'
                    self._auto_verified = False
                self.finish_details()
                return

            self.parse_command_payload(opcode, cmd_rd, cmd_bytes, txn)

            crc_b = self.rb(cmd_rd)
            calc = self.crc8(cmd_bytes)
            cmd_crc_ok = (calc == crc_b[0])
            self.emit_crc(self._cmd_cells, crc_b, cmd_crc_ok, 'CMD', calc)
            if not cmd_crc_ok:
                self.warn(clocks[0][0], crc_b[4],
                          'Command CRC mismatch: received 0x%02X, calculated 0x%02X'
                          % (crc_b[0], calc))
            self._cmd_span = (clocks[0][0], crc_b[4])

            # Turn-Around window: fixed 2 serial clocks in every I/O mode.
            if cmd_rd.remaining() < 2:
                raise ParseError('missing 2-clock Turn-Around (TAR) window')
            tar_pos = cmd_rd.pos
            tar_ss = clocks[tar_pos][0]
            if tar_pos + 2 < len(clocks):
                tar_es = clocks[tar_pos + 2][0]
            else:
                tar_es = clocks[tar_pos + 1][0] + 1
            self.wave_put(W_TAR, tar_ss, tar_es, ['TAR (2 clocks)', 'TAR'])

            # Commit the command row and its decoded/raw-data detail rows
            # before parsing the response.
            self.finish_cmd_row()
            self.finish_details()

            # Switch active context to the response row.
            self._active_cells = self._rsp_cells
            self._notes = self._rsp_notes
            self._warnings = self._rsp_warnings
            self._rsp_started = True
            rsp_rd = BitReader(clocks, mode, 'rsp', start=tar_pos + 2, end=len(clocks))
            accepted = self.parse_response(txn, rsp_rd)
            self.finish_rsp_row()

            # In auto mode, a successful SET_CONFIGURATION changes the I/O mode
            # at the deassertion edge of CS#.
            if self.auto_mode and txn['new_mode'] and accepted and cmd_crc_ok:
                if txn['new_mode'] == 'quad' and not (self.have_io2 and self.have_io3):
                    self._detail_rows.append({COL_MEMO: (
                        'Warning: SET_CONFIGURATION selects Quad I/O but IO[2]/IO[3] '
                        'channels are not bound; I/O mode not switched', ANN_WARN)})
                else:
                    self.cur_mode = txn['new_mode']

            self.finish_details()

        except ParseError as exc:
            pos = min(cmd_rd.pos, len(clocks) - 1)
            ss = clocks[pos][0] if pos >= 0 else cs_start
            msg = 'Frame parse stopped: %s' % str(exc)
            if not self._cmd_emitted:
                self._warnings = self._cmd_warnings
                self._cmd_warnings.append(msg)
                self._cmd_span = (clocks[0][0], clocks[-1][0] + 1)
                self.finish_cmd_row()
            elif self._rsp_started and not self._rsp_emitted:
                self._warnings = self._rsp_warnings
                self._rsp_warnings.append(msg)
                if self._rsp_span[1] <= self._rsp_span[0]:
                    self._rsp_span = (self._rsp_span[0], clocks[-1][0] + 1)
                self.finish_rsp_row()
            else:
                self._detail_rows.append({COL_MEMO: ('Warning: ' + msg, ANN_WARN)})
            if isinstance(exc, PayloadFormatError) and exc.mark_pos is not None:
                p0 = exc.mark_pos
                if 0 <= p0 < len(clocks):
                    err_ss = clocks[p0][0]
                    p1 = exc.mark_end_pos
                    if p1 is not None and p0 <= p1 < len(clocks):
                        err_es = clocks[p1][0]
                    else:
                        err_es = clocks[-1][0] + 1
                    self.wave_put(W_CRC_ERR, err_ss, err_es,
                                  self._wave_error_texts(exc.wave_label))
            elif ss is not None:
                self.wave_put(W_CRC_ERR, ss, clocks[-1][0] + 1, ['Frame error', 'ERR'])
            self.finish_details()

    # ---------------------------------------------------------- RESET command
    def handle_reset_command(self, ob, rd, clocks, cs_start, cs_end):
        remaining = len(clocks) - rd.pos
        if remaining > 0:
            ss = clocks[rd.pos][0]
            es = clocks[-1][0] + 1
            self.wave_put(W_HEADER, ss, es,
                          ['In-band RESET hold: %d clocks, I/O high (expected 16)'
                           % remaining, 'HOLD(%d)' % remaining, 'HOLD'])
        else:
            self.warn(ob[3], ob[4], 'In-band RESET: no 16-clock hold phase observed')
        if remaining != 16:
            self.warn(ob[3], clocks[-1][0] + 1,
                      'In-band RESET: expected 16 clocks with I/O high, saw %d'
                      % remaining)
        self.tset(self._cmd_cells, COL_CYCTYPE, 'In-band RESET (0xFF)',
                  ob[3], clocks[-1][0] + 1, ANN_CYCTYPE)
        self.add_detail_line('RESET: HoldClocks=%d' % remaining)
        self.add_detail_line('RESET: ExpectedHold=16')

    # --------------------------------------------------------- command payload
    def parse_command_payload(self, opcode, rd, crc_list, txn):
        if opcode in (0x00, 0x02):
            self.parse_packet(rd, crc_list, 'pc')
        elif opcode == 0x04:
            self.parse_vw_packet(rd, crc_list)
        elif opcode == 0x06:
            self.parse_packet(rd, crc_list, 'oob')
        elif opcode in (0x08, 0x0A):
            self.parse_packet(rd, crc_list, 'flash')
        elif opcode == 0x21:  # GET_CONFIGURATION
            b0 = self.rb(rd, crc_list)
            b1 = self.rb(rd, crc_list)
            addr = (b0[0] << 8) | b1[0]
            txn['cfg_addr'] = addr
            self.emit_address([b0, b1], addr, 16,
                              _config_reg_suffix(addr))
        elif opcode == 0x22:  # SET_CONFIGURATION
            b0 = self.rb(rd, crc_list)
            b1 = self.rb(rd, crc_list)
            addr = (b0[0] << 8) | b1[0]
            self.emit_address([b0, b1], addr, 16,
                              _config_reg_suffix(addr))
            data = self.read_data(rd, 4, crc_list, table=True, wave=True)
            dvals = [x[0] for x in data]
            data_val = dvals[0] | (dvals[1] << 8) | (dvals[2] << 16) | (dvals[3] << 24)
            txn['cfg_addr'] = addr
            txn['cfg_data'] = data_val
            for line in decode_config_reg(addr, data_val):
                self.add_detail_line(line)
            if self.auto_mode and (addr & 0x0FFC) == 0x008:
                mode_bits = (data_val >> 26) & 0x03
                if mode_bits in (0, 1, 2):
                    txn['new_mode'] = ('single', 'dual', 'quad')[mode_bits]
                else:
                    self.warn(data[0][3], data[-1][4],
                              'Reserved I/O Mode Select encoding (11b) in SET_CONFIGURATION')
        elif opcode in (0x01, 0x03, 0x05, 0x07, 0x09, 0x0B, 0x25):
            pass
        elif 0x40 <= opcode <= 0x4F:
            self.parse_short_command(opcode, rd, crc_list, txn)
        else:
            cpb = rd.clocks_per_byte()
            raise PayloadFormatError(
                'unknown command opcode 0x%02X' % opcode,
                kind='Opcode', wave_label='ERR:opcode invalid',
                mark_pos=rd.pos - cpb, mark_end_pos=rd.pos)

    def parse_short_command(self, opcode, rd, crc_list, txn):
        base = opcode & 0xFC
        lc = opcode & 0x03
        if lc not in SHORT_LEN:
            last = rd.clocks[rd.pos - 1][0]
            self.warn(last, last, 'Reserved short request length encoding C1C0=10b')
            raise ParseError('reserved short request length encoding')
        n = SHORT_LEN[lc]
        self.tset(self._cmd_cells, COL_LEN,
                  '%d byte(s) (C1C0=%s)' % (n, format(lc, '02b')),
                  0, 0, ANN_LEN)

        if base == 0x40:  # PUT_IORD_SHORT
            a0 = self.rb(rd, crc_list)
            a1 = self.rb(rd, crc_list)
            addr = (a0[0] << 8) | a1[0]
            self.tset(self._cmd_cells, COL_CYCTYPE, 'Short I/O Read',
                      a0[3], a1[4], ANN_CYCTYPE)
            self.emit_address([a0, a1], addr, 16)
            txn['short_kind'] = 'iord'
            txn['short_len'] = n

        elif base == 0x44:  # PUT_IOWR_SHORT
            a0 = self.rb(rd, crc_list)
            a1 = self.rb(rd, crc_list)
            addr = (a0[0] << 8) | a1[0]
            self.emit_address([a0, a1], addr, 16)
            data = self.read_data(rd, n, crc_list, table=True, wave=True)
            self.tset(self._cmd_cells, COL_CYCTYPE, 'Short I/O Write',
                      a0[3], data[-1][4], ANN_CYCTYPE)
            txn['short_kind'] = 'iowr'
            txn['short_len'] = n

        elif base == 0x48:  # PUT_MEMRD32_SHORT
            ab = [self.rb(rd, crc_list) for _ in range(4)]
            addr = 0
            for b in ab:
                addr = (addr << 8) | b[0]
            self.tset(self._cmd_cells, COL_CYCTYPE, 'Short Memory Read 32',
                      ab[0][3], ab[-1][4], ANN_CYCTYPE)
            self.emit_address(ab, addr, 32)
            txn['short_kind'] = 'memrd'
            txn['short_len'] = n

        else:  # PUT_MEMWR32_SHORT (0x4C..0x4F)
            ab = [self.rb(rd, crc_list) for _ in range(4)]
            addr = 0
            for b in ab:
                addr = (addr << 8) | b[0]
            self.emit_address(ab, addr, 32)
            data = self.read_data(rd, n, crc_list, table=True, wave=True)
            self.tset(self._cmd_cells, COL_CYCTYPE, 'Short Memory Write 32',
                      ab[0][3], data[-1][4], ANN_CYCTYPE)
            txn['short_kind'] = 'memwr'
            txn['short_len'] = n

    # -------------------------------------------------------- response parsing
    def parse_response(self, txn, rd):
        opcode = txn['opcode']
        wait_count = 0
        if rd.pos < len(rd.clocks):
            self._rsp_span = (rd.clocks[rd.pos][0], rd.clocks[rd.pos][0])
        self._rsp_started = True

        while True:
            b = rd.read_byte()
            if b is None:
                if rd.remaining() > 0:
                    tail = rd.clocks[rd.pos:rd.end]
                    all_high = True
                    for c in tail:
                        if not (c[1] and c[2] and (c[3] or not self.have_io2) and
                                (c[4] or not self.have_io3)):
                            all_high = False
                            break
                    if all_high:
                        ss = tail[0][0]
                        es = tail[-1][0] + 1
                        self._rsp_span = (ss, es)
                        self.tset(self._rsp_cells, COL_OPCODE, 'NO_RESPONSE(FF)',
                                  ss, es, ANN_RESPONSE)
                        self.tset(self._rsp_cells, COL_INFO,
                                  'RSP Mod=3 (NO_RESPONSE)\n'
                                  'RSP RSV=3 (NO_RESPONSE)\n'
                                  'RSP WAIT_STATE=%d' % wait_count,
                                  ss, es, None)
                        self.wave_put(W_RESP, ss, es,
                                      ['NO_RESPONSE (data lines pulled high)',
                                       'NO_RESP', 'NO_RESP'])
                        return False
                raise ParseError('missing or incomplete response phase')
            val = b[0]
            code = val & 0x0F
            mod = (val >> 6) & 0x03
            rsv = (val >> 4) & 0x03
            if code == 0x0F and mod == 0x00 and rsv == 0x00:
                wait_count += 1
                self.emit_wait_row(b, val)
                continue
            break

        if val == 0xFF:
            full = 'NO_RESPONSE (0xFF)'
            if wait_count:
                full += ' after %d WAIT_STATE' % wait_count
            self.tset(self._rsp_cells, COL_INFO,
                      'RSP Mod=3 (NO_RESPONSE)\n'
                      'RSP RSV=3 (NO_RESPONSE)\n'
                      'RSP WAIT_STATE=%d' % wait_count, b[3], b[4], None)
            self.emit_rsp_opcode(b, val, 'NO_RESPONSE(FF)', [full, 'NO_RESP(FF)', 'NO_RESP'])
            self._rsp_span = (b[3], b[4])
            return False

        code = val & 0x0F
        mod = (val >> 6) & 0x03
        rsv = (val >> 4) & 0x03
        code_name = RESPONSE_CODES.get(code, 'RESERVED_CODE_0x%X' % code)
        mod_names = {
            0: 'No append',
            1: 'Peripheral completion appended',
            2: 'Virtual Wire packet appended',
            3: 'Flash completion appended',
        }
        # Compact table wording that fits one Details line.
        mod_table = {
            0: 'No append',
            1: 'PC completion',
            2: 'VW packet',
            3: 'Flash Cmpl',
        }
        if code == 0x08 and opcode == 0x25:
            mod_txt = mod_table[mod]
        elif mod == 0:
            mod_txt = 'No append'
        else:
            mod_txt = 'Reserved/invalid'

        full = 'RSP: %s (0x%02X)' % (code_name, val)
        if code == 0x08 and opcode == 0x25:
            full += ', modifier=%d (%s)' % (mod, mod_names[mod].lower())
        if rsv:
            full += ', RSV=%d' % rsv
        if wait_count:
            full += ' after %d WAIT_STATE' % wait_count
        # Response field breakdown (RSP opcode bits [7:6], [5:4], [3:0]).
        # Response Code is already shown in the OpCode/Response column.
        self.tset(self._rsp_cells, COL_INFO,
                  'RSP Mod=%d (%s)\nRSP RSV=%d\nRSP WAIT_STATE=%d'
                  % (mod, mod_txt, rsv, wait_count),
                  b[3], b[4], None)
        table_name = '%s(%02X)' % (code_name, val)
        wave = [full, 'RESP(%02X)' % val, 'R(%02X)' % val]
        self.emit_rsp_opcode(b, val, table_name, wave)

        accepted = (code == 0x08)
        if mod != 0 and opcode != 0x25:
            self.warn(b[3], b[4],
                      'Response modifier must be 00 for this command (got %d)' % mod)
        if opcode == 0x25 and mod != 0 and not accepted:
            self.warn(b[3], b[4], 'Response modifier is only valid with ACCEPT on GET_STATUS')
        if rsv:
            self.warn(b[3], b[4], 'Reserved bits [5:4] of RSP opcode are non-zero')

        rsp_crc_bytes = [val]
        if accepted:
            try:
                self.parse_response_payload(opcode, mod, txn, rd, rsp_crc_bytes)
            except ParseError as exc:
                # The eSPI transport frame itself (command, TAR, response,
                # STS and CRC) can still be valid when a response payload
                # field does not match its packet format. Parse STS/CRC from
                # the frame tail, mark only the failing field/payload in red,
                # and record raw bytes after TAR in Memo for analysis.
                kind, label, mark_pos, _mark_end = \
                    self._payload_error_info(exc, opcode, mod)
                cpb = rd.clocks_per_byte()
                raw_from_resp = self._raw_phase_bytes(rd, b[1], rd.end)
                raw_after_tar = self._raw_phase_bytes(rd, rd.start, rd.end)
                if len(raw_from_resp) < 4 or rd.end - 3 * cpb < b[1]:
                    raise ParseError(str(exc))
                rsp_crc_bytes[:] = raw_from_resp[:-3]
                rd.pos = rd.end - 3 * cpb
                payload_start = b[1] + cpb
                sts_start = rd.end - 3 * cpb
                if mark_pos is None or mark_pos < payload_start \
                        or mark_pos >= sts_start:
                    mark_pos = payload_start
                if sts_start > mark_pos:
                    pay_ss = rd.clocks[mark_pos][0]
                    pay_es = rd.clocks[sts_start][0]
                    self.wave_put(W_CRC_ERR, pay_ss, pay_es,
                                  self._wave_error_texts(label))
                self.add_note(
                    '%s payload invalid (%s); After TAR: %s'
                    % (kind, exc,
                       ' '.join('%02X' % v for v in raw_after_tar)))

        cpb = rd.clocks_per_byte()
        # The response tail is 2-byte STS followed by 1-byte CRC. Parse
        # whatever complete fields remain; mark only a missing/truncated
        # tail field in red instead of aborting the whole frame.
        if rd.end - rd.pos < 2 * cpb:
            err_ss = (rd.clocks[rd.pos][0] if rd.pos < len(rd.clocks)
                      else rd.clocks[-1][0] + 1)
            err_es = max(self._frame_end_sample, err_ss + 1)
            self.wave_put(W_CRC_ERR, err_ss, err_es,
                          self._wave_error_texts('ERR:STS missing'))
            self.add_note('Response STS missing/truncated '
                          '(frame ended before all expected bits were received)')
            self._rsp_span = (self._rsp_span[0], err_es)
            return accepted

        sb0 = self.rb(rd, rsp_crc_bytes)
        sb1 = self.rb(rd, rsp_crc_bytes)
        status = sb0[0] | (sb1[0] << 8)
        self.tset(self._rsp_cells, COL_STATUS, '%04X' % status,
                  sb0[3], sb1[4], ANN_STATUS)
        self.wave_put(W_STATUS, sb0[3], sb0[4],
                      ['STS(%02X)' % sb0[0], 'S(%02X)' % sb0[0]])
        self.wave_put(W_STATUS, sb1[3], sb1[4],
                      ['STS(%02X)' % sb1[0], 'S(%02X)' % sb1[0]])
        # Decode all defined STS bits (including zero bits), one item per row,
        # starting right after the main response row which carries the raw STS
        # value. Reserved bits 10/11/14/15 are omitted to save rows; if any of
        # them is set, the warning below is still emitted in Memo.
        if not self.compact:
            for bit in STATUS_DISPLAY_BITS:
                self.add_sts_row('STS[%d] %s=%d'
                                 % (bit, STATUS_BIT_NAMES[bit],
                                    (status >> bit) & 0x01))
        if status & STATUS_RESERVED_MASK:
            self.warn(sb0[3], sb1[4],
                      'Reserved Status bits are set: 0x%04X' % (status & STATUS_RESERVED_MASK))

        if rd.end - rd.pos < cpb:
            err_ss = (rd.clocks[rd.pos][0] if rd.pos < len(rd.clocks)
                      else rd.clocks[-1][0] + 1)
            err_es = max(self._frame_end_sample, err_ss + 1)
            self.wave_put(W_CRC_ERR, err_ss, err_es,
                          self._wave_error_texts('ERR:CRC missing'))
            self.add_note('Response CRC missing/truncated '
                          '(frame ended before all expected bits were received)')
            self._rsp_span = (self._rsp_span[0], err_es)
            return accepted

        crc_b = self.rb(rd)
        calc = self.crc8(rsp_crc_bytes)
        ok = (calc == crc_b[0])
        self.emit_crc(self._rsp_cells, crc_b, ok, 'RSP', calc)
        if not ok:
            self.warn(crc_b[3], crc_b[4],
                      'Response CRC mismatch: received 0x%02X, calculated 0x%02X'
                      % (crc_b[0], calc))
        self._rsp_span = (self._rsp_span[0], crc_b[4])

        if rd.remaining() > 0:
            ss = rd.clocks[rd.pos][0]
            es = rd.clocks[-1][0] + 1
            self.warn(ss, es, 'Trailing clocks after response CRC: %d' % rd.remaining())

        return accepted

    def parse_response_payload(self, opcode, mod, txn, rd, crc_list):
        if opcode in (0x01, 0x02, 0x03):
            self.parse_packet(rd, crc_list, 'pc')
        elif opcode == 0x05:  # GET_VWIRE
            self.parse_vw_packet(rd, crc_list, response_context=True)
        elif opcode == 0x07:  # GET_OOB
            self.parse_packet(rd, crc_list, 'oob')
        elif opcode in (0x09, 0x0A, 0x0B):
            self.parse_packet(rd, crc_list, 'flash',
                              expect_completion=(opcode == 0x0B))
        elif opcode == 0x21:  # GET_CONFIGURATION: 1 DW of data
            data_pos = rd.pos
            try:
                data = self.read_data(rd, 4, crc_list,
                                      table=True, wave=True)
            except ParseError as exc:
                raise PayloadFormatError(
                    str(exc), kind='Config',
                    wave_label='ERR:Config payload size invalid',
                    mark_pos=data_pos)
            dvals = [x[0] for x in data]
            val = dvals[0] | (dvals[1] << 8) | (dvals[2] << 16) | (dvals[3] << 24)
            txn['cfg_data'] = val
            if txn.get('cfg_addr') is not None:
                for line in decode_config_reg(txn['cfg_addr'], val):
                    self.add_detail_line(line)
        elif opcode == 0x25:  # GET_STATUS with response modifier payload
            if mod == 1:
                self.parse_packet(rd, crc_list, 'pc')
            elif mod == 2:
                self.parse_vw_packet(rd, crc_list, response_context=True)
            elif mod == 3:
                self.parse_packet(rd, crc_list, 'flash',
                                  expect_completion=True)
        elif 0x40 <= opcode <= 0x4F:
            kind = txn.get('short_kind')
            n = txn.get('short_len', 0)
            if kind in ('iord', 'memrd') and n:
                data_pos = rd.pos
                try:
                    self.read_data(rd, n, crc_list, table=True, wave=True)
                except ParseError as exc:
                    raise PayloadFormatError(
                        str(exc), kind='Short',
                        wave_label='ERR:Short payload size invalid',
                        mark_pos=data_pos)

    # -------------------------------------------------------- packet dispatch
    def parse_packet(self, rd, crc_list, channel, expect_completion=False):
        ct_b = self.rb(rd, crc_list)
        if channel == 'pc':
            self.parse_pc_packet(rd, crc_list, ct_b)
        elif channel == 'flash':
            self.parse_flash_packet(rd, crc_list, ct_b,
                                    expect_completion=expect_completion)
        else:
            self.parse_oob_packet(rd, crc_list, ct_b)

    def parse_completion(self, rd, crc_list, ct_b, chan_label=''):
        ct = ct_b[0]
        prefix = (chan_label + ' ') if chan_label else ''
        kind = 'Flash' if chan_label else 'PC'
        err_label = 'ERR:%s payload size invalid' % kind

        def fail(exc, pos):
            raise PayloadFormatError(
                str(exc), kind=kind, wave_label=err_label, mark_pos=pos)

        if ct == 0x06:
            no_data_name = (prefix + 'CmplNoD(06)') if chan_label else \
                'Completion w/o Data(06)'
            self.emit_cycle_type(
                ct_b,
                no_data_name,
                ['Successful Completion w/o Data (0x06)', 'CMPL_ND(06)', 'CMPL(06)'])
            self.tset(self._active_cells, COL_SC, 'ONLY', ct_b[3], ct_b[4], ANN_SC)
            hdr_pos = rd.pos
            try:
                tag, raw_len, _ = self.parse_header_tl(
                    rd, crc_list, zero_4096=False)
            except ParseError as exc:
                fail(exc, hdr_pos)
            if raw_len != 0:
                self.warn(ct_b[3], ct_b[4],
                          'Length field must be 0 for Completion without Data')
        else:
            p = (ct >> 1) & 0x03
            pname = SPLIT_NAMES[p]
            self.tset(self._active_cells, COL_SC,
                      '%s(P1P0=%s)' % (pname, format(p, '02b')),
                      ct_b[3], ct_b[4], ANN_SC)
            if ct & 1:
                self.emit_cycle_type(
                    ct_b,
                    prefix + 'CmplD(%s)(%02X)' % (pname, ct),
                    ['%sCompletion With Data (%s) (0x%02X)' % (prefix, pname.title(), ct),
                     'CMPL_%s(%02X)' % (pname[0], ct), 'CMPL(%02X)' % ct])
                hdr_pos = rd.pos
                try:
                    tag, raw_len, len_bytes = self.parse_header_tl(
                        rd, crc_list, zero_4096=True)
                except ParseError as exc:
                    fail(exc, hdr_pos)
                data_pos = rd.pos
                try:
                    self.read_data(rd, len_bytes, crc_list, table=True, wave=True)
                except ParseError as exc:
                    fail(exc, data_pos)
            else:
                self.emit_cycle_type(
                    ct_b,
                    prefix + 'Unsucc(%s)(%02X)' % (pname, ct),
                    ['%sUnsuccessful Completion (%s) (0x%02X)' % (prefix, pname.title(), ct),
                     'UNSUCC_%s(%02X)' % (pname[0], ct), 'UNSUCC(%02X)' % ct])
                hdr_pos = rd.pos
                try:
                    tag, raw_len, _ = self.parse_header_tl(
                        rd, crc_list, zero_4096=False)
                except ParseError as exc:
                    fail(exc, hdr_pos)
                if (p & 0x02) == 0:
                    self.warn(ct_b[3], ct_b[4],
                              'Reserved unsuccessful completion encoding '
                              '(P1 must be 1, so only Last/Only are valid)')
                if raw_len != 0:
                    self.warn(ct_b[3], ct_b[4],
                              'Length field must be 0 for Unsuccessful Completion')

    # ----------------------------------------------------- Peripheral channel
    def parse_pc_packet(self, rd, crc_list, ct_b):
        ct = ct_b[0]

        if ct in PC_CYCLE_NAMES:
            name = PC_CYCLE_NAMES[ct]
            tok_long, tok_short = PC_CYCLE_TOKENS[ct]
            self.emit_cycle_type(ct_b, '%s(%02X)' % (name, ct),
                                 ['%s (0x%02X)' % (name, ct),
                                  '%s(%02X)' % (tok_long, ct),
                                  '%s(%02X)' % (tok_short, ct)])
            is_read = ct in (0x00, 0x02)
            is64 = ct in (0x02, 0x03)
            hdr_pos = rd.pos
            try:
                tag, raw_len, len_bytes = self.parse_header_tl(
                    rd, crc_list, zero_4096=True)
            except ParseError as exc:
                raise PayloadFormatError(
                    str(exc), kind='PC',
                    wave_label='ERR:PC payload size invalid',
                    mark_pos=hdr_pos)
            naddr = 8 if is64 else 4
            addr_pos = rd.pos
            try:
                ab = [self.rb(rd, crc_list) for _ in range(naddr)]
            except ParseError as exc:
                raise PayloadFormatError(
                    str(exc), kind='PC',
                    wave_label='ERR:PC payload size invalid',
                    mark_pos=addr_pos)
            addr = 0
            for b in ab:
                addr = (addr << 8) | b[0]
            self.emit_address(ab, addr, 64 if is64 else 32)
            if not is_read:
                data_pos = rd.pos
                try:
                    self.read_data(rd, len_bytes, crc_list,
                                   table=True, wave=True)
                except ParseError as exc:
                    raise PayloadFormatError(
                        str(exc), kind='PC',
                        wave_label='ERR:PC payload size invalid',
                        mark_pos=data_pos)
            return

        if (ct & 0xF0) == 0x10:
            has_data = bool(ct & 0x01)
            routing = (ct >> 1) & 0x07
            name = 'Message with Data' if has_data else 'Message'
            if has_data:
                wave = ['Message with Data (0x%02X, routing=%d)' % (ct, routing),
                        'MSG_D(%02X)' % ct, 'MSG(%02X)' % ct]
                table = 'Message with Data(%02X)' % ct
            else:
                wave = ['Message (0x%02X, routing=%d)' % (ct, routing),
                        'MSG(%02X)' % ct, 'MSG']
                table = 'Message(%02X)' % ct
            self.emit_cycle_type(ct_b, table, wave)
            if routing != 0:
                self.warn(ct_b[3], ct_b[4],
                          'Reserved Message routing field r2r1r0=%d' % routing)
            hdr_pos = rd.pos
            try:
                tag, raw_len, len_bytes = self.parse_header_tl(
                    rd, crc_list, zero_4096=has_data)
            except ParseError as exc:
                raise PayloadFormatError(
                    str(exc), kind='PC',
                    wave_label='ERR:PC payload size invalid',
                    mark_pos=hdr_pos)
            mc_pos = rd.pos
            try:
                mc = self.rb(rd, crc_list)
            except ParseError as exc:
                raise PayloadFormatError(
                    str(exc), kind='PC',
                    wave_label='ERR:PC payload size invalid',
                    mark_pos=mc_pos)
            if mc[0] == 0x01:
                self.wave_put(W_HEADER, mc[3], mc[4],
                              ['Message Code: LTR (0x01)', 'MCODE(01)', 'MC(01)'])
            else:
                self.wave_put(W_HEADER, mc[3], mc[4],
                              ['Message Code: 0x%02X' % mc[0],
                               'MCODE(%02X)' % mc[0], 'MC(%02X)' % mc[0]])
            spec_pos = rd.pos
            try:
                spec = [self.rb(rd, crc_list) for _ in range(4)]
            except ParseError as exc:
                raise PayloadFormatError(
                    str(exc), kind='PC',
                    wave_label='ERR:PC payload size invalid',
                    mark_pos=spec_pos)
            self.add_detail_line('Message: Routing=%d(%s)'
                                 % (routing, 'Local' if routing == 0 else 'Reserved'))
            self.add_detail_line('Message: Code=0x%02X(%s)'
                                 % (mc[0], 'LTR' if mc[0] == 0x01 else 'Reserved'))
            self.add_detail_line('Message: Spec=%s'
                                 % ' '.join('%02X' % b[0] for b in spec))
            # Emit message-specific waveform blocks and decoded fields before
            # any data payload.
            if mc[0] == 0x01:
                svals = [b[0] for b in spec]
                b4, b5 = svals[0], svals[1]
                rq = (b4 >> 7) & 0x01
                rsv = (b4 >> 5) & 0x03
                ls = (b4 >> 2) & 0x07
                lv = ((b4 & 0x03) << 8) | b5
                if ls in LTR_SCALES:
                    scale_txt = '%dns' % LTR_SCALES[ls]
                    if rq:
                        lat = '%dns (%d x %dns)' % (
                            lv * LTR_SCALES[ls], lv, LTR_SCALES[ls])
                        lat_table = '%dns' % (lv * LTR_SCALES[ls])
                    else:
                        lat = None
                        lat_table = None
                else:
                    scale_txt = 'Reserved'
                    if rq:
                        lat = 'reserved scale %d' % ls
                        lat_table = 'Rsvd(LS=%d)' % ls
                    else:
                        lat = None
                        lat_table = None
                if rq:
                    full = 'LTR Message: RQ=1 LS=%d LV=%d latency=%s' % (ls, lv, lat)
                else:
                    full = 'LTR Message: RQ=0 (no service requirement)'
                self.wave_put(W_HEADER, spec[0][3], spec[-1][4],
                              [full,
                               'LTR(%02X%02X%02X%02X)' % tuple(svals),
                               'LTR(%02X%02X)' % (svals[0], svals[1]),
                               'LTR'])
                self.add_detail_line('LTR: RQ=%d' % rq)
                self.add_detail_line('LTR: RSV=%d' % rsv)
                self.add_detail_line('LTR: LS=%d(%s)' % (ls, scale_txt))
                self.add_detail_line('LTR: LV=%d' % lv)
                self.add_detail_line('LTR: Latency=%s'
                                     % (lat_table if rq else 'N/A(RQ=0)'))
                self.add_detail_line('LTR: RSV_Bytes=%02X %02X'
                                     % (svals[2], svals[3]))
                if rsv or svals[2] or svals[3]:
                    self.warn(spec[0][3], spec[-1][4],
                              'LTR reserved field is non-zero')
            else:
                for b in spec:
                    self.wave_put(W_HEADER, b[3], b[4],
                                  ['Message Specific: 0x%02X' % b[0],
                                   'SPEC(%02X)' % b[0], 'SP(%02X)' % b[0]])

            data = []
            if has_data:
                data_pos = rd.pos
                try:
                    data = self.read_data(rd, len_bytes, crc_list,
                                          table=True, wave=True)
                except ParseError as exc:
                    raise PayloadFormatError(
                        str(exc), kind='PC',
                        wave_label='ERR:PC payload size invalid',
                        mark_pos=data_pos)
            elif raw_len != 0:
                self.warn(spec[-1][3], spec[-1][4],
                          'Length field is reserved for Message cycle type (must be 0)')
            return

        if ct == 0x06 or (ct & 0xF8) == 0x08:
            self.parse_completion(rd, crc_list, ct_b, '')
            return

        self.tset(self._active_cells, COL_CYCTYPE,
                  'Unknown PC Cycle(%02X)' % ct,
                  ct_b[3], ct_b[4], ANN_CYCTYPE)
        raise PayloadFormatError(
            'unknown Peripheral cycle type 0x%02X' % ct,
            kind='PC', wave_label='ERR:PC cycle type invalid',
            mark_pos=ct_b[1],
            mark_end_pos=ct_b[1] + rd.clocks_per_byte())

    # ----------------------------------------------------------- OOB channel
    def parse_oob_packet(self, rd, crc_list, ct_b):
        ct = ct_b[0]
        if ct != 0x21:
            self.tset(self._active_cells, COL_CYCTYPE,
                      'Unknown OOB Cycle(%02X)' % ct,
                      ct_b[3], ct_b[4], ANN_CYCTYPE)
            raise OobFormatError(
                'unknown OOB cycle type 0x%02X (expected 0x21)' % ct,
                wave_label='ERR:OOB cycle type invalid',
                mark_pos=ct_b[1],
                mark_end_pos=ct_b[1] + rd.clocks_per_byte())

        self.emit_cycle_type(ct_b, 'OOB (Tunneled SMBus)(21)',
                             ['OOB (Tunneled SMBus) Message (0x21)', 'OOB(21)', 'OOB'])
        try:
            tag, raw_len, len_bytes = self.parse_header_tl(
                rd, crc_list, zero_4096=True)
        except ParseError as exc:
            raise OobFormatError(
                'OOB header truncated (%s)' % exc,
                wave_label='ERR:OOB payload size invalid',
                mark_pos=ct_b[1])
        data_start_pos = rd.pos
        try:
            data = self.read_data(rd, len_bytes, crc_list,
                                  table=False, wave=False)
        except ParseError:
            raise OobFormatError(
                'OOB Length=%d bytes do not fit in frame' % len_bytes,
                wave_label='ERR:OOB payload size invalid',
                mark_pos=data_start_pos)
        dvals = [x[0] for x in data]
        pkt_es = self.pkt_end(rd)
        self.place_table_data(data)

        if len(dvals) >= 3:
            addr_byte = dvals[0]
            smbus_addr = addr_byte >> 1
            cmd = dvals[1]
            count = dvals[2]
            payload = dvals[3:3 + count]
            rest = dvals[3 + count:]
            pec = None
            if len(rest) == 1:
                pec = rest[0]
            elif len(rest) > 1:
                self.warn(data[3 + count][3], data[-1][4],
                          'OOB packet has %d extra byte(s) after SMBus payload'
                          % len(rest))
            expected = 3 + count + (1 if pec is not None else 0)
            if len(dvals) != expected:
                self.warn(ct_b[3], pkt_es,
                          'OOB Length field (%d) does not match SMBus Byte Count (%d)%s'
                          % (len(dvals), count, ' + PEC' if pec is not None else ''))
            if addr_byte & 0x01:
                self.warn(data[0][3], data[0][4],
                          'SMBus target address byte bit[0] should be 0')
            if len(payload) < count:
                self.warn(data[2][3], data[2][4],
                          'OOB packet truncated: SMBus Byte Count=%d but only %d data byte(s)'
                          % (count, len(payload)))

            rw = addr_byte & 0x01
            cmd_txt = 'MCTP' if cmd == 0x0F else 'Generic SMBus block write'
            self.wave_put(W_HEADER, data[0][3], data[0][4],
                          ['SMBus Target Address: 0x%02X (7-bit 0x%02X)'
                           % (addr_byte, smbus_addr),
                           'SMB_ADDR(%02X)' % addr_byte, 'SMB(%02X)' % addr_byte])
            self.wave_put(W_HEADER, data[1][3], data[1][4],
                          ['SMBus Command: 0x%02X (%s)' % (cmd, cmd_txt),
                           'SMB_CMD(%02X)' % cmd, 'CMD(%02X)' % cmd])
            self.wave_put(W_HEADER, data[2][3], data[2][4],
                          ['SMBus Byte Count: %d' % count,
                           'SMB_CNT(%02X)' % count, 'CNT(%02X)' % count])

            pec_txt = ('0x%02X' % pec) if pec is not None else 'None'
            self.add_detail_line('SMBus: Addr=0x%02X' % addr_byte)
            self.add_detail_line('SMBus: Addr7=0x%02X' % smbus_addr)
            self.add_detail_line('SMBus: R/W#=%d (%s)'
                                 % (rw, 'Read' if rw else 'Write'))
            cmd_table = 'MCTP' if cmd == 0x0F else 'Generic'
            self.add_detail_line('SMBus: Cmd=0x%02X(%s)' % (cmd, cmd_table))
            self.add_detail_line('SMBus: ByteCount=%d' % count)
            self.add_detail_line('SMBus: PEC=%s' % pec_txt)
            for line in self.data_chunk_lines(payload, 0, 'SMB Data'):
                self.add_detail_line(line)

            idx = 3
            payload_end = 3 + len(payload)
            if len(payload) < count:
                if payload:
                    self.wave_put(
                        W_CRC_ERR, data[3][3],
                        data[3 + len(payload) - 1][4],
                        self._wave_error_texts('ERR:OOB payload size invalid'))
                else:
                    self.wave_put(
                        W_CRC_ERR, data[2][3], data[2][4],
                        self._wave_error_texts('ERR:OOB payload size invalid'))
                idx = payload_end
            else:
                while idx < payload_end:
                    self.wave_put(W_DATA, data[idx][3], data[idx][4],
                                  ['Data(%02X)' % data[idx][0],
                                   'D(%02X)' % data[idx][0], 'D'])
                    idx += 1
            if pec is not None and idx < len(data):
                self.wave_put(W_HEADER, data[idx][3], data[idx][4],
                              ['SMBus PEC: 0x%02X' % pec, 'PEC(%02X)' % pec, 'PEC'])
                idx += 1
            while idx < len(data):
                self.wave_put(W_DATA, data[idx][3], data[idx][4],
                              ['Data(%02X)' % data[idx][0], 'D(%02X)' % data[idx][0], 'D'])
                idx += 1
        else:
            self.warn(ct_b[3], pkt_es,
                      'OOB packet too short for SMBus block write header (Length=%d)'
                      % len(dvals))
            if data:
                self.wave_put(
                    W_CRC_ERR, data[0][3], data[-1][4],
                    self._wave_error_texts('ERR:OOB payload size invalid'))

    # --------------------------------------------------------- Flash channel
    def parse_flash_packet(self, rd, crc_list, ct_b, expect_completion=False):
        ct = ct_b[0]

        if expect_completion:
            if not (ct == 0x06 or (ct & 0xF8) == 0x08):
                raise FlashFormatError(
                    '0x%02X is not a Flash Completion cycle type' % ct,
                    ct_b[1])

        if ct in (0x00, 0x01, 0x02):
            if ct == 0x00:
                table, tok = 'Flash Read(00)', 'FL_RD(00)'
                wave = ['Flash Read (0x00)', 'FL_RD(00)', 'FR(00)']
            elif ct == 0x01:
                table, tok = 'Flash Write(01)', 'FL_WR(01)'
                wave = ['Flash Write (0x01)', 'FL_WR(01)', 'FW(01)']
            else:
                table, tok = 'Flash Erase(02)', 'FL_ER(02)'
                wave = ['Flash Erase (0x02)', 'FL_ER(02)', 'FE(02)']
            self.emit_cycle_type(ct_b, table, wave)
            is_erase = (ct == 0x02)
            hdr_pos = rd.pos
            try:
                tag, raw_len, len_bytes = self.parse_header_tl(
                    rd, crc_list, zero_4096=not is_erase, erase=is_erase)
            except ParseError as exc:
                raise PayloadFormatError(
                    str(exc), kind='Flash',
                    wave_label='ERR:Flash payload size invalid',
                    mark_pos=hdr_pos)
            addr_pos = rd.pos
            try:
                ab = [self.rb(rd, crc_list) for _ in range(4)]
            except ParseError as exc:
                raise PayloadFormatError(
                    str(exc), kind='Flash',
                    wave_label='ERR:Flash payload size invalid',
                    mark_pos=addr_pos)
            addr = 0
            for b in ab:
                addr = (addr << 8) | b[0]
            self.emit_address(ab, addr, 32)
            if ct == 0x01:
                data_pos = rd.pos
                try:
                    self.read_data(rd, len_bytes, crc_list,
                                   table=True, wave=True)
                except ParseError as exc:
                    raise PayloadFormatError(
                        str(exc), kind='Flash',
                        wave_label='ERR:Flash payload size invalid',
                        mark_pos=data_pos)
            elif is_erase:
                code = raw_len & 0x07
                self.add_detail_line('Erase: SizeCode=%d' % code)
                self.add_detail_line('Erase: Target=%s'
                                     % FLASH_ERASE_TARGET_ATTACHED.get(code, 'Reserved'))
                self.add_detail_line('Erase: Controller=%s'
                                     % FLASH_ERASE_CONTROLLER_ATTACHED.get(code, 'Reserved'))
            return

        if (ct & 0x9F) in (0x03, 0x04):
            is_op1 = ((ct & 0x9F) == 0x03)
            dev = (ct >> 5) & 0x03
            if is_op1:
                self.emit_cycle_type(ct_b, 'RPMC Op.1 Dev%d(%02X)' % (dev, ct),
                                     ['Flash RPMC Op.1 (device %d) (0x%02X)' % (dev, ct),
                                      'RPMC1(%02X)' % ct, 'R1(%02X)' % ct])
            else:
                self.emit_cycle_type(ct_b, 'RPMC Op.2 Dev%d(%02X)' % (dev, ct),
                                     ['Flash RPMC Op.2 (device %d) (0x%02X)' % (dev, ct),
                                      'RPMC2(%02X)' % ct, 'R2(%02X)' % ct])
            hdr_pos = rd.pos
            try:
                tag, raw_len, len_bytes = self.parse_header_tl(
                    rd, crc_list, zero_4096=is_op1)
            except ParseError as exc:
                raise PayloadFormatError(
                    str(exc), kind='Flash',
                    wave_label='ERR:Flash payload size invalid',
                    mark_pos=hdr_pos)
            if is_op1:
                data_pos = rd.pos
                try:
                    self.read_data(rd, len_bytes, crc_list,
                                   table=True, wave=True)
                except ParseError as exc:
                    raise PayloadFormatError(
                        str(exc), kind='Flash',
                        wave_label='ERR:Flash payload size invalid',
                        mark_pos=data_pos)
            elif raw_len != 0:
                self.warn(ct_b[3], self.pkt_end(rd),
                          'Length field should be 0 for RPMC Op.2 request')
            return

        if ct == 0x06 or (ct & 0xF8) == 0x08:
            self.parse_completion(rd, crc_list, ct_b, 'Flash')
            return

        self.tset(self._active_cells, COL_CYCTYPE,
                  'Unknown Flash Cycle(%02X)' % ct,
                  ct_b[3], ct_b[4], ANN_CYCTYPE)
        raise PayloadFormatError(
            'unknown Flash cycle type 0x%02X' % ct,
            kind='Flash', wave_label='ERR:Flash cycle type invalid',
            mark_pos=ct_b[1],
            mark_end_pos=ct_b[1] + rd.clocks_per_byte())

    # --------------------------------------------------- Virtual Wire channel
    def vw_group_texts(self, idx, dat):
        pfx = 'VW[%d]' % idx
        # Compact prefix for Details lines (no brackets) to stay single-line.
        spfx = 'VW%d' % idx
        if idx in (0, 1):
            irq = idx * 128 + (dat & 0x7F)
            lvl = (dat >> 7) & 0x01
            title = 'VW[%d] Interrupt' % idx
            full = ('VW[%d] Interrupt: IRQ%d %s (level=%d, data=0x%02X)'
                    % (idx, irq, 'assert' if lvl else 'deassert', lvl, dat))
            lines = [
                '%s Int: IRQ=%d' % (spfx, irq),
                '%s Int: Level=%d(%s)'
                % (spfx, lvl, 'assert' if lvl else 'deassert'),
                '%s Int: Data=0x%02X' % (spfx, dat),
            ]
            return title, full, lines

        if 2 <= idx <= 7:
            names = VW_SYSTEM_EVENTS[idx]
            valid = (dat >> 4) & 0x0F
            level = dat & 0x0F
            parts = []
            lines = [
                '%s SE: Valid=0x%X' % (spfx, valid),
                '%s SE: Level=0x%X' % (spfx, level),
            ]
            for b in range(4):
                if valid & (1 << b):
                    val = (level >> b) & 0x01
                    sig = names[b]
                    parts.append('%s=%d' % (sig, val))
                    lines.append('%s SE: %s=%d'
                                 % (spfx, VW_SYSTEM_EVENT_TABLE.get(sig, sig), val))
            if not parts:
                parts.append('no valid bits')
            title = 'VW[%d] System Event' % idx
            full = ('%s: Valid=0x%X Level=0x%X [%s]'
                    % (title, valid, level, ' '.join(parts)))
            return title, full, lines

        if 8 <= idx <= 63:
            title = pfx + ' Reserved'
            full = 'VW[%d] Reserved: 0x%02X' % (idx, dat)
            return title, full, ['%s Rsvd: Data=0x%02X' % (spfx, dat)]
        if 64 <= idx <= 127:
            title = pfx + ' Platform-specific'
            full = 'VW[%d] Platform-specific: 0x%02X' % (idx, dat)
            return title, full, ['%s Platform: Data=0x%02X' % (spfx, dat)]
        valid = (dat >> 4) & 0x0F
        level = dat & 0x0F
        parts = []
        title = 'VW[%d] GPIO Expander' % idx
        lines = [
            '%s GPIO: Valid=0x%X' % (spfx, valid),
            '%s GPIO: Level=0x%X' % (spfx, level),
        ]
        for b in range(4):
            if valid & (1 << b):
                val = (level >> b) & 0x01
                parts.append('GPIO%d=%d' % (b, val))
                lines.append('%s GPIO: GPIO%d=%d' % (spfx, b, val))
        if not parts:
            parts.append('no valid bits')
        full = '%s: %s (valid=0x%X level=0x%X)' % (title, ' '.join(parts), valid, level)
        return title, full, lines

    def parse_vw_packet(self, rd, crc_list, response_context=False):
        cnt_b = self.rb(rd, crc_list)
        raw = cnt_b[0]
        n = (raw & 0x3F) + 1
        if response_context:
            cpb = rd.clocks_per_byte()
            if rd.remaining() < (2 * n + 3) * cpb:
                raise PayloadFormatError(
                    'Virtual Wire payload truncated: %d group(s) need %d bytes'
                    % (n, 2 * n),
                    kind='VW', wave_label='ERR:VW payload size invalid',
                    mark_pos=rd.pos)
        if raw & 0xC0:
            self.warn(cnt_b[3], cnt_b[4],
                      'Virtual Wire Count reserved bits [7:6] are non-zero')
        self.wave_put(W_HEADER, cnt_b[3], cnt_b[4],
                      ['Virtual Wire Count: %d group(s) (raw=0x%02X)' % (n, raw),
                       'VW_CNT(%02X)' % raw, 'VWC(%02X)' % raw, 'VW'])
        self.add_detail_line('VW Count=%d group(s)' % n)
        self.add_detail_line('VW Count: Raw=0x%02X' % raw)
        self.add_detail_line('VW Count: RSV[7:6]=%d' % ((raw >> 6) & 0x03))
        raw_bytes = [cnt_b]
        for _ in range(n):
            ib = self.rb(rd, crc_list)
            db = self.rb(rd, crc_list)
            raw_bytes.extend([ib, db])
            idx, dat = ib[0], db[0]
            title, full, lines = self.vw_group_texts(idx, dat)
            self.wave_put(W_HEADER, ib[3], ib[4],
                          [title, 'VW_IDX(%02X)' % idx, 'VIDX(%02X)' % idx, 'VI(%02X)' % idx])
            self.wave_put(W_DATA, db[3], db[4],
                          [full, 'VW_DAT(%02X)' % dat, 'VDAT(%02X)' % dat, 'VD(%02X)' % dat])
            for line in lines:
                self.add_detail_line(line)
        last_es = raw_bytes[-1][4]
        self.tset(self._active_cells, COL_CYCTYPE, 'Virtual Wire',
                  cnt_b[3], last_es, ANN_CYCTYPE)
        self.place_table_data(raw_bytes)
        return raw_bytes
