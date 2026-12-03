"""兼容旧导入路径；配置模型现位于 beidou_grid.domain.config。"""

from beidou_grid.domain.config import (
    DEFAULT_OUTPUT_DIR,
    HEIGHT_RESOLUTIONS,
    LEVEL_CODE_LENGTHS,
    LEVEL_LABELS,
    LEVEL_SIZES,
    LEVEL_SUBDIVISIONS,
    BeiDou2DConfig,
    BeiDou3DConfig,
)

__all__ = [
    "DEFAULT_OUTPUT_DIR", "HEIGHT_RESOLUTIONS", "LEVEL_CODE_LENGTHS",
    "LEVEL_LABELS", "LEVEL_SIZES", "LEVEL_SUBDIVISIONS",
    "BeiDou2DConfig", "BeiDou3DConfig",
]
