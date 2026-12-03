"""
北斗二维网格位置码网格引擎 — 可参数化的生成核心
基于 GB/T 39409-2020《北斗网格位置码》国家标准

将所有编码函数与生成逻辑从 generate_beidou_grid.py 中提取出来，
接受 beidou_params.BeiDou2DConfig 对象控制所有参数。
支持进度回调和取消（通过 threading.Event）。
不依赖 PySide6。
"""

import math
import os
import threading
from urllib.parse import quote_plus

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box
from sqlalchemy import create_engine, text

from beidou_grid.algorithms.grid_codes import (
    encode_level1, encode_level2, encode_level3, encode_level4, encode_level5,
    encode_level6, encode_level7, encode_level8, encode_level9, encode_level10,
    get_l1_params, get_l1_bounds, get_generation_bounds, compute_full_code,
    _extract_col_row_from_code,
)

from beidou_params import (
    BeiDou2DConfig,
    LEVEL_SIZES,
    LEVEL_SUBDIVISIONS,
    LEVEL_LABELS,
    LEVEL_CODE_LENGTHS,
)


# ============================================================
# 网格生成函数
# ============================================================

def generate_level1(config, bounds):
    """
    生成 Level 1 网格数据。
    bounds: (west, east, south, north)
    """
    bounds_w, bounds_e, bounds_s, bounds_n = bounds
    records = []

    # 确定覆盖范围的经度带和纬度带
    for lon_band in range(1, 61):
        l1_w = (lon_band - 1) * 6 - 180
        l1_e = l1_w + 6
        if l1_e <= bounds_w or l1_w >= bounds_e:
            continue

        for hemisphere in ['N', 'S']:
            for lat_band in range(22):
                l1_s = lat_band * 4
                l1_n = l1_s + 4
                if hemisphere == 'S':
                    actual_s, actual_n = -l1_n, -l1_s
                else:
                    actual_s, actual_n = l1_s, l1_n

                if actual_n <= bounds_s or actual_s >= bounds_n:
                    continue

                code = encode_level1(lon_band, lat_band, hemisphere)
                geom = box(l1_w, actual_s, l1_e, actual_n)
                records.append({
                    "grid_code": code,
                    "level": 1,
                    "col_idx": lon_band,
                    "row_idx": lat_band,
                    "west": float(l1_w),
                    "east": float(l1_e),
                    "south": float(actual_s),
                    "north": float(actual_n),
                    "parent_code": None,
                    "geometry": geom,
                })

    return gpd.GeoDataFrame(records, crs="EPSG:4326")


