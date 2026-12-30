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
OUT_BASE = os.path.join(ROOT, "airplane_window_3d")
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
    scene.eevee.bloom_intensity = 0.09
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
# CEL-SHADED MATERIALS (CABIN, CHARACTER, GLASS PANES, METABALL AIR/FOG)
# =========================================================================
def get_outline_mat():
    name = "Mat_InkOutline"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    mat.shadow_method = "NONE"
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = hex_to_rgba("#12171F")
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_toon_mat(name, base_hex, shadow_hex, hi_hex=None, shadow_cut=0.40, hi_cut=0.85, alpha=1.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear()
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


def make_emissive_mat(name, color_hex, strength=1.8):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True; nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = hex_to_rgba(color_hex); em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_pane_glass_mat(name, tint_hex="#C8EEFF", alpha=0.32):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True; mat.blend_method = "BLEND"; mat.shadow_method = "NONE"
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lw = nt.nodes.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.42
    cr = nt.nodes.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"
    cr.color_ramp.elements[0].position = 0.0; cr.color_ramp.elements[0].color = hex_to_rgba(tint_hex)
    cr.color_ramp.elements[1].position = 0.65; cr.color_ramp.elements[1].color = hex_to_rgba("#FFFFFF")
    em = nt.nodes.new("ShaderNodeEmission")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader"); mx.inputs["Fac"].default_value = alpha
    nt.links.new(lw.outputs["Facing"], cr.inputs["Fac"]); nt.links.new(cr.outputs["Color"], em.inputs["Color"])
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


def add_outline(obj, thickness=0.015):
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


def add_sun(rot_deg=(42, 18, 32), energy=3.3):
    ld = bpy.data.lights.new("KeySun", type="SUN"); ld.energy = energy; ld.angle = math.radians(1.0)
    lo = bpy.data.objects.new("KeySun", ld); bpy.context.collection.objects.link(lo)
    lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    return lo


def add_tracked_camera(loc_start, loc_end, target_start, target_end, n_frames, lens=44.0):
    target = bpy.data.objects.new("CamTarget", None); bpy.context.collection.objects.link(target)
    target.location = target_start; target.keyframe_insert("location", frame=1)
    target.location = target_end; target.keyframe_insert("location", frame=n_frames)
    cd = bpy.data.cameras.new("Cam"); cd.lens = lens; cd.clip_end = 400.0
    co = bpy.data.objects.new("Cam", cd); bpy.context.collection.objects.link(co)
    co.location = loc_start; co.keyframe_insert("location", frame=1)
    co.location = loc_end; co.keyframe_insert("location", frame=n_frames)
    con = co.constraints.new("TRACK_TO"); con.target = target; con.track_axis = "TRACK_NEGATIVE_Z"; con.up_axis = "UP_Y"
    bpy.context.scene.camera = co
    return co, target


# =========================================================================
# DETAILED 3D STYLIZED PASSENGER CHARACTER (HEAD, HAIR, EYES, HOODIE, ARMS)
# =========================================================================
def build_passenger_character(location=(-0.55, -0.75, 0.72), look_at_window=True, n_frames=60):
    root = bpy.data.objects.new("PassengerCharRoot", None)
    bpy.context.collection.objects.link(root)
    root.location = location

    skin = make_toon_mat("Mat_Skin", "#F7C59F", "#D4936A", "#FFE3CC")
    hair = make_toon_mat("Mat_Hair", "#2E241F", "#17110E", "#524139")
    hoodie = make_toon_mat("Mat_HoodieTeal", "#25859C", "#155566", "#54B8CF")
    pants = make_toon_mat("Mat_PantsDark", "#343E4A", "#1C2229")
    eye_w = make_toon_mat("Mat_EyeW", "#FFFFFF", "#DCE4EC")
    eye_b = make_toon_mat("Mat_EyeB", "#14181F", "#0A0C10")

    # Torso (sculpted beveled hoodie body)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.62))
    torso = bpy.context.active_object; torso.scale = (0.64, 0.36, 0.82)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.bevel(offset=0.12, segments=3); bpy.ops.object.mode_set(mode="OBJECT")
    shade_smooth(torso); torso.data.materials.append(hoodie); add_outline(torso, 0.014); torso.parent = root

    # Hoodie Collar Ring
    bpy.ops.mesh.primitive_torus_add(major_radius=0.18, minor_radius=0.075, location=(0, 0, 1.04))
    col = bpy.context.active_object; shade_smooth(col); col.data.materials.append(hoodie); add_outline(col, 0.012); col.parent = root

    # Neck
    bpy.ops.mesh.primitive_cylinder_add(radius=0.10, depth=0.22, location=(0, 0, 1.14))
    neck = bpy.context.active_object; shade_smooth(neck); neck.data.materials.append(skin); add_outline(neck, 0.010); neck.parent = root

    # Head Pivot (animated subtle turn toward the airplane window!)
    hpiv = bpy.data.objects.new("CharHeadPivot", None); bpy.context.collection.objects.link(hpiv)
    hpiv.location = (0, 0, 1.24); hpiv.parent = root

    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=0.27, location=(0, 0, 0.16))
    head = bpy.context.active_object; head.scale = (0.92, 0.96, 1.05)
    shade_smooth(head); head.data.materials.append(skin); add_outline(head, 0.014); head.parent = hpiv

    # Ears
    for ex in (-0.25, 0.25):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.065, location=(ex, 0.0, 0.15))
        ear = bpy.context.active_object; shade_smooth(ear); ear.data.materials.append(skin); add_outline(ear, 0.008); ear.parent = hpiv

    # Styled 3D Hair Cap + Front Swoop!
    bpy.ops.mesh.primitive_uv_sphere_add(segments=22, ring_count=14, radius=0.285, location=(0, -0.02, 0.22))
    hcap = bpy.context.active_object; hcap.scale = (0.96, 1.02, 0.92)
    shade_smooth(hcap); hcap.data.materials.append(hair); add_outline(hcap, 0.014); hcap.parent = hpiv
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=0.14, location=(-0.10, 0.20, 0.34))
    swoop = bpy.context.active_object; swoop.scale = (1.35, 0.85, 0.65)
    shade_smooth(swoop); swoop.data.materials.append(hair); add_outline(swoop, 0.012); swoop.parent = hpiv

    # Expressive Eyes & Eyebrows on +Y face
    for ex in (-0.095, 0.095):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.048, location=(ex, 0.23, 0.17))
        ew = bpy.context.active_object; ew.data.materials.append(eye_w); ew.parent = hpiv
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=0.026, location=(ex, 0.265, 0.17))
        eb = bpy.context.active_object; eb.data.materials.append(eye_b); eb.parent = hpiv
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(ex, 0.255, 0.24))
        br = bpy.context.active_object; br.scale = (0.09, 0.025, 0.025); br.data.materials.append(hair); br.parent = hpiv

    if look_at_window:
        hpiv.rotation_euler = (0, 0, math.radians(-18)); hpiv.keyframe_insert("rotation_euler", frame=1)
        hpiv.rotation_euler = (math.radians(-6), 0, math.radians(-46)); hpiv.keyframe_insert("rotation_euler", frame=n_frames)

    # Shoulders, Arms & Hands resting on armrests / leaning toward window
    for side in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=0.13, location=(side * 0.36, 0, 0.92))
        sh = bpy.context.active_object; shade_smooth(sh); sh.data.materials.append(hoodie); add_outline(sh, 0.012); sh.parent = root
        bpy.ops.mesh.primitive_cylinder_add(radius=0.10, depth=0.45, location=(side * 0.40, 0.14, 0.68), rotation=(math.radians(-38), 0, side * math.radians(-10)))
        arm = bpy.context.active_object; shade_smooth(arm); arm.data.materials.append(hoodie); add_outline(arm, 0.012); arm.parent = root
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.085, location=(side * 0.42, 0.32, 0.48))
        hd = bpy.context.active_object; shade_smooth(hd); hd.data.materials.append(skin); add_outline(hd, 0.010); hd.parent = root

    # Seated Legs
    for side in (-1, 1):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.13, depth=0.68, location=(side * 0.17, 0.34, 0.16), rotation=(math.pi / 2, 0, 0))
        lg = bpy.context.active_object; shade_smooth(lg); lg.data.materials.append(pants); add_outline(lg, 0.012); lg.parent = root

    return root


