import bpy
import bmesh
import json
import math
import os
import random
import sys
from mathutils import Vector

argv = sys.argv
if "--" in argv:
    argv = argv[argv.index("--") + 1 :]
else:
    argv = []

MODE = argv[0] if len(argv) > 0 else "preview"
SCENE_FILTER = argv[1] if len(argv) > 1 else "all"

ROOT = "/home/antigravity/jay312008/cartoon-short-studio"
OUT_BASE = os.path.join(ROOT, "airbag_3d")
TIMELINE_PATH = os.path.join(OUT_BASE, "timeline.json")
PREVIEW_DIR = os.path.join(OUT_BASE, "preview_3d")
FRAMES_DIR = os.path.join(OUT_BASE, "frames_3d")
os.makedirs(PREVIEW_DIR, exist_ok=True)
os.makedirs(FRAMES_DIR, exist_ok=True)

with open(TIMELINE_PATH) as f:
    TIMELINE = json.load(f)

FPS = 24


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_to_rgba(h, a=1.0):
    h = h.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b), a)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 8
    scene.eevee.use_gtao = False
    scene.eevee.use_bloom = True
    scene.eevee.bloom_threshold = 1.15
    scene.eevee.bloom_intensity = 0.12
    scene.eevee.shadow_cube_size = "1024"
    scene.eevee.shadow_cascade_size = "1024"
    scene.eevee.use_soft_shadows = False

    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    if MODE == "preview":
        scene.render.resolution_x = 540
        scene.render.resolution_y = 960
    else:
        scene.render.resolution_x = 720
        scene.render.resolution_y = 1280
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 94
    scene.render.fps = FPS
    return scene