def generate_level_n(parent_gdf, level, config, bounds):
    """
    通用的子级网格生成函数（Level 2-10）。
    在每个父网格内按指定的列行数细分，过滤超出范围的子网格。
    使用 numpy 预计算坐标并批量过滤，减少逐格边界检查开销。
    bounds: (west, east, south, north)
    """
    bounds_w, bounds_e, bounds_s, bounds_n = bounds
    num_cols, num_rows = LEVEL_SUBDIVISIONS[level]
    cell_lon, cell_lat = LEVEL_SIZES[level]

    encode_funcs = {
        2: encode_level2,
        3: encode_level3,
        4: encode_level4,
        5: encode_level5,
        6: encode_level6,
        7: encode_level7,
        8: encode_level8,
        9: encode_level9,
        10: encode_level10,
    }
    encode_fn = encode_funcs[level]

    # 预计算行列偏移数组
    col_indices = np.arange(num_cols, dtype=np.int32)
    row_indices = np.arange(num_rows, dtype=np.int32)
    col_offsets = col_indices * cell_lon
    row_offsets = row_indices * cell_lat

    records = []

    for _, parent in parent_gdf.iterrows():
        p_west = parent["west"]
        p_south = parent["south"]
        p_code = parent["grid_code"]

        # 批量计算所有子格的东西/南北边界
        child_west_all = p_west + col_offsets
        child_east_all = child_west_all + cell_lon
        child_south_all = p_south + row_offsets
        child_north_all = child_south_all + cell_lat

        # 布尔掩码过滤超出范围的列和行
        valid_col_mask = (child_east_all > bounds_w) & (child_west_all < bounds_e)
        valid_row_mask = (child_north_all > bounds_s) & (child_south_all < bounds_n)

        valid_cols = col_indices[valid_col_mask]
        valid_rows = row_indices[valid_row_mask]

        if len(valid_cols) == 0 or len(valid_rows) == 0:
            continue

        # 列表推导批量生成子格记录
        records.extend([
            {
                "grid_code": p_code + encode_fn(int(c), int(r)),
                "level": level,
                "col_idx": int(c),
                "row_idx": int(r),
                "west": float(p_west + c * cell_lon),
                "east": float(p_west + c * cell_lon + cell_lon),
                "south": float(p_south + r * cell_lat),
                "north": float(p_south + r * cell_lat + cell_lat),
                "parent_code": p_code,
                "geometry": box(
                    float(p_west + c * cell_lon),
                    float(p_south + r * cell_lat),
                    float(p_west + c * cell_lon + cell_lon),
                    float(p_south + r * cell_lat + cell_lat),
                ),
            }
            for c in valid_cols
            for r in valid_rows
        ])

    if not records:
        return gpd.GeoDataFrame(
            columns=["grid_code", "level", "col_idx", "row_idx",
                     "west", "east", "south", "north", "parent_code", "geometry"],
            geometry="geometry",
            crs="EPSG:4326"
        )

    return gpd.GeoDataFrame(records, crs="EPSG:4326")


def generate_high_level(level, config, bounds):
    """
    高级别网格独立生成（Level 5-10），无 L6 父网格时使用。
    使用网格对齐的整数循环，set O(1) 去重，避免浮点累积误差。
    bounds: (west, east, south, north)
    """
    bounds_w, bounds_e, bounds_s, bounds_n = bounds
    cell_lon, cell_lat = LEVEL_SIZES[level]

    # 从范围左下角第一个网格中心点获取对齐原点
    first_center_lon = bounds_w + cell_lon / 2
    first_center_lat = bounds_s + cell_lat / 2
    _, origin_w, _, origin_s, _ = compute_full_code(first_center_lon, first_center_lat, level)

    num_cols = int((bounds_e - origin_w) / cell_lon) + 1
    num_rows = int((bounds_n - origin_s) / cell_lat) + 1

    seen_codes = set()
    records = []

    encode_fn = {
        5: encode_level5, 6: encode_level6, 7: encode_level7,
        8: encode_level8, 9: encode_level9, 10: encode_level10,
    }[level]

    for col in range(num_cols):
        w = origin_w + col * cell_lon
        if w >= bounds_e:
            break
        e = w + cell_lon

        for row in range(num_rows):
            s = origin_s + row * cell_lat
            if s >= bounds_n:
                break

            center_lon = w + cell_lon / 2
            center_lat = s + cell_lat / 2
            code, g_w, g_e, g_s, g_n = compute_full_code(center_lon, center_lat, level)

            if code in seen_codes:
                continue
            seen_codes.add(code)

            col_idx, row_idx = _extract_col_row_from_code(code, level)
            parent_code = code[:LEVEL_CODE_LENGTHS[level - 1]] if level > 1 else None

            records.append({
                "grid_code": code,
                "level": level,
                "col_idx": col_idx,
                "row_idx": row_idx,
                "west": g_w,
                "east": g_e,
                "south": g_s,
                "north": g_n,
                "parent_code": parent_code,
                "geometry": box(g_w, g_s, g_e, g_n),
            })

    if not records:
        return gpd.GeoDataFrame(
            columns=["grid_code", "level", "col_idx", "row_idx",
                     "west", "east", "south", "north", "parent_code", "geometry"],
            geometry="geometry", crs="EPSG:4326"
        )

    return gpd.GeoDataFrame(records, crs="EPSG:4326")