# =========================================================================
# DETAILED 3D AIRPLANE CABIN + EXTERIOR WING & CLOUD DECK
# =========================================================================
def build_airplane_cabin_and_exterior(sunset=False, shade_slide=False, n_frames=60):
    root = bpy.data.objects.new("AirplaneCabinRoot", None)
    bpy.context.collection.objects.link(root)

    wall_mat = make_toon_mat("Mat_CabinWall", "#EDF2F7", "#B8C7D6", "#FFFFFF")
    bezel_mat = make_toon_mat("Mat_WindowBezel", "#DCE5EE", "#9AAAB8", "#FFFFFF")
    seat_blue = make_toon_mat("Mat_SeatBlue", "#2866A8", "#163D69", "#5C9CE0")
    headrest = make_toon_mat("Mat_Headrest", "#F25C2A", "#B5350E", "#FF9A75")
    arm_dark = make_toon_mat("Mat_ArmDark", "#3B4450", "#1F242B")
    carpet = make_toon_mat("Mat_Carpet", "#2B4666", "#192B40")
    wing_mat = make_toon_mat("Mat_JetWing", "#E6EEF5", "#9AAAB8", "#FFFFFF")
    cloud_mat = make_toon_mat("Mat_Cloud", "#FFE3B8" if sunset else "#FFFFFF", "#D98C4A" if sunset else "#C4DCF0")
    light_strip = make_emissive_mat("Mat_CabinLight", "#FFF8E0", strength=1.8)

    # Cabin Carpeted Floor (Z = 0.0)
    bpy.ops.mesh.primitive_plane_add(size=16.0, location=(-2.0, 0, 0.0))
    fl = bpy.context.active_object; fl.data.materials.append(carpet); fl.parent = root

    # Fuselage Side Wall at X = +1.35 with REAL OPEN OVAL WINDOW CUTOUT (using 4 framed wall panels around Y[-0.65, 0.65], Z[1.25, 2.75])!
    # Bottom wall below window
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.35, 0.0, 0.62))
    w_bot = bpy.context.active_object; w_bot.scale = (0.28, 12.0, 1.25); w_bot.data.materials.append(wall_mat); w_bot.parent = root
    # Top wall above window
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.35, 0.0, 3.65))
    w_top = bpy.context.active_object; w_top.scale = (0.28, 12.0, 1.85); w_top.data.materials.append(wall_mat); w_top.parent = root
    # Front wall pillar (Y > 0.65)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.35, 3.65, 2.00))
    w_fr = bpy.context.active_object; w_fr.scale = (0.28, 6.0, 1.55); w_fr.data.materials.append(wall_mat); w_fr.parent = root
    # Back wall pillar (Y < -0.65)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.35, -3.65, 2.00))
    w_bk = bpy.context.active_object; w_bk.scale = (0.28, 6.0, 1.55); w_bk.data.materials.append(wall_mat); w_bk.parent = root

    # Overhead Luggage Bin + Warm Glowing Cabin Ceiling Light Strip!
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.55, 0.0, 3.85))
    ob = bpy.context.active_object; ob.scale = (1.65, 11.0, 0.85)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.bevel(offset=0.14, segments=2); bpy.ops.object.mode_set(mode="OBJECT")
    shade_smooth(ob); ob.data.materials.append(wall_mat); add_outline(ob, 0.016); ob.parent = root
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.12, 0.0, 3.40))
    ls = bpy.context.active_object; ls.scale = (0.14, 10.5, 0.06); ls.data.materials.append(light_strip); ls.parent = root

    # Sculpted Recessed Oval Window Bezel Ring at X = 1.25, Y = 0.0, Z = 2.00!
    bpy.ops.mesh.primitive_torus_add(major_radius=0.72, minor_radius=0.11, location=(1.24, 0.0, 2.00), rotation=(0, math.pi / 2, 0))
    bez = bpy.context.active_object; bez.scale = (1.08, 0.90, 1.0)
    shade_smooth(bez); bez.data.materials.append(bezel_mat); add_outline(bez, 0.014); bez.parent = root

    # Tiny Bleed Hole Ring visible at the bottom of the window (X = 1.32, Y = 0.0, Z = 1.44)!
    bpy.ops.mesh.primitive_torus_add(major_radius=0.042, minor_radius=0.012, location=(1.32, 0.0, 1.44), rotation=(0, math.pi / 2, 0))
    bh = bpy.context.active_object; bh.data.materials.append(arm_dark); bh.parent = root

    # Sliding Window Shade (slides smoothly UP if shade_slide=True)
    if shade_slide:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.28, 0.0, 2.45))
        sh = bpy.context.active_object; sh.scale = (0.04, 1.35, 1.25); sh.data.materials.append(bezel_mat); add_outline(sh, 0.010); sh.parent = root
        sh.location = (1.28, 0.0, 2.15); sh.keyframe_insert("location", frame=1)
        sh.location = (1.28, 0.0, 3.25); sh.keyframe_insert("location", frame=max(2, int(n_frames * 0.55)))

    # Sculpted Airline Seats (Row 1 at Y = -0.85, Row 2 in front at Y = +1.15)
    for sy in (-0.85, 1.15):
        # Seat Cushion
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.55, sy + 0.15, 0.72))
        sc = bpy.context.active_object; sc.scale = (1.15, 0.95, 0.24)
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.bevel(offset=0.06, segments=2); bpy.ops.object.mode_set(mode="OBJECT")
        shade_smooth(sc); sc.data.materials.append(seat_blue); add_outline(sc, 0.014); sc.parent = root
        # Seat Backrest
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.55, sy - 0.30, 1.55))
        sb = bpy.context.active_object; sb.scale = (1.12, 0.24, 1.48); sb.rotation_euler = (math.radians(-10), 0, 0)
        bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.bevel(offset=0.06, segments=2); bpy.ops.object.mode_set(mode="OBJECT")
        shade_smooth(sb); sb.data.materials.append(seat_blue); add_outline(sb, 0.014); sb.parent = root
        # Orange Accent Headrest Pillow
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.55, sy - 0.16, 2.05))
        hr = bpy.context.active_object; hr.scale = (0.78, 0.12, 0.34); hr.rotation_euler = (math.radians(-10), 0, 0)
        hr.data.materials.append(headrest); add_outline(hr, 0.010); hr.parent = root
        # Armrests
        for ax in (-1.12, 0.02):
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(ax, sy + 0.10, 1.05))
            ar = bpy.context.active_object; ar.scale = (0.12, 0.85, 0.10); ar.data.materials.append(arm_dark); add_outline(ar, 0.010); ar.parent = root

    # --- EXTERIOR JET WING, ENGINE & FLUFFY 3D CLOUD DECK (X > 2.0) ---
    # Swept Jet Wing extending outside window (+X)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(8.5, -1.5, 0.85))
    wg = bpy.context.active_object; wg.scale = (13.0, 3.8, 0.28); wg.rotation_euler = (0, math.radians(-3), math.radians(-16))
    wg.data.materials.append(wing_mat); add_outline(wg, 0.025); wg.parent = root
    # Swept Winglet at Wingtip
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(14.6, -3.4, 1.85))
    wl = bpy.context.active_object; wl.scale = (0.28, 1.5, 1.9); wl.rotation_euler = (0, math.radians(-18), math.radians(-16))
    wl.data.materials.append(headrest); add_outline(wl, 0.025); wl.parent = root

    # Fluffy 3D Cloud Deck drifting past outside the window!
    cl_root = bpy.data.objects.new("ExteriorClouds", None); bpy.context.collection.objects.link(cl_root); cl_root.parent = root
    for cx, cy, cz, cs in [(12, 3, -1.8, 1.8), (18, -4, -1.2, 2.2), (14, 10, -2.0, 1.9), (22, 6, 0.5, 2.4)]:
        for ox, oy, oz, r in [(-1.0, 0, 0, 0.8), (0, 0.3, 0.25, 1.1), (1.0, -0.2, 0.05, 0.85)]:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=r * cs, location=(cx + ox * cs, cy + oy * cs, cz + oz * cs))
            cl = bpy.context.active_object; shade_smooth(cl); cl.data.materials.append(cloud_mat); add_outline(cl, 0.032); cl.parent = cl_root
    cl_root.location = (0, 4.0, 0); cl_root.keyframe_insert("location", frame=1)
    cl_root.location = (0, -6.0, 0); cl_root.keyframe_insert("location", frame=n_frames)

    return root


