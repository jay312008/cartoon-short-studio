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

MODE = argv[0] if len(argv) > 0 else "preview"  # "preview" or "full"
SCENE_FILTER = argv[1] if len(argv) > 1 else "all"

ROOT = "/home/antigravity/jay312008/cartoon-short-studio"
OUT_BASE = os.path.join(ROOT, "train_wheels_3d")
TIMELINE_PATH = os.path.join(OUT_BASE, "timeline.json")
PREVIEW_DIR = os.path.join(OUT_BASE, "preview_3d")
FRAMES_DIR = os.path.join(OUT_BASE, "frames_3d")
os.makedirs(PREVIEW_DIR, exist_ok=True)
os.makedirs(FRAMES_DIR, exist_ok=True)

with open(TIMELINE_PATH) as f:
    TIMELINE = json.load(f)

FPS = 24

# Exact Zero-Clipping Track & Wheel Geometry Constants
RAIL_HALF = 1.20       # Left rail X = -1.20, Right rail X = +1.20
SLEEPER_TOP = 0.14
RAIL_TOP = 0.42
TREAD_X_IN = 1.02
TREAD_X_OUT = 1.56
R_TREAD_IN = 0.88      # Wider inner cone radius (blue band)
R_TREAD_OUT = 0.68     # Narrower outer cone radius (yellow band)
R_FLANGE = 1.04        # Inner flange radius (sits cleanly inside gauge!)


def tread_radius_at(abs_x):
    frac = max(0.0, min(1.0, (abs_x - TREAD_X_IN) / (TREAD_X_OUT - TREAD_X_IN)))
    return R_TREAD_IN + (R_TREAD_OUT - R_TREAD_IN) * frac


R_CONTACT_CENTER = tread_radius_at(RAIL_HALF)  # ~0.8133
WHEEL_Z_CENTER = RAIL_TOP + R_CONTACT_CENTER   # ~1.2333 (exact tangent!)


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
    scene.eevee.bloom_intensity = 0.10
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
# CEL-SHADED MATERIALS + METABALL SMOKE + CUTTING MAT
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
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_toon_mat(name, base_hex, shadow_hex, hi_hex=None, shadow_cut=0.40, hi_cut=0.85):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1, 1, 1, 1)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = hex_to_rgba(shadow_hex)
    ramp.color_ramp.elements[1].position = shadow_cut
    ramp.color_ramp.elements[1].color = hex_to_rgba(base_hex)
    if hi_hex:
        e2 = ramp.color_ramp.elements.new(hi_cut)
        e2.color = hex_to_rgba(hi_hex)
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"])
    nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_emissive_mat(name, color_hex, strength=1.6):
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


