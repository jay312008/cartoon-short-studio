import bpy
import bmesh
import json
import math
import os
import random
import sys
from mathutils import Vector, Euler

argv = sys.argv
if "--" in argv:
    argv = argv[argv.index("--") + 1 :]
else:
    argv = []

MODE = argv[0] if len(argv) > 0 else "test_clip"  # "preview", "test_clip", "full"
SCENE_FILTER = argv[1] if len(argv) > 1 else "all"

ROOT = "/home/antigravity/jay312008/cartoon-short-studio"
TIMELINE_PATH = os.path.join(ROOT, "bottle_rocket_short", "timeline.json")
OUT_BASE = os.path.join(ROOT, "bottle_rocket_3d_v2")
PREVIEW_DIR = os.path.join(OUT_BASE, "preview_v2")
FRAMES_DIR = os.path.join(OUT_BASE, "frames_v2")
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
# MATERIALS (CRISP CEL-SHADED 3D TOON + RIM HIGHLIGHTS + GLOWING FLAMES)
# =========================================================================
def get_outline_mat(color_hex="#11161E"):
    name = f"Mat_Outline_{color_hex}"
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
    em.inputs["Color"].default_value = hex_to_rgba(color_hex)
    em.inputs["Strength"].default_value = 1.0
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_toon_mat(name, base_hex, shadow_hex, hi_hex=None, shadow_cut=0.40, hi_cut=0.84, alpha=1.0, emit_strength=1.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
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
    em.inputs["Strength"].default_value = emit_strength

    nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"])
    nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], em.inputs["Color"])

    if alpha < 0.99:
        mat.blend_method = "BLEND"
        mat.shadow_method = "NONE"
        trans = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        mix.inputs["Fac"].default_value = alpha
        nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
        nt.links.new(em.outputs["Emission"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    else:
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_emissive_mat(name, color_hex, strength=1.5, alpha=1.0):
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
    if alpha < 0.99:
        mat.blend_method = "BLEND"
        mat.shadow_method = "NONE"
        trans = nt.nodes.new("ShaderNodeBsdfTransparent")
        mix = nt.nodes.new("ShaderNodeMixShader")
        mix.inputs["Fac"].default_value = alpha
        nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
        nt.links.new(em.outputs["Emission"], mix.inputs[2])
        nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    else:
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_clear_plastic_mat():
    name = "Mat_ClearPlasticV2"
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
    col_ramp.color_ramp.elements[0].color = hex_to_rgba("#C2ECFC")
    col_ramp.color_ramp.elements[1].position = 0.60
    col_ramp.color_ramp.elements[1].color = hex_to_rgba("#FFFFFF")

    alpha_ramp = nt.nodes.new("ShaderNodeValToRGB")
    alpha_ramp.color_ramp.interpolation = "CONSTANT"
    alpha_ramp.color_ramp.elements[0].position = 0.0
    alpha_ramp.color_ramp.elements[0].color = (0.16, 0.16, 0.16, 1.0)
    alpha_ramp.color_ramp.elements[1].position = 0.56
    alpha_ramp.color_ramp.elements[1].color = (0.68, 0.68, 0.68, 1.0)
    e2 = alpha_ramp.color_ramp.elements.new(0.84)
    e2.color = (0.94, 0.94, 0.94, 1.0)

    em = nt.nodes.new("ShaderNodeEmission")
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")

    nt.links.new(lw.outputs["Facing"], col_ramp.inputs["Fac"])
    nt.links.new(lw.outputs["Facing"], alpha_ramp.inputs["Fac"])
    nt.links.new(col_ramp.outputs["Color"], em.inputs["Color"])
    nt.links.new(alpha_ramp.outputs["Color"], mix.inputs["Fac"])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(em.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_water_mat():
    name = "Mat_WaterV2"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.blend_method = "BLEND"
    mat.shadow_method = "NONE"
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = hex_to_rgba("#1A7CC2")
    ramp.color_ramp.elements[1].position = 0.36
    ramp.color_ramp.elements[1].color = hex_to_rgba("#3EB8FA")
    e2 = ramp.color_ramp.elements.new(0.80)
    e2.color = hex_to_rgba("#A6E6FF")

    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.05
    trans = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs["Fac"].default_value = 0.86

    nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"])
    nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], em.inputs["Color"])
    nt.links.new(trans.outputs["BSDF"], mix.inputs[1])
    nt.links.new(em.outputs["Emission"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def make_cutting_mat_material():
    name = "Mat_CuttingMatV2"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tex_coord.outputs["Object"], sep.inputs["Vector"])

    def axis_grid(val_socket, spacing=0.8, width=0.022):
        div = nt.nodes.new("ShaderNodeMath")
        div.operation = "DIVIDE"
        div.inputs[1].default_value = spacing
        nt.links.new(val_socket, div.inputs[0])
        frac = nt.nodes.new("ShaderNodeMath")
        frac.operation = "FRACT"
        nt.links.new(div.outputs["Value"], frac.inputs[0])
        lt1 = nt.nodes.new("ShaderNodeMath")
        lt1.operation = "LESS_THAN"
        lt1.inputs[1].default_value = width
        nt.links.new(frac.outputs["Value"], lt1.inputs[0])
        gt1 = nt.nodes.new("ShaderNodeMath")
        gt1.operation = "GREATER_THAN"
        gt1.inputs[1].default_value = 1.0 - width
        nt.links.new(frac.outputs["Value"], gt1.inputs[0])
        mx = nt.nodes.new("ShaderNodeMath")
        mx.operation = "MAXIMUM"
        nt.links.new(lt1.outputs["Value"], mx.inputs[0])
        nt.links.new(gt1.outputs["Value"], mx.inputs[1])
        return mx.outputs["Value"]

    gx = axis_grid(sep.outputs["X"], 0.8, 0.022)
    gy = axis_grid(sep.outputs["Y"], 0.8, 0.022)
    grid = nt.nodes.new("ShaderNodeMath")
    grid.operation = "MAXIMUM"
    nt.links.new(gx, grid.inputs[0])
    nt.links.new(gy, grid.inputs[1])

    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    sh_ramp = nt.nodes.new("ShaderNodeValToRGB")
    sh_ramp.color_ramp.interpolation = "CONSTANT"
    sh_ramp.color_ramp.elements[0].position = 0.0
    sh_ramp.color_ramp.elements[0].color = hex_to_rgba("#1B4563")
    sh_ramp.color_ramp.elements[1].position = 0.38
    sh_ramp.color_ramp.elements[1].color = hex_to_rgba("#347A9E")
    nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"])
    nt.links.new(s2r.outputs["Color"], sh_ramp.inputs["Fac"])

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["B"].default_value = hex_to_rgba("#D6F0FA")
    grid_str = nt.nodes.new("ShaderNodeMath")
    grid_str.operation = "MULTIPLY"
    grid_str.inputs[1].default_value = 0.62
    nt.links.new(grid.outputs["Value"], grid_str.inputs[0])
    nt.links.new(grid_str.outputs["Value"], mix_col.inputs["Factor"])
    nt.links.new(sh_ramp.outputs["Color"], mix_col.inputs["A"])

    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(mix_col.outputs["Result"], em.inputs["Color"])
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
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = hex_to_rgba(bot_hex)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = hex_to_rgba(top_hex)

    if radial:
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Location"].default_value = (-0.5, -0.5, 0.0)
        mapping.inputs["Scale"].default_value = (1.6, 1.6, 1.0)
        grad = nt.nodes.new("ShaderNodeTexGradient")
        grad.gradient_type = "QUADRATIC_SPHERE"
        nt.links.new(tc.outputs["Window"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], grad.inputs["Vector"])
        nt.links.new(grad.outputs["Fac"], ramp.inputs["Fac"])
    else:
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Window"], sep.inputs["Vector"])
        nt.links.new(sep.outputs["Y"], ramp.inputs["Fac"])

    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


# =========================================================================
# MESH, OUTLINE & CAMERA HELPERS
# =========================================================================
def add_outline(obj, thickness=0.018):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.select_set(False)
    if len(obj.data.materials) == 0:
        obj.data.materials.append(make_toon_mat("Default", "#CCCCCC", "#888888"))
    obj.data.materials.append(get_outline_mat())
    mod = obj.modifiers.new("InkOutline", "SOLIDIFY")
    mod.thickness = thickness
    mod.offset = 1.0
    mod.use_flip_normals = True
    mod.material_offset = 1
    mod.use_rim = False
    return obj


def shade_smooth(obj):
    for p in obj.data.polygons:
        p.use_smooth = True


def add_sun(location=(5, -5, 8), rot_deg=(42, 12, 35), energy=3.2):
    ldata = bpy.data.lights.new("KeySun", type="SUN")
    ldata.energy = energy
    ldata.angle = math.radians(1.0)
    lobj = bpy.data.objects.new("KeySun", ldata)
    bpy.context.collection.objects.link(lobj)
    lobj.location = location
    lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    return lobj


def add_tracked_camera(loc_start, loc_end, target_start, target_end, n_frames, lens=45.0, shake_amp=0.0):
    """Smooth cinematic camera with Track-To target Empty & optional handheld/launch shake."""
    target = bpy.data.objects.new("CamTarget", None)
    bpy.context.collection.objects.link(target)
    target.location = target_start
    target.keyframe_insert("location", frame=1)
    target.location = target_end
    target.keyframe_insert("location", frame=n_frames)

    cdata = bpy.data.cameras.new("Cam")
    cdata.lens = lens
    cdata.clip_end = 300.0
    cobj = bpy.data.objects.new("Cam", cdata)
    bpy.context.collection.objects.link(cobj)

    if shake_amp > 0.001:
        rng = random.Random(101)
        for f in range(1, n_frames + 1):
            u = (f - 1) / max(1, n_frames - 1)
            lx = loc_start[0] + (loc_end[0] - loc_start[0]) * u + rng.uniform(-shake_amp, shake_amp)
            ly = loc_start[1] + (loc_end[1] - loc_start[1]) * u
            lz = loc_start[2] + (loc_end[2] - loc_start[2]) * u + rng.uniform(-shake_amp, shake_amp)
            cobj.location = (lx, ly, lz)
            cobj.keyframe_insert("location", frame=f)
    else:
        cobj.location = loc_start
        cobj.keyframe_insert("location", frame=1)
        cobj.location = loc_end
        cobj.keyframe_insert("location", frame=n_frames)

    con = cobj.constraints.new("TRACK_TO")
    con.target = target
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    bpy.context.scene.camera = cobj
    return cobj, target


def make_lathe(name, profile_rz, segs=36, mat=None, outline=0.016):
    bm = bmesh.new()
    rings = []
    for r, z in profile_rz:
        ring = []
        for s in range(segs):
            ang = (s / segs) * math.tau
            v = bm.verts.new((r * math.cos(ang), r * math.sin(ang), z))
            ring.append(v)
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
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    shade_smooth(obj)
    if mat:
        obj.data.materials.append(mat)
    if outline > 0:
        add_outline(obj, outline)
    return obj


# =========================================================================
# REAL VFX HELPERS (GRAVITY-LOCKED SLOSHING WATER, BUBBLES, JET, STEAM, FLAMES)
# =========================================================================
def build_gravity_sloshing_water(cavity_obj, n_frames, z_surface_fn, tilt_fn=None, wave_amp=0.10, wave_speed=0.22):
    """
    Creates a TRUE gravity-aligned 3D water volume clipped inside `cavity_obj` via BOOLEAN INTERSECT!
    - The top surface stays level with world gravity (plus dynamic slosh tilt via `tilt_fn`)
    - An animated Clouds Displace modifier makes the water surface visibly jiggle & ripple!
    - Even when the bottle flips 180°, the water naturally flows & sloshes to the bottom!
    """
    # Build subdivided box whose TOP face sits at z = 0 in local space, extending down to z = -6.0
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
    water = bpy.context.active_object
    water.name = "GravityWater"

    # Reshape vertices so box spans X[-3,3], Y[-3,3], Z[-6, 0] with high density on top surface
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=24, y_segments=24, size=3.2)
    top_verts = list(bm.verts)
    top_faces = list(bm.faces)
    # Extrude downward to z = -6.0
    ret = bmesh.ops.extrude_face_region(bm, geom=top_faces)
    ext_verts = [e for e in ret["geom"] if isinstance(e, bmesh.types.BMVert)]
    for v in ext_verts:
        v.co.z = -6.0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(water.data)
    bm.free()
    shade_smooth(water)
    water.data.materials.append(make_water_mat())

    # Animated Displace modifier for real liquid surface jiggle & waves!
    tex = bpy.data.textures.new("WaterJiggleTex", type="CLOUDS")
    tex.noise_scale = 0.72
    tex.noise_depth = 2

    driver_empty = bpy.data.objects.new("WaterWaveDriver", None)
    bpy.context.collection.objects.link(driver_empty)
    driver_empty.location = (0, 0, 0)
    driver_empty.keyframe_insert("location", frame=1)
    driver_empty.location = (n_frames * wave_speed * 0.45, n_frames * wave_speed * 0.35, n_frames * wave_speed * 0.25)
    driver_empty.keyframe_insert("location", frame=n_frames)

    disp = water.modifiers.new("LiquidJiggle", "DISPLACE")
    disp.texture = tex
    disp.texture_coords = "OBJECT"
    disp.texture_coords_object = driver_empty
    disp.direction = "Z"
    disp.strength = wave_amp

    # Boolean INTERSECT with bottle's smooth inner cavity!
    bool_mod = water.modifiers.new("BottleClip", "BOOLEAN")
    bool_mod.operation = "INTERSECT"
    bool_mod.solver = "FAST"
    bool_mod.object = cavity_obj

    # Keyframe water surface height & slosh tilt per frame!
    for f in range(1, n_frames + 1):
        u = (f - 1) / max(1, n_frames - 1)
        wx, wy, wz = z_surface_fn(u)
        water.location = (wx, wy, wz)
        water.keyframe_insert("location", frame=f)
        if tilt_fn:
            rx, ry = tilt_fn(u)
            water.rotation_euler = (rx, ry, 0.0)
            water.keyframe_insert("rotation_euler", frame=f)

    return water


def add_rising_bubbles(center_xy, z_min, z_max, n_frames, count=26, spread=0.34, speed_mult=1.0, parent=None):
    """Animated 3D cel-shaded bubbles streaming up with organic wobble & pop at meniscus."""
    bub_mat = make_emissive_mat("Mat_BubbleV2", "#E8F9FF", strength=1.15, alpha=0.88)
    rng = random.Random(42)
    objs = []
    for i in range(count):
        rad = rng.uniform(0.045, 0.11)
        phase = rng.uniform(0.0, 1.0)
        bx0 = center_xy[0] + rng.uniform(-spread, spread)
        by0 = center_xy[1] + rng.uniform(-spread * 0.7, spread * 0.7)
        wob_freq = rng.uniform(2.0, 4.5)
        wob_amp = rng.uniform(0.04, 0.10)

        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=rad, location=(bx0, by0, z_min))
        b = bpy.context.active_object
        b.name = f"Bubble_{i:02d}"
        shade_smooth(b)
        b.data.materials.append(bub_mat)
        if parent:
            b.parent = parent

        for f in range(1, n_frames + 1, 2):
            u = ((f - 1) / max(1, n_frames - 1)) * 2.2 * speed_mult + phase
            p = u % 1.0
            z = z_min + (z_max - z_min) * p
            x = bx0 + math.sin(p * math.tau * wob_freq + i) * wob_amp
            y = by0 + math.cos(p * math.tau * wob_freq + i) * wob_amp * 0.5
            s = math.sin(p * math.pi) ** 0.35
            b.location = (x, y, z)
            b.scale = (s, s, s)
            b.keyframe_insert("location", frame=f)
            b.keyframe_insert("scale", frame=f)
        objs.append(b)
    return objs


