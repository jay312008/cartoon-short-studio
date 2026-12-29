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
OUT_BASE = os.path.join(ROOT, "toilet_siphon_3d")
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
    scene.eevee.bloom_intensity = 0.08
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
# CEL-SHADED MATERIALS (BATHROOM TILES, CLEAR CUTAWAY, WATER, METABALL GAS)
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
    if alpha < 0.99:
        mat.blend_method = "BLEND"
        mat.shadow_method = "NONE"
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mx = nt.nodes.new("ShaderNodeMixShader")
        mx.inputs["Fac"].default_value = alpha
        nt.links.new(tr.outputs["BSDF"], mx.inputs[1])
        nt.links.new(em.outputs["Emission"], mx.inputs[2])
        nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])
    else:
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_clear_cutaway_mat():
    name = "Mat_ClearCutaway"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.blend_method = "BLEND"
    mat.shadow_method = "NONE"
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.42
    col_ramp = nt.nodes.new("ShaderNodeValToRGB")
    col_ramp.color_ramp.interpolation = "CONSTANT"
    col_ramp.color_ramp.elements[0].position = 0.0
    col_ramp.color_ramp.elements[0].color = hex_to_rgba("#D6F2FC")
    col_ramp.color_ramp.elements[1].position = 0.62
    col_ramp.color_ramp.elements[1].color = hex_to_rgba("#FFFFFF")
    alpha_ramp = nt.nodes.new("ShaderNodeValToRGB")
    alpha_ramp.color_ramp.interpolation = "CONSTANT"
    alpha_ramp.color_ramp.elements[0].position = 0.0
    alpha_ramp.color_ramp.elements[0].color = (0.14, 0.14, 0.14, 1.0)
    alpha_ramp.color_ramp.elements[1].position = 0.60
    alpha_ramp.color_ramp.elements[1].color = (0.62, 0.62, 0.62, 1.0)
    e2 = alpha_ramp.color_ramp.elements.new(0.84)
    e2.color = (0.90, 0.90, 0.90, 1.0)
    em = nt.nodes.new("ShaderNodeEmission")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lw.outputs["Facing"], col_ramp.inputs["Fac"])
    nt.links.new(lw.outputs["Facing"], alpha_ramp.inputs["Fac"])
    nt.links.new(col_ramp.outputs["Color"], em.inputs["Color"])
    nt.links.new(alpha_ramp.outputs["Color"], mx.inputs["Fac"])
    nt.links.new(tr.outputs["BSDF"], mx.inputs[1])
    nt.links.new(em.outputs["Emission"], mx.inputs[2])
    nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_tile_mat(name, base_hex, shadow_hex, grout_hex, spacing_x=1.0, spacing_y=1.0, axis_pair=("X", "Y")):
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

    def line(sock, sp, w=0.028):
        dv = nt.nodes.new("ShaderNodeMath"); dv.operation = "DIVIDE"; dv.inputs[1].default_value = sp
        nt.links.new(sock, dv.inputs[0])
        fr = nt.nodes.new("ShaderNodeMath"); fr.operation = "FRACT"; nt.links.new(dv.outputs["Value"], fr.inputs[0])
        lt = nt.nodes.new("ShaderNodeMath"); lt.operation = "LESS_THAN"; lt.inputs[1].default_value = w; nt.links.new(fr.outputs["Value"], lt.inputs[0])
        gt = nt.nodes.new("ShaderNodeMath"); gt.operation = "GREATER_THAN"; gt.inputs[1].default_value = 1.0 - w; nt.links.new(fr.outputs["Value"], gt.inputs[0])
        mx = nt.nodes.new("ShaderNodeMath"); mx.operation = "MAXIMUM"; nt.links.new(lt.outputs["Value"], mx.inputs[0]); nt.links.new(gt.outputs["Value"], mx.inputs[1])
        return mx.outputs["Value"]

    g1 = line(sep.outputs[axis_pair[0]], spacing_x)
    g2 = line(sep.outputs[axis_pair[1]], spacing_y)
    grid = nt.nodes.new("ShaderNodeMath"); grid.operation = "MAXIMUM"; nt.links.new(g1, grid.inputs[0]); nt.links.new(g2, grid.inputs[1])

    diff = nt.nodes.new("ShaderNodeBsdfDiffuse"); diff.inputs["Color"].default_value = (1, 1, 1, 1)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    sh = nt.nodes.new("ShaderNodeValToRGB"); sh.color_ramp.interpolation = "CONSTANT"
    sh.color_ramp.elements[0].position = 0.0; sh.color_ramp.elements[0].color = hex_to_rgba(shadow_hex)
    sh.color_ramp.elements[1].position = 0.36; sh.color_ramp.elements[1].color = hex_to_rgba(base_hex)
    nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"]); nt.links.new(s2r.outputs["Color"], sh.inputs["Fac"])

    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.inputs["B"].default_value = hex_to_rgba(grout_hex)
    gs = nt.nodes.new("ShaderNodeMath"); gs.operation = "MULTIPLY"; gs.inputs[1].default_value = 0.72
    nt.links.new(grid.outputs["Value"], gs.inputs[0]); nt.links.new(gs.outputs["Value"], mix.inputs["Factor"]); nt.links.new(sh.outputs["Color"], mix.inputs["A"])
    em = nt.nodes.new("ShaderNodeEmission"); nt.links.new(mix.outputs["Result"], em.inputs["Color"]); nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_smoke_toon_mat(name, base_hex, shadow_hex):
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