def _get_pg_engine(config):
    """创建 SQLAlchemy PostGIS 引擎（调用方负责 dispose）"""
    encoded_user = quote_plus(config.pg_user)
    encoded_pwd = quote_plus(config.pg_password)
    conn_str = (
        f"postgresql://{encoded_user}:{encoded_pwd}"
        f"@{config.pg_host}:{config.pg_port}/{config.pg_database}"
    )
    return create_engine(conn_str)


def _write_gdf_to_postgis(gdf, engine, table_name, schema, if_exists="replace"):
    """将单个 GeoDataFrame 写入 PostGIS"""
    if gdf.empty:
        return
    gdf = gdf.copy()
    gdf["level"] = gdf["level"].astype(int)
    gdf["col_idx"] = gdf["col_idx"].astype(int)
    gdf["row_idx"] = gdf["row_idx"].astype(int)
    gdf.to_postgis(
        table_name, engine, schema=schema,
        if_exists=if_exists, index=False,
    )


def write_to_postgis(gdfs, config, skip_levels=None):
    """将所有级别的 GeoDataFrame 写入 PostGIS 数据库"""
    engine = _get_pg_engine(config)
    skip_levels = skip_levels or set()

    try:
        for level, gdf in gdfs.items():
            if level in skip_levels:
                continue

            table_name = f"{config.pg_table_prefix}{level}"
            count = gdf.attrs.get("cell_count", len(gdf))
            print(f"  写入表 {config.pg_schema}.{table_name}: {count} 个网格...")

            if gdf.empty:
                print(f"  [警告] Level {level} 无数据，跳过")
                continue

            _write_gdf_to_postgis(gdf, engine, table_name, config.pg_schema)
    finally:
        engine.dispose()


def _write_gdf_to_spatialite(gdf, output_path, layer_name, is_first=False):
    """将 GeoDataFrame 写入 SpatiaLite（首次创建/后续追加）"""
    if gdf.empty:
        return
    gdf = gdf.copy()
    gdf["level"] = gdf["level"].astype(int)
    gdf["col_idx"] = gdf["col_idx"].astype(int)
    gdf["row_idx"] = gdf["row_idx"].astype(int)
    if is_first and (not os.path.exists(output_path)):
        gdf.to_file(output_path, driver="SQLite", layer=layer_name, SPATIALITE="YES")
    else:
        gdf.to_file(output_path, driver="SQLite", layer=layer_name, mode="a", SPATIALITE="YES")