def build_turbulent_water_jet(z_start, height, radius_bot, n_frames, parent=None, inverted_parent=False):
    """
    Real 3D turbulent pressurized water jet with:
    - Animated Displace wavy outer & inner jet cores
    - 32 animated 3D flying water droplets spraying downward & outward!
    """
    jet_root = bpy.data.objects.new("WaterJetVFXRoot", None)
    bpy.context.collection.objects.link(jet_root)
    if parent:
        jet_root.parent = parent
    if inverted_parent:
        jet_root.rotation_euler.x = math.pi

    jet_mat = make_toon_mat("Mat_JetV2", "#47BDFF", "#1C82CC", "#E6F8FF", alpha=0.92)
    core_mat = make_emissive_mat("Mat_JetCoreV2", "#FFFFFF", strength=1.2, alpha=0.95)
    drop_mat = make_toon_mat("Mat_DropV2", "#8CE0FF", "#2892DB", "#FFFFFF")

    # Subdivided lathe jet cone so Displace creates rich organic water turbulence!
    rings = 16
    prof = []
    for k in range(rings + 1):
        frac = k / rings  # 0 at bottom, 1 at nozzle
        z = z_start - height * (1.0 - frac)
        r = radius_bot * ((1.0 - frac) ** 0.72) + 0.22 * frac
        prof.append((r, z))
    prof.insert(0, (0.01, z_start - height))
    prof.append((0.01, z_start))
    jet = make_lathe("TurbulentJetOuter", prof, segs=24, mat=jet_mat, outline=0.020)
    jet.parent = jet_root

    # Fast downward-scrolling Displace texture for rushing water energy!
    tex = bpy.data.textures.new("JetTurbTex", type="CLOUDS")
    tex.noise_scale = 0.55
    jdrv = bpy.data.objects.new("JetScrollDriver", None)
    bpy.context.collection.objects.link(jdrv)
    jdrv.location = (0, 0, 0)
    jdrv.keyframe_insert("location", frame=1)
    jdrv.location = (0, 0, height * 4.5)
    jdrv.keyframe_insert("location", frame=n_frames)

    disp = jet.modifiers.new("JetTurbulence", "DISPLACE")
    disp.texture = tex
    disp.texture_coords = "OBJECT"
    disp.texture_coords_object = jdrv
    disp.strength = 0.24

    # Bright white pressurized core
    c_prof = [(0.01, z_start - height), (radius_bot * 0.38, z_start - height), (0.14, z_start), (0.01, z_start)]
    core = make_lathe("TurbulentJetCore", c_prof, segs=18, mat=core_mat, outline=0.0)
    core.parent = jet_root

    # 30 Animated 3D water spray droplets shooting downward & outward!
    rng = random.Random(77)
    for d in range(30):
        ang = rng.uniform(0, math.tau)
        ph = rng.uniform(0, 1.0)
        spread_r = rng.uniform(0.35, radius_bot * 1.45)
        rad = rng.uniform(0.06, 0.13)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=rad, location=(0, 0, z_start))
        dr = bpy.context.active_object
        dr.name = f"SprayDrop_{d:02d}"
        shade_smooth(dr)
        dr.data.materials.append(drop_mat)
        add_outline(dr, 0.012)
        dr.parent = jet_root

        for f in range(1, n_frames + 1, 2):
            u = ((f - 1) / max(1, n_frames - 1)) * 3.0 + ph
            p = u % 1.0
            r_cur = 0.22 + spread_r * (p ** 0.85)
            z_cur = z_start - height * p
            dr.location = (math.cos(ang) * r_cur, math.sin(ang) * r_cur, z_cur)
            s = math.sin(p * math.pi) ** 0.25
            dr.scale = (s * 0.8, s * 0.8, s * 1.85)  # stretched droplet streak!
            dr.keyframe_insert("location", frame=f)
            dr.keyframe_insert("scale", frame=f)

    return jet_root