# =========================================================================
# PRECISION 3-PANE AIRPLANE WINDOW CUTAWAY + BLEED HOLE + METABALL AIR/FOG
# =========================================================================
def build_three_pane_cutaway(n_frames, explode_gap=0.0, crack_outer=False, show_hole_glow=False):
    """
    Precision 3D cutaway of the 3 airplane window panes aligned along X:
    - Inner Scratch Pane (X = -0.75 - explode_gap)
    - Middle Structural Pane with REAL DRILLED BLEED HOLE (X = 0.0)
    - Outer Pressure Pane (X = +0.75 + explode_gap)
    """
    root = bpy.data.objects.new("ThreePaneCutaway", None)
    bpy.context.collection.objects.link(root)

    alu_mat = make_toon_mat("Mat_AluFrame", "#B8C6D4", "#637384", "#FFFFFF")
    inner_g = make_pane_glass_mat("Mat_InnerPane", "#E8F7FF", alpha=0.28)
    mid_g = make_pane_glass_mat("Mat_MidPane", "#7CD4FF", alpha=0.42)
    outer_g = make_pane_glass_mat("Mat_OuterPane", "#38A8F5", alpha=0.48)
    hole_ring = make_emissive_mat("Mat_HoleGlow", "#FFD83D", strength=1.8) if show_hole_glow else make_toon_mat("Mat_HoleRim", "#22272E", "#101318")

    # 1. Inner Scratch Pane (thin plastic)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.75 - explode_gap, 0, 1.85))
    p_in = bpy.context.active_object; p_in.scale = (0.06, 1.55, 2.25)
    p_in.data.materials.append(inner_g); add_outline(p_in, 0.014); p_in.parent = root

    # 2. Middle Structural Pane with REAL laser-drilled Bleed Hole ring near bottom (Z = 1.05)!
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0, 1.85))
    p_mid = bpy.context.active_object; p_mid.scale = (0.14, 1.55, 2.25)
    p_mid.data.materials.append(mid_g); add_outline(p_mid, 0.016); p_mid.parent = root

    bpy.ops.mesh.primitive_torus_add(major_radius=0.14, minor_radius=0.042, location=(0.0, 0.0, 1.05), rotation=(0, math.pi / 2, 0))
    hr = bpy.context.active_object; shade_smooth(hr); hr.data.materials.append(hole_ring); add_outline(hr, 0.010); hr.parent = root

    # 3. Outer Pressure Pane (thick structural acrylic)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.75 + explode_gap, 0, 1.85))
    p_out = bpy.context.active_object; p_out.scale = (0.20, 1.55, 2.25)
    p_out.data.materials.append(outer_g); add_outline(p_out, 0.018); p_out.parent = root

    # Bottom Aluminum Fuselage Sill Frame holding all 3 panes!
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0, 0.62))
    sill = bpy.context.active_object; sill.scale = (2.2 + explode_gap * 2.2, 1.85, 0.24)
    sill.data.materials.append(alu_mat); add_outline(sill, 0.016); sill.parent = root

    # Dramatic 3D Crack Lines on Outer Pressure Pane when crack_outer=True!
    if crack_outer:
        cr_mat = make_emissive_mat("Mat_CrackWhite", "#FFFFFF", strength=2.0)
        for ang, ln in [(0.4, 1.2), (1.3, 0.95), (2.2, 1.15), (-0.7, 1.0), (-1.9, 0.85), (3.0, 0.9)]:
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.86 + explode_gap, math.cos(ang) * ln * 0.45, 1.95 + math.sin(ang) * ln * 0.45))
            c = bpy.context.active_object; c.scale = (0.04, ln, 0.035); c.rotation_euler = (ang, 0, 0)
            c.data.materials.append(cr_mat); c.parent = root
            c.scale = (0.04, 0.01, 0.035); c.keyframe_insert("scale", frame=max(1, int(n_frames * 0.30)))
            c.scale = (0.04, ln, 0.035); c.keyframe_insert("scale", frame=max(2, int(n_frames * 0.45)))

    return root