def generate_high_level_chunked(level, config, bounds, l6_parent_gdf=None):
    """
    Level 7-10 分块流式生成：从 L6 父网格逐格细分至目标级别，
    分批写入 SpatiaLite 或 PostGIS，避免内存溢出。若 L6 不可用则回退到 generate_high_level。
    返回 (GeoDataFrame | None, cell_count)。
    """
    if l6_parent_gdf is None or l6_parent_gdf.empty:
        gdf = generate_high_level(level, config, bounds)
        return gdf, len(gdf)

    use_postgis = config.output_type == "postgis"
    table_name = f"{config.pg_table_prefix}{level}"
    layer_name = f"grid_level_{level}"
    output_path = os.path.join(config.output_dir, config.output_db_name)
    bounds_w, bounds_e, bounds_s, bounds_n = bounds

    # PostGIS 引擎（一次创建，复用）
    pg_engine = None
    if use_postgis:
        pg_engine = _get_pg_engine(config)

    WRITE_BATCH = 100000
    PARENT_CHUNK = 100
    batch_records = []
    total_count = 0
    is_first_write = True

    try:
        n_l6 = len(l6_parent_gdf)
        for start in range(0, n_l6, PARENT_CHUNK):
            end = min(start + PARENT_CHUNK, n_l6)
            chunk = l6_parent_gdf.iloc[start:end]
            current_gdf = gpd.GeoDataFrame(chunk, crs="EPSG:4326")

            for sub_level in range(7, level + 1):
                if current_gdf.empty:
                    break
                current_gdf = generate_level_n(current_gdf, sub_level, config, bounds)
                if current_gdf.empty:
                    break

            if not current_gdf.empty:
                sub_records = current_gdf.to_dict("records")
                batch_records.extend(sub_records)
                total_count += len(sub_records)

            # 批次写入，释放内存
            if len(batch_records) >= WRITE_BATCH:
                batch_gdf = gpd.GeoDataFrame(batch_records, crs="EPSG:4326", geometry="geometry")
                if use_postgis:
                    _write_gdf_to_postgis(
                        batch_gdf, pg_engine, table_name, config.pg_schema,
                        if_exists="replace" if is_first_write else "append"
                    )
                else:
                    _write_gdf_to_spatialite(batch_gdf, output_path, layer_name, is_first_write)
                is_first_write = False
                batch_records.clear()

        # 写入剩余记录
        if batch_records:
            batch_gdf = gpd.GeoDataFrame(batch_records, crs="EPSG:4326", geometry="geometry")
            if use_postgis:
                _write_gdf_to_postgis(
                    batch_gdf, pg_engine, table_name, config.pg_schema,
                    if_exists="replace" if is_first_write else "append"
                )
            else:
                _write_gdf_to_spatialite(batch_gdf, output_path, layer_name, is_first_write)
            batch_records.clear()
    finally:
        if pg_engine is not None:
            pg_engine.dispose()

    # 返回空的占位 GeoDataFrame（数据已写入目标）
    result_gdf = gpd.GeoDataFrame(
        {"grid_code": [], "level": [], "col_idx": [], "row_idx": [],
         "west": [], "east": [], "south": [], "north": [],
         "parent_code": [], "geometry": []},
        geometry="geometry", crs="EPSG:4326"
    )
    return result_gdf, total_count


# ============================================================
# 写入 SpatiaLite
# ============================================================

def write_to_spatialite(gdfs, config, skip_levels=None):
    """将所有级别的 GeoDataFrame 写入 SpatiaLite 数据库。
    skip_levels: 已在流式生成中写入的级别集合，跳过不重复写入。
    """
    output_path = os.path.join(config.output_dir, config.output_db_name)
    skip_levels = skip_levels or set()
    streaming_done = bool(skip_levels)

    if not streaming_done and os.path.exists(output_path):
        os.remove(output_path)

    for level, gdf in gdfs.items():
        if level in skip_levels:
            continue

        layer_name = f"grid_level_{level}"
        print(f"  写入图层 {layer_name}: {len(gdf)} 个网格...")

        if gdf.empty:
            print(f"  [警告] Level {level} 无数据，跳过")
            continue

        gdf = gdf.copy()
        gdf["level"] = gdf["level"].astype(int)
        gdf["col_idx"] = gdf["col_idx"].astype(int)
        gdf["row_idx"] = gdf["row_idx"].astype(int)

        if not os.path.exists(output_path):
            gdf.to_file(output_path, driver="SQLite", layer=layer_name, SPATIALITE="YES")
        else:
            gdf.to_file(output_path, driver="SQLite", layer=layer_name, mode="a", SPATIALITE="YES")


# ============================================================
# 主入口函数
# ============================================================