def make_smoke_toon_mat(name, base_hex, shadow_hex):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1, 1, 1, 1)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = hex_to_rgba(shadow_hex)
    ramp.color_ramp.elements[1].position = 0.36
    ramp.color_ramp.elements[1].color = hex_to_rgba(base_hex)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.32
    ink_ramp = nt.nodes.new("ShaderNodeValToRGB")
    ink_ramp.color_ramp.interpolation = "CONSTANT"
    ink_ramp.color_ramp.elements[0].position = 0.0
    ink_ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    ink_ramp.color_ramp.elements[1].position = 0.78
    ink_ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["B"].default_value = hex_to_rgba("#1A2029")
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"])
    nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(lw.outputs["Facing"], ink_ramp.inputs["Fac"])
    nt.links.new(ink_ramp.outputs["Color"], mix.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], mix.inputs["A"])
    nt.links.new(mix.outputs["Result"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_cutting_mat_material():
    name = "Mat_CuttingMatTrain"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

    def axis_grid(val_socket, spacing=0.9, width=0.022):
        div = nt.nodes.new("ShaderNodeMath"); div.operation = "DIVIDE"; div.inputs[1].default_value = spacing
        nt.links.new(val_socket, div.inputs[0])
        fr = nt.nodes.new("ShaderNodeMath"); fr.operation = "FRACT"; nt.links.new(div.outputs["Value"], fr.inputs[0])
        lt = nt.nodes.new("ShaderNodeMath"); lt.operation = "LESS_THAN"; lt.inputs[1].default_value = width; nt.links.new(fr.outputs["Value"], lt.inputs[0])
        gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 1.0 - width; nt.links.new(fr.outputs["Value"], gt.inputs[0])
        mx = nt.nodes.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; nt.links.new(lt.outputs["Value"], mx.inputs[0]); nt.links.new(gt.outputs["Value"], mx.inputs[1])
        return mx.outputs["Value"]

    gx = axis_grid(sep.outputs["X"]); gy = axis_grid(sep.outputs["Y"])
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
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = hex_to_rgba(bot_hex)
    ramp.color_ramp.elements[1].position = 1.0; ramp.color_ramp.elements[1].color = hex_to_rgba(top_hex)
    if radial:
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Location"].default_value = (-0.5, -0.5, 0.0); mp.inputs["Scale"].default_value = (1.6, 1.6, 1.0)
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


def add_sun(rot_deg=(44, 14, 34), energy=3.3):
    ld = bpy.data.lights.new("KeySun", type="SUN")
    ld.energy = energy; ld.angle = math.radians(1.0)
    lo = bpy.data.objects.new("KeySun", ld)
    bpy.context.collection.objects.link(lo)
    lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    return lo


def add_tracked_camera(loc_start, loc_end, target_start, target_end, n_frames, lens=44.0, shake_amp=0.0):
    target = bpy.data.objects.new("CamTarget", None)
    bpy.context.collection.objects.link(target)
    target.location = target_start; target.keyframe_insert("location", frame=1)
    target.location = target_end; target.keyframe_insert("location", frame=n_frames)
    cd = bpy.data.cameras.new("Cam"); cd.lens = lens; cd.clip_end = 400.0
    co = bpy.data.objects.new("Cam", cd)
    bpy.context.collection.objects.link(co)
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


def make_lathe_x(name, profile_rx, segs=36, mat=None, outline=0.016):
    """Revolve a list of (radius, x_coord) around the X axis (perfect for train wheels/axles!)."""
    bm = bmesh.new()
    rings = []
    for r, x in profile_rx:
        ring = []
        for s in range(segs):
            ang = (s / segs) * math.tau
            v = bm.verts.new((x, r * math.cos(ang), r * math.sin(ang)))
            ring.append(v)
        rings.append(ring)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
    if profile_rx[0][0] > 0.005:
        bm.faces.new(list(reversed(rings[0])))
    if profile_rx[-1][0] > 0.005:
        bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh); bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    shade_smooth(obj)
    if mat:
        obj.data.materials.append(mat)
    if outline > 0:
        add_outline(obj, outline)
    return obj


# =========================================================================
# 3D TRACK, CONICAL WHEELSET, FLAT WHEELSET, BULLET TRAIN, SPARKS & SMOKE
# =========================================================================
def build_straight_track(y_min=-12.0, y_max=22.0, with_sleepers=True):
    root = bpy.data.objects.new("StraightTrackRoot", None)
    bpy.context.collection.objects.link(root)
    steel_mat = make_toon_mat("Mat_RailSteel", "#C8D5E0", "#708294", "#FFFFFF")
    wood_mat = make_toon_mat("Mat_SleeperWood", "#8C5A34", "#543218")

    length = y_max - y_min
    ymid = (y_min + y_max) * 0.5
    for sx in (-RAIL_HALF, RAIL_HALF):
        # Clean I-beam rail sitting on sleepers (Z = 0.14 to 0.42)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, ymid, (SLEEPER_TOP + RAIL_TOP) * 0.5))
        rail = bpy.context.active_object
        rail.scale = (0.14, length, RAIL_TOP - SLEEPER_TOP)
        rail.data.materials.append(steel_mat)
        add_outline(rail, 0.015)
        rail.parent = root

    if with_sleepers:
        y = y_min
        while y <= y_max:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, y, SLEEPER_TOP * 0.5))
            sl = bpy.context.active_object
            sl.scale = (3.4, 0.34, SLEEPER_TOP)
            sl.data.materials.append(wood_mat)
            add_outline(sl, 0.012)
            sl.parent = root
            y += 1.05
    return root