def add_sun(rot_deg=(46, 16, 32), energy=3.3):
    ld = bpy.data.lights.new("KeySun", type="SUN")
    ld.energy = energy; ld.angle = math.radians(1.0)
    lo = bpy.data.objects.new("KeySun", ld)
    bpy.context.collection.objects.link(lo)
    lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    return lo


def add_tracked_camera(loc_start, loc_end, target_start, target_end, n_frames, lens=44.0):
    target = bpy.data.objects.new("CamTarget", None)
    bpy.context.collection.objects.link(target)
    target.location = target_start; target.keyframe_insert("location", frame=1)
    target.location = target_end; target.keyframe_insert("location", frame=n_frames)
    cd = bpy.data.cameras.new("Cam"); cd.lens = lens; cd.clip_end = 300.0
    co = bpy.data.objects.new("Cam", cd)
    bpy.context.collection.objects.link(co)
    co.location = loc_start; co.keyframe_insert("location", frame=1)
    co.location = loc_end; co.keyframe_insert("location", frame=n_frames)
    con = co.constraints.new("TRACK_TO"); con.target = target; con.track_axis = "TRACK_NEGATIVE_Z"; con.up_axis = "UP_Y"
    bpy.context.scene.camera = co
    return co, target


def make_lathe(name, profile_rz, segs=32, mat=None, outline=0.016):
    bm = bmesh.new()
    rings = []
    for r, z in profile_rz:
        ring = [bm.verts.new((r * math.cos((s / segs) * math.tau), r * math.sin((s / segs) * math.tau), z)) for s in range(segs)]
        rings.append(ring)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
    if profile_rz[0][0] > 0.005:
        bm.faces.new(list(reversed(rings[0])))
    if profile_rz[-1][0] > 0.005:
        bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name); bm.to_mesh(mesh); bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    shade_smooth(obj)
    if mat:
        obj.data.materials.append(mat)
    if outline > 0:
        add_outline(obj, outline)
    return obj