def generate_2d_grid(config, progress_callback=None, stop_event=None):
    """
    根据配置生成北斗二维网格 1-10 级的完整空间数据。

    参数
    ----------
    config : BeiDou2DConfig
        包含所有范围、中心点、层级、输出路径等配置。
    progress_callback : callable | None
        签名 f(percent: int, message: str)，每完成一个层级调用一次。
    stop_event : threading.Event | None
        设置后，在下一个层级开始前停止生成并返回已完成的层级。

    返回
    ----------
    dict[int, GeoDataFrame]
        {level: GeoDataFrame}，仅包含 config.levels 中指定的层级。
    """
    levels = sorted(config.levels)
    if not levels:
        return {}

    max_level = max(levels)
    # 计算进度阶段数：每层级一个阶段 + 写入
    n_phases = len(levels) + 1

    # 内部存储所有已生成的层（包括中间层）
    all_gdfs = {}
    chunked_level_counts = {}  # 流式生成的级别 → 单元格数量
    phase_idx = 0

    for level in range(1, max_level + 1):
        # ---- 取消检查 ----
        if stop_event is not None and stop_event.is_set():
            break

        bounds = get_generation_bounds(level, config)

        # ---- 生成网格 ----
        if level == 1:
            gdf = generate_level1(config, bounds)
            all_gdfs[level] = gdf
            cell_count = len(gdf)
        elif level <= 6:
            # Level 2-6: 父子层级细分，避免逐格 compute_full_code
            parent_gdf = all_gdfs[level - 1]
            gdf = generate_level_n(parent_gdf, level, config, bounds)
            all_gdfs[level] = gdf
            cell_count = len(gdf)
        else:
            # Level 7-10: 流式分批写入 SpatiaLite
            gdf, cell_count = generate_high_level_chunked(
                level, config, bounds, all_gdfs.get(6)
            )
            all_gdfs[level] = gdf
            # 仅当GDF为空占位符时标记为已流式写入
            if cell_count > 0 and gdf.empty:
                chunked_level_counts[level] = cell_count

        # ---- 进度报告 ----
        if level in config.levels and progress_callback is not None:
            percent = int((phase_idx + 1) / n_phases * 100)
            size_label = LEVEL_LABELS.get(level, "")
            progress_callback(percent, f"生成 Level {level}: {cell_count} 个网格...")
            phase_idx += 1

    # ---- 筛选结果 ----
    result = {k: v for k, v in all_gdfs.items() if k in config.levels}

    # ---- 补充流式级别的计数 ----
    for lv, count in chunked_level_counts.items():
        if lv in result:
            result[lv].attrs["cell_count"] = count

    if not result:
        return result

    # ---- 取消检查 ----
    if stop_event is not None and stop_event.is_set():
        return result

    # ---- 写入输出（SpatiaLite 或 PostGIS） ----
    skip_set = set(chunked_level_counts.keys())
    if config.output_type == "postgis":
        write_to_postgis(result, config, skip_levels=skip_set)
        if progress_callback is not None:
            progress_callback(100, "写入 PostGIS 完成")
    else:
        write_to_spatialite(result, config, skip_levels=skip_set)
        if progress_callback is not None:
            progress_callback(100, "写入 SpatiaLite 完成")

    return result


