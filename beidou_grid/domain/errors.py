"""领域异常，避免业务层依赖 GUI 或数据库异常类型。"""

class ConfigurationError(ValueError):
    """生成配置不合法。"""

class GenerationCancelled(RuntimeError):
    """网格生成被用户取消。"""
