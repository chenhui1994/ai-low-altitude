"""
北斗网格生成器 — 参数模型
定义 2D 和 3D 网格生成的所有可配置参数、默认值、验证和序列化。

无最大网格数限制 — 全地理范围按自然分辨率生成。
"""

import math

from dataclasses import dataclass, field, asdict
from pathlib import Path


# ============================================================
# 常量
# ============================================================

from beidou_grid.domain.specification import (
    LEVEL_SIZES,
    LEVEL_SUBDIVISIONS,
    LEVEL_CODE_LENGTHS,
    HEIGHT_RESOLUTIONS,
    LEVEL_LABELS,
)


# 默认输出目录（脚本所在目录）
DEFAULT_OUTPUT_DIR = str(Path(__file__).resolve().parents[2])


# ============================================================
# 2D 配置类
# ============================================================

@dataclass
class BeiDou2DConfig:
    """北斗二维网格生成配置（无数据量限制，全范围生成）"""

    # 地理范围 (度)
    west: float = 113.7
    east: float = 114.5
    south: float = 22.4
    north: float = 23.5

    # 中心点 (高级别缩小范围用)
    center_lon: float = 114.1
    center_lat: float = 22.95

    # 要生成的层级 (1-10)
    levels: list = field(default_factory=lambda: [1, 2, 3, 4, 5, 6, 7])

    # 输出
    output_dir: str = DEFAULT_OUTPUT_DIR
    output_db_name: str = "beidou_grid.sqlite"
    crs: str = "EPSG:4326"

    # 输出类型: "spatialite" 或 "postgis"
    output_type: str = "spatialite"

    # PostGIS 连接参数
    pg_host: str = "localhost"
    pg_port: int = 5432
    pg_database: str = "gx_low_altitude"
    pg_schema: str = "public"
    pg_user: str = "postgres"
    pg_password: str = "123456"
    pg_table_prefix: str = "grid_level_"

    def validate(self) -> list[str]:
        """验证配置，返回错误信息列表（空=合法）"""
        errors = []

        # 经纬度范围
        if not (-180 <= self.west < self.east <= 180):
            errors.append(f"经度范围无效: {self.west} ~ {self.east}（需 -180 ≤ west < east ≤ 180）")
        if not (-90 <= self.south < self.north <= 90):
            errors.append(f"纬度范围无效: {self.south} ~ {self.north}（需 -90 ≤ south < north ≤ 90）")
        if not (self.west <= self.center_lon <= self.east):
            errors.append(f"中心经度 {self.center_lon} 不在范围 {self.west}~{self.east} 内")
        if not (self.south <= self.center_lat <= self.north):
            errors.append(f"中心纬度 {self.center_lat} 不在范围 {self.south}~{self.north} 内")

        # 层级
        if not self.levels:
            errors.append("至少需要选择一个生成层级")
        for lvl in self.levels:
            if lvl not in range(1, 11):
                errors.append(f"无效层级: {lvl}（仅支持 1-10）")

        # 输出
        if not self.output_dir:
            errors.append("输出目录不能为空")
        if self.output_type == "spatialite":
            if not self.output_db_name or not self.output_db_name.strip():
                errors.append("数据库文件名不能为空")
        elif self.output_type == "postgis":
            if not self.pg_host or not self.pg_host.strip():
                errors.append("PostGIS 主机地址不能为空")
            if not self.pg_database or not self.pg_database.strip():
                errors.append("PostGIS 数据库名不能为空")
            if not self.pg_user or not self.pg_user.strip():
                errors.append("PostGIS 用户名不能为空")
            if not self.pg_schema or not self.pg_schema.strip():
                errors.append("PostGIS Schema 不能为空")
            if self.pg_port < 1 or self.pg_port > 65535:
                errors.append(f"PostGIS 端口号无效: {self.pg_port}")
        else:
            errors.append(f"无效的输出类型: {self.output_type}（仅支持 spatialite 或 postgis）")
        if not self.crs or not self.crs.strip():
            errors.append("CRS 不能为空")

        return errors

    def to_dict(self) -> dict:
        """序列化为字典"""
        d = asdict(self)
        d["levels"] = ",".join(str(l) for l in self.levels)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "BeiDou2DConfig":
        """从字典反序列化"""
        d = dict(d)
        if "levels" in d and isinstance(d["levels"], str):
            d["levels"] = [int(l) for l in d["levels"].split(",") if l.strip()]
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})

    def estimate_2d_cells(self) -> dict[int, int]:
        """预估各级的2D网格数（全地理范围）"""
        estimates = {}
        for level in self.levels:
            cell_lon, cell_lat = LEVEL_SIZES[level]
            lon_range = self.east - self.west
            lat_range = self.north - self.south
            cols = max(1, int(lon_range / cell_lon))
            rows = max(1, int(lat_range / cell_lat))
            estimates[level] = cols * rows
        return estimates


# ============================================================
# 3D 配置类
# ============================================================