def build_curved_track(radius=14.0, ang_start=-0.35, ang_end=0.85, segs=36, highlight_rails=False):
    """Curved 3D track curving smoothly to the LEFT (center at X = -radius, Y = 0)."""
    root = bpy.data.objects.new("CurvedTrackRoot", None)
    bpy.context.collection.objects.link(root)
    steel_mat = make_toon_mat("Mat_RailSteel", "#C8D5E0", "#708294", "#FFFFFF")
    blue_mat = make_toon_mat("Mat_OuterRailBlue", "#39AFF7", "#1B74B8", "#9CE2FF")
    yel_mat = make_toon_mat("Mat_InnerRailYel", "#F8C927", "#C48A0E", "#FFF2A6")
    wood_mat = make_toon_mat("Mat_SleeperWood", "#8C5A34", "#543218")

    # Outer rail = radius + RAIL_HALF (right side of track), Inner rail = radius - RAIL_HALF (left side)
    for idx, dr in enumerate((-RAIL_HALF, RAIL_HALF)):
        r_rail = radius + dr
        mat = (yel_mat if idx == 0 else blue_mat) if highlight_rails else steel_mat
        bm = bmesh.new()
        hw = 0.075
        z0, z1 = SLEEPER_TOP, RAIL_TOP
        prev_ring = None
        for k in range(segs + 1):
            a = ang_start + (ang_end - ang_start) * (k / segs)
            ca, sa = math.cos(a), math.sin(a)
            # Track center at X = -radius + r*cos(a), Y = r*sin(a)
            pts = [
                (-radius + (r_rail - hw) * ca, (r_rail - hw) * sa, z0),
                (-radius + (r_rail + hw) * ca, (r_rail + hw) * sa, z0),
                (-radius + (r_rail + hw) * ca, (r_rail + hw) * sa, z1),
                (-radius + (r_rail - hw) * ca, (r_rail - hw) * sa, z1),
            ]
            ring = [bm.verts.new(p) for p in pts]
            if prev_ring:
                for i in range(4):
                    ni = (i + 1) % 4
                    bm.faces.new((prev_ring[i], prev_ring[ni], ring[ni], ring[i]))
            prev_ring = ring
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        m = bpy.data.meshes.new(f"CurvedRail_{idx}")
        bm.to_mesh(m); bm.free()
        ro = bpy.data.objects.new(f"CurvedRail_{idx}", m)
        bpy.context.collection.objects.link(ro)
        ro.data.materials.append(mat)
        add_outline(ro, 0.015)
        ro.parent = root

    # Wooden sleepers along curve
    for k in range(0, segs + 1, 2):
        a = ang_start + (ang_end - ang_start) * (k / segs)
        cx = -radius + radius * math.cos(a)
        cy = radius * math.sin(a)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(cx, cy, SLEEPER_TOP * 0.5))
        sl = bpy.context.active_object
        sl.scale = (3.4, 0.34, SLEEPER_TOP)
        sl.rotation_euler.z = a
        sl.data.materials.append(wood_mat)
        add_outline(sl, 0.012)
        sl.parent = root
    return root


def build_conical_wheelset(color_coded=False, highlight_flange=False, flat_cylinder=False):
    """
    Exact zero-clipping 3D wheelset centered at local (0,0,0), axle along X.
    When placed at Z = WHEEL_Z_CENTER, both treads rest EXACTLY tangent on RAIL_TOP!
    """
    root = bpy.data.objects.new("WheelsetRoot", None)
    bpy.context.collection.objects.link(root)

    steel_mat = make_toon_mat("Mat_WheelSteel", "#B8C6D4", "#637384", "#F2F8FC")
    axle_mat = make_toon_mat("Mat_AxleOrange", "#F25C2A", "#B5350E", "#FF9A75") if color_coded else make_toon_mat("Mat_AxleDark", "#46505C", "#252B33")
    flange_mat = make_toon_mat("Mat_FlangeOrange", "#F25C2A", "#B5350E", "#FF9A75") if highlight_flange else steel_mat
    blue_cone = make_toon_mat("Mat_ConeBlue", "#39AFF7", "#1B74B8", "#9CE2FF")
    yel_cone = make_toon_mat("Mat_ConeYel", "#F8C927", "#C48A0E", "#FFF2A6")

    # Solid steel axle rod
    axle = make_lathe_x("SolidAxle", [(0.15, -TREAD_X_IN), (0.15, TREAD_X_IN)], segs=24, mat=axle_mat, outline=0.014)
    axle.parent = root

    for side in (-1, 1):
        s_tag = "L" if side < 0 else "R"
        # Build profile from smaller X to larger X explicitly so normals ALWAYS point outward!
        if side == 1:
            fl_pts = [(0.15, TREAD_X_IN - 0.08), (R_FLANGE, TREAD_X_IN - 0.08), (R_FLANGE, TREAD_X_IN), (R_TREAD_IN, TREAD_X_IN)]
            r_mid = (R_TREAD_IN + R_TREAD_OUT) * 0.5
            x_mid = (TREAD_X_IN + TREAD_X_OUT) * 0.5
            p_in = [(R_TREAD_IN, TREAD_X_IN), (r_mid, x_mid)]
            p_out = [(r_mid, x_mid), (R_TREAD_OUT, TREAD_X_OUT), (0.15, TREAD_X_OUT)]
            tr_pts = [(R_TREAD_IN, TREAD_X_IN), (R_TREAD_OUT, TREAD_X_OUT), (0.15, TREAD_X_OUT)]
            flat_pts = [(0.15, TREAD_X_IN), (R_CONTACT_CENTER, TREAD_X_IN), (R_CONTACT_CENTER, TREAD_X_OUT), (0.15, TREAD_X_OUT)]
        else:
            fl_pts = [(R_TREAD_IN, -TREAD_X_IN), (R_FLANGE, -TREAD_X_IN), (R_FLANGE, -(TREAD_X_IN - 0.08)), (0.15, -(TREAD_X_IN - 0.08))]
            r_mid = (R_TREAD_IN + R_TREAD_OUT) * 0.5
            x_mid = (TREAD_X_IN + TREAD_X_OUT) * 0.5
            p_in = [(r_mid, -x_mid), (R_TREAD_IN, -TREAD_X_IN)]
            p_out = [(0.15, -TREAD_X_OUT), (R_TREAD_OUT, -TREAD_X_OUT), (r_mid, -x_mid)]
            tr_pts = [(0.15, -TREAD_X_OUT), (R_TREAD_OUT, -TREAD_X_OUT), (R_TREAD_IN, -TREAD_X_IN)]
            flat_pts = [(0.15, -TREAD_X_OUT), (R_CONTACT_CENTER, -TREAD_X_OUT), (R_CONTACT_CENTER, -TREAD_X_IN), (0.15, -TREAD_X_IN)]

        if flat_cylinder:
            w = make_lathe_x(f"FlatWheel_{s_tag}", flat_pts, segs=32, mat=steel_mat, outline=0.018)
            w.parent = root
        else:
            fl = make_lathe_x(f"Flange_{s_tag}", fl_pts, segs=32, mat=flange_mat, outline=0.016)
            fl.parent = root

            if color_coded:
                w_in = make_lathe_x(f"ConeInner_{s_tag}", p_in, segs=32, mat=blue_cone, outline=0.016)
                w_out = make_lathe_x(f"ConeOuter_{s_tag}", p_out, segs=32, mat=yel_cone, outline=0.016)
                w_in.parent = root; w_out.parent = root
            else:
                w = make_lathe_x(f"ConeTread_{s_tag}", tr_pts, segs=32, mat=steel_mat, outline=0.018)
                w.parent = root

        # Subtle spoke marker bolt on outer wheel face so rotation is unmistakably visible!
        bpy.ops.mesh.primitive_cylinder_add(radius=0.09, depth=0.08, location=(side * (TREAD_X_OUT + 0.03), 0.36, 0), rotation=(0, math.pi / 2, 0))
        bolt = bpy.context.active_object
        bolt.data.materials.append(make_toon_mat("Mat_Bolt", "#2B323B", "#14181E"))
        bolt.parent = root

    return root