def test_postgis_connection(config) -> tuple[bool, str]:
    """测试 PostGIS 数据库连接。
    先验证 PostgreSQL 连通性，再检测 PostGIS 扩展是否安装。
    返回 (ok: bool, message: str)
    """
    engine = None
    try:
        engine = _get_pg_engine(config)
        with engine.connect() as conn:
            # 1. 验证 PostgreSQL 版本
            result = conn.execute(text("SELECT version();"))
            pg_version = result.scalar()

            # 2. 检查 schema 是否存在
            schema_check = conn.execute(
                text("SELECT schema_name FROM information_schema.schemata WHERE schema_name = :schema"),
                {"schema": config.pg_schema}
            ).scalar()
            if not schema_check:
                return False, (
                    f"Schema '{config.pg_schema}' 不存在。\n"
                    f"请在数据库中执行: CREATE SCHEMA {config.pg_schema};"
                )

            # 3. 检查 PostGIS 扩展
            ext_check = conn.execute(
                text(
                    "SELECT extname FROM pg_extension "
                    "WHERE extname = 'postgis' AND extnamespace = "
                    "(SELECT oid FROM pg_namespace WHERE nspname = :schema)"
                ),
                {"schema": config.pg_schema}
            ).scalar()
            if not ext_check:
                # 检查是否在 public schema 中
                ext_public = conn.execute(
                    text("SELECT extname FROM pg_extension WHERE extname = 'postgis'")
                ).scalar()
                if ext_public:
                    return True, f"PostgreSQL 连接成功，PostGIS 在 public schema 中已安装"
                return False, (
                    f"PostgreSQL 连接成功，但 PostGIS 扩展未安装。\n"
                    f"请在数据库中执行: CREATE EXTENSION postgis;"
                )

            # 4. PostGIS 版本
            pgis_version = conn.execute(text("SELECT PostGIS_version();")).scalar()
            return True, f"连接成功\nPostgreSQL: {pg_version[:40]}...\nPostGIS: {pgis_version}"
    except Exception as e:
        error_msg = str(e)
        if "password" in error_msg.lower():
            return False, f"认证失败: 用户名或密码错误"
        if "could not" in error_msg.lower() and "connect" in error_msg.lower():
            return False, f"无法连接到 {config.pg_host}:{config.pg_port}: {error_msg.split(chr(10))[0]}"
        return False, f"连接失败: {error_msg.split(chr(10))[0]}"
    finally:
        if engine is not None:
            engine.dispose()


# ============================================================
# 命令行入口（兼容旧的独立运行方式）
# ============================================================

if __name__ == "__main__":
    from beidou_params import BeiDou2DConfig

    config = BeiDou2DConfig()
    config.levels = [1, 2, 3, 4, 5, 6, 7]

    output_label = "PostGIS" if config.output_type == "postgis" else "SpatiaLite"
    print("=" * 60)
    print(f"北斗二维网格位置码 {output_label} 数据库生成（引擎模式）")
    print("标准: GB/T 39409-2020")
    print(f"区域: {config.west}-{config.east}E, {config.south}-{config.north}N")
    if config.output_type == "postgis":
        print(f"PostGIS: {config.pg_host}:{config.pg_port}/{config.pg_database} [{config.pg_schema}]")
    print("=" * 60)

    def progress(percent, message):
        print(f"  [{percent:3d}%] {message}")

    result = generate_2d_grid(config, progress_callback=progress)

    # 打印汇总
    print(f"\n{'=' * 60}")
    print("各级别网格汇总:")
    print(f"{'级别':<6}{'网格数':<10}{'编码长度':<10}{'网格尺寸'}")
    print("-" * 50)
    for level in sorted(result.keys()):
        gdf = result[level]
        # 流式写入的级别从 attrs 获取计数
        count = gdf.attrs.get("cell_count", len(gdf))
        code_len = LEVEL_CODE_LENGTHS.get(level, "?")
        size_label = LEVEL_LABELS.get(level, "?")
        print(f"  {level:<4}{count:<10}{str(code_len):<10}{size_label}")

    # 打印编码示例
    print(f"\n编码示例:")
    for level in sorted(result.keys()):
        if not result[level].empty:
            sample = result[level].iloc[0]
            print(f"  Level {level}: {sample['grid_code']}")
        elif result[level].attrs.get("cell_count", 0) > 0:
            print(f"  Level {level}: (数据已流式写入 SpatiaLite)")

    if config.output_type == "postgis":
        print(f"\n完成! 数据已写入 PostGIS: "
              f"{config.pg_host}:{config.pg_port}/{config.pg_database} [{config.pg_schema}]")
    else:
        output_path = os.path.join(config.output_dir, config.output_db_name)
        print(f"\n完成! 数据库已保存至: {output_path}")
        if os.path.exists(output_path):
            print(f"文件大小: {os.path.getsize(output_path) / 1024 / 1024:.2f} MB")