def make_smoke_toon_mat(name, base_hex, shadow_hex):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = hex_to_rgba(shadow_hex)
    ramp.color_ramp.elements[1].position = 0.36
    ramp.color_ramp.elements[1].color = hex_to_rgba(base_hex)

    # Crisp cel-shaded dark ink outer silhouette via Layer Weight (Facing)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.32
    ink_ramp = nt.nodes.new("ShaderNodeValToRGB")
    ink_ramp.color_ramp.interpolation = "CONSTANT"
    ink_ramp.color_ramp.elements[0].position = 0.0
    ink_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ink_ramp.color_ramp.elements[1].position = 0.78
    ink_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["B"].default_value = hex_to_rgba("#1A2029")

    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0

    nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"])
    nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(lw.outputs["Facing"], ink_ramp.inputs["Fac"])
    nt.links.new(ink_ramp.outputs["Color"], mix.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], mix.inputs["A"])
    nt.links.new(mix.outputs["Result"], em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def add_steam_smoke_clouds(origin, n_frames, count=22, radius_range=(0.45, 0.95), spread_xy=2.8, rise_z=1.2, color_hex="#FFFFFF", shadow_hex="#C8DDF0"):
    """
    Seamlessly fused organic billowing cel-shaded 3D smoke/steam plume using Blender Metaballs!
    Puffs organically merge, billow, and split off as one continuous cloud instead of separate circles.
    """
    mat = make_smoke_toon_mat(f"Mat_SmokeMB_{color_hex}", color_hex, shadow_hex)
    rng = random.Random(99)
    family_prefix = f"SmokeCloud{abs(hash((origin, color_hex))) % 9999}"
    objs = []

    for i in range(count):
        ang = (i / count) * math.tau + rng.uniform(-0.25, 0.25)
        ph = rng.uniform(0.0, 0.85)
        r_base = rng.uniform(*radius_range)
        dist = rng.uniform(spread_xy * 0.35, spread_xy)

        mb_data = bpy.data.metaballs.new(f"{family_prefix}_{i:02d}")
        mb_data.resolution = 0.16
        mb_data.render_resolution = 0.11
        mb_data.threshold = 0.62
        el = mb_data.elements.new(type="BALL")
        el.radius = r_base

        # Shared base name prefix before "." makes Blender automatically fuse all metaballs into ONE organic cloud!
        obj_name = family_prefix if i == 0 else f"{family_prefix}.{i:03d}"
        mobj = bpy.data.objects.new(obj_name, mb_data)
        bpy.context.collection.objects.link(mobj)
        mobj.location = origin
        if i == 0:
            mobj.data.materials.append(mat)

        for f in range(1, n_frames + 1, 2):
            u = ((f - 1) / max(1, n_frames - 1)) * 1.9 + ph
            p = u % 1.0
            # Swirling organic billowing trajectory
            swirl = ang + p * 0.55
            px = origin[0] + math.cos(swirl) * dist * (p ** 0.72)
            py = origin[1] + math.sin(swirl) * dist * (p ** 0.72)
            pz = origin[2] + rise_z * p + math.sin(p * math.pi) * 0.42
            # Non-uniform organic stretch so puffs look like wispy billowing plumes
            s = (math.sin(p * math.pi) ** 0.42) * (0.45 + 0.95 * p)
            mobj.location = (px, py, pz)
            mobj.scale = (s * 1.25, s * 1.10, s * 0.82)
            mobj.keyframe_insert("location", frame=f)
            mobj.keyframe_insert("scale", frame=f)
        objs.append(mobj)
    return objs


def build_turbulent_rocket_flame(n_frames, parent=None):
    """Multi-layered flickering cel-shaded 3D rocket exhaust flame (outer orange + mid yellow + hot white core)."""
    froot = bpy.data.objects.new("RocketFlameVFX", None)
    bpy.context.collection.objects.link(froot)
    if parent:
        froot.parent = parent

    out_mat = make_emissive_mat("Mat_FlameOuterV2", "#FF661A", strength=1.35)
    mid_mat = make_emissive_mat("Mat_FlameMidV2", "#FFD93D", strength=1.55)
    core_mat = make_emissive_mat("Mat_FlameCoreV2", "#FFFDF0", strength=1.85)

    def make_flame_cone(name, height, rad, mat, outline=0.0):
        pts = [(0.01, -height)]
        for k in range(1, 10):
            fr = k / 10.0
            z = -height * (1.0 - fr)
            r = rad * math.sin(fr * math.pi * 0.78)
            pts.append((max(0.02, r), z))
        pts.append((rad * 0.75, 0.0))
        pts.append((0.01, 0.0))
        obj = make_lathe(name, pts, segs=22, mat=mat, outline=outline)
        obj.parent = froot
        return obj

    outer = make_flame_cone("FlameOuter", 2.9, 0.85, out_mat, outline=0.022)
    mid = make_flame_cone("FlameMid", 2.1, 0.56, mid_mat, outline=0.0)
    core = make_flame_cone("FlameCore", 1.35, 0.34, core_mat, outline=0.0)

    # Fast turbulent flame displacement!
    ftex = bpy.data.textures.new("FlameTurbTex", type="CLOUDS")
    ftex.noise_scale = 0.45
    fdrv = bpy.data.objects.new("FlameScrollDriver", None)
    bpy.context.collection.objects.link(fdrv)
    fdrv.location = (0, 0, 0)
    fdrv.keyframe_insert("location", frame=1)
    fdrv.location = (0, 0, 14.0)
    fdrv.keyframe_insert("location", frame=n_frames)

    for obj, amp in ((outer, 0.24), (mid, 0.16)):
        d = obj.modifiers.new("FlameFlicker", "DISPLACE")
        d.texture = ftex
        d.texture_coords = "OBJECT"
        d.texture_coords_object = fdrv
        d.strength = amp

    # High-frequency Z-stretch flicker!
    rng = random.Random(55)
    for f in range(1, n_frames + 1):
        sz = 0.88 + rng.uniform(0.0, 0.34)
        sxy = 0.94 + rng.uniform(0.0, 0.14)
        froot.scale = (sxy, sxy, sz)
        froot.keyframe_insert("scale", frame=f)

    return froot


# =========================================================================
# 3D ASSET BUILDERS (BOTTLE WITH INNER CAVITY FOR BOOLEAN WATER, CORK, ETC.)
# =========================================================================
def build_cutting_mat(z=0.0, size=20.0):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, z))
    mp = bpy.context.active_object
    mp.name = "CuttingMat"
    mp.data.materials.append(make_cutting_mat_material())
    return mp


