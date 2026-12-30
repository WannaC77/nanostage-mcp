# -*- coding: utf-8 -*-
"""Blender 影棚、相机、材质与网格辅助（兼容 Blender 4.2–4.5）。"""
from __future__ import annotations

_STUDIO = r"""
def _clear_scene():
    # factory-startup 自带 Cube/Light，会把大白方块渲染到图中央
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)


def _studio(target=(0, 0, 0), cam_dir=(1, 0.85, 0.55), ortho_scale=20.0, ortho=True,
            bg=(1, 1, 1), bg_strength=1.0, ambient=0.18, key=1.0, fill=1.0, rim=0.9,
            shadow_soft=1.0, focal=None, fstop=22.0, dof=False):
    # Light Path 分离「相机看到的背景」与「照到物体的环境光」，保留立体阴影层次
    from mathutils import Vector
    sc = bpy.context.scene
    world = bpy.data.worlds.new("W") if not sc.world else sc.world
    sc.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputWorld")
    mix = nt.nodes.new("ShaderNodeMixShader")
    lp = nt.nodes.new("ShaderNodeLightPath")
    b_cam = nt.nodes.new("ShaderNodeBackground")
    b_amb = nt.nodes.new("ShaderNodeBackground")
    b_cam.inputs[0].default_value = (*bg, 1.0)
    b_cam.inputs[1].default_value = bg_strength
    b_amb.inputs[0].default_value = (*bg, 1.0)
    b_amb.inputs[1].default_value = ambient
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(b_amb.outputs[0], mix.inputs[1])
    nt.links.new(b_cam.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out_n.inputs[0])

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.type = 'ORTHO' if ortho else 'PERSP'
    if ortho:
        cam_data.ortho_scale = ortho_scale
    else:
        cam_data.lens = 85
    cam = bpy.data.objects.new("Cam", cam_data)
    sc.collection.objects.link(cam)
    d = Vector(cam_dir).normalized()
    dist = max(ortho_scale, 6.0) * 2.2
    cam.location = Vector(target) + d * dist
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.camera = cam
    if focal is None:
        focal = dist
    cam_data.dof.use_dof = bool(dof)
    cam_data.dof.focus_distance = focal
    cam_data.dof.aperture_fstop = fstop

    for nm, loc, power, ang in (
        ("KeySun",  (1.0, 0.82, 1.30), 1.55 * key, 0.14),
        ("FillSun", (-1.30, 0.55, 0.40), 0.62 * fill, 0.55),
        ("RimSun",  (0.20, -1.30, 0.85), 0.80 * rim, 0.40),
    ):
        ld = bpy.data.lights.new(nm, type='SUN')
        ld.energy = power
        ld.angle = ang
        lo = bpy.data.objects.new(nm, ld)
        sc.collection.objects.link(lo)
        lo.location = Vector(target) + Vector(loc).normalized() * (ortho_scale * 3.2)
        lo.rotation_euler = (Vector(target) - lo.location).to_track_quat('-Z', 'Y').to_euler()
    return cam


def _hex_rgb(h):
    h = str(h).lstrip("#")
    if len(h) != 6:
        return (0.6, 0.6, 0.62)
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _mat(name, rgb, rough=0.45, metal=0.0, alpha=1.0, sss=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if sss:
        bsdf.inputs["Subsurface Weight"].default_value = sss
        bsdf.inputs["Subsurface Radius"].default_value = (0.6, 0.25, 0.18)
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        # 兼容 Blender 4.2–4.5（surface_render_method）与旧版（blend_method）
        if hasattr(m, "surface_render_method"):
            try:
                m.surface_render_method = 'BLENDED'
            except Exception:
                pass
        elif hasattr(m, "blend_method"):
            try:
                m.blend_method = 'BLEND'
            except Exception:
                pass
        try:
            bsdf.inputs["Coat Weight"].default_value = 0.25
        except Exception:
            pass
    return m


def _obj_from_bm(name, bm, mat):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if mat:
        ob.data.materials.append(mat)
    return ob


def _smooth(ob):
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob
"""


def studio_code(target=(0, 0, 0), cam_dir=(1, 0.85, 0.55), ortho_scale=60.0,
                ortho=True, bg=(1, 1, 1), **kw) -> str:
    """只产出 `_studio(...)` 调用；调用方需已包含 `_STUDIO` 定义。"""
    extra = "".join(", " + k + "=" + repr(v) for k, v in kw.items())
    return (
        f"\n_studio(target={target!r}, cam_dir={cam_dir!r}, "
        f"ortho_scale={ortho_scale}, ortho={ortho}, bg={bg!r}{extra})\n"
    )