# =========================================================================
# RICH 3D CEL-SHADED BATHROOM ENVIRONMENT (ZERO EMPTY VOID!)
# =========================================================================
def build_bathroom_environment(cutaway_floor_pit=False):
    root = bpy.data.objects.new("BathroomEnvRoot", None)
    bpy.context.collection.objects.link(root)

    floor_mat = make_tile_mat("Mat_BathFloor", "#EBF3F5", "#B8CDD4", "#84A3B0", 1.1, 1.1, ("X", "Y"))
    wall_tile = make_tile_mat("Mat_BathWallTile", "#BCE3EB", "#8BBBC7", "#FFFFFF", 0.9, 0.5, ("X", "Z"))
    upper_wall = make_toon_mat("Mat_BathUpperWall", "#F6F1E6", "#D9CEB8")
    trim_mat = make_toon_mat("Mat_TrimWhite", "#FFFFFF", "#CFDCE3")
    wood_mat = make_toon_mat("Mat_VanityWood", "#B57B4C", "#784C28", "#D9A06C")
    chrome_mat = make_toon_mat("Mat_Chrome", "#DCE6EE", "#8A9AA8", "#FFFFFF")
    towel_mat = make_toon_mat("Mat_TowelBlue", "#3B9AE1", "#20669E", "#7DC5F7")
    plant_mat = make_toon_mat("Mat_PlantGreen", "#4EA832", "#2D6E19", "#7ED660")
    pot_mat = make_toon_mat("Mat_TerracottaPot", "#D96B38", "#944019")
    mirror_mat = make_toon_mat("Mat_Mirror", "#C8EEFA", "#8EC4D9", "#FFFFFF")

    # Ceramic Tiled Floor (Z = 0.0)
    bpy.ops.mesh.primitive_plane_add(size=18.0, location=(0, 0, 0.0))
    fl = bpy.context.active_object; fl.name = "BathFloor"
    fl.data.materials.append(floor_mat); fl.parent = root

    # Back Wall (Y = +2.35): lower tiled wainscoting + chair rail + cream upper wall
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 2.45, 1.45))
    bw_low = bpy.context.active_object; bw_low.scale = (18.0, 0.2, 2.9); bw_low.data.materials.append(wall_tile); bw_low.parent = root
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 2.38, 2.92))
    rail = bpy.context.active_object; rail.scale = (18.0, 0.22, 0.14); rail.data.materials.append(trim_mat); add_outline(rail, 0.014); rail.parent = root
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 2.45, 5.8))
    bw_hi = bpy.context.active_object; bw_hi.scale = (18.0, 0.2, 5.6); bw_hi.data.materials.append(upper_wall); bw_hi.parent = root

    # Left Wall (X = -6.8, far enough to never block side cutaway cameras!)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-6.8, -1.0, 4.0))
    lw = bpy.context.active_object; lw.scale = (0.2, 16.0, 8.0); lw.data.materials.append(upper_wall); lw.parent = root

    # Toilet-Paper Roll Holder on Back-Left Wall (X = -1.95, Y = 2.15, Z = 1.65)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.22, depth=0.42, location=(-1.95, 2.12, 1.65), rotation=(0, math.pi / 2, 0))
    tp = bpy.context.active_object; tp.data.materials.append(trim_mat); add_outline(tp, 0.014); tp.parent = root
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.95, 2.28, 1.85))
    tp_br = bpy.context.active_object; tp_br.scale = (0.55, 0.12, 0.08); tp_br.data.materials.append(chrome_mat); add_outline(tp_br, 0.01); tp_br.parent = root

    # Chrome Towel Bar & Folded Blue Towel (X = -2.45, Y = 2.22, Z = 3.25)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.04, depth=1.35, location=(-2.45, 2.22, 3.35), rotation=(0, math.pi / 2, 0))
    tbar = bpy.context.active_object; tbar.data.materials.append(chrome_mat); add_outline(tbar, 0.01); tbar.parent = root
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-2.45, 2.18, 2.95))
    twl = bpy.context.active_object; twl.scale = (0.85, 0.18, 0.85); twl.data.materials.append(towel_mat); add_outline(twl, 0.016); twl.parent = root

    # Bathroom Vanity Cabinet + Counter + Mirror + Potted Plant on Right (X = +3.1, Y = 1.65)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.2, 1.55, 1.15))
    van = bpy.context.active_object; van.scale = (2.1, 1.4, 2.3); van.data.materials.append(wood_mat); add_outline(van, 0.018); van.parent = root
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.2, 1.55, 2.36))
    cnt = bpy.context.active_object; cnt.scale = (2.25, 1.52, 0.14); cnt.data.materials.append(trim_mat); add_outline(cnt, 0.016); cnt.parent = root
    # Framed Wall Mirror above Vanity
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.1, 2.28, 4.1))
    mfr = bpy.context.active_object; mfr.scale = (1.8, 0.10, 2.1); mfr.data.materials.append(wood_mat); add_outline(mfr, 0.016); mfr.parent = root
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.1, 2.22, 4.1))
    mgl = bpy.context.active_object; mgl.scale = (1.58, 0.04, 1.88); mgl.data.materials.append(mirror_mat); mgl.parent = root
    # Small Potted Plant on Counter
    pot = make_lathe("PlantPot", [(0.01, 0), (0.18, 0), (0.24, 0.38), (0.01, 0.38)], segs=18, mat=pot_mat, outline=0.012)
    pot.location = (2.55, 1.55, 2.43); pot.parent = root
    for ox, oy, oz, r in [(0, 0, 0.55, 0.24), (-0.16, 0.08, 0.48, 0.18), (0.16, -0.06, 0.50, 0.19)]:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=r, location=(2.55 + ox, 1.55 + oy, 2.43 + oz))
        lf = bpy.context.active_object; shade_smooth(lf); lf.data.materials.append(plant_mat); add_outline(lf, 0.014); lf.parent = root

    return root