def build_cork_and_valve(parent=None, with_valve=True, scale=1.0):
    root = bpy.data.objects.new("CorkRoot", None)
    bpy.context.collection.objects.link(root)
    if parent:
        root.parent = parent

    cork_mat = make_toon_mat("Mat_CorkV2", "#434A54", "#22262D", "#687280")
    cork_prof = [
        (0.01, 0.0), (0.42, 0.0), (0.45, 0.06), (0.52, 0.78),
        (0.49, 0.85), (0.14, 0.85), (0.12, 0.10), (0.01, 0.10),
    ]
    cork = make_lathe("RubberCork", cork_prof, segs=32, mat=cork_mat, outline=0.018)
    cork.parent = root

    valve = None
    if with_valve:
        brass_mat = make_toon_mat("Mat_BrassV2", "#E8BE4A", "#A67A1E", "#FFF2B2")
        valve_prof = [
            (0.01, 0.35), (0.125, 0.35), (0.125, 1.05),
            (0.148, 1.08), (0.122, 1.12), (0.148, 1.16), (0.122, 1.20),
            (0.148, 1.24), (0.122, 1.28), (0.148, 1.32), (0.122, 1.36),
            (0.125, 1.54), (0.09, 1.54), (0.08, 1.38), (0.01, 1.38),
        ]
        valve = make_lathe("BrassValve", valve_prof, segs=24, mat=brass_mat, outline=0.012)
        valve.parent = root

    root.scale = (scale, scale, scale)
    return root, valve


def build_bottle_rocket_v2(with_fins=True, with_nose=True, with_cork=False, inverted=False):
    """
    Returns (root, inner_cavity_obj, cork_root) where `inner_cavity_obj` is a hidden
    watertight mesh matching the bottle's exact interior for real gravity-locked BOOLEAN water!
    """
    root = bpy.data.objects.new("BottleRocketRoot", None)
    bpy.context.collection.objects.link(root)

    plastic_mat = make_clear_plastic_mat()
    green_mat = make_toon_mat("Mat_GreenCapV2", "#3BA846", "#1E6B27", "#7CE386")
    red_mat = make_toon_mat("Mat_RedFinV2", "#EF473A", "#B22218", "#FF8A80")
    yellow_mat = make_toon_mat("Mat_YellowNoseV2", "#F8C927", "#C98C0E", "#FFF2A6")

    bottle_prof = [
        (0.01, -1.82), (0.45, -1.85), (0.72, -1.78), (0.82, -1.58),
        (0.84, -1.10), (0.79, -0.95), (0.84, -0.80),
        (0.84, 0.35), (0.79, 0.50), (0.84, 0.65),
        (0.82, 1.05), (0.68, 1.48), (0.36, 1.85), (0.24, 2.02),
        (0.24, 2.35), (0.20, 2.35),
    ]
    bottle = make_lathe("ClearBottle", bottle_prof, segs=36, mat=plastic_mat, outline=0.022)
    bottle.parent = root

    # Hidden slightly-inset watertight inner cavity for BOOLEAN INTERSECT gravity water!
    cav_prof = [
        (0.01, -1.78), (0.43, -1.78), (0.68, -1.72), (0.77, -1.54),
        (0.78, 1.02), (0.64, 1.44), (0.32, 1.82), (0.20, 1.98), (0.01, 1.98),
    ]
    cavity = make_lathe("BottleInnerCavity", cav_prof, segs=28, mat=None, outline=0.0)
    cavity.parent = root
    cavity.hide_render = True
    cavity.hide_viewport = True

    collar = make_lathe("GreenCollar", [(0.22, 1.98), (0.31, 1.98), (0.31, 2.24), (0.22, 2.24)], segs=28, mat=green_mat, outline=0.014)
    collar.parent = root

    if with_fins:
        for k in range(3):
            ang = math.radians(k * 120 + 30)
            bm = bmesh.new()
            t = 0.045
            pts = [(0.74, 0.85), (1.52, 1.65), (1.52, 2.12), (0.58, 1.60)]
            fv = [bm.verts.new((x, -t, z)) for x, z in pts]
            bv = [bm.verts.new((x, t, z)) for x, z in pts]
            bm.faces.new(fv); bm.faces.new(list(reversed(bv)))
            for i in range(4):
                ni = (i + 1) % 4
                bm.faces.new((fv[i], fv[ni], bv[ni], bv[i]))
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            mesh = bpy.data.meshes.new(f"RedFin_{k}")
            bm.to_mesh(mesh); bm.free()
            fin = bpy.data.objects.new(f"RedFin_{k}", mesh)
            bpy.context.collection.objects.link(fin)
            fin.data.materials.append(red_mat)
            add_outline(fin, 0.016)
            fin.rotation_euler.z = ang
            fin.parent = root

    if with_nose:
        nose_prof = [(0.01, -2.78), (0.28, -2.42), (0.62, -2.02), (0.76, -1.78), (0.55, -1.78)]
        nose = make_lathe("YellowNose", nose_prof, segs=32, mat=yellow_mat, outline=0.018)
        nose.parent = root

    cork_obj = None
    if with_cork:
        cork_obj, _ = build_cork_and_valve(parent=root, with_valve=True, scale=0.48)
        cork_obj.location = (0, 0, 2.02)

    if inverted:
        root.rotation_euler.x = math.pi

    return root, cavity, cork_obj


def build_outdoor_world():
    grass_mat = make_toon_mat("Mat_GrassV2", "#6EC443", "#4A962A", "#98E068")
    trunk_mat = make_toon_mat("Mat_TrunkV2", "#8B5A2B", "#5C3818")
    leaf_mat = make_toon_mat("Mat_LeavesV2", "#4EA832", "#2F751C", "#78CC58")
    cloud_mat = make_toon_mat("Mat_CloudV2", "#FFFFFF", "#D4E8F5")

    bpy.ops.mesh.primitive_grid_add(x_subdivisions=36, y_subdivisions=36, size=48, location=(0, 6, -3.15))
    ground = bpy.context.active_object
    ground.name = "RollingHills"
    for v in ground.data.vertices:
        d = math.hypot(v.co.x, v.co.y + 6)
        hill = 1.7 * math.sin(v.co.x * 0.22) * math.cos(v.co.y * 0.18) + max(0, (v.co.y - 2) * 0.15)
        v.co.z += hill * min(1.0, max(0.0, (d - 3.0) / 6.0))
    shade_smooth(ground)
    ground.data.materials.append(grass_mat)

    for tx, ty, tz, sc in [(-6.0, 9.5, -2.1, 1.1), (-3.2, 13.0, -1.6, 0.9), (4.8, 10.2, -2.0, 1.15), (7.6, 14.0, -1.5, 0.95)]:
        bpy.ops.mesh.primitive_cylinder_add(radius=0.22 * sc, depth=1.6 * sc, location=(tx, ty, tz + 0.8 * sc))
        tr = bpy.context.active_object
        tr.data.materials.append(trunk_mat)
        add_outline(tr, 0.025)
        for ox, oy, oz, rad in [(0, 0, 2.0, 1.05), (-0.65, 0.2, 1.75, 0.72), (0.65, -0.1, 1.8, 0.75)]:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=rad * sc, location=(tx + ox * sc, ty + oy * sc, tz + oz * sc))
            lf = bpy.context.active_object
            shade_smooth(lf)
            lf.data.materials.append(leaf_mat)
            add_outline(lf, 0.028)

    for cx, cy, cz, cs in [(-4.2, 16, 6.0, 1.0), (4.5, 18, 7.8, 1.2), (-2.5, 17, 10.8, 0.85)]:
        for ox, oz, r in [(-0.9, 0, 0.7), (0, 0.3, 0.95), (0.95, 0.05, 0.72)]:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=r * cs, location=(cx + ox * cs, cy, cz + oz * cs))
            cl = bpy.context.active_object
            shade_smooth(cl)
            cl.data.materials.append(cloud_mat)
            add_outline(cl, 0.025)


