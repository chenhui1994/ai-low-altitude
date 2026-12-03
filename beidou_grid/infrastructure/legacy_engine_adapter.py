"""旧版算法适配器。

保留旧引擎作为稳定实现，便于按层逐步迁移，避免一次性搬迁破坏现有功能。
"""


def generate_2d(config, progress_callback=None, stop_event=None):
    from beidou_grid_engine import generate_2d_grid
    return generate_2d_grid(config, progress_callback=progress_callback, stop_event=stop_event)


def generate_3d(config, progress_callback=None, stop_event=None):
    from beidou_3d_engine import generate_3d_grid
    return generate_3d_grid(config, progress_callback=progress_callback, stop_event=stop_event)