# =========================================================================
# 3D TOILET + INTERNAL MECHANICS (TANK, FLAPPER, FLOAT BALL, S-TRAP PIPE)
# =========================================================================
def build_toilet_assembly(
    n_frames,
    tank_cutaway=False,
    bowl_cutaway=False,
    handle_press=False,
    flapper_open=False,
    tank_water_range=(0.82, 0.82),
    bowl_water_range=(0.35, 0.35),
    siphon_bevel_range=(0.0, 0.0),
    siphon_start_range=(0.0, 0.0),
    float_rise=False,
):
    root = bpy.data.objects.new("ToiletRoot", None)
    bpy.context.collection.objects.link(root)

    porcelain = make_toon_mat("Mat_Porcelain", "#F7FAFC", "#C4D4DE", "#FFFFFF")
    clear_cut = make_clear_cutaway_mat()
    chrome = make_toon_mat("Mat_Chrome", "#DCE6EE", "#8A9AA8", "#FFFFFF")
    red_flap = make_toon_mat("Mat_RedFlapper", "#EF473A", "#B22218", "#FF8A80")
    orange_flt = make_toon_mat("Mat_OrangeFloat", "#F57E20", "#B54E0A", "#FFB673")
    brass = make_toon_mat("Mat_Brass", "#E8BE4A", "#A67A1E", "#FFF2A6")
    water_mat = make_toon_mat("Mat_WaterBlue", "#3CB6FA", "#1C7BC2", "#A3E4FF", alpha=0.88)

    tank_mat = clear_cut if tank_cutaway else porcelain
    bowl_mat = clear_cut if bowl_cutaway else porcelain

    # --- 1. REAR TANK (Y = +1.15, Z = 2.05 .. 4.05) ---
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 1.15, 3.05))
    tank = bpy.context.active_object; tank.name = "ToiletTank"
    tank.scale = (1.75, 0.88, 2.0)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.bevel(offset=0.08, segments=2); bpy.ops.object.mode_set(mode="OBJECT")
    shade_smooth(tank)
    tank.data.materials.append(tank_mat)
    add_outline(tank, 0.020)
    tank.parent = root

    # Tank Lid (always crisp porcelain)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 1.15, 4.10))
    lid = bpy.context.active_object; lid.scale = (1.88, 0.98, 0.14)
    lid.data.materials.append(porcelain); add_outline(lid, 0.018); lid.parent = root

    # Chrome Flush Handle on Left-Front of Tank (X = -0.92, Y = 0.72, Z = 3.72)
    h_pivot = bpy.data.objects.new("HandlePivot", None)
    bpy.context.collection.objects.link(h_pivot)
    h_pivot.location = (-0.88, 0.74, 3.72); h_pivot.parent = root
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.22, -0.06, 0.0))
    hbar = bpy.context.active_object; hbar.scale = (0.48, 0.09, 0.09)
    hbar.data.materials.append(chrome); add_outline(hbar, 0.012); hbar.parent = h_pivot
    if handle_press:
        h_pivot.rotation_euler = (0, 0, 0); h_pivot.keyframe_insert("rotation_euler", frame=1)
        h_pivot.rotation_euler = (0, math.radians(-38), 0); h_pivot.keyframe_insert("rotation_euler", frame=max(2, int(n_frames * 0.45)))
        h_pivot.rotation_euler = (0, 0, 0); h_pivot.keyframe_insert("rotation_euler", frame=n_frames)

    # Internal Tank Mechanics (visible when tank_cutaway=True)
    if tank_cutaway:
        # Rippling Tank Water Box (strictly inside 1.75 x 0.88 tank walls!)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 1.15, 2.15))
        tw = bpy.context.active_object; tw.name = "TankWater"
        tw.data.materials.append(water_mat)
        tw.parent = root
        h0, h1 = tank_water_range
        for f in range(1, n_frames + 1):
            u = (f - 1) / max(1, n_frames - 1)
            h_cur = 1.52 * (h0 + (h1 - h0) * u)
            tw.scale = (1.28, 0.56, max(0.06, h_cur))
            tw.location = (0, 1.15, 2.12 + max(0.06, h_cur) * 0.5)
            tw.keyframe_insert("scale", frame=f); tw.keyframe_insert("location", frame=f)

        # Red Hinged Rubber Flapper at Tank Bottom (Z = 2.14)
        fpiv = bpy.data.objects.new("FlapperPivot", None)
        bpy.context.collection.objects.link(fpiv)
        fpiv.location = (0.0, 1.32, 2.16); fpiv.parent = root
        flp = make_lathe("RedFlapper", [(0.01, 0), (0.30, 0), (0.26, 0.14), (0.01, 0.14)], segs=22, mat=red_flap, outline=0.014)
        flp.location = (0.0, -0.20, 0.0); flp.parent = fpiv
        if flapper_open:
            fpiv.rotation_euler = (0, 0, 0); fpiv.keyframe_insert("rotation_euler", frame=1)
            fpiv.rotation_euler = (math.radians(-62), 0, 0); fpiv.keyframe_insert("rotation_euler", frame=max(2, int(n_frames * 0.30)))
            fpiv.rotation_euler = (math.radians(-62), 0, 0); fpiv.keyframe_insert("rotation_euler", frame=n_frames)

        # Vertical Brass Fill Valve Tube (left inside tank) + Orange Float Ball on Brass Arm!
        ftube = make_lathe("FillTube", [(0.01, 2.10), (0.08, 2.10), (0.08, 3.65), (0.01, 3.65)], segs=16, mat=brass, outline=0.010)
        ftube.location = (-0.56, 1.15, 0.0); ftube.parent = root

        arm_piv = bpy.data.objects.new("FloatArmPivot", None)
        bpy.context.collection.objects.link(arm_piv)
        arm_piv.location = (-0.52, 1.15, 3.55); arm_piv.parent = root
        bpy.ops.mesh.primitive_cylinder_add(radius=0.03, depth=0.95, location=(0.45, 0, 0), rotation=(0, math.pi / 2, 0))
        arm = bpy.context.active_object; arm.data.materials.append(brass); add_outline(arm, 0.008); arm.parent = arm_piv
        bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=0.22, location=(0.92, 0, 0))
        fball = bpy.context.active_object; shade_smooth(fball); fball.data.materials.append(orange_flt); add_outline(fball, 0.014); fball.parent = arm_piv

        if float_rise:
            arm_piv.rotation_euler = (0, math.radians(38), 0); arm_piv.keyframe_insert("rotation_euler", frame=1)
            arm_piv.rotation_euler = (0, math.radians(-4), 0); arm_piv.keyframe_insert("rotation_euler", frame=max(2, int(n_frames * 0.85)))
        else:
            ang = math.radians(30) if tank_water_range[0] < 0.4 else math.radians(-4)
            arm_piv.rotation_euler = (0, ang, 0)

    # --- 2. FRONT BOWL & PEDESTAL (Y = -0.35, Z = 0.0 .. 1.92) ---
    bowl_prof = [
        (0.01, 0.0), (0.68, 0.0), (0.62, 0.25), (0.50, 0.72),
        (0.68, 1.15), (0.94, 1.62), (0.98, 1.88), (0.84, 1.88),
        (0.76, 1.35), (0.44, 0.95), (0.01, 0.95),
    ]
    bowl = make_lathe("ToiletBowl", bowl_prof, segs=32, mat=bowl_mat, outline=0.020)
    bowl.location = (0, -0.32, 0.0); bowl.parent = root

    # Connector bridge from tank to bowl (Y = 0.35..1.15, Z = 1.65..2.05)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.65, 1.82))
    bridge = bpy.context.active_object; bridge.scale = (1.1, 0.95, 0.36)
    bridge.data.materials.append(bowl_mat); add_outline(bridge, 0.016); bridge.parent = root

    # Bowl Rippling Water Disc (Z animates smoothly with bowl_water_range!)
    bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=0.68, depth=0.14, location=(0, -0.32, 1.15))
    bw = bpy.context.active_object; bw.name = "BowlWater"
    shade_smooth(bw); bw.data.materials.append(water_mat); bw.parent = root
    tex = bpy.data.textures.new("BowlWaveTex", type="CLOUDS"); tex.noise_scale = 0.55
    drv = bpy.data.objects.new("BowlWaveDrv", None); bpy.context.collection.objects.link(drv)
    drv.location = (0, 0, 0); drv.keyframe_insert("location", frame=1)
    drv.location = (4.0, 3.0, 2.0); drv.keyframe_insert("location", frame=n_frames)
    disp = bw.modifiers.new("WaveJiggle", "DISPLACE"); disp.texture = tex; disp.texture_coords = "OBJECT"; disp.texture_coords_object = drv; disp.direction = "Z"; disp.strength = 0.06
    b0, b1 = bowl_water_range
    for f in range(1, n_frames + 1):
        u = (f - 1) / max(1, n_frames - 1)
        lvl = b0 + (b1 - b0) * u
        bw.location = (0, -0.32, 0.98 + lvl * 0.72)
        s = 0.62 + lvl * 0.42
        bw.scale = (s, s, 1.0)
        bw.keyframe_insert("location", frame=f); bw.keyframe_insert("scale", frame=f)

    # --- 3. HIDDEN S-TRAP PIPE (CLEAR GLASS TUBE + ANIMATED FLOWING BLUE WATER CURVE!) ---
    if bowl_cutaway:
        # Exact S-curve centerline: Bowl bottom (0, -0.32, 0.98) -> Lower U-bend (0, -0.05, 0.42)
        # -> Upper Crest (0, +0.62, 1.48) -> Floor Drain Plunge (0, +1.02, -0.10)
        s_pts = [
            (0.0, -0.32, 0.98),
            (0.0, -0.12, 0.42),
            (0.0, 0.25, 0.62),
            (0.0, 0.62, 1.48),
            (0.0, 0.98, 1.15),
            (0.0, 1.02, -0.10),
        ]
        # Outer transparent S-trap glass pipe
        pcurve = bpy.data.curves.new("STrapGlass", type="CURVE")
        pcurve.dimensions = "3D"; pcurve.bevel_depth = 0.24; pcurve.resolution_u = 16
        sp = pcurve.splines.new("BEZIER"); sp.bezier_points.add(len(s_pts) - 1)
        for i, pt in enumerate(s_pts):
            bp = sp.bezier_points[i]; bp.co = pt; bp.handle_left_type = "AUTO"; bp.handle_right_type = "AUTO"
        pipe_obj = bpy.data.objects.new("STrapGlassPipe", pcurve)
        bpy.context.collection.objects.link(pipe_obj)
        pipe_obj.data.materials.append(clear_cut); pipe_obj.parent = root

        # Inner animated sky-blue flowing water stream (uses bevel_factor_start/end for ZERO-CLIPPING flow!)
        wcurve = bpy.data.curves.new("STrapWater", type="CURVE")
        wcurve.dimensions = "3D"; wcurve.bevel_depth = 0.19; wcurve.resolution_u = 16
        wcurve.use_fill_caps = True
        wsp = wcurve.splines.new("BEZIER"); wsp.bezier_points.add(len(s_pts) - 1)
        for i, pt in enumerate(s_pts):
            bp = wsp.bezier_points[i]; bp.co = pt; bp.handle_left_type = "AUTO"; bp.handle_right_type = "AUTO"
        wpipe = bpy.data.objects.new("STrapWaterFlow", wcurve)
        bpy.context.collection.objects.link(wpipe)
        wpipe.data.materials.append(water_mat); wpipe.parent = root

        st0, st1 = siphon_start_range
        en0, en1 = siphon_bevel_range
        wcurve.bevel_factor_start = st0; wcurve.bevel_factor_end = en0
        wcurve.keyframe_insert("bevel_factor_start", frame=1); wcurve.keyframe_insert("bevel_factor_end", frame=1)
        wcurve.bevel_factor_start = st1; wcurve.bevel_factor_end = en1
        wcurve.keyframe_insert("bevel_factor_start", frame=n_frames); wcurve.keyframe_insert("bevel_factor_end", frame=n_frames)

    return root


