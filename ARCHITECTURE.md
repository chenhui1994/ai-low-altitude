# 架构与重构路线

## 当前目录结构

```text
beidou_grid/
  domain/
    config.py             # 2D/3D 配置模型与校验
    specification.py      # 网格层级、尺寸、编码长度、高度分辨率等领域规格
    errors.py             # 领域异常
  algorithms/
    grid_codes.py         # 纯 Python 编码、位置计算和网格边界算法
  application/
    generation_service.py # 生成用例编排与配置校验
  infrastructure/
    legacy_engine_adapter.py # 兼容旧生成引擎的适配器
    spatial_store.py      # SpatiaLite/PostGIS 持久化
  presentation/
    # 桌面 UI 适配目标目录

ui/                       # 现有 PySide6 界面（逐步迁移）
beidou_params.py           # 旧配置导入兼容门面
beidou_grid_engine.py      # 2D 空间数据生成兼容入口
beidou_3d_engine.py        # 3D OBJ/MTL 生成入口
```

## 依赖规则

- `domain` 只依赖 Python 标准库和领域规格，不依赖 Qt、GeoPandas、数据库驱动。
- `algorithms` 只负责可复用的网格编码和位置计算，不负责 UI、空间数据库或文件写入。
- `application` 负责用例编排，通过注入的生成器调用算法/引擎。
- `infrastructure` 负责数据库、文件格式和旧引擎适配。
- `presentation` 负责用户交互，通过应用层发起任务。
- 根目录旧模块暂时保留为兼容入口，后续迁移完成后再考虑弃用。

## 本轮已完成

1. 将 2D/3D 配置模型迁入 `domain/config.py`，根目录 `beidou_params.py` 改为兼容导入门面。
2. 将层级尺寸、子分划数、编码长度、高度分辨率和层级标签迁入 `domain/specification.py`。
3. 将编码字符集、Level 1-10 编码、经纬度定位、完整网格编码和边界计算迁入 `algorithms/grid_codes.py`。
4. 2D 网格引擎改为调用纯算法模块；3D 引擎不再从 2D 引擎导入编码逻辑。
5. 将 PostGIS/SpatiaLite 写入和 PostGIS 连接检测迁入 `infrastructure/spatial_store.py`。
6. 2D 网格引擎保留空间网格构建与生成流程，并通过基础设施层完成持久化。
7. 旧配置模块保留兼容导入路径，避免现有脚本和 UI 一次性失效。

## 后续重构

1. 将 2D/3D 空间生成流程进一步拆成纯几何算法、批处理策略和输出端口。
2. 抽象统一的网格生成结果模型，避免 UI Worker 自行解释 GeoDataFrame 和字典结构。
3. 将 OBJ/MTL 写出逻辑拆成独立 3D 文件存储适配器。
4. 将 Qt 面板、线程和结果展示逐步迁入 `presentation`，让 UI 只依赖应用服务。
5. 将数据库连接配置与凭据管理独立，移除代码中的默认明文数据库密码。
6. 建立 GB/T 39409-2020 标准向量、边界条件、2D/3D 回归和数据库集成测试。

## 质量与标准说明

本轮按用户要求只提交代码，不执行测试、编译或构建。因此不能据此宣称运行正确或测试通过。网格算法是否符合 GB/T 39409-2020，仍需基于标准原文和可复现测试向量验证。