def build_bullet_train(n_frames):
    """Sleek cel-shaded 3D high-speed bullet train with spinning wheelsets sitting 100% flush on rails."""
    root = bpy.data.objects.new("BulletTrainRoot", None)
    bpy.context.collection.objects.link(root)

    body_mat = make_toon_mat("Mat_TrainWhite", "#F4F7FA", "#BFD0DE", "#FFFFFF")
    red_mat = make_toon_mat("Mat_TrainRed", "#EF473A", "#B22218", "#FF8A80")
    win_mat = make_toon_mat("Mat_TrainWin", "#24374A", "#121E29", "#5C85AD")
    dark_mat = make_toon_mat("Mat_BogieDark", "#343C47", "#1A1F26")
    head_mat = make_emissive_mat("Mat_Headlight", "#FFF5B8", strength=2.0)

    # 2 spinning bogie wheelsets at y = +2.2 and y = -2.2, exact Z = WHEEL_Z_CENTER!
    for idx, wy in enumerate((-2.2, 2.2)):
        ws = build_conical_wheelset(color_coded=False)
        ws.location = (0, wy, WHEEL_Z_CENTER)
        ws.parent = root
        ws.rotation_euler = (0, 0, 0)
        ws.keyframe_insert("rotation_euler", frame=1)
        ws.rotation_euler = (-math.tau * 5.0, 0, 0)
        ws.keyframe_insert("rotation_euler", frame=n_frames)

    # Lower bogie skirt chassis (sits cleanly above wheel hubs at Z = 1.85)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.2, 1.85))
    ch = bpy.context.active_object
    ch.scale = (2.65, 7.2, 0.55)
    ch.data.materials.append(dark_mat)
    add_outline(ch, 0.020)
    ch.parent = root

    # Main passenger cabin body (Z = 2.12 to 4.15)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.4, 3.12))
    cab = bpy.context.active_object
    cab.scale = (2.85, 6.4, 2.05)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.bevel(offset=0.22, segments=3)
    bpy.ops.object.mode_set(mode="OBJECT")
    shade_smooth(cab)
    cab.data.materials.append(body_mat)
    add_outline(cab, 0.024)
    cab.parent = root

    # Aerodynamic slanted red nose cone (extending forward along +Y from y=2.6 to 5.4)
    bm = bmesh.new()
    v_back = [bm.verts.new((-1.38, 2.6, 2.15)), bm.verts.new((1.38, 2.6, 2.15)), bm.verts.new((1.22, 2.6, 4.10)), bm.verts.new((-1.22, 2.6, 4.10))]
    v_front = [bm.verts.new((-0.85, 5.2, 2.18)), bm.verts.new((0.85, 5.2, 2.18)), bm.verts.new((0.65, 4.8, 2.95)), bm.verts.new((-0.65, 4.8, 2.95))]
    bm.faces.new(list(reversed(v_back)))
    bm.faces.new(v_front)
    for i in range(4):
        ni = (i + 1) % 4
        bm.faces.new((v_back[i], v_back[ni], v_front[ni], v_front[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    nm = bpy.data.meshes.new("TrainNose")
    bm.to_mesh(nm); bm.free()
    nose = bpy.data.objects.new("TrainNose", nm)
    bpy.context.collection.objects.link(nose)
    nose.data.materials.append(red_mat)
    add_outline(nose, 0.024)
    nose.parent = root

    # Side red racing stripe + dark window band
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.4, 2.48))
    st = bpy.context.active_object; st.scale = (2.92, 6.2, 0.34); st.data.materials.append(red_mat); st.parent = root

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.3, 3.35))
    win = bpy.context.active_object; win.scale = (2.92, 5.8, 0.68); win.data.materials.append(win_mat); win.parent = root

    # Glowing twin headlights on nose!
    for hx in (-0.48, 0.48):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.14, location=(hx, 5.05, 2.48))
        hl = bpy.context.active_object; hl.data.materials.append(head_mat); hl.parent = root

    return root


