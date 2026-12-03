"""二维网格持久化适配器：SpatiaLite 与 PostGIS。"""

import os
from urllib.parse import quote_plus

from sqlalchemy import create_engine, text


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