# =========================================================================
# CEL-SHADED MATERIALS + METABALL NITROGEN GAS + CUTTING MAT
# =========================================================================
def get_outline_mat():
    name = "Mat_InkOutline"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    mat.shadow_method = "NONE"
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = hex_to_rgba("#11161E")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_toon_mat(name, base_hex, shadow_hex, hi_hex=None, shadow_cut=0.40, hi_cut=0.85, alpha=1.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse"); diff.inputs["Color"].default_value = (1, 1, 1, 1)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB"); ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = hex_to_rgba(shadow_hex)
    ramp.color_ramp.elements[1].position = shadow_cut; ramp.color_ramp.elements[1].color = hex_to_rgba(base_hex)
    if hi_hex:
        e2 = ramp.color_ramp.elements.new(hi_cut); e2.color = hex_to_rgba(hi_hex)
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"]); nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], em.inputs["Color"])
    if alpha < 0.99:
        mat.blend_method = "BLEND"; mat.shadow_method = "NONE"
        tr = nt.nodes.new("ShaderNodeBsdfTransparent"); mx = nt.nodes.new("ShaderNodeMixShader"); mx.inputs["Fac"].default_value = alpha
        nt.links.new(tr.outputs["BSDF"], mx.inputs[1]); nt.links.new(em.outputs["Emission"], mx.inputs[2]); nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])
    else:
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_emissive_mat(name, color_hex, strength=2.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = hex_to_rgba(color_hex)
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_clear_glass_mat():
    name = "Mat_ClearGlass"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True; mat.blend_method = "BLEND"; mat.shadow_method = "NONE"
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lw = nt.nodes.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.42
    cr = nt.nodes.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"
    cr.color_ramp.elements[0].position = 0.0; cr.color_ramp.elements[0].color = hex_to_rgba("#D6F2FC")
    cr.color_ramp.elements[1].position = 0.62; cr.color_ramp.elements[1].color = hex_to_rgba("#FFFFFF")
    ar = nt.nodes.new("ShaderNodeValToRGB"); ar.color_ramp.interpolation = "CONSTANT"
    ar.color_ramp.elements[0].position = 0.0; ar.color_ramp.elements[0].color = (0.14, 0.14, 0.14, 1.0)
    ar.color_ramp.elements[1].position = 0.62; ar.color_ramp.elements[1].color = (0.65, 0.65, 0.65, 1.0)
    em = nt.nodes.new("ShaderNodeEmission"); tr = nt.nodes.new("ShaderNodeBsdfTransparent"); mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lw.outputs["Facing"], cr.inputs["Fac"]); nt.links.new(lw.outputs["Facing"], ar.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], em.inputs["Color"]); nt.links.new(ar.outputs["Color"], mx.inputs["Fac"])
    nt.links.new(tr.outputs["BSDF"], mx.inputs[1]); nt.links.new(em.outputs["Emission"], mx.inputs[2]); nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_smoke_toon_mat(name, base_hex, shadow_hex):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse"); diff.inputs["Color"].default_value = (1, 1, 1, 1)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB"); ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = hex_to_rgba(shadow_hex)
    ramp.color_ramp.elements[1].position = 0.36; ramp.color_ramp.elements[1].color = hex_to_rgba(base_hex)
    lw = nt.nodes.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.32
    ink = nt.nodes.new("ShaderNodeValToRGB"); ink.color_ramp.interpolation = "CONSTANT"
    ink.color_ramp.elements[0].position = 0.0; ink.color_ramp.elements[0].color = (0, 0, 0, 1)
    ink.color_ramp.elements[1].position = 0.78; ink.color_ramp.elements[1].color = (1, 1, 1, 1)
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.inputs["B"].default_value = hex_to_rgba("#1A2029")
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"]); nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(lw.outputs["Facing"], ink.inputs["Fac"]); nt.links.new(ink.outputs["Color"], mix.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], mix.inputs["A"]); nt.links.new(mix.outputs["Result"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_cutting_mat_material():
    name = "Mat_CuttingMatAirbag"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

    def line(sock, sp=0.8, w=0.022):
        dv = nt.nodes.new("ShaderNodeMath"); dv.operation = "DIVIDE"; dv.inputs[1].default_value = sp; nt.links.new(sock, dv.inputs[0])
        fr = nt.nodes.new("ShaderNodeMath"); fr.operation = "FRACT"; nt.links.new(dv.outputs["Value"], fr.inputs[0])
        lt = nt.nodes.new("ShaderNodeMath"); lt.operation = "LESS_THAN"; lt.inputs[1].default_value = w; nt.links.new(fr.outputs["Value"], lt.inputs[0])
        gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 1.0 - w; nt.links.new(fr.outputs["Value"], gt.inputs[0])
        mx = nt.nodes.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; nt.links.new(lt.outputs["Value"], mx.inputs[0]); nt.links.new(gt.outputs["Value"], mx.inputs[1])
        return mx.outputs["Value"]

    gx = line(sep.outputs["X"]); gy = line(sep.outputs["Y"])
    grid = nt.nodes.new("ShaderNodeMath"); grid.operation = "MAXIMUM"; nt.links.new(gx, grid.inputs[0]); nt.links.new(gy, grid.inputs[1])
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse"); diff.inputs["Color"].default_value = (1, 1, 1, 1)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    sh = nt.nodes.new("ShaderNodeValToRGB"); sh.color_ramp.interpolation = "CONSTANT"
    sh.color_ramp.elements[0].position = 0.0; sh.color_ramp.elements[0].color = hex_to_rgba("#1B4563")
    sh.color_ramp.elements[1].position = 0.38; sh.color_ramp.elements[1].color = hex_to_rgba("#347A9E")
    nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"]); nt.links.new(s2r.outputs["Color"], sh.inputs["Fac"])
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.inputs["B"].default_value = hex_to_rgba("#D6F0FA")
    gs = nt.nodes.new("ShaderNodeMath"); gs.operation = "MULTIPLY"; gs.inputs[1].default_value = 0.62
    nt.links.new(grid.outputs["Value"], gs.inputs[0]); nt.links.new(gs.outputs["Value"], mix.inputs["Factor"]); nt.links.new(sh.outputs["Color"], mix.inputs["A"])
    em = nt.nodes.new("ShaderNodeEmission"); nt.links.new(mix.outputs["Result"], em.inputs["Color"]); nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def set_world_gradient(scene, bot_hex, top_hex, radial=False):
    world = bpy.data.worlds.new("World")
    scene.world = world; world.use_nodes = True; nt = world.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld"); bg = nt.nodes.new("ShaderNodeBackground"); tc = nt.nodes.new("ShaderNodeTexCoord")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = hex_to_rgba(bot_hex)
    ramp.color_ramp.elements[1].position = 1.0; ramp.color_ramp.elements[1].color = hex_to_rgba(top_hex)
    if radial:
        mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Location"].default_value = (-0.5, -0.5, 0.0); mp.inputs["Scale"].default_value = (1.6, 1.6, 1.0)
        gr = nt.nodes.new("ShaderNodeTexGradient"); gr.gradient_type = "QUADRATIC_SPHERE"
        nt.links.new(tc.outputs["Window"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], gr.inputs["Vector"]); nt.links.new(gr.outputs["Fac"], ramp.inputs["Fac"])
    else:
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Window"], sep.inputs["Vector"]); nt.links.new(sep.outputs["Y"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"]); nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def add_outline(obj, thickness=0.018):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.select_set(False)
    if len(obj.data.materials) == 0:
        obj.data.materials.append(make_toon_mat("Default", "#CCCCCC", "#888888"))
    obj.data.materials.append(get_outline_mat())
    mod = obj.modifiers.new("InkOutline", "SOLIDIFY")
    mod.thickness = thickness; mod.offset = 1.0; mod.use_flip_normals = True; mod.material_offset = 1; mod.use_rim = False
    return obj