def build_outdoor_hills():
    grass_mat = make_toon_mat("Mat_Grass", "#6EC443", "#4A962A", "#95DE64")
    trunk_mat = make_toon_mat("Mat_Trunk", "#8B5A2B", "#5C3818")
    leaf_mat = make_toon_mat("Mat_Leaves", "#4EA832", "#2F751C", "#78CC58")
    cloud_mat = make_toon_mat("Mat_Cloud", "#FFFFFF", "#D4E8F5")

    bpy.ops.mesh.primitive_grid_add(x_subdivisions=36, y_subdivisions=36, size=80, location=(0, 8, -0.02))
    ground = bpy.context.active_object
    for v in ground.data.vertices:
        # Keep flat corridor along track (|x| < 5.0) so hills NEVER clip tracks!
        d_track = max(0.0, abs(v.co.x) - 5.0)
        hill = 2.8 * math.sin(v.co.x * 0.14) * math.cos(v.co.y * 0.12) + d_track * 0.18
        v.co.z += hill * min(1.0, d_track / 6.0)
    shade_smooth(ground)
    ground.data.materials.append(grass_mat)

    for tx, ty, tz, sc in [(-8.5, 6, 0.2, 1.3), (-11.0, 14, 0.5, 1.5), (9.0, 8, 0.2, 1.4), (12.5, 18, 0.8, 1.2), (-7.5, 22, 0.6, 1.1)]:
        bpy.ops.mesh.primitive_cylinder_add(radius=0.25 * sc, depth=1.8 * sc, location=(tx, ty, tz + 0.9 * sc))
        tr = bpy.context.active_object; tr.data.materials.append(trunk_mat); add_outline(tr, 0.025)
        for ox, oy, oz, rad in [(0, 0, 2.2, 1.1), (-0.7, 0.2, 1.9, 0.78), (0.7, -0.1, 1.95, 0.80)]:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=rad * sc, location=(tx + ox * sc, ty + oy * sc, tz + oz * sc))
            lf = bpy.context.active_object; shade_smooth(lf); lf.data.materials.append(leaf_mat); add_outline(lf, 0.028)

    for cx, cy, cz, cs in [(-8.0, 26, 9.5, 1.4), (7.5, 30, 11.5, 1.6)]:
        for ox, oz, r in [(-1.1, 0, 0.85), (0, 0.35, 1.15), (1.15, 0.05, 0.88)]:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=r * cs, location=(cx + ox * cs, cy, cz + oz * cs))
            cl = bpy.context.active_object; shade_smooth(cl); cl.data.materials.append(cloud_mat); add_outline(cl, 0.028)


def add_metaball_smoke(origin, n_frames, count=16, r_range=(0.28, 0.58), spread_xy=1.6, rise_z=1.5, base_hex="#E8EFF5", shadow_hex="#9AA8B5"):
    mat = make_smoke_toon_mat(f"Mat_MB_{base_hex}", base_hex, shadow_hex)
    rng = random.Random(55)
    fam = f"SmokeMB{abs(hash((origin, base_hex))) % 9999}"
    for i in range(count):
        ang = (i / count) * math.tau + rng.uniform(-0.3, 0.3)
        ph = rng.uniform(0, 0.9)
        rb = rng.uniform(*r_range)
        dist = rng.uniform(spread_xy * 0.3, spread_xy)
        mb = bpy.data.metaballs.new(f"{fam}_{i:02d}")
        mb.resolution = 0.22; mb.render_resolution = 0.18; mb.threshold = 0.62
        el = mb.elements.new(type="BALL"); el.radius = rb
        mobj = bpy.data.objects.new(fam if i == 0 else f"{fam}.{i:03d}", mb)
        bpy.context.collection.objects.link(mobj)
        if i == 0:
            mobj.data.materials.append(mat)
        for f in range(1, n_frames + 1, 2):
            p = (((f - 1) / max(1, n_frames - 1)) * 2.1 + ph) % 1.0
            px = origin[0] + math.cos(ang + p * 0.5) * dist * p
            py = origin[1] + math.sin(ang + p * 0.5) * dist * p
            pz = origin[2] + rise_z * p
            s = (math.sin(p * math.pi) ** 0.45) * (0.4 + 0.9 * p)
            mobj.location = (px, py, pz)
            mobj.scale = (s * 1.2, s * 1.05, s * 0.85)
            mobj.keyframe_insert("location", frame=f); mobj.keyframe_insert("scale", frame=f)


