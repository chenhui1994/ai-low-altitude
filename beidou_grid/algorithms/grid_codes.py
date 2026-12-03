"""北斗网格编码与位置计算算法。

本模块只依赖标准库和领域规格常量，不负责 GeoDataFrame、数据库或文件输出。
"""

import math

from beidou_grid.domain.specification import LEVEL_SIZES


# 编码字符集 — 模块级常量（不随配置变化）
# ============================================================

# Level 2 列字符集: 0-9, A, B (12个值)
L2_COL_CHARS = list("0123456789AB")
L2_COL_MAP = {c: i for i, c in enumerate(L2_COL_CHARS)}
# Level 2 行字符集: 0-7 (8个值)
L2_ROW_CHARS = list("01234567")
L2_ROW_MAP = {c: i for i, c in enumerate(L2_ROW_CHARS)}

# Level 4 列字符集: 0-9, A-E (15个值)
L4_COL_CHARS = list("0123456789ABCDE")
L4_COL_MAP = {c: i for i, c in enumerate(L4_COL_CHARS)}
# Level 4 行字符集: 0-9 (10个值)
L4_ROW_CHARS = list("0123456789")
L4_ROW_MAP = {c: i for i, c in enumerate(L4_ROW_CHARS)}

# Level 5 列/行字符集: 0-9, A-E (15个值)
L5_CHARS = list("0123456789ABCDE")
L5_MAP = {c: i for i, c in enumerate(L5_CHARS)}

# Level 7-10 列/行字符集: 0-7 (8个值)，延续 8×8 细分模式
L7_CHARS = list("01234567")
L7_MAP = {c: i for i, c in enumerate(L7_CHARS)}
L8_CHARS = list("01234567")
L8_MAP = {c: i for i, c in enumerate(L8_CHARS)}
L9_CHARS = list("01234567")
L9_MAP = {c: i for i, c in enumerate(L9_CHARS)}
L10_CHARS = list("01234567")
L10_MAP = {c: i for i, c in enumerate(L10_CHARS)}


# ============================================================
# Level 1 编码: 半球(1) + 经度带(2) + 纬度带(1) = 4字符
# ============================================================

def encode_level1(lon_band, lat_band, hemisphere):
    """
    Level 1 编码: 半球(1) + 经度带(2) + 纬度带(1) = 4字符
    lon_band: 1-60
    lat_band: 0-21 (映射到A-V)
    hemisphere: 'N' or 'S'
    """
    lat_char = chr(ord('A') + lat_band)
    return f"{hemisphere}{lon_band:02d}{lat_char}"


# ============================================================
# Level 2-10 编码函数
# ============================================================

def encode_level2(col, row):
    """Level 2 编码: 列(0-11) + 行(0-7) = 2字符"""
    return f"{L2_COL_CHARS[col]}{L2_ROW_CHARS[row]}"


def encode_level3(col, row):
    """Level 3 编码: Z序编码 0-5, 在2列x3行网格中"""
    # Z序: code = row * 2 + col
    code = row * 2 + col
    return str(code)


def encode_level4(col, row):
    """Level 4 编码: 列(0-14) + 行(0-9) = 2字符"""
    return f"{L4_COL_CHARS[col]}{L4_ROW_CHARS[row]}"


def encode_level5(col, row):
    """Level 5 编码: 列(0-14) + 行(0-14) = 2字符"""
    return f"{L5_CHARS[col]}{L5_CHARS[row]}"


def encode_level6(col, row):
    """Level 6 编码: Z序编码 0-3, 在2列x2行网格中"""
    code = row * 2 + col
    return str(code)


def encode_level7(col, row):
    """Level 7 编码: 列(0-7) + 行(0-7) = 2字符"""
    return f"{L7_CHARS[col]}{L7_CHARS[row]}"


def encode_level8(col, row):
    """Level 8 编码: 列(0-7) + 行(0-7) = 2字符"""
    return f"{L8_CHARS[col]}{L8_CHARS[row]}"


def encode_level9(col, row):
    """Level 9 编码: 列(0-7) + 行(0-7) = 2字符"""
    return f"{L9_CHARS[col]}{L9_CHARS[row]}"


def encode_level10(col, row):
    """Level 10 编码: 列(0-7) + 行(0-7) = 2字符"""
    return f"{L10_CHARS[col]}{L10_CHARS[row]}"


# ============================================================
# Level 1 相关计算
# ============================================================