def shade_smooth(obj):
    for p in obj.data.polygons:
        p.use_smooth = True


def add_sun(rot_deg=(46, 16, 34), energy=3.3):
    ld = bpy.data.lights.new("KeySun", type="SUN"); ld.energy = energy; ld.angle = math.radians(1.0)
    lo = bpy.data.objects.new("KeySun", ld); bpy.context.collection.objects.link(lo)
    lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    return lo


def add_tracked_camera(loc_start, loc_end, target_start, target_end, n_frames, lens=44.0, shake_amp=0.0):
    target = bpy.data.objects.new("CamTarget", None); bpy.context.collection.objects.link(target)
    target.location = target_start; target.keyframe_insert("location", frame=1)
    target.location = target_end; target.keyframe_insert("location", frame=n_frames)
    cd = bpy.data.cameras.new("Cam"); cd.lens = lens; cd.clip_end = 400.0
    co = bpy.data.objects.new("Cam", cd); bpy.context.collection.objects.link(co)
    if shake_amp > 0.001:
        rng = random.Random(101)
        for f in range(1, n_frames + 1):
            u = (f - 1) / max(1, n_frames - 1)
            co.location = (
                loc_start[0] + (loc_end[0] - loc_start[0]) * u + rng.uniform(-shake_amp, shake_amp),
                loc_start[1] + (loc_end[1] - loc_start[1]) * u,
                loc_start[2] + (loc_end[2] - loc_start[2]) * u + rng.uniform(-shake_amp, shake_amp),
            )
            co.keyframe_insert("location", frame=f)
    else:
        co.location = loc_start; co.keyframe_insert("location", frame=1)
        co.location = loc_end; co.keyframe_insert("location", frame=n_frames)
    con = co.constraints.new("TRACK_TO"); con.target = target; con.track_axis = "TRACK_NEGATIVE_Z"; con.up_axis = "UP_Y"
    bpy.context.scene.camera = co
    return co, target


# =========================================================================
# RICH 3D ROAD, CAR, CAR INTERIOR CABIN, STEERING WHEEL, AIRBAG & VFX
# =========================================================================
def build_outdoor_road():
    grass = make_toon_mat("Mat_Grass", "#6EC443", "#4A962A", "#95DE64")
    asphalt = make_toon_mat("Mat_Road", "#48515C", "#2D333B")
    stripe = make_toon_mat("Mat_Stripe", "#FFD83D", "#C49A14")
    trunk = make_toon_mat("Mat_Trunk", "#8B5A2B", "#5C3818")
    leaf = make_toon_mat("Mat_Leaves", "#4EA832", "#2F751C", "#78CC58")

    bpy.ops.mesh.primitive_plane_add(size=100, location=(0, 12, -0.02))
    bpy.context.active_object.data.materials.append(grass)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 14, 0.01))
    rd = bpy.context.active_object; rd.scale = (6.8, 70.0, 0.06); rd.data.materials.append(asphalt)
    for sy in range(-12, 42, 4):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, sy, 0.05))
        st = bpy.context.active_object; st.scale = (0.22, 1.8, 0.02); st.data.materials.append(stripe)

    for tx, ty, sc in [(-7.5, 4, 1.3), (-10.0, 14, 1.5), (7.8, 8, 1.35), (10.5, 20, 1.4), (-8.0, 26, 1.2)]:
        bpy.ops.mesh.primitive_cylinder_add(radius=0.24 * sc, depth=1.8 * sc, location=(tx, ty, 0.9 * sc))
        tr = bpy.context.active_object; tr.data.materials.append(trunk); add_outline(tr, 0.025)
        for ox, oy, oz, r in [(0, 0, 2.2, 1.1), (-0.7, 0.2, 1.9, 0.78), (0.7, -0.1, 1.95, 0.80)]:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=r * sc, location=(tx + ox * sc, ty + oy * sc, oz * sc))
            lf = bpy.context.active_object; shade_smooth(lf); lf.data.materials.append(leaf); add_outline(lf, 0.028)