def build_launch_stand(z=-3.15):
    metal_mat = make_toon_mat("Mat_StandMetalV2", "#B8C4D0", "#768494", "#E6EEF5")
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, z + 0.55))
    plate = bpy.context.active_object
    plate.scale = (1.6, 1.6, 0.16)
    plate.data.materials.append(metal_mat)
    add_outline(plate, 0.02)
    for lx in (-0.62, 0.62):
        for ly in (-0.62, 0.62):
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(lx, ly, z + 0.25))
            leg = bpy.context.active_object
            leg.scale = (0.16, 0.16, 0.58)
            leg.data.materials.append(metal_mat)
            add_outline(leg, 0.018)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.14, depth=0.65, location=(0, 0, z + 0.92))
    pin = bpy.context.active_object
    pin.data.materials.append(metal_mat)
    add_outline(pin, 0.018)


# =========================================================================
# 12 UPGRADED V2 SCENES (REAL GRAVITY WATER, PARTICLES, STEAM, FLAMES, CAMERAS)
# =========================================================================
def setup_scene(scene_idx, n_frames):
    scene = clear_scene()
    scene.frame_start = 1
    scene.frame_end = n_frames
    sid = TIMELINE["scenes"][scene_idx]["id"]

    if sid == "air_hop":
        set_world_gradient(scene, "#8FD5FA", "#2389D9")
        add_sun(rot_deg=(48, 12, 32), energy=3.2)
        build_outdoor_world()
        build_launch_stand(z=-3.15)
        rocket, _, _ = build_bottle_rocket_v2(with_fins=True, with_nose=True, inverted=True)

        rocket.location = (0, 0, 0.20)
        rocket.keyframe_insert("location", frame=1)
        rocket.location = (0, 0, 0.20)
        rocket.keyframe_insert("location", frame=max(2, int(n_frames * 0.38)))
        rocket.location = (0, 0, 1.55)
        rocket.keyframe_insert("location", frame=max(3, int(n_frames * 0.65)))
        rocket.location = (0, 0, 0.35)
        rocket.keyframe_insert("location", frame=n_frames)

        # Expanding weak white air puff cluster!
        add_steam_smoke_clouds((0, 0, -1.85), n_frames, count=7, radius_range=(0.22, 0.42), spread_xy=1.1, rise_z=0.25)

        add_tracked_camera((2.6, -9.8, 0.6), (1.4, -8.8, 0.9), (0, 0, -0.1), (0, 0, 0.3), n_frames, lens=42)

    elif sid == "water_blast":
        set_world_gradient(scene, "#7DD0FA", "#1878CC")
        add_sun(rot_deg=(45, 15, 30), energy=3.2)
        build_outdoor_world()
        build_launch_stand(z=-3.15)
        rocket, cavity, _ = build_bottle_rocket_v2(with_fins=True, with_nose=True, inverted=True)

        # Liftoff motion!
        z0, z1 = 0.25, 4.4
        rocket.location = (0, 0, z0)
        rocket.keyframe_insert("location", frame=1)
        rocket.location = (0, 0, z1)
        rocket.keyframe_insert("location", frame=n_frames)

        # Gravity-locked jiggling water draining as it blasts off!
        def water_z(u):
            rz = z0 + (z1 - z0) * u
            fill = 1.25 * (1.0 - 0.72 * u)
            return (0.0, 0.0, rz - 1.98 + fill)
        build_gravity_sloshing_water(cavity, n_frames, water_z, wave_amp=0.14, wave_speed=0.35)

        # Turbulent 3D water jet + 30 flying spray droplets!
        build_turbulent_water_jet(z_start=-2.22, height=6.2, radius_bot=1.35, n_frames=n_frames, parent=rocket, inverted_parent=True)
        # Billowing cel-shaded steam & water mist erupting across the launch pad!
        add_steam_smoke_clouds((0, 0, -2.65), n_frames, count=20, radius_range=(0.50, 1.05), spread_xy=3.4, rise_z=1.3)

        # Dramatic low-angle 3/4 hero tracking camera with launch vibration!
        add_tracked_camera((3.2, -9.8, -1.6), (2.2, -9.2, 1.2), (0, 0, 0.2), (0, 0, 2.8), n_frames, lens=36, shake_amp=0.10)

    elif sid == "drill_cork":
        set_world_gradient(scene, "#286485", "#1C4966")
        add_sun(rot_deg=(44, -18, 36), energy=3.4)
        build_cutting_mat(z=0.0)
        cork_root, _ = build_cork_and_valve(with_valve=False, scale=1.45)

        drill_root = bpy.data.objects.new("DrillRoot", None)
        bpy.context.collection.objects.link(drill_root)
        steel_mat = make_toon_mat("Mat_SteelV2", "#D2DEE8", "#788C9E", "#FFFFFF")
        chuck_mat = make_toon_mat("Mat_ChuckV2", "#353C47", "#1D2229", "#5C6675")
        orange_mat = make_toon_mat("Mat_OrangeV2", "#F25C2A", "#B83810", "#FF9A75")

        bpy.ops.mesh.primitive_cylinder_add(vertices=18, radius=0.18, depth=2.1, location=(0, 0, 1.05))
        bit = bpy.context.active_object
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.subdivide(number_cuts=16)
        bpy.ops.object.mode_set(mode="OBJECT")
        for v in bit.data.vertices:
            ang = math.atan2(v.co.y, v.co.x)
            flute = 0.66 + 0.34 * math.cos(2 * ang + v.co.z * 6.8)
            r = math.hypot(v.co.x, v.co.y)
            if r > 0.01:
                v.co.x *= flute; v.co.y *= flute
        shade_smooth(bit)
        bit.data.materials.append(steel_mat)
        add_outline(bit, 0.015)
        bit.parent = drill_root

        chuck = make_lathe("DrillChuck", [(0.01, 2.05), (0.34, 2.05), (0.58, 2.60), (0.64, 3.55), (0.72, 4.05), (0.01, 4.05)], segs=24, mat=chuck_mat, outline=0.018)
        chuck.parent = drill_root
        ring = make_lathe("OrangeRing", [(0.60, 2.75), (0.68, 2.75), (0.68, 3.10), (0.60, 3.10)], segs=24, mat=orange_mat, outline=0.014)
        ring.parent = drill_root

        drill_root.location = (0, 0, 1.55)
        drill_root.rotation_euler = (0, 0, 0)
        drill_root.keyframe_insert("location", frame=1)
        drill_root.keyframe_insert("rotation_euler", frame=1)
        drill_root.location = (0, 0, 0.65)
        drill_root.rotation_euler = (0, 0, math.tau * 8)
        drill_root.keyframe_insert("location", frame=n_frames)
        drill_root.keyframe_insert("rotation_euler", frame=n_frames)

        # Flying 3D rubber shavings bursting out of drilled hole!
        chip_mat = make_toon_mat("Mat_ChipV2", "#2D323A", "#15181C")
        rng = random.Random(31)
        for c in range(14):
            ang = rng.uniform(0, math.tau)
            ph = rng.uniform(0, 1.0)
            dist = rng.uniform(0.75, 1.65)
            bpy.ops.mesh.primitive_cube_add(size=0.09, location=(0, 0, 1.25))
            ch = bpy.context.active_object
            ch.scale = (1.6, 0.7, 0.5)
            ch.data.materials.append(chip_mat)
            add_outline(ch, 0.008)
            for f in range(1, n_frames + 1, 2):
                p = (((f - 1) / max(1, n_frames - 1)) * 2.4 + ph) % 1.0
                ch.location = (math.cos(ang) * dist * p, math.sin(ang) * dist * p, 1.25 + math.sin(p * math.pi) * 0.75 - p * 0.85)
                ch.rotation_euler = (p * 9, p * 6, ang)
                ch.keyframe_insert("location", frame=f)
                ch.keyframe_insert("rotation_euler", frame=f)

        # Smooth 3/4 macro push-in & subtle orbit matching frame_3_0s.png!
        add_tracked_camera((2.6, -6.2, 4.4), (1.4, -5.4, 3.8), (0, 0, 1.45), (0, 0, 1.25), n_frames, lens=46)

    elif sid == "insert_valve":
        set_world_gradient(scene, "#286485", "#1C4966")
        add_sun(rot_deg=(46, -15, 34), energy=3.4)
        build_cutting_mat(z=0.0)
        cork_root, valve_obj = build_cork_and_valve(with_valve=True, scale=1.65)

        valve_obj.location = (0, 0, 0.92)
        valve_obj.keyframe_insert("location", frame=1)
        valve_obj.location = (0, 0, 0.0)
        valve_obj.keyframe_insert("location", frame=max(2, int(n_frames * 0.76)))
        valve_obj.location = (0, 0, 0.0)
        valve_obj.keyframe_insert("location", frame=n_frames)

        add_tracked_camera((-2.6, -5.2, 3.7), (-1.4, -4.6, 3.2), (0, 0, 1.35), (0, 0, 1.15), n_frames, lens=48)

    elif sid == "glue_fins":
        set_world_gradient(scene, "#286485", "#1C4966")
        add_sun(rot_deg=(48, -14, 38), energy=3.4)
        build_cutting_mat(z=0.0)

        rocket, _, _ = build_bottle_rocket_v2(with_fins=True, with_nose=False, inverted=False)
        rocket.location = (0.4, 0.25, 0.88)
        rocket.rotation_euler = (math.radians(90), math.radians(18), math.radians(-22))

        glue_root = bpy.data.objects.new("GlueBottleRoot", None)
        bpy.context.collection.objects.link(glue_root)
        nozzle_mat = make_toon_mat("Mat_GlueNozzleV2", "#F24D22", "#B52C0A", "#FF8C6B")
        cream_mat = make_toon_mat("Mat_GlueCreamV2", "#F5ECD8", "#CFC1A3")
        teal_mat = make_toon_mat("Mat_GlueTealV2", "#1F808F", "#12525C", "#54B5C4")

        nozzle = make_lathe("GlueNozzle", [(0.03, 0.0), (0.28, 0.85), (0.01, 0.85)], segs=24, mat=nozzle_mat, outline=0.016)
        collar = make_lathe("GlueCollar", [(0.28, 0.85), (0.48, 0.85), (0.48, 1.45), (0.28, 1.45)], segs=24, mat=cream_mat, outline=0.016)
        body = make_lathe("GlueBody", [(0.48, 1.45), (0.62, 1.55), (0.62, 3.2), (0.01, 3.2)], segs=24, mat=teal_mat, outline=0.018)
        for o in (nozzle, collar, body):
            o.parent = glue_root

        glue_root.rotation_euler = (math.radians(-48), math.radians(-38), math.radians(25))
        glue_root.location = (-0.52, -0.45, 1.25)
        glue_root.keyframe_insert("location", frame=1)
        glue_root.location = (-0.08, -1.55, 1.25)
        glue_root.keyframe_insert("location", frame=n_frames)

        # Growing 3D white glue bead!
        bead_mat = make_toon_mat("Mat_GlueBeadV2", "#FFFFFF", "#D8E4EE")
        bpy.ops.mesh.primitive_cylinder_add(radius=0.075, depth=1.25, location=(-0.30, -1.00, 1.18))
        bead = bpy.context.active_object
        bead.rotation_euler = (math.radians(90), 0, math.radians(-22))
        bead.data.materials.append(bead_mat)
        add_outline(bead, 0.012)
        bead.scale = (1.0, 1.0, 0.05)
        bead.keyframe_insert("scale", frame=1)
        bead.scale = (1.0, 1.0, 1.0)
        bead.keyframe_insert("scale", frame=n_frames)

        add_tracked_camera((-2.6, -6.4, 5.2), (-1.4, -5.8, 4.6), (0.1, -0.4, 0.9), (0.1, -0.6, 0.9), n_frames, lens=44)

    elif sid == "pour_water":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 14, 32), energy=3.2)

        rocket, cavity, _ = build_bottle_rocket_v2(with_fins=True, with_nose=False, inverted=False)
        rocket.location = (0, 0, -0.55)

        # Gravity-locked rising water with live splash jiggle!
        def pour_z(u):
            fill = 0.12 + 1.18 * min(1.0, u / 0.88)
            return (0.0, 0.0, -0.55 - 1.78 + fill)
        build_gravity_sloshing_water(cavity, n_frames, pour_z, wave_amp=0.14, wave_speed=0.38)
        add_rising_bubbles((0.0, 0.0), -2.2, -1.2, n_frames, count=14, spread=0.28, speed_mult=1.2)

        pitcher_mat = make_clear_plastic_mat()
        pitcher = make_lathe("Pitcher", [(0.01, 0), (0.62, 0), (0.68, 1.45), (0.54, 1.45)], segs=24, mat=pitcher_mat, outline=0.016)
        pitcher.location = (-1.75, 0, 2.85)
        pitcher.rotation_euler = (0, math.radians(118), 0)

        stream_mat = make_toon_mat("Mat_StreamV2", "#4AC0FF", "#2088D4", "#B3E8FF")
        scurve = bpy.data.curves.new("PourStream", type="CURVE")
        scurve.dimensions = "3D"
        scurve.bevel_depth = 0.088
        sp = scurve.splines.new("BEZIER")
        sp.bezier_points.add(2)
        for i, pt in enumerate([(-0.78, 0, 2.55), (-0.08, 0, 2.42), (0.0, 0, -1.2)]):
            bp = sp.bezier_points[i]
            bp.co = pt
            bp.handle_left_type = "AUTO"
            bp.handle_right_type = "AUTO"
        stream = bpy.data.objects.new("WaterStream", scurve)
        bpy.context.collection.objects.link(stream)
        stream.data.materials.append(stream_mat)

        add_tracked_camera((2.2, -9.8, 1.1), (1.0, -9.4, 0.6), (0, 0, 0.45), (0, 0, 0.15), n_frames, lens=46)

    elif sid == "plug_flip":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 14, 32), energy=3.2)

        rocket, cavity, cork_obj = build_bottle_rocket_v2(with_fins=True, with_nose=True, with_cork=True, inverted=False)
        rocket.location = (0, 0, 0.25)

        # Phase 1: cork jams into neck
        cork_obj.location = (0, 0, 2.85)
        cork_obj.keyframe_insert("location", frame=1)
        cork_obj.location = (0, 0, 2.02)
        cork_obj.keyframe_insert("location", frame=max(2, int(n_frames * 0.32)))

        # Phase 2: smooth 180-deg flip around Y!
        f_start_flip = max(3, int(n_frames * 0.34))
        f_end_flip = max(4, int(n_frames * 0.88))
        rocket.rotation_euler = (0, 0, 0)
        rocket.keyframe_insert("rotation_euler", frame=1)
        rocket.rotation_euler = (0, 0, 0)
        rocket.keyframe_insert("rotation_euler", frame=f_start_flip)
        rocket.rotation_euler = (0, math.pi, 0)
        rocket.keyframe_insert("rotation_euler", frame=f_end_flip)
        rocket.rotation_euler = (0, math.pi, 0)
        rocket.keyframe_insert("rotation_euler", frame=n_frames)

        # TRUE GRAVITY-LOCKED SLOSHING WATER!
        # As the bottle flips 180° around Y, the water surface stays horizontal (world gravity!)
        # with dynamic rotational momentum slosh (tilt_fn) and live surface wave jiggle!
        def flip_water_z(u):
            # When upright (u < 0.34): bottle bottom is at z = 0.25 - 1.80 = -1.55 -> surface at -0.35
            # When sideways (u ~ 0.61): bottle center is at z = 0.25, radius 0.8 -> surface at +0.05
            # When inverted (u > 0.88): bottle neck is at z = 0.25 - 2.00 = -1.75 -> surface at -0.35
            if u < 0.34:
                return (0.0, 0.0, -0.32)
            elif u > 0.88:
                return (0.0, 0.0, -0.32)
            else:
                p = (u - 0.34) / (0.88 - 0.34)
                # Smoothly maintain 1/3 liquid volume as cross-section widens horizontally
                z_surf = -0.32 + math.sin(p * math.pi) * 0.42
                return (0.0, 0.0, z_surf)

        def flip_slosh_tilt(u):
            # Dynamic liquid slosh lag during & right after flip!
            if u < 0.34:
                return (0.0, math.sin(u * 25) * 0.04)
            p = (u - 0.34) / 0.66
            slosh_y = -0.38 * math.sin(p * math.pi * 2.2) * math.exp(-p * 1.4)
            slosh_x = 0.12 * math.sin(p * math.pi * 3.5) * math.exp(-p * 1.8)
            return (slosh_x, slosh_y)

        build_gravity_sloshing_water(cavity, n_frames, flip_water_z, tilt_fn=flip_slosh_tilt, wave_amp=0.14, wave_speed=0.35)

        add_tracked_camera((2.6, -10.0, 1.0), (1.8, -9.6, 0.4), (0, 0, 0.2), (0, 0, 0.2), n_frames, lens=44)

    elif sid == "pump_air":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(45, 16, 30), energy=3.2)
        build_cutting_mat(z=-3.15)

        rocket, cavity, _ = build_bottle_rocket_v2(with_fins=True, with_nose=True, with_cork=True, inverted=True)
        rocket.location = (-0.55, 0, 0.65)

        # Jiggling pressurized water + 28 rapid rising 3D bubbles streaming from valve!
        build_gravity_sloshing_water(cavity, n_frames, lambda u: (-0.55, 0.0, -0.05), wave_amp=0.13, wave_speed=0.40)
        add_rising_bubbles((-0.55, 0.0), -1.30, -0.05, n_frames, count=28, spread=0.36, speed_mult=1.35)

        orange_mat = make_toon_mat("Mat_PumpOrangeV2", "#F25C2A", "#B5360E", "#FF9A75")
        dark_mat = make_toon_mat("Mat_PumpDarkV2", "#333A45", "#1A1E24")
        steel_mat = make_toon_mat("Mat_PumpSteelV2", "#DCE5EE", "#8A9AA8")

        barrel = make_lathe("PumpBarrel", [(0.01, -3.15), (0.24, -3.15), (0.24, -0.75), (0.01, -0.75)], segs=24, mat=orange_mat, outline=0.016)
        barrel.location.x = 1.85
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.85, 0, -3.08))
        foot = bpy.context.active_object
        foot.scale = (1.15, 0.45, 0.16)
        foot.data.materials.append(dark_mat)
        add_outline(foot, 0.016)

        handle_root = bpy.data.objects.new("PumpHandleRoot", None)
        bpy.context.collection.objects.link(handle_root)
        handle_root.location = (1.85, 0, 0.0)
        rod = make_lathe("PumpRod", [(0.07, -1.2), (0.07, 0.35)], segs=16, mat=steel_mat, outline=0.01)
        rod.parent = handle_root
        bpy.ops.mesh.primitive_cylinder_add(radius=0.11, depth=1.15, location=(0, 0, 0.38), rotation=(0, math.pi / 2, 0))
        grip = bpy.context.active_object
        grip.data.materials.append(dark_mat)
        add_outline(grip, 0.014)
        grip.parent = handle_root

        for k in range(7):
            fr = max(1, int(1 + (k / 6.0) * (n_frames - 1)))
            handle_root.location.z = 0.25 if k % 2 == 0 else -0.75
            handle_root.keyframe_insert("location", frame=fr)

        curve_data = bpy.data.curves.new("HoseCurve", type="CURVE")
        curve_data.dimensions = "3D"
        curve_data.bevel_depth = 0.068
        sp = curve_data.splines.new("BEZIER")
        sp.bezier_points.add(2)
        for idx, pt in enumerate([(1.62, 0, -2.95), (0.55, 0.15, -3.10), (-0.55, 0, -2.02)]):
            bp = sp.bezier_points[idx]
            bp.co = pt
            bp.handle_left_type = "AUTO"
            bp.handle_right_type = "AUTO"
        hose = bpy.data.objects.new("PumpHose", curve_data)
        bpy.context.collection.objects.link(hose)
        hose.data.materials.append(dark_mat)

        add_tracked_camera((2.6, -10.6, 0.8), (1.4, -9.8, 0.4), (0.25, 0, -0.2), (0.15, 0, -0.2), n_frames, lens=44)

    elif sid == "air_spring":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 14, 32), energy=3.2)
        build_cutting_mat(z=-3.15)

        rocket, cavity, cork_obj = build_bottle_rocket_v2(with_fins=True, with_nose=True, with_cork=True, inverted=True)
        rocket.location = (0, 0, 0.55)

        # Violently trembling pressurized water surface + bubbles!
        def spring_z(u):
            drop = 0.45 * max(0.0, (u - 0.65) / 0.35)
            return (0.0, 0.0, -0.10 - drop)
        build_gravity_sloshing_water(cavity, n_frames, spring_z, wave_amp=0.18, wave_speed=0.50)
        add_rising_bubbles((0.0, 0.0), -1.35, -0.15, n_frames, count=18, spread=0.35, speed_mult=1.5)

        ring_mat = make_emissive_mat("Mat_AirRingV2", "#FFE45E", strength=1.25)
        for r in range(3):
            bpy.ops.mesh.primitive_torus_add(major_radius=0.52, minor_radius=0.055, location=(0, 0, 0.65 + r * 0.48))
            tor = bpy.context.active_object
            shade_smooth(tor)
            tor.data.materials.append(ring_mat)
            add_outline(tor, 0.012)
            for f in range(1, n_frames + 1, 3):
                s = 1.0 + 0.14 * math.sin(f * 0.45 + r)
                tor.scale = (s, s, s)
                tor.keyframe_insert("scale", frame=f)

        # Cork blasts out at 64%!
        cork_obj.location = (0, 0, 2.02)
        cork_obj.keyframe_insert("location", frame=1)
        cork_obj.location = (0, 0, 2.02)
        cork_obj.keyframe_insert("location", frame=max(2, int(n_frames * 0.64)))
        cork_obj.location = (0, 0, 4.10)
        cork_obj.keyframe_insert("location", frame=n_frames)

        # Pressure burst puff when cork pops!
        add_steam_smoke_clouds((0, 0, -1.95), n_frames, count=10, radius_range=(0.25, 0.55), spread_xy=1.6, rise_z=-0.4)

        add_tracked_camera((2.0, -9.6, 0.7), (1.0, -9.0, 0.4), (0, 0, 0.15), (0, 0, 0.15), n_frames, lens=46, shake_amp=0.05)

    elif sid == "newton_thrust":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 14, 32), energy=3.2)

        rocket, cavity, _ = build_bottle_rocket_v2(with_fins=True, with_nose=True, inverted=True)
        z0, z1 = 0.25, 1.95
        rocket.location = (0, 0, z0)
        rocket.keyframe_insert("location", frame=1)
        rocket.location = (0, 0, z1)
        rocket.keyframe_insert("location", frame=n_frames)

        def thrust_z(u):
            rz = z0 + (z1 - z0) * u
            fill = 1.25 * (1.0 - 0.80 * u)
            return (0.0, 0.0, rz - 1.98 + fill)
        build_gravity_sloshing_water(cavity, n_frames, thrust_z, wave_amp=0.16, wave_speed=0.45)

        build_turbulent_water_jet(z_start=-2.22, height=6.4, radius_bot=1.30, n_frames=n_frames, parent=rocket, inverted_parent=True)

        add_tracked_camera((2.2, -10.4, 0.1), (1.6, -10.0, 1.3), (0, 0, 0.1), (0, 0, 1.4), n_frames, lens=42, shake_amp=0.07)

    elif sid == "nasa_reveal":
        set_world_gradient(scene, "#3D2109", "#B8803B", radial=True)
        add_sun(rot_deg=(46, 22, 38), energy=3.5)

        floor_mat = make_toon_mat("Mat_AmberFloorV2", "#7A4B1E", "#45260B")
        bpy.ops.mesh.primitive_plane_add(size=28, location=(0, 0, -2.55))
        fl = bpy.context.active_object
        fl.data.materials.append(floor_mat)

        ped_mat = make_toon_mat("Mat_PedestalV2", "#5A381A", "#331D0B")
        bpy.ops.mesh.primitive_cylinder_add(radius=1.35, depth=0.65, location=(0, 0, -2.22))
        ped = bpy.context.active_object
        ped.data.materials.append(ped_mat)
        add_outline(ped, 0.02)

        sat_root = bpy.data.objects.new("SaturnVRoot", None)
        bpy.context.collection.objects.link(sat_root)
        cream_mat = make_toon_mat("Mat_SatCreamV2", "#F2E4CC", "#B89B74", "#FFF8EB")
        blk_mat = make_toon_mat("Mat_SatBlackV2", "#2E2722", "#14100D")
        terra_mat = make_toon_mat("Mat_SatTerraV2", "#D95A2B", "#943312", "#FF9266")

        s1 = make_lathe("SatStage1", [(0.01, 0), (0.62, 0), (0.62, 1.85), (0.01, 1.85)], segs=32, mat=cream_mat, outline=0.02)
        b1 = make_lathe("SatBand1", [(0.635, 0.35), (0.635, 0.95)], segs=32, mat=blk_mat, outline=0.0)
        b2 = make_lathe("SatBand2", [(0.635, 1.55), (0.635, 1.85)], segs=32, mat=terra_mat, outline=0.0)
        s2 = make_lathe("SatStage2", [(0.62, 1.85), (0.48, 2.75), (0.48, 3.65), (0.01, 3.65)], segs=32, mat=cream_mat, outline=0.02)
        b3 = make_lathe("SatBand3", [(0.50, 2.90), (0.50, 3.25)], segs=32, mat=blk_mat, outline=0.0)
        cone = make_lathe("SatCone", [(0.48, 3.65), (0.20, 4.35), (0.04, 4.95), (0.01, 4.95)], segs=28, mat=cream_mat, outline=0.018)
        for o in (s1, b1, b2, s2, b3, cone):
            o.parent = sat_root

        for k in range(4):
            bm = bmesh.new()
            t = 0.04
            pts = [(0.58, 0.05), (1.12, -0.08), (1.12, 0.25), (0.58, 0.95)]
            fv = [bm.verts.new((x, -t, z)) for x, z in pts]
            bv = [bm.verts.new((x, t, z)) for x, z in pts]
            bm.faces.new(fv); bm.faces.new(list(reversed(bv)))
            for i in range(4):
                ni = (i + 1) % 4
                bm.faces.new((fv[i], fv[ni], bv[ni], bv[i]))
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            m = bpy.data.meshes.new(f"SatFin_{k}")
            bm.to_mesh(m); bm.free()
            fo = bpy.data.objects.new(f"SatFin_{k}", m)
            bpy.context.collection.objects.link(fo)
            fo.data.materials.append(terra_mat)
            add_outline(fo, 0.016)
            fo.rotation_euler.z = math.radians(k * 90 + 45)
            fo.parent = sat_root

        # Real multi-layered turbulent flickering 3D exhaust flames!
        build_turbulent_rocket_flame(n_frames, parent=sat_root)
        # Billowing warm cel-shaded exhaust smoke clouds rolling across the launch pad!
        add_steam_smoke_clouds((0, 0, -2.05), n_frames, count=22, radius_range=(0.55, 1.15), spread_xy=3.8, rise_z=1.35, color_hex="#FFE7C2", shadow_hex="#B87A40")

        sat_root.location = (0, 0, -0.85)
        sat_root.keyframe_insert("location", frame=1)
        sat_root.location = (0, 0, 1.35)
        sat_root.keyframe_insert("location", frame=n_frames)

        # Hero low-angle 3/4 tracking shot with engine rumble camera shake!
        add_tracked_camera((3.4, -10.8, -0.4), (2.0, -10.4, 1.4), (0, 0, 0.7), (0, 0, 2.2), n_frames, lens=40, shake_amp=0.09)

    elif sid == "outro_soar":
        set_world_gradient(scene, "#9BDDFF", "#1676C9")
        add_sun(rot_deg=(40, 15, 28), energy=3.3)

        cloud_mat = make_toon_mat("Mat_SkyCloudV2", "#FFFFFF", "#D4E8F5")
        cloud_root = bpy.data.objects.new("CloudsRoot", None)
        bpy.context.collection.objects.link(cloud_root)
        for cx, cy, cz, cs in [(-2.8, 3.5, 2.2, 0.9), (3.1, 4.5, -0.6, 1.1), (-2.2, 5.0, -3.2, 1.0), (2.5, 3.8, 4.6, 0.85)]:
            for ox, oz, r in [(-0.75, 0, 0.55), (0, 0.25, 0.78), (0.78, 0.05, 0.58)]:
                bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=r * cs, location=(cx + ox * cs, cy, cz + oz * cs))
                cl = bpy.context.active_object
                shade_smooth(cl)
                cl.data.materials.append(cloud_mat)
                add_outline(cl, 0.022)
                cl.parent = cloud_root

        cloud_root.location = (0, 0, 2.0)
        cloud_root.keyframe_insert("location", frame=1)
        cloud_root.location = (0, 0, -3.2)
        cloud_root.keyframe_insert("location", frame=n_frames)

        rocket, cavity, _ = build_bottle_rocket_v2(with_fins=True, with_nose=True, inverted=True)
        rocket.location = (0, 0, -0.35)
        rocket.rotation_euler = (math.pi, 0, math.radians(-14))
        rocket.keyframe_insert("location", frame=1)
        rocket.keyframe_insert("rotation_euler", frame=1)
        rocket.location = (0, 0, 0.75)
        rocket.rotation_euler = (math.pi, 0, math.radians(22))
        rocket.keyframe_insert("location", frame=n_frames)
        rocket.keyframe_insert("rotation_euler", frame=n_frames)

        # Trailing cel-shaded mist/vapor puffs streaming behind soaring rocket!
        add_steam_smoke_clouds((0, 0, -2.35), n_frames, count=14, radius_range=(0.22, 0.52), spread_xy=0.9, rise_z=-3.5)

        add_tracked_camera((3.2, -9.2, -0.4), (1.8, -8.8, 0.8), (0, 0, 0.0), (0, 0, 0.6), n_frames, lens=42)

    return scene