def add_sparks(origin, n_frames, count=26):
    """Bright glowing 3D cel-shaded sparks flying off the grinding rail flange!"""
    sp_mat = make_emissive_mat("Mat_Spark", "#FFE14D", strength=2.4)
    rng = random.Random(88)
    for i in range(count):
        ph = rng.uniform(0, 1.0)
        vx = rng.uniform(0.6, 2.2)
        vy = rng.uniform(-2.6, -0.6)
        vz = rng.uniform(0.5, 2.2)
        bpy.ops.mesh.primitive_cube_add(size=0.07, location=origin)
        sp = bpy.context.active_object
        sp.data.materials.append(sp_mat)
        for f in range(1, n_frames + 1, 2):
            p = (((f - 1) / max(1, n_frames - 1)) * 3.4 + ph) % 1.0
            sp.location = (origin[0] + vx * p, origin[1] + vy * p, origin[2] + vz * p - 1.6 * p * p)
            s = max(0.01, (1.0 - p))
            sp.scale = (s * 0.6, s * 2.8, s * 0.6)
            sp.keyframe_insert("location", frame=f); sp.keyframe_insert("scale", frame=f)


# =========================================================================
# 10 ZERO-CLIPPING 3D SCENES FOR "WHY TRAIN WHEELS NEVER FALL OFF"
# =========================================================================
def setup_scene(scene_idx, n_frames):
    scene = clear_scene()
    scene.frame_start = 1
    scene.frame_end = n_frames
    sid = TIMELINE["scenes"][scene_idx]["id"]

    if sid == "hook_train":
        set_world_gradient(scene, "#8FD5FA", "#1F82D6")
        add_sun(rot_deg=(46, 14, 34), energy=3.3)
        build_outdoor_hills()
        build_straight_track(y_min=-10.0, y_max=34.0)
        train = build_bullet_train(n_frames)
        train.location = (0, -2.0, 0)
        train.keyframe_insert("location", frame=1)
        train.location = (0, 14.0, 0)
        train.keyframe_insert("location", frame=n_frames)
        # Wide dynamic 3/4 dolly-alongside shot showing the full sleek train on tracks!
        add_tracked_camera((11.5, 9.5, 4.4), (10.5, 22.5, 3.8), (0, 0.5, 2.2), (0, 15.5, 2.2), n_frames, lens=36)

    elif sid == "stable_wheels":
        set_world_gradient(scene, "#8FD5FA", "#1F82D6")
        add_sun(rot_deg=(44, 18, 30), energy=3.3)
        build_outdoor_hills()
        build_straight_track(y_min=-6.0, y_max=22.0)
        ws = build_conical_wheelset(color_coded=False)
        ws.location = (0, 0.0, WHEEL_Z_CENTER)
        ws.rotation_euler = (0, 0, 0)
        ws.keyframe_insert("location", frame=1); ws.keyframe_insert("rotation_euler", frame=1)
        ws.location = (0, 9.0, WHEEL_Z_CENTER)
        ws.rotation_euler = (-9.0 / R_CONTACT_CENTER, 0, 0)
        ws.keyframe_insert("location", frame=n_frames); ws.keyframe_insert("rotation_euler", frame=n_frames)
        # Clean 3/4 tracking shot showing full spinning wheelset on rails!
        add_tracked_camera((5.8, -4.6, 2.4), (5.4, 4.4, 2.2), (0.0, 0.2, 1.1), (0.0, 9.2, 1.1), n_frames, lens=44)

    elif sid == "flange_myth":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 12, 32), energy=3.2)
        build_straight_track(y_min=-4.0, y_max=4.0, with_sleepers=True)
        ws = build_conical_wheelset(color_coded=False, highlight_flange=True)
        ws.location = (0, 0, WHEEL_Z_CENTER)
        ws.rotation_euler = (0, 0, 0); ws.keyframe_insert("rotation_euler", frame=1)
        ws.rotation_euler = (-math.tau * 1.2, 0, 0); ws.keyframe_insert("rotation_euler", frame=n_frames)
        add_tracked_camera((0.4, -6.2, 1.6), (0.9, -4.4, 1.15), (0.5, 0, 1.05), (1.05, 0, 0.85), n_frames, lens=50)

    elif sid == "flange_grind":
        set_world_gradient(scene, "#357B96", "#0A4C63")
        add_sun(rot_deg=(44, 15, 32), energy=3.3)
        build_straight_track(y_min=-6.0, y_max=8.0, with_sleepers=True)
        ws = build_conical_wheelset(color_coded=False, highlight_flange=True)
        dx = 0.14
        r_r = tread_radius_at(RAIL_HALF - dx)
        r_l = tread_radius_at(RAIL_HALF + dx)
        ws.location = (dx, 0, RAIL_TOP + (r_r + r_l) * 0.5)
        ws.rotation_euler = (0, -math.atan2(r_r - r_l, 2.4), 0)
        ws.keyframe_insert("rotation_euler", frame=1)
        ws.rotation_euler = (-math.tau * 4.5, -math.atan2(r_r - r_l, 2.4), 0)
        ws.keyframe_insert("rotation_euler", frame=n_frames)
        add_sparks((RAIL_HALF - 0.08, -0.15, RAIL_TOP + 0.06), n_frames, count=28)
        add_metaball_smoke((RAIL_HALF - 0.05, -0.2, RAIL_TOP + 0.25), n_frames, count=14, r_range=(0.20, 0.42), spread_xy=1.2, rise_z=1.4)
        add_tracked_camera((2.6, -4.6, 1.5), (2.2, -4.0, 1.25), (1.05, 0, 0.75), (1.05, 0, 0.75), n_frames, lens=50, shake_amp=0.07)

    elif sid == "flat_fail":
        set_world_gradient(scene, "#286485", "#1C4966")
        add_sun(rot_deg=(46, -12, 34), energy=3.3)
        bpy.ops.mesh.primitive_plane_add(size=36, location=(0, 4, 0.0))
        bpy.context.active_object.data.materials.append(make_cutting_mat_material())
        build_curved_track(radius=12.0, ang_start=-0.25, ang_end=0.75, segs=32)

        ws = build_conical_wheelset(flat_cylinder=True)
        for f in range(1, n_frames + 1):
            u = (f - 1) / max(1, n_frames - 1)
            y = -1.2 + u * 6.8
            drop = 0.0 if u < 0.52 else ((u - 0.52) / 0.48) ** 2 * (RAIL_TOP - SLEEPER_TOP)
            tilt = 0.0 if u < 0.52 else ((u - 0.52) / 0.48) * 0.28
            ws.location = (0.0 + max(0, u - 0.4) * 0.8, y, WHEEL_Z_CENTER - drop)
            ws.rotation_euler = (-y / R_CONTACT_CENTER, tilt, 0)
            ws.keyframe_insert("location", frame=f); ws.keyframe_insert("rotation_euler", frame=f)

        add_tracked_camera((4.8, -5.5, 4.4), (5.2, 0.5, 3.8), (0.0, 0.5, 1.0), (0.4, 4.2, 0.9), n_frames, lens=40)

    elif sid == "cone_reveal":
        set_world_gradient(scene, "#286485", "#1C4966")
        add_sun(rot_deg=(44, -16, 36), energy=3.4)
        bpy.ops.mesh.primitive_plane_add(size=24, location=(0, 0, 0.0))
        bpy.context.active_object.data.materials.append(make_cutting_mat_material())
        ws = build_conical_wheelset(color_coded=True)
        ws.location = (0, 0, 1.45)
        ws.rotation_euler = (0, 0, math.radians(-22))
        ws.keyframe_insert("rotation_euler", frame=1)
        ws.rotation_euler = (0, 0, math.radians(24))
        ws.keyframe_insert("rotation_euler", frame=n_frames)
        # Wider 3/4 view so BOTH full blue/yellow conical wheels fit cleanly in 9:16!
        add_tracked_camera((1.2, -9.2, 4.2), (0.0, -8.4, 3.6), (0, 0, 1.35), (0, 0, 1.35), n_frames, lens=42)

    elif sid == "axle_locked":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 14, 32), energy=3.2)
        build_straight_track(y_min=-4.0, y_max=4.0, with_sleepers=True)
        ws = build_conical_wheelset(color_coded=True)
        ws.location = (0, 0, WHEEL_Z_CENTER)
        ws.rotation_euler = (0, 0, 0); ws.keyframe_insert("rotation_euler", frame=1)
        ws.rotation_euler = (-math.tau * 2.5, 0, 0); ws.keyframe_insert("rotation_euler", frame=n_frames)
        add_tracked_camera((2.0, -9.4, 3.2), (-1.8, -9.2, 3.0), (0, 0, 1.15), (0, 0, 1.15), n_frames, lens=42)

    elif sid == "curve_magic":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 14, 32), energy=3.2)
        build_straight_track(y_min=-4.0, y_max=4.0, with_sleepers=True)
        ws = build_conical_wheelset(color_coded=True)
        for f in range(1, n_frames + 1):
            u = (f - 1) / max(1, n_frames - 1)
            ease = 0.5 - 0.5 * math.cos(min(1.0, u / 0.72) * math.pi)
            dx = 0.16 * ease
            r_r = tread_radius_at(RAIL_HALF - dx)
            r_l = tread_radius_at(RAIL_HALF + dx)
            z_c = RAIL_TOP + (r_r + r_l) * 0.5
            roll_y = -math.atan2(r_r - r_l, 2.4)
            ws.location = (dx, 0, z_c)
            ws.rotation_euler = (-u * math.tau * 2.0, roll_y, 0)
            ws.keyframe_insert("location", frame=f); ws.keyframe_insert("rotation_euler", frame=f)
        add_tracked_camera((0.0, -9.2, 2.2), (0.3, -8.4, 1.9), (0, 0, 1.15), (0.15, 0, 1.10), n_frames, lens=42)

    elif sid == "self_steer":
        set_world_gradient(scene, "#286485", "#1C4966")
        add_sun(rot_deg=(46, -12, 34), energy=3.3)
        bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 6, 0.0))
        bpy.context.active_object.data.materials.append(make_cutting_mat_material())
        rad = 13.0
        build_curved_track(radius=rad, ang_start=-0.25, ang_end=0.80, segs=36, highlight_rails=True)
        ws = build_conical_wheelset(color_coded=True)
        for f in range(1, n_frames + 1):
            u = (f - 1) / max(1, n_frames - 1)
            a = -0.10 + u * 0.68
            cx = -rad + rad * math.cos(a)
            cy = rad * math.sin(a)
            ws.location = (cx, cy, WHEEL_Z_CENTER)
            ws.rotation_euler = (-u * math.tau * 3.0, 0, a)
            ws.keyframe_insert("location", frame=f); ws.keyframe_insert("rotation_euler", frame=f)
        add_tracked_camera((4.6, -4.6, 5.8), (2.2, 4.2, 5.4), (-0.4, 1.0, 1.0), (-2.2, 7.2, 1.0), n_frames, lens=40)

    elif sid == "outro_hero":
        set_world_gradient(scene, "#3D2109", "#B8803B", radial=True)
        add_sun(rot_deg=(48, 22, 38), energy=3.5)
        fl_mat = make_toon_mat("Mat_AmberGround", "#7A4B1E", "#45260B")
        bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 8, -0.02))
        bpy.context.active_object.data.materials.append(fl_mat)
        build_straight_track(y_min=-10.0, y_max=28.0)
        train = build_bullet_train(n_frames)
        train.location = (0, -4.0, 0)
        train.keyframe_insert("location", frame=1)
        train.location = (0, 10.0, 0)
        train.keyframe_insert("location", frame=n_frames)
        add_metaball_smoke((0, -2.5, 0.65), n_frames, count=12, r_range=(0.35, 0.68), spread_xy=2.0, rise_z=1.0, base_hex="#FFE7C2", shadow_hex="#B87A40")
        add_tracked_camera((10.8, 6.5, 3.2), (9.8, 17.5, 3.4), (0, -1.0, 2.0), (0, 11.0, 2.2), n_frames, lens=36)

    return scene