def add_metaball_cloud(origin, n_frames, count=14, r_range=(0.14, 0.28), spread=(0.5, 0.5), rise_z=0.7, base_hex="#A3E635", shadow_hex="#4D7C0F"):
    mat = make_smoke_toon_mat(f"Mat_MB_{base_hex}", base_hex, shadow_hex)
    rng = random.Random(61)
    fam = f"MBCloud{abs(hash((origin, base_hex))) % 9999}"
    for i in range(count):
        ang = (i / count) * math.tau + rng.uniform(-0.3, 0.3)
        ph = rng.uniform(0, 0.9)
        rb = rng.uniform(*r_range)
        mb = bpy.data.metaballs.new(f"{fam}_{i:02d}")
        mb.resolution = 0.14; mb.render_resolution = 0.11; mb.threshold = 0.62
        el = mb.elements.new(type="BALL"); el.radius = rb
        mobj = bpy.data.objects.new(fam if i == 0 else f"{fam}.{i:03d}", mb)
        bpy.context.collection.objects.link(mobj)
        if i == 0:
            mobj.data.materials.append(mat)
        for f in range(1, n_frames + 1, 2):
            p = (((f - 1) / max(1, n_frames - 1)) * 2.0 + ph) % 1.0
            px = origin[0] + math.cos(ang + p * 0.6) * spread[0] * p
            py = origin[1] + math.sin(ang + p * 0.6) * spread[1] * p
            pz = origin[2] + rise_z * p
            s = (math.sin(p * math.pi) ** 0.45) * (0.45 + 0.85 * p)
            mobj.location = (px, py, pz); mobj.scale = (s, s, s)
            mobj.keyframe_insert("location", frame=f); mobj.keyframe_insert("scale", frame=f)