def build_sedan_car(n_frames):
    root = bpy.data.objects.new("SedanCarRoot", None); bpy.context.collection.objects.link(root)
    body_mat = make_toon_mat("Mat_CarBlue", "#2E96E8", "#185E9C", "#7CC8FF")
    win_mat = make_toon_mat("Mat_CarWin", "#24374A", "#121E29", "#6993BA")
    tire_mat = make_toon_mat("Mat_Tire", "#2A2F36", "#13161A")
    rim_mat = make_toon_mat("Mat_Rim", "#DCE6EE", "#8A9AA8", "#FFFFFF")
    head_mat = make_emissive_mat("Mat_Headlight", "#FFF5B8", strength=2.0)

    # Lower body (Z = 0.55..1.50)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 1.02))
    lo = bpy.context.active_object; lo.scale = (2.35, 5.2, 0.95)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.bevel(offset=0.14, segments=2); bpy.ops.object.mode_set(mode="OBJECT")
    shade_smooth(lo); lo.data.materials.append(body_mat); add_outline(lo, 0.022); lo.parent = root

    # Upper greenhouse cabin (Z = 1.48..2.25)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.35, 1.82))
    up = bpy.context.active_object; up.scale = (2.05, 2.75, 0.78)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.bevel(offset=0.14, segments=2); bpy.ops.object.mode_set(mode="OBJECT")
    shade_smooth(up); up.data.materials.append(win_mat); add_outline(up, 0.020); up.parent = root

    # 4 Spinning 3D Wheels resting cleanly at Z = 0.52 (radius 0.52 -> exact road contact!)
    for wx in (-1.18, 1.18):
        for wy in (-1.55, 1.55):
            bpy.ops.mesh.primitive_cylinder_add(radius=0.52, depth=0.34, location=(wx, wy, 0.52), rotation=(0, math.pi / 2, 0))
            w = bpy.context.active_object; shade_smooth(w); w.data.materials.append(tire_mat); add_outline(w, 0.018); w.parent = root
            bpy.ops.mesh.primitive_cylinder_add(radius=0.28, depth=0.38, location=(wx, wy, 0.52), rotation=(0, math.pi / 2, 0))
            rm = bpy.context.active_object; rm.data.materials.append(rim_mat); rm.parent = root

    for hx in (-0.75, 0.75):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(hx, 2.58, 1.12))
        hl = bpy.context.active_object; hl.scale = (0.42, 0.12, 0.22); hl.data.materials.append(head_mat); hl.parent = root

    return root


def build_car_interior_cabin():
    """Full bright 3D car interior: dashboard, speedometer, windshield frame, A-pillars, road outside!"""
    root = bpy.data.objects.new("CabinEnvRoot", None); bpy.context.collection.objects.link(root)
    dash_mat = make_toon_mat("Mat_DashDark", "#3B434E", "#1F242B", "#5E6978")
    trim_mat = make_toon_mat("Mat_CabinTrim", "#525D6B", "#2C333D")
    gauge_mat = make_emissive_mat("Mat_GaugeGlow", "#4AD4FF", strength=1.2)

    # Wide 3D Dashboard Slab (Y = +1.4, Z = 0.0 .. 1.35)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 1.45, 0.65))
    dash = bpy.context.active_object; dash.scale = (7.2, 2.0, 1.35)
    dash.data.materials.append(dash_mat); add_outline(dash, 0.018); dash.parent = root

    # Instrument Cluster Hood behind Steering Wheel (Y = 1.05, Z = 1.55)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 1.05, 1.52))
    hood = bpy.context.active_object; hood.scale = (2.1, 0.9, 0.52)
    hood.data.materials.append(dash_mat); add_outline(hood, 0.016); hood.parent = root
    for gx in (-0.48, 0.48):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.22, depth=0.04, location=(gx, 0.58, 1.52), rotation=(math.pi / 2, 0, 0))
        g = bpy.context.active_object; g.data.materials.append(gauge_mat); g.parent = root

    # Left & Right A-Pillars framing the bright windshield!
    for px in (-2.9, 2.9):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px, 1.25, 2.85))
        ap = bpy.context.active_object; ap.scale = (0.34, 0.36, 3.2); ap.rotation_euler = (math.radians(-22), 0, 0)
        ap.data.materials.append(trim_mat); add_outline(ap, 0.016); ap.parent = root

    return root


