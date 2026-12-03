"""网格生成用例编排。

通过依赖注入接收算法实现，应用层不直接依赖 Qt、GeoPandas 或数据库。
"""
from typing import Callable, Any

from beidou_grid.domain.errors import ConfigurationError


class GenerationService:
    """验证配置并调用对应的网格生成算法。"""

    def __init__(self, generate_2d: Callable[..., Any], generate_3d: Callable[..., Any]):
        self._generate_2d = generate_2d
        self._generate_3d = generate_3d

    def execute(self, generation_type: str, config: Any, progress_callback=None, stop_event=None):
        errors = config.validate()
        if errors:
            raise ConfigurationError("\\n".join(errors))
        if generation_type == "2d":
            generator = self._generate_2d
        elif generation_type == "3d":
            generator = self._generate_3d
        else:
            raise ValueError(f"不支持的生成类型: {generation_type}")
        return generator(config, progress_callback=progress_callback, stop_event=stop_event)
