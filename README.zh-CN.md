# nanostage-mcp（中文说明）

![python](https://img.shields.io/badge/python-3.11%2B-blue)
![blender](https://img.shields.io/badge/blender-4.2--4.5%20LTS-orange)
![license](https://img.shields.io/badge/license-MIT-green)
![tools](https://img.shields.io/badge/tools-15-purple)

**把分子机制、脂质体/纳米载体与跨尺度科研构想，转化为封面级、几何准确、可复现的 Blender Cycles 3D 配图。**

> [English](README.md) | **简体中文**

---

## 为什么叫 `NanoStage`？

**NanoStage = Nanoscale Stage（纳米级影棚舞台）**。  
就像电影工业与高端产品设计中的专业摄影棚一样，它专为 **1 Blender unit = 1 nm** 的纳米尺度打造。姊妹包 **[MolSpec](https://github.com/WannaC77/molspec-mcp)**（分子规范书）负责把分子结构事实与相互作用核验准确；`NanoStage` 则把这份规范连同脂质体、PEG 化隐形脂质体、胶束等跨尺度载体搬上 **Blender Cycles 物理光影舞台**，把科学构想转化为立体、清晰、零差错的论文主图与封面图。

> **先核规范（`MolSpec`），再上舞台（`NanoStage`）。**（工具前缀保留 `bl_*`，直觉对应 Blender Cycles 后端。）

## 核心定位：做“思想的 3D 翻译器”，而不是重型仿真器

本工具专注做好一件事：**让科研人员脑中的机制与制剂构想，零差错、高质感地落地成论文主图、封面图、PPT 与科普配图**。  
它补足了 PyMOL 不擅长的跨尺度领域：**双层脂质体 / PEG 化隐形脂质体 / 胶束剖面、腔内防碰撞药物装填、Molecular Nodes 丝滑卡通以及 Cycles 物理光影渲染**。

## 与 `molspec-mcp` 的分工

- **`molspec-mcp`**：精确结构审计、相互作用定量表、中文标注机制图、SAR 对照图、导出世界坐标 SES `.obj` 与 `scene_manifest.json`。
- **`nanostage-mcp`（本仓库）**：一键消费 `scene_manifest.json`（`bl_from_manifest`），并独立提供跨尺度纳米载体建模与 Cycles 出版级渲染。

两套开源包**零代码耦合、独立 `.venv`、各自可单独使用**。

## 效果图示例

| `1K4T` 清单驱动装配（`bl_from_manifest`） | PEG 化脂质体剖面（`bl_lipid`） |
| :---: | :---: |
| ![Blender 清单渲染示例](docs/images/blender_manifest_demo.png) | ![脂质体剖面示例](docs/images/liposome_demo.png) |

## 快速安装

```bash
git clone https://github.com/WannaC77/nanostage-mcp.git
cd nanostage-mcp
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e .
```

请另行安装 **Blender 4.2–4.5 LTS**；如需最高质量蛋白卡通，可加装 **Molecular Nodes 4.5.11**（注意：Blender 4.5 LTS 最高兼容至 4.5.11）。

## 15 个 MCP 工具一览

- **环境与执行**：`bl_info`、`bl_presets`、`bl_env`、`bl_run`、`bl_scene`、`bl_render`
- **跨插件协同**：`bl_from_manifest`（自动 `Å → nm` 换算、显式轴向导入 `.obj`、3D 作用力虚线）
- **建模**：`bl_molecule`、`bl_mn_molecule`、`bl_mn_status`、`bl_ligand`、`bl_lipid`、`bl_liposome`
- **质检**：`bl_check`、`bl_diff`

## 工程亮点

1. **极轻宿主依赖**：MCP 侧仅需 `mcp` 与 `pillow`，无需 `numpy`/`scipy`。
2. **保护高光的纯白背景后处理**：8× 降采样边缘连通域 Flood-Fill，4K 图 ~250ms 消除边缘灰角且 0 像素损伤分子内部高光。
3. **真实可见面积密度与防碰撞装药**：按 `slice`/`quarter`/`half`/`none` 真实面积分别汇报内外小叶密度；3D 空间哈希保证药物零穿插。
4. **Windows 桌面友好与显存保护**：`BELOW_NORMAL` 优先级后台无窗渲染；顶点数超 50 万自动降 `tile_size=256` 保护 8GB 显存。

## 许可

MIT License — © 2026 WannaC77。