def build_steering_wheel_and_airbag(n_frames, inflate_range=(0.0, 0.0), split_cover=False, cutaway_hub=False, show_vents=False):
    """3D Steering wheel at (0, 0.0, 1.45) facing driver (-Y), with zero-clipping inflating airbag & back vents!"""
    root = bpy.data.objects.new("SteeringRoot", None); bpy.context.collection.objects.link(root)
    root.location = (0, 0.0, 1.45)

    rim_mat = make_toon_mat("Mat_WheelRim", "#2D333B", "#14171C", "#505A66")
    hub_mat = make_clear_glass_mat() if cutaway_hub else make_toon_mat("Mat_HubDark", "#3D4550", "#1E2329")
    bag_mat = make_toon_mat("Mat_AirbagWhite", "#F7FAFC", "#C8D6E0", "#FFFFFF")
    vent_mat = make_toon_mat("Mat_VentDark", "#1F242B", "#0E1114")

    # Outer steering wheel ring (in XZ plane, facing -Y)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.82, minor_radius=0.095, location=(0, 0, 0), rotation=(math.pi / 2, 0, 0))
    rim = bpy.context.active_object; shade_smooth(rim); rim.data.materials.append(rim_mat); add_outline(rim, 0.016); rim.parent = root

    # 3 Spokes connecting hub to rim
    for ang_deg in (0, 180, -90):
        a = math.radians(ang_deg)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(math.cos(a) * 0.48, 0.02, math.sin(a) * 0.48))
        sp = bpy.context.active_object; sp.scale = (0.58 if ang_deg != -90 else 0.14, 0.12, 0.14 if ang_deg != -90 else 0.58)
        sp.data.materials.append(rim_mat); add_outline(sp, 0.012); sp.parent = root

    # Steering column going forward into dashboard (+Y)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.22, depth=1.2, location=(0, 0.65, -0.08), rotation=(math.pi / 2, 0, 0))
    col = bpy.context.active_object; shade_smooth(col); col.data.materials.append(rim_mat); add_outline(col, 0.014); col.parent = root

    # Center Hub Cover (splits open cleanly when split_cover=True!)
    if split_cover:
        for side in (-1, 1):
            piv = bpy.data.objects.new(f"CoverPiv_{side}", None); bpy.context.collection.objects.link(piv)
            piv.location = (0, -0.08, side * 0.28); piv.parent = root
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, -side * 0.13))
            flap = bpy.context.active_object; flap.scale = (0.56, 0.12, 0.26)
            flap.data.materials.append(hub_mat); add_outline(flap, 0.012); flap.parent = piv
            piv.rotation_euler = (0, 0, 0); piv.keyframe_insert("rotation_euler", frame=1)
            piv.rotation_euler = (side * math.radians(-85), 0, 0); piv.keyframe_insert("rotation_euler", frame=max(2, int(n_frames * 0.35)))
    else:
        bpy.ops.mesh.primitive_cylinder_add(radius=0.34, depth=0.22, location=(0, 0.02, 0), rotation=(math.pi / 2, 0, 0))
        hub = bpy.context.active_object; shade_smooth(hub); hub.data.materials.append(hub_mat); add_outline(hub, 0.016); hub.parent = root

    # Inflating 3D Cel-Shaded Airbag Cushion expanding toward driver (-Y)!
    s0, s1 = inflate_range
    if s0 > 0.001 or s1 > 0.001:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=1.0, location=(0, -0.15, 0))
        bag = bpy.context.active_object; bag.name = "AirbagCushion"
        shade_smooth(bag); bag.data.materials.append(bag_mat); add_outline(bag, 0.020); bag.parent = root
        for f in range(1, n_frames + 1):
            u = (f - 1) / max(1, n_frames - 1)
            sc = s0 + (s1 - s0) * min(1.0, u / 0.65)
            bag.scale = (max(0.05, sc * 0.96), max(0.05, sc * 0.68), max(0.05, sc * 0.96))
            bag.location = (0, -0.14 - sc * 0.66, 0)
            bag.keyframe_insert("scale", frame=f); bag.keyframe_insert("location", frame=f)

        if show_vents:
            # Two crisp circular dark vent ports on the back (+Y) side of the inflated airbag!
            for vx in (-0.42, 0.42):
                bpy.ops.mesh.primitive_cylinder_add(radius=0.14, depth=0.06, location=(vx, -0.22, 0.18), rotation=(math.pi / 2, 0, 0))
                v = bpy.context.active_object; v.data.materials.append(vent_mat); add_outline(v, 0.012); v.parent = root

    return root


def add_metaball_gas(origin, n_frames, count=16, r_range=(0.20, 0.46), dir_vec=(0, -1, 0), spread=0.95, base_hex="#FFFFFF", shadow_hex="#B8D4E8"):
    mat = make_smoke_toon_mat(f"Mat_GasMB_{base_hex}", base_hex, shadow_hex)
    rng = random.Random(73)
    fam = f"GasMB{abs(hash((origin, base_hex))) % 9999}"
    for i in range(count):
        ang = (i / count) * math.tau + rng.uniform(-0.3, 0.3)
        ph = rng.uniform(0, 0.85)
        rb = rng.uniform(*r_range)
        mb = bpy.data.metaballs.new(f"{fam}_{i:02d}")
        mb.resolution = 0.20; mb.render_resolution = 0.16; mb.threshold = 0.62
        el = mb.elements.new(type="BALL"); el.radius = rb
        mobj = bpy.data.objects.new(fam if i == 0 else f"{fam}.{i:03d}", mb)
        bpy.context.collection.objects.link(mobj)
        if i == 0:
            mobj.data.materials.append(mat)
        for f in range(1, n_frames + 1, 2):
            p = (((f - 1) / max(1, n_frames - 1)) * 2.2 + ph) % 1.0
            px = origin[0] + dir_vec[0] * p * 2.0 + math.cos(ang) * spread * p
            py = origin[1] + dir_vec[1] * p * 2.0 + math.sin(ang) * spread * 0.4 * p
            pz = origin[2] + dir_vec[2] * p * 2.0 + math.sin(ang) * spread * p
            s = (math.sin(p * math.pi) ** 0.42) * (0.45 + 0.95 * p)
            mobj.location = (px, py, pz); mobj.scale = (s, s, s)
            mobj.keyframe_insert("location", frame=f); mobj.keyframe_insert("scale", frame=f)