def add_metaball_air(origin, n_frames, count=14, r_range=(0.12, 0.24), dir_vec=(1, 0, 0), spread=0.45, base_hex="#FFFFFF", shadow_hex="#B8DFF5"):
    mat = make_smoke_toon_mat(f"Mat_AirMB_{base_hex}", base_hex, shadow_hex)
    rng = random.Random(44)
    fam = f"AirMB{abs(hash((origin, base_hex))) % 9999}"
    for i in range(count):
        ang = (i / count) * math.tau + rng.uniform(-0.3, 0.3)
        ph = rng.uniform(0, 0.85)
        rb = rng.uniform(*r_range)
        mb = bpy.data.metaballs.new(f"{fam}_{i:02d}")
        mb.resolution = 0.16; mb.render_resolution = 0.13; mb.threshold = 0.62
        el = mb.elements.new(type="BALL"); el.radius = rb
        mobj = bpy.data.objects.new(fam if i == 0 else f"{fam}.{i:03d}", mb)
        bpy.context.collection.objects.link(mobj)
        if i == 0:
            mobj.data.materials.append(mat)
        for f in range(1, n_frames + 1, 2):
            p = (((f - 1) / max(1, n_frames - 1)) * 2.2 + ph) % 1.0
            px = origin[0] + dir_vec[0] * p * 1.4
            py = origin[1] + dir_vec[1] * p * 1.4 + math.cos(ang) * spread * p
            pz = origin[2] + dir_vec[2] * p * 1.4 + math.sin(ang) * spread * p
            s = (math.sin(p * math.pi) ** 0.42) * (0.45 + 0.9 * p)
            mobj.location = (px, py, pz); mobj.scale = (s, s, s)
            mobj.keyframe_insert("location", frame=f); mobj.keyframe_insert("scale", frame=f)