def main():
    scenes = TIMELINE["scenes"]
    indices = list(range(len(scenes))) if SCENE_FILTER == "all" else [int(x) for x in SCENE_FILTER.split(",")]
    for idx in indices:
        sc_meta = scenes[idx]
        n_frames = max(2, int(round(sc_meta["duration"] * FPS)))
        scene = setup_scene(idx, n_frames)
        if MODE == "preview":
            scene.frame_set(max(1, int(round(n_frames * 0.55))))
            out_p = os.path.join(PREVIEW_DIR, f"{idx:02d}_{sc_meta['id']}.jpg")
            scene.render.filepath = out_p
            bpy.ops.render.render(write_still=True)
            print(f"[TRAIN PREVIEW] Scene {idx:02d} ({sc_meta['id']}) -> {out_p}", flush=True)
        else:
            sc_dir = os.path.join(FRAMES_DIR, f"{idx:02d}_{sc_meta['id']}")
            os.makedirs(sc_dir, exist_ok=True)
            scene.render.filepath = os.path.join(sc_dir, "frame_")
            bpy.ops.render.render(animation=True)
            print(f"[TRAIN FULL] Scene {idx:02d} ({sc_meta['id']}) -> {n_frames} frames", flush=True)


if __name__ == "__main__":
    main()