# =========================================================================
# 10 RICH 3D CAR + INTERIOR + CUTAWAY SCENES FOR SHORT #3 (CAR AIRBAG)
# =========================================================================
def setup_scene(scene_idx, n_frames):
    scene = clear_scene()
    scene.frame_start = 1
    scene.frame_end = n_frames
    sid = TIMELINE["scenes"][scene_idx]["id"]

    if sid == "hook_car":
        set_world_gradient(scene, "#8FD5FA", "#1E82D6")
        add_sun(rot_deg=(46, 16, 34), energy=3.3)
        build_outdoor_road()
        car = build_sedan_car(n_frames)
        car.location = (0, -2.0, 0); car.keyframe_insert("location", frame=1)
        car.location = (0, 12.0, 0); car.keyframe_insert("location", frame=n_frames)
        add_tracked_camera((7.6, 5.2, 2.8), (6.8, 17.5, 2.5), (0, 0.0, 1.1), (0, 13.0, 1.1), n_frames, lens=40)

    elif sid == "interior_wheel":
        set_world_gradient(scene, "#8FD5FA", "#2488DB")
        add_sun(rot_deg=(44, 18, 32), energy=3.3)
        build_outdoor_road()
        build_car_interior_cabin()
        build_steering_wheel_and_airbag(n_frames)
        add_tracked_camera((0.8, -3.6, 2.1), (0.3, -3.0, 1.85), (0, 0.0, 1.45), (0, 0.0, 1.45), n_frames, lens=42)

    elif sid == "crash_impact":
        set_world_gradient(scene, "#8FD5FA", "#1E82D6")
        add_sun(rot_deg=(46, 16, 34), energy=3.3)
        build_outdoor_road()
        # Yellow-and-black crash barrier at Y = +4.2
        bar_mat = make_toon_mat("Mat_BarrierYel", "#F8C927", "#C48A0E")
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 4.4, 0.85))
        bar = bpy.context.active_object; bar.scale = (4.8, 0.85, 1.7); bar.data.materials.append(bar_mat); add_outline(bar, 0.022)

        car = build_sedan_car(n_frames)
        car.location = (0, -1.8, 0); car.keyframe_insert("location", frame=1)
        car.location = (0, 1.32, 0); car.keyframe_insert("location", frame=max(2, int(n_frames * 0.48)))
        car.location = (0, 1.25, 0); car.keyframe_insert("location", frame=n_frames)
        add_metaball_gas((0, 3.85, 0.9), n_frames, count=12, r_range=(0.25, 0.50), dir_vec=(0, -0.4, 0.7), spread=1.4, base_hex="#FFFFFF", shadow_hex="#C4D4E0")
        add_tracked_camera((6.4, 0.8, 2.4), (5.8, 2.4, 2.2), (0, 1.2, 1.0), (0, 2.6, 1.0), n_frames, lens=40, shake_amp=0.10)

    elif sid == "sensor_ball":
        set_world_gradient(scene, "#286485", "#1C4966")
        add_sun(rot_deg=(44, -14, 34), energy=3.4)
        bpy.ops.mesh.primitive_plane_add(size=24, location=(0, 0, 0.0))
        bpy.context.active_object.data.materials.append(make_cutting_mat_material())

        # Clear Glass Deceleration Sensor Tube resting on cutting mat!
        glass = make_clear_glass_mat()
        brass = make_toon_mat("Mat_Brass", "#E8BE4A", "#A67A1E", "#FFF2A6")
        steel = make_toon_mat("Mat_SteelBall", "#E2ECF5", "#7C90A3", "#FFFFFF")
        red_c = make_toon_mat("Mat_ContactRed", "#EF473A", "#B22218")

        bpy.ops.mesh.primitive_cylinder_add(radius=0.52, depth=3.4, location=(0, 0, 0.65), rotation=(0, math.pi / 2, 0))
        tube = bpy.context.active_object; shade_smooth(tube); tube.data.materials.append(glass); add_outline(tube, 0.018)

        # End caps & electrical contact plates on right (+X = 1.65)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.68, 0, 0.65))
        cp = bpy.context.active_object; cp.scale = (0.18, 0.75, 0.75); cp.data.materials.append(red_c); add_outline(cp, 0.014)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.68, 0, 0.65))
        bk = bpy.context.active_object; bk.scale = (0.18, 0.75, 0.75); bk.data.materials.append(brass); add_outline(bk, 0.014)

        # Chrome Steel Ball breaking free and slamming into right electrical contact!
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=14, radius=0.36, location=(-1.05, 0, 0.65))
        ball = bpy.context.active_object; shade_smooth(ball); ball.data.materials.append(steel); add_outline(ball, 0.016)
        ball.location = (-1.05, 0, 0.65); ball.keyframe_insert("location", frame=1)
        ball.location = (1.18, 0, 0.65); ball.keyframe_insert("location", frame=max(2, int(n_frames * 0.65)))

        # Glowing yellow spark burst at contact!
        sp_mat = make_emissive_mat("Mat_SparkYel", "#FFE44D", strength=2.4)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.38, location=(1.55, 0, 0.65))
        sp = bpy.context.active_object; sp.data.materials.append(sp_mat)
        sp.scale = (0.01, 0.01, 0.01); sp.keyframe_insert("scale", frame=max(1, int(n_frames * 0.60)))
        sp.scale = (1.3, 1.3, 1.3); sp.keyframe_insert("scale", frame=max(2, int(n_frames * 0.72)))
        sp.scale = (0.01, 0.01, 0.01); sp.keyframe_insert("scale", frame=n_frames)

        add_tracked_camera((0.0, -7.2, 3.2), (0.6, -6.2, 2.7), (0.0, 0, 0.65), (0.4, 0, 0.65), n_frames, lens=44)

    elif sid == "spark_igniter":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(44, 16, 32), energy=3.3)
        build_car_interior_cabin()
        build_steering_wheel_and_airbag(n_frames, cutaway_hub=True)

        # Orange Chemical Igniter Capsule inside the clear steering wheel hub!
        cap_mat = make_toon_mat("Mat_CapsuleOrange", "#F25C2A", "#B5350E", "#FF9A75")
        bpy.ops.mesh.primitive_cylinder_add(radius=0.22, depth=0.32, location=(0, 0.02, 1.45), rotation=(math.pi / 2, 0, 0))
        cap = bpy.context.active_object; shade_smooth(cap); cap.data.materials.append(cap_mat); add_outline(cap, 0.014)

        sp_mat = make_emissive_mat("Mat_IgniteSpark", "#FFF066", strength=2.6)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.26, location=(0, -0.06, 1.45))
        sp = bpy.context.active_object; sp.data.materials.append(sp_mat)
        for f in range(1, n_frames + 1, 2):
            s = 0.25 + 0.95 * abs(math.sin(f * 0.45))
            sp.scale = (s, s, s); sp.keyframe_insert("scale", frame=f)

        add_tracked_camera((0.9, -2.8, 1.85), (0.4, -2.2, 1.65), (0, 0.0, 1.45), (0, 0.0, 1.45), n_frames, lens=48)

    elif sid == "chemical_blast":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(44, 16, 32), energy=3.3)
        build_car_interior_cabin()
        build_steering_wheel_and_airbag(n_frames, cutaway_hub=True)

        # Orange-yellow micro-explosion flash + massive expanding white Metaball Nitrogen Gas!
        fl_mat = make_emissive_mat("Mat_MicroFlash", "#FF8C1A", strength=2.2)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=0.45, location=(0, -0.05, 1.45))
        fl = bpy.context.active_object; fl.data.materials.append(fl_mat)
        fl.scale = (0.2, 0.2, 0.2); fl.keyframe_insert("scale", frame=1)
        fl.scale = (1.35, 1.35, 1.35); fl.keyframe_insert("scale", frame=max(2, int(n_frames * 0.35)))
        fl.scale = (0.3, 0.3, 0.3); fl.keyframe_insert("scale", frame=n_frames)

        add_metaball_gas((0, -0.15, 1.45), n_frames, count=18, r_range=(0.24, 0.52), dir_vec=(0, -0.9, 0.05), spread=1.1, base_hex="#FFFFFF", shadow_hex="#B8DDF5")
        add_tracked_camera((1.6, -3.4, 2.0), (1.0, -3.0, 1.8), (0, -0.2, 1.45), (0, -0.4, 1.45), n_frames, lens=44, shake_amp=0.06)

    elif sid == "bag_burst":
        set_world_gradient(scene, "#8FD5FA", "#2488DB")
        add_sun(rot_deg=(44, 18, 32), energy=3.3)
        build_outdoor_road()
        build_car_interior_cabin()
        build_steering_wheel_and_airbag(n_frames, inflate_range=(0.12, 1.05), split_cover=True)
        add_metaball_gas((0, -0.25, 1.45), n_frames, count=12, r_range=(0.18, 0.36), dir_vec=(0, -0.7, 0.2), spread=1.2)
        add_tracked_camera((2.2, -3.8, 2.1), (1.8, -3.4, 1.9), (0, -0.35, 1.45), (0, -0.55, 1.45), n_frames, lens=42, shake_amp=0.05)

    elif sid == "cushion_catch":
        set_world_gradient(scene, "#8FD5FA", "#2488DB")
        add_sun(rot_deg=(44, 18, 32), energy=3.3)
        build_outdoor_road()
        build_car_interior_cabin()
        build_steering_wheel_and_airbag(n_frames, inflate_range=(1.02, 0.94), split_cover=True)

        # Stylized Yellow Cel-Shaded Crash-Test Dummy Head moving forward cleanly into the airbag cushion!
        dum_mat = make_toon_mat("Mat_DummyYel", "#F8C927", "#C48A0E", "#FFF2A6")
        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=14, radius=0.44, location=(0, -2.55, 1.65))
        head = bpy.context.active_object; shade_smooth(head); head.data.materials.append(dum_mat); add_outline(head, 0.018)
        # Moves from Y = -2.55 forward to Y = -1.78 (exact tangent touch on airbag front at Y = -1.45!)
        head.location = (0, -2.55, 1.65); head.keyframe_insert("location", frame=1)
        head.location = (0, -1.82, 1.52); head.keyframe_insert("location", frame=max(2, int(n_frames * 0.72)))
        head.location = (0, -1.92, 1.55); head.keyframe_insert("location", frame=n_frames)

        add_tracked_camera((3.8, -2.6, 2.1), (3.4, -2.0, 1.95), (0, -1.1, 1.50), (0, -1.1, 1.50), n_frames, lens=44)

    elif sid == "back_vents":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(44, 18, 32), energy=3.3)
        build_car_interior_cabin()
        build_steering_wheel_and_airbag(n_frames, inflate_range=(1.02, 0.78), split_cover=True, show_vents=True)
        # White Metaball gas streaming out of the rear vent holes!
        add_metaball_gas((-0.45, -0.15, 1.62), n_frames, count=10, r_range=(0.14, 0.30), dir_vec=(-0.8, 0.4, 0.3), spread=0.55)
        add_metaball_gas((0.45, -0.15, 1.62), n_frames, count=10, r_range=(0.14, 0.30), dir_vec=(0.8, 0.4, 0.3), spread=0.55)
        add_tracked_camera((3.6, -1.4, 2.2), (3.2, -0.8, 2.0), (0, -0.45, 1.50), (0, -0.45, 1.50), n_frames, lens=44)

    elif sid == "outro_hero":
        set_world_gradient(scene, "#3D2109", "#B8803B", radial=True)
        add_sun(rot_deg=(48, 22, 38), energy=3.5)
        bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0.0))
        bpy.context.active_object.data.materials.append(make_toon_mat("Mat_AmberFloor", "#7A4B1E", "#45260B"))
        build_steering_wheel_and_airbag(n_frames, inflate_range=(0.98, 0.98), split_cover=True)
        add_tracked_camera((3.2, -3.8, 2.3), (1.8, -3.4, 2.1), (0, -0.4, 1.45), (0, -0.4, 1.45), n_frames, lens=44)

    return scene


