"""Blender MCP 插件（server name: `blender`）。

只负责 Blender 这一条链：几何装配、材质、Cycles 渲染。
结构分析（距离/接触/残基）一律不在这里做——那是 `pymol` 插件的事。

默认 `blender -b -P`，不弹窗口。
"""

__version__ = "0.2.0"