def get_l1_params(lon, lat):
    """根据经纬度计算 Level 1 参数"""
    hemisphere = 'N' if lat >= 0 else 'S'
    abs_lat = abs(lat)

    # 经度带号: 1-60, 从180degW开始每6deg一个带
    lon_band = int(math.floor((lon + 180) / 6)) + 1
    if lon_band > 60:
        lon_band = 60

    # 纬度带号: 0-21 (A-V), 从赤道开始每4deg一个带
    lat_band = int(math.floor(abs_lat / 4))
    if lat_band > 21:
        lat_band = 21

    return hemisphere, lon_band, lat_band


def get_l1_bounds(hemisphere, lon_band, lat_band):
    """计算 Level 1 网格的地理边界"""
    west = (lon_band - 1) * 6 - 180
    east = west + 6
    south = lat_band * 4
    north = south + 4
    if hemisphere == 'S':
        south, north = -north, -south
    return west, east, south, north


# ============================================================
# 生成范围计算（参数化）
# ============================================================

def get_generation_bounds(level, config):
    """
    计算生成范围 — 全部级别使用完整地理区域，不做缩减。
    """
    return config.west, config.east, config.south, config.north


# ============================================================
# 完整编码计算
# ============================================================

def compute_full_code(lon, lat, level):
    """
    根据经纬度和目标级别计算完整的北斗网格编码。
    返回 (code, west, east, south, north) - 编码及该网格的边界。
    """
    hemisphere, lon_band, lat_band = get_l1_params(lon, lat)

    # Level 1
    code = encode_level1(lon_band, lat_band, hemisphere)
    l1_w, l1_e, l1_s, l1_n = get_l1_bounds(hemisphere, lon_band, lat_band)

    if level == 1:
        return code, l1_w, l1_e, l1_s, l1_n

    # Level 2
    l2_col = int(math.floor((lon - l1_w) / LEVEL_SIZES[2][0]))
    l2_row = int(math.floor((lat - l1_s) / LEVEL_SIZES[2][1]))
    l2_col = min(l2_col, 11)
    l2_row = min(l2_row, 7)
    code += encode_level2(l2_col, l2_row)
    l2_w = l1_w + l2_col * LEVEL_SIZES[2][0]
    l2_s = l1_s + l2_row * LEVEL_SIZES[2][1]

    if level == 2:
        return code, l2_w, l2_w + LEVEL_SIZES[2][0], l2_s, l2_s + LEVEL_SIZES[2][1]

    # Level 3
    l3_col = int(math.floor((lon - l2_w) / LEVEL_SIZES[3][0]))
    l3_row = int(math.floor((lat - l2_s) / LEVEL_SIZES[3][1]))
    l3_col = min(l3_col, 1)
    l3_row = min(l3_row, 2)
    code += encode_level3(l3_col, l3_row)
    l3_w = l2_w + l3_col * LEVEL_SIZES[3][0]
    l3_s = l2_s + l3_row * LEVEL_SIZES[3][1]

    if level == 3:
        return code, l3_w, l3_w + LEVEL_SIZES[3][0], l3_s, l3_s + LEVEL_SIZES[3][1]

    # Level 4
    l4_col = int(math.floor((lon - l3_w) / LEVEL_SIZES[4][0]))
    l4_row = int(math.floor((lat - l3_s) / LEVEL_SIZES[4][1]))
    l4_col = min(l4_col, 14)
    l4_row = min(l4_row, 9)
    code += encode_level4(l4_col, l4_row)
    l4_w = l3_w + l4_col * LEVEL_SIZES[4][0]
    l4_s = l3_s + l4_row * LEVEL_SIZES[4][1]

    if level == 4:
        return code, l4_w, l4_w + LEVEL_SIZES[4][0], l4_s, l4_s + LEVEL_SIZES[4][1]

    # Level 5
    l5_col = int(math.floor((lon - l4_w) / LEVEL_SIZES[5][0]))
    l5_row = int(math.floor((lat - l4_s) / LEVEL_SIZES[5][1]))
    l5_col = min(l5_col, 14)
    l5_row = min(l5_row, 14)
    code += encode_level5(l5_col, l5_row)
    l5_w = l4_w + l5_col * LEVEL_SIZES[5][0]
    l5_s = l4_s + l5_row * LEVEL_SIZES[5][1]

    if level == 5:
        return code, l5_w, l5_w + LEVEL_SIZES[5][0], l5_s, l5_s + LEVEL_SIZES[5][1]

    # Level 6
    l6_col = int(math.floor((lon - l5_w) / LEVEL_SIZES[6][0]))
    l6_row = int(math.floor((lat - l5_s) / LEVEL_SIZES[6][1]))
    l6_col = min(l6_col, 1)
    l6_row = min(l6_row, 1)
    code += encode_level6(l6_col, l6_row)
    l6_w = l5_w + l6_col * LEVEL_SIZES[6][0]
    l6_s = l5_s + l6_row * LEVEL_SIZES[6][1]

    if level == 6:
        return code, l6_w, l6_w + LEVEL_SIZES[6][0], l6_s, l6_s + LEVEL_SIZES[6][1]

    # Level 7
    l7_col = int(math.floor((lon - l6_w) / LEVEL_SIZES[7][0]))
    l7_row = int(math.floor((lat - l6_s) / LEVEL_SIZES[7][1]))
    l7_col = min(l7_col, 7)
    l7_row = min(l7_row, 7)
    code += encode_level7(l7_col, l7_row)
    l7_w = l6_w + l7_col * LEVEL_SIZES[7][0]
    l7_s = l6_s + l7_row * LEVEL_SIZES[7][1]

    if level == 7:
        return code, l7_w, l7_w + LEVEL_SIZES[7][0], l7_s, l7_s + LEVEL_SIZES[7][1]

    # Level 8
    l8_col = int(math.floor((lon - l7_w) / LEVEL_SIZES[8][0]))
    l8_row = int(math.floor((lat - l7_s) / LEVEL_SIZES[8][1]))
    l8_col = min(l8_col, 7)
    l8_row = min(l8_row, 7)
    code += encode_level8(l8_col, l8_row)
    l8_w = l7_w + l8_col * LEVEL_SIZES[8][0]
    l8_s = l7_s + l8_row * LEVEL_SIZES[8][1]

    if level == 8:
        return code, l8_w, l8_w + LEVEL_SIZES[8][0], l8_s, l8_s + LEVEL_SIZES[8][1]

    # Level 9
    l9_col = int(math.floor((lon - l8_w) / LEVEL_SIZES[9][0]))
    l9_row = int(math.floor((lat - l8_s) / LEVEL_SIZES[9][1]))
    l9_col = min(l9_col, 7)
    l9_row = min(l9_row, 7)
    code += encode_level9(l9_col, l9_row)
    l9_w = l8_w + l9_col * LEVEL_SIZES[9][0]
    l9_s = l8_s + l9_row * LEVEL_SIZES[9][1]

    if level == 9:
        return code, l9_w, l9_w + LEVEL_SIZES[9][0], l9_s, l9_s + LEVEL_SIZES[9][1]

    # Level 10
    l10_col = int(math.floor((lon - l9_w) / LEVEL_SIZES[10][0]))
    l10_row = int(math.floor((lat - l9_s) / LEVEL_SIZES[10][1]))
    l10_col = min(l10_col, 7)
    l10_row = min(l10_row, 7)
    code += encode_level10(l10_col, l10_row)
    l10_w = l9_w + l10_col * LEVEL_SIZES[10][0]
    l10_s = l9_s + l10_row * LEVEL_SIZES[10][1]

    return code, l10_w, l10_w + LEVEL_SIZES[10][0], l10_s, l10_s + LEVEL_SIZES[10][1]


# ============================================================
# 从编码提取 col/row
# ============================================================

def _extract_col_row_from_code(code, level):
    """从编码中提取当前级别的col和row索引"""
    # L6 使用1位Z序编码，特殊处理
    if level == 6:
        offset = 11
        code_val = int(code[offset])
        col_idx = code_val % 2
        row_idx = code_val // 2
        return col_idx, row_idx

    # 各级编码字符集的反向映射 (char → index, O(1) 查找)
    charsets = {
        5: (L5_MAP, L5_MAP),
        7: (L7_MAP, L7_MAP),
        8: (L8_MAP, L8_MAP),
        9: (L9_MAP, L9_MAP),
        10: (L10_MAP, L10_MAP),
    }
    # 各级编码在完整code中的起始位置（L6为1位Z序，影响后续偏移）
    level_offsets = {5: 9, 7: 12, 8: 14, 9: 16, 10: 18}

    offset = level_offsets[level]
    col_char = code[offset]
    row_char = code[offset + 1]

    col_map, row_map = charsets[level]
    col_idx = col_map[col_char]
    row_idx = row_map[row_char]

    return col_idx, row_idx


# ============================================================