def main():
    scenes = TIMELINE["scenes"]
    indices = list(range(len(scenes))) if SCENE_FILTER == "all" else [int(x) for x in SCENE_FILTER.split(",")]
    for idx in indices:
        sc_meta = scenes[idx]
        n_frames = max(2, int(round(sc_meta["duration"] * FPS)))
        scene = setup_scene(idx, n_frames)
        if MODE == "preview":
            scene.frame_set(max(1, int(round(n_frames * 0.56))))
            out_p = os.path.join(PREVIEW_DIR, f"{idx:02d}_{sc_meta['id']}.jpg")
            scene.render.filepath = out_p
            bpy.ops.render.render(write_still=True)
            print(f"[AIRBAG PREVIEW] Scene {idx:02d} ({sc_meta['id']}) -> {out_p}", flush=True)
        else:
            sc_dir = os.path.join(FRAMES_DIR, f"{idx:02d}_{sc_meta['id']}")
            os.makedirs(sc_dir, exist_ok=True)
            scene.render.filepath = os.path.join(sc_dir, "frame_")
            bpy.ops.render.render(animation=True)
            print(f"[AIRBAG FULL] Scene {idx:02d} ({sc_meta['id']}) -> {n_frames} frames", flush=True)


if __name__ == "__main__":
    main()