@dataclass
class BeiDou3DConfig:
    """北斗三维网格生成配置（无高度层上限，无数据量限制）"""

    # 地理范围 (度)
    west: float = 113.7
    east: float = 114.5
    south: float = 22.4
    north: float = 23.5

    # 中心点
    center_lon: float = 114.1
    center_lat: float = 22.95

    # 要生成的层级 (1-10)
    levels: list = field(default_factory=lambda: [1, 2, 3, 4, 5, 6, 7])

    # 输出
    output_dir: str = DEFAULT_OUTPUT_DIR
    obj_pattern: str = "beidou_3d_level_{level}"

    # 高度设置
    h_min: float = 0.0
    h_max: float = 1000.0

    # 坐标系
    source_crs: str = "EPSG:4326"
    target_crs: str = "EPSG:4547"

    # MTL 材质 — 颜色 (0.0 ~ 1.0)
    mtl_ka_r: float = 0.1
    mtl_ka_g: float = 0.1
    mtl_ka_b: float = 0.3
    mtl_kd_r: float = 0.3
    mtl_kd_g: float = 0.5
    mtl_kd_b: float = 0.9
    mtl_ks_r: float = 0.1
    mtl_ks_g: float = 0.1
    mtl_ks_b: float = 0.1

    # MTL 材质 — 其他
    mtl_ns: float = 30.0
    mtl_d: float = 0.3
    mtl_illum: int = 2

    @property
    def mtl_ka(self) -> tuple:
        return (self.mtl_ka_r, self.mtl_ka_g, self.mtl_ka_b)

    @property
    def mtl_kd(self) -> tuple:
        return (self.mtl_kd_r, self.mtl_kd_g, self.mtl_kd_b)

    @property
    def mtl_ks(self) -> tuple:
        return (self.mtl_ks_r, self.mtl_ks_g, self.mtl_ks_b)

    def get_height_resolution(self, level: int) -> float:
        """获取指定层级的高度分辨率"""
        return HEIGHT_RESOLUTIONS.get(level, 1.0)

    def get_height_layers(self, level: int) -> list:
        """计算指定层级的高度层列表 [(h_bottom, h_top), ...]，无上限限制"""
        h_res = self.get_height_resolution(level)
        if h_res >= self.h_max:
            return [(self.h_min, self.h_max)]

        num_layers = int(math.ceil((self.h_max - self.h_min) / h_res))

        layers = []
        for i in range(num_layers):
            h_bottom = self.h_min + i * h_res
            h_top = h_bottom + h_res
            if h_bottom >= self.h_max:
                break
            layers.append((h_bottom, min(h_top, self.h_max)))
        return layers

    def validate(self) -> list[str]:
        """验证配置，返回错误信息列表"""
        errors = []

        # 经纬度范围
        if not (-180 <= self.west < self.east <= 180):
            errors.append(f"经度范围无效: {self.west} ~ {self.east}")
        if not (-90 <= self.south < self.north <= 90):
            errors.append(f"纬度范围无效: {self.south} ~ {self.north}")
        if not (self.west <= self.center_lon <= self.east):
            errors.append(f"中心经度 {self.center_lon} 不在范围内")
        if not (self.south <= self.center_lat <= self.north):
            errors.append(f"中心纬度 {self.center_lat} 不在范围内")

        # 层级
        if not self.levels:
            errors.append("至少选择一个生成层级")
        for lvl in self.levels:
            if lvl not in range(1, 11):
                errors.append(f"无效层级: {lvl}（仅支持 1-10）")

        # 高度
        if self.h_min >= self.h_max:
            errors.append(f"高度范围无效: {self.h_min} ~ {self.h_max}（需 h_min < h_max）")

        # CRS
        if not self.source_crs or not self.target_crs:
            errors.append("源/目标 CRS 不能为空")

        # MTL 颜色
        for name, val in [("Ka_R", self.mtl_ka_r), ("Ka_G", self.mtl_ka_g), ("Ka_B", self.mtl_ka_b),
                          ("Kd_R", self.mtl_kd_r), ("Kd_G", self.mtl_kd_g), ("Kd_B", self.mtl_kd_b),
                          ("Ks_R", self.mtl_ks_r), ("Ks_G", self.mtl_ks_g), ("Ks_B", self.mtl_ks_b)]:
            if not (0.0 <= val <= 1.0):
                errors.append(f"MTL {name}={val} 需在 0.0~1.0 之间")
        if not (0.0 <= self.mtl_d <= 1.0):
            errors.append(f"MTL 不透明度 d={self.mtl_d} 需在 0.0~1.0 之间")

        # 文件名模板
        if "{level}" not in self.obj_pattern:
            errors.append(f"OBJ 文件名模板需包含 {{level}} 占位符")

        return errors

    def to_dict(self) -> dict:
        """序列化"""
        d = asdict(self)
        d["levels"] = ",".join(str(l) for l in self.levels)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "BeiDou3DConfig":
        """反序列化"""
        d = dict(d)
        if "levels" in d and isinstance(d["levels"], str):
            d["levels"] = [int(l) for l in d["levels"].split(",") if l.strip()]
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})

    def estimate_3d_cells(self) -> dict[int, int]:
        """预估各级的3D网格数（全地理范围）"""
        estimates = {}
        for level in self.levels:
            cell_lon, cell_lat = LEVEL_SIZES[level]
            lon_range = self.east - self.west
            lat_range = self.north - self.south
            cols = max(1, int(lon_range / cell_lon))
            rows = max(1, int(lat_range / cell_lat))
            h_layers = len(self.get_height_layers(level))
            estimates[level] = cols * rows * h_layers
        return estimates