def add_bubbles(origin, z_span, n_frames, count=18, spread=0.28):
    mat = make_toon_mat("Mat_BubWhite", "#FFFFFF", "#B8E8FF", alpha=0.88)
    rng = random.Random(21)
    for i in range(count):
        ph = rng.uniform(0, 1.0)
        ox = origin[0] + rng.uniform(-spread, spread)
        oy = origin[1] + rng.uniform(-spread, spread)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=rng.uniform(0.04, 0.09), location=origin)
        b = bpy.context.active_object; shade_smooth(b); b.data.materials.append(mat)
        for f in range(1, n_frames + 1, 2):
            p = (((f - 1) / max(1, n_frames - 1)) * 2.6 + ph) % 1.0
            b.location = (ox + math.sin(p * 12 + i) * 0.04, oy, origin[2] + z_span * p)
            s = math.sin(p * math.pi) ** 0.35
            b.scale = (s, s, s)
            b.keyframe_insert("location", frame=f); b.keyframe_insert("scale", frame=f)


# =========================================================================
# 10 RICH 3D BATHROOM + CUTAWAY + ROMAN AQUEDUCT SCENES
# =========================================================================
def setup_scene(scene_idx, n_frames):
    scene = clear_scene()
    scene.frame_start = 1
    scene.frame_end = n_frames
    sid = TIMELINE["scenes"][scene_idx]["id"]

    if sid == "hook_bathroom":
        set_world_gradient(scene, "#E0F2F7", "#BCE3EB")
        add_sun(rot_deg=(46, 16, 32), energy=3.3)
        build_bathroom_environment()
        build_toilet_assembly(n_frames, tank_cutaway=False, bowl_cutaway=False)
        add_tracked_camera((-2.6, -5.8, 3.3), (-1.6, -4.6, 2.8), (0.2, 0.4, 1.9), (0.0, 0.5, 2.2), n_frames, lens=42)

    elif sid == "handle_press":
        set_world_gradient(scene, "#E0F2F7", "#BCE3EB")
        add_sun(rot_deg=(46, 16, 32), energy=3.3)
        build_bathroom_environment()
        build_toilet_assembly(n_frames, tank_cutaway=True, bowl_cutaway=False, handle_press=True, tank_water_range=(0.82, 0.78))
        add_tracked_camera((-2.4, -3.4, 3.9), (-1.8, -2.8, 3.7), (-0.45, 0.85, 3.45), (-0.45, 0.85, 3.35), n_frames, lens=48)

    elif sid == "flapper_lift":
        set_world_gradient(scene, "#E0F2F7", "#BCE3EB")
        add_sun(rot_deg=(46, 16, 32), energy=3.3)
        build_bathroom_environment()
        build_toilet_assembly(n_frames, tank_cutaway=True, bowl_cutaway=False, flapper_open=True, tank_water_range=(0.82, 0.15), bowl_water_range=(0.35, 0.78))
        add_bubbles((0.0, 1.12, 2.20), 1.0, n_frames, count=16, spread=0.35)
        add_tracked_camera((-1.6, -4.6, 3.6), (-0.9, -4.0, 3.1), (0.0, 1.0, 2.85), (0.0, 0.9, 2.65), n_frames, lens=46)

    elif sid == "secret_strap":
        set_world_gradient(scene, "#E0F2F7", "#BCE3EB")
        add_sun(rot_deg=(44, 18, 30), energy=3.3)
        build_bathroom_environment()
        build_toilet_assembly(n_frames, tank_cutaway=False, bowl_cutaway=True, bowl_water_range=(0.35, 0.35), siphon_bevel_range=(0.38, 0.38))
        add_tracked_camera((-5.6, -2.4, 2.0), (-5.0, -1.2, 1.7), (0.0, 0.30, 1.25), (0.0, 0.35, 1.15), n_frames, lens=42)

    elif sid == "resting_seal":
        set_world_gradient(scene, "#E0F2F7", "#BCE3EB")
        add_sun(rot_deg=(44, 18, 30), energy=3.3)
        build_bathroom_environment()
        build_toilet_assembly(n_frames, tank_cutaway=False, bowl_cutaway=True, bowl_water_range=(0.35, 0.35), siphon_bevel_range=(0.38, 0.38))
        add_metaball_cloud((0.0, 1.00, 0.15), n_frames, count=12, r_range=(0.12, 0.22), spread=(0.22, 0.22), rise_z=0.85, base_hex="#A3E635", shadow_hex="#4D7C0F")
        add_tracked_camera((-5.2, -1.4, 1.55), (-4.6, -0.6, 1.35), (0.0, 0.35, 1.05), (0.0, 0.40, 1.00), n_frames, lens=44)

    elif sid == "water_crest":
        set_world_gradient(scene, "#E0F2F7", "#BCE3EB")
        add_sun(rot_deg=(44, 18, 30), energy=3.3)
        build_bathroom_environment()
        build_toilet_assembly(n_frames, tank_cutaway=True, bowl_cutaway=True, flapper_open=True, tank_water_range=(0.70, 0.20), bowl_water_range=(0.35, 0.88), siphon_bevel_range=(0.38, 0.96))
        add_bubbles((0.0, -0.28, 1.05), 0.65, n_frames, count=18, spread=0.32)
        add_tracked_camera((-5.4, -1.6, 1.85), (-4.8, -0.8, 1.65), (0.0, 0.35, 1.30), (0.0, 0.42, 1.25), n_frames, lens=42)

    elif sid == "siphon_pull":
        set_world_gradient(scene, "#E0F2F7", "#BCE3EB")
        add_sun(rot_deg=(44, 18, 30), energy=3.3)
        build_bathroom_environment()
        build_toilet_assembly(n_frames, tank_cutaway=False, bowl_cutaway=True, bowl_water_range=(0.88, 0.14), siphon_bevel_range=(1.0, 1.0), siphon_start_range=(0.0, 0.18))
        add_bubbles((0.0, 1.00, 1.25), -1.15, n_frames, count=22, spread=0.16)
        add_tracked_camera((-5.2, -1.4, 1.65), (-4.6, -0.6, 1.35), (0.0, 0.35, 1.15), (0.0, 0.45, 1.05), n_frames, lens=42)

    elif sid == "air_break":
        set_world_gradient(scene, "#E0F2F7", "#BCE3EB")
        add_sun(rot_deg=(44, 18, 30), energy=3.3)
        build_bathroom_environment()
        build_toilet_assembly(n_frames, tank_cutaway=False, bowl_cutaway=True, bowl_water_range=(0.18, 0.12), siphon_bevel_range=(0.95, 0.38), siphon_start_range=(0.15, 0.0))
        add_metaball_cloud((0.0, 0.35, 0.92), n_frames, count=10, r_range=(0.14, 0.25), spread=(0.25, 0.30), rise_z=0.55, base_hex="#FFFFFF", shadow_hex="#B8DFF5")
        add_tracked_camera((-4.8, -1.2, 1.65), (-4.3, -0.6, 1.45), (0.0, 0.32, 1.10), (0.0, 0.40, 1.12), n_frames, lens=44)

    elif sid == "float_refill":
        set_world_gradient(scene, "#E0F2F7", "#BCE3EB")
        add_sun(rot_deg=(46, 16, 32), energy=3.3)
        build_bathroom_environment()
        build_toilet_assembly(n_frames, tank_cutaway=True, bowl_cutaway=False, tank_water_range=(0.18, 0.85), bowl_water_range=(0.18, 0.36), float_rise=True)
        add_bubbles((-0.45, 1.15, 2.25), 1.15, n_frames, count=18, spread=0.26)
        add_tracked_camera((-1.4, -4.4, 3.65), (-0.6, -3.7, 3.45), (0.0, 1.12, 3.10), (0.0, 1.12, 3.25), n_frames, lens=48)

    elif sid == "roman_outro":
        # Warm amber/ochre historical aqueduct shift!
        set_world_gradient(scene, "#3D2109", "#B8803B", radial=True)
        add_sun(rot_deg=(48, 22, 38), energy=3.5)
        stone = make_toon_mat("Mat_RomanStone", "#E6CFA8", "#9E7E52", "#FFF4DE")
        terra = make_toon_mat("Mat_RomanTerra", "#D96634", "#8F3814", "#FF9C70")
        water = make_toon_mat("Mat_RomanWater", "#42B8FA", "#1B7AC2", "#A8E6FF")

        bpy.ops.mesh.primitive_plane_add(size=36, location=(0, 0, 0.0))
        bpy.context.active_object.data.materials.append(make_toon_mat("Mat_AmberFloor", "#7A4B1E", "#45260B"))

        # Stone Roman Aqueduct Pillars & Top Channel
        for px in (-1.45, 1.45):
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px, 1.2, 2.1))
            pil = bpy.context.active_object; pil.scale = (0.72, 0.85, 4.2); pil.data.materials.append(stone); add_outline(pil, 0.022)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 1.2, 4.35))
        lintel = bpy.context.active_object; lintel.scale = (4.2, 0.95, 0.55); lintel.data.materials.append(stone); add_outline(lintel, 0.022)

        # Terracotta Siphon Basin below
        basin = make_lathe("RomanBasin", [(0.01, 0), (1.15, 0), (1.45, 0.95), (1.28, 1.05), (1.05, 0.35), (0.01, 0.35)], segs=28, mat=terra, outline=0.022)
        basin.location = (0, -0.35, 0.0)
        # Water inside basin
        bw = make_lathe("BasinWater", [(0.01, 0.35), (1.22, 0.35), (1.22, 0.86), (0.01, 0.86)], segs=28, mat=water, outline=0.0)
        bw.location = (0, -0.35, 0.0)
        # Flowing arched gravity water stream from aqueduct spout into terracotta basin!
        scurve = bpy.data.curves.new("AqueductWater", type="CURVE")
        scurve.dimensions = "3D"; scurve.bevel_depth = 0.14
        sp = scurve.splines.new("BEZIER"); sp.bezier_points.add(2)
        for i, pt in enumerate([(0, 0.72, 4.18), (0, 0.05, 3.25), (0, -0.35, 0.75)]):
            bp = sp.bezier_points[i]; bp.co = pt; bp.handle_left_type = "AUTO"; bp.handle_right_type = "AUTO"
        wobj = bpy.data.objects.new("AqueductStream", scurve)
        bpy.context.collection.objects.link(wobj); wobj.data.materials.append(water)
        add_bubbles((0, -0.35, 0.85), 0.75, n_frames, count=14, spread=0.45)

        add_tracked_camera((3.2, -7.8, 2.5), (1.6, -7.0, 2.8), (0, 0.2, 2.1), (0, 0.2, 2.2), n_frames, lens=42)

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
            print(f"[TOILET PREVIEW] Scene {idx:02d} ({sc_meta['id']}) -> {out_p}", flush=True)
        else:
            sc_dir = os.path.join(FRAMES_DIR, f"{idx:02d}_{sc_meta['id']}")
            os.makedirs(sc_dir, exist_ok=True)
            scene.render.filepath = os.path.join(sc_dir, "frame_")
            bpy.ops.render.render(animation=True)
            print(f"[TOILET FULL] Scene {idx:02d} ({sc_meta['id']}) -> {n_frames} frames", flush=True)


if __name__ == "__main__":
    main()