# =========================================================================
# 9 DETAILED 3D SCENES FOR "WHY AIRPLANE WINDOWS HAVE A TINY HOLE"
# =========================================================================
def setup_scene(scene_idx, n_frames):
    scene = clear_scene()
    scene.frame_start = 1
    scene.frame_end = n_frames
    sid = TIMELINE["scenes"][scene_idx]["id"]

    if sid == "hook_window":
        set_world_gradient(scene, "#96D8FA", "#1F80D6")
        add_sun(rot_deg=(42, 18, 32), energy=3.3)
        build_airplane_cabin_and_exterior(sunset=False, shade_slide=True, n_frames=n_frames)
        build_passenger_character(location=(-0.55, -0.75, 0.72), look_at_window=True, n_frames=n_frames)
        # Front-aisle 3/4 shot showing passenger face, hoodie, blue seat, overhead bin & oval window + clouds!
        add_tracked_camera((-2.25, 0.65, 2.15), (-1.55, 0.25, 1.95), (0.15, -0.45, 1.75), (0.65, -0.15, 1.75), n_frames, lens=36)

    elif sid == "cabin_pressure":
        set_world_gradient(scene, "#78C8FA", "#135EA8")
        add_sun(rot_deg=(42, 18, 32), energy=3.3)
        build_airplane_cabin_and_exterior(sunset=False, n_frames=n_frames)
        # Unobstructed view right through the oval window showing jet wing, winglet & drifting 3D clouds!
        add_tracked_camera((-0.65, 0.05, 2.05), (-0.15, 0.05, 2.00), (6.0, -0.8, 1.45), (7.0, -1.0, 1.35), n_frames, lens=34)

    elif sid == "three_panes":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 16, 32), energy=3.3)
        build_three_pane_cutaway(n_frames, explode_gap=0.25, show_hole_glow=False)
        add_tracked_camera((-1.6, -5.8, 2.5), (1.2, -5.6, 2.3), (0.0, 0.0, 1.75), (0.0, 0.0, 1.75), n_frames, lens=44)

    elif sid == "scratch_pane":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 16, 32), energy=3.3)
        build_three_pane_cutaway(n_frames, explode_gap=0.22)
        add_tracked_camera((-2.6, -4.4, 2.2), (-2.0, -3.8, 2.0), (-0.95, 0.0, 1.80), (-0.95, 0.0, 1.80), n_frames, lens=48)

    elif sid == "bleed_hole":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 16, 32), energy=3.3)
        build_three_pane_cutaway(n_frames, explode_gap=0.22, show_hole_glow=True)
        # Macro zoom straight into the glowing golden Bleed Hole on the middle pane!
        add_tracked_camera((-0.6, -4.2, 1.55), (-0.2, -3.1, 1.25), (0.0, 0.0, 1.15), (0.0, 0.0, 1.05), n_frames, lens=50)

    elif sid == "pressure_route":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 16, 32), energy=3.3)
        build_three_pane_cutaway(n_frames, explode_gap=0.22, show_hole_glow=True)
        # Animated Metaball pressurized cabin air flowing through the Bleed Hole into the outer gap!
        add_metaball_air((-0.55, 0.0, 1.05), n_frames, count=14, r_range=(0.11, 0.22), dir_vec=(1.0, 0.0, 0.35), spread=0.35, base_hex="#FFFFFF", shadow_hex="#A8DCF7")
        add_tracked_camera((0.0, -5.4, 2.1), (0.4, -4.8, 1.9), (0.2, 0.0, 1.65), (0.35, 0.0, 1.65), n_frames, lens=44)

    elif sid == "failsafe_crack":
        set_world_gradient(scene, "#357B96", "#0A4C63")
        add_sun(rot_deg=(42, 16, 32), energy=3.3)
        build_three_pane_cutaway(n_frames, explode_gap=0.25, crack_outer=True, show_hole_glow=True)
        add_tracked_camera((2.2, -5.0, 2.2), (1.4, -4.6, 2.0), (0.55, 0.0, 1.85), (0.35, 0.0, 1.85), n_frames, lens=46)

    elif sid == "no_fog":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 16, 32), energy=3.3)
        build_three_pane_cutaway(n_frames, explode_gap=0.22, show_hole_glow=True)
        # Wispy blue-white moisture mist escaping cleanly through the bleed hole!
        add_metaball_air((0.45, 0.0, 1.65), n_frames, count=14, r_range=(0.13, 0.26), dir_vec=(-0.85, 0.0, -0.45), spread=0.40, base_hex="#DFF6FF", shadow_hex="#8AC8EB")
        add_tracked_camera((-0.4, -5.2, 2.0), (0.2, -4.6, 1.8), (0.1, 0.0, 1.55), (0.0, 0.0, 1.45), n_frames, lens=46)

    elif sid == "sunset_outro":
        # Warm golden-hour sunset over glowing 3D clouds outside the airplane window!
        set_world_gradient(scene, "#F28D35", "#3D1E3B")
        add_sun(rot_deg=(28, 22, 42), energy=3.6)
        build_airplane_cabin_and_exterior(sunset=True, n_frames=n_frames)
        build_passenger_character(location=(-0.55, -0.75, 0.72), look_at_window=True, n_frames=n_frames)
        add_tracked_camera((-2.15, 0.55, 2.10), (-1.45, 0.20, 1.95), (0.20, -0.40, 1.75), (0.75, -0.10, 1.80), n_frames, lens=36)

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
            print(f"[AIRPLANE PREVIEW] Scene {idx:02d} ({sc_meta['id']}) -> {out_p}", flush=True)
        else:
            sc_dir = os.path.join(FRAMES_DIR, f"{idx:02d}_{sc_meta['id']}")
            os.makedirs(sc_dir, exist_ok=True)
            scene.render.filepath = os.path.join(sc_dir, "frame_")
            bpy.ops.render.render(animation=True)
            print(f"[AIRPLANE FULL] Scene {idx:02d} ({sc_meta['id']}) -> {n_frames} frames", flush=True)


if __name__ == "__main__":
    main()