def main():
    scenes = TIMELINE["scenes"]
    if SCENE_FILTER == "all":
        indices = list(range(len(scenes)))
    else:
        indices = [int(x) for x in SCENE_FILTER.split(",")]

    for idx in indices:
        sc_meta = scenes[idx]
        n_frames = max(2, int(round(sc_meta["duration"] * FPS)))
        scene = setup_scene(idx, n_frames)

        if MODE == "preview":
            mid_f = max(1, int(round(n_frames * 0.56)))
            scene.frame_set(mid_f)
            out_path = os.path.join(PREVIEW_DIR, f"{idx:02d}_{sc_meta['id']}.jpg")
            scene.render.filepath = out_path
            bpy.ops.render.render(write_still=True)
            print(f"[PREVIEW V2] Scene {idx:02d} ({sc_meta['id']}) -> {out_path}", flush=True)
        elif MODE == "test_clip":
            # Render 36 frames (~1.5s) of this scene for fast VFX motion reel verification!
            sc_dir = os.path.join(OUT_BASE, "test_frames", f"{idx:02d}_{sc_meta['id']}")
            os.makedirs(sc_dir, exist_ok=True)
            # Sample 36 frames evenly across the scene or render first 48 frames
            scene.frame_start = 1
            scene.frame_end = min(n_frames, 48)
            scene.render.filepath = os.path.join(sc_dir, "frame_")
            bpy.ops.render.render(animation=True)
            print(f"[TEST CLIP V2] Scene {idx:02d} ({sc_meta['id']}) -> {scene.frame_end} frames", flush=True)
        else:
            sc_dir = os.path.join(FRAMES_DIR, f"{idx:02d}_{sc_meta['id']}")
            os.makedirs(sc_dir, exist_ok=True)
            scene.render.filepath = os.path.join(sc_dir, "frame_")
            bpy.ops.render.render(animation=True)
            print(f"[FULL V2] Scene {idx:02d} ({sc_meta['id']}) -> {n_frames} frames", flush=True)


if __name__ == "__main__":
    main()
