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
TIMELINE_PATH = os.path.join(ROOT, "airplane_window_3d", "timeline.json")
OUT_BASE = os.path.join(ROOT, "airplane_window_3d_v2")
ASSETS_DIR = os.path.join(OUT_BASE, "assets")
PREVIEW_DIR = os.path.join(OUT_BASE, "preview_v2")
FRAMES_DIR = os.path.join(OUT_BASE, "frames_v2")
os.makedirs(PREVIEW_DIR, exist_ok=True)
os.makedirs(FRAMES_DIR, exist_ok=True)

AIRPLANE_GLB = os.path.join(ASSETS_DIR, "airplane.glb")
CHAR_GLB = os.path.join(ASSETS_DIR, "cesium_man.glb")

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
# CEL-SHADED MATERIALS + GLB TOON CONVERTER
# =========================================================================
def get_outline_mat():
    name = "Mat_InkOutline"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True; mat.use_backface_culling = True; mat.shadow_method = "NONE"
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
    em = nt.nodes.new("ShaderNodeEmission"); tr = nt.nodes.new("ShaderNodeBsdfTransparent")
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


def convert_imported_materials_to_toon(objs):
    """Converts every PBR material on imported GLB models into crisp cel-shaded 2-band toon materials!"""
    seen = set()
    for obj in objs:
        if obj.type != "MESH":
            continue
        for slot in obj.material_slots:
            mat = slot.material
            if not mat or mat.name in seen:
                continue
            seen.add(mat.name)
            if not mat.use_nodes:
                continue
            nt = mat.node_tree
            # Preserve existing Base Color (either image texture or RGBA)
            base_col = (0.85, 0.88, 0.92, 1.0)
            tex_node = None
            for n in nt.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    bc_in = n.inputs["Base Color"]
                    if bc_in.is_linked:
                        from_node = bc_in.links[0].from_node
                        if from_node.type == "TEX_IMAGE" and from_node.image:
                            tex_node = from_node
                    else:
                        base_col = tuple(bc_in.default_value)
                    break

            # Rebuild as clean cel-shaded 2-band toon shader!
            img = tex_node.image if tex_node else None
            nt.nodes.clear()
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            diff = nt.nodes.new("ShaderNodeBsdfDiffuse"); diff.inputs["Color"].default_value = (1, 1, 1, 1)
            s2r = nt.nodes.new("ShaderNodeShaderToRGB")
            ramp = nt.nodes.new("ShaderNodeValToRGB"); ramp.color_ramp.interpolation = "CONSTANT"
            ramp.color_ramp.elements[0].position = 0.0; ramp.color_ramp.elements[0].color = (0.52, 0.56, 0.65, 1.0)
            ramp.color_ramp.elements[1].position = 0.38; ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

            mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs["Factor"].default_value = 1.0
            if img:
                tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = img
                nt.links.new(tn.outputs["Color"], mul.inputs["A"])
            else:
                mul.inputs["A"].default_value = base_col

            em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Strength"].default_value = 1.0
            nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"])
            nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
            nt.links.new(ramp.outputs["Color"], mul.inputs["B"])
            nt.links.new(mul.outputs["Result"], em.inputs["Color"])
            nt.links.new(em.outputs["Emission"], out.inputs["Surface"])


def import_glb_normalized(filepath, name_prefix, target_size=6.0, outline_thickness=0.0):
    """Imports a real GLB 3D model, normalizes its bounding box to `target_size`, and cel-shades it!"""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=filepath)
    imported = [o for o in bpy.data.objects if o not in before]

    root = bpy.data.objects.new(f"{name_prefix}_Root", None)
    bpy.context.collection.objects.link(root)

    # Parent top-level imported objects to root
    for o in imported:
        if o.parent is None:
            o.parent = root

    bpy.context.view_layer.update()
    # Compute world-space bounding box of all imported meshes
    min_v = Vector((1e9, 1e9, 1e9))
    max_v = Vector((-1e9, -1e9, -1e9))
    for o in imported:
        if o.type == "MESH":
            for corner in o.bound_box:
                wc = o.matrix_world @ Vector(corner)
                min_v.x = min(min_v.x, wc.x); min_v.y = min(min_v.y, wc.y); min_v.z = min(min_v.z, wc.z)
                max_v.x = max(max_v.x, wc.x); max_v.y = max(max_v.y, wc.y); max_v.z = max(max_v.z, wc.z)

    size = max_v - min_v
    max_dim = max(size.x, size.y, size.z, 0.001)
    scale_f = target_size / max_dim
    center = (min_v + max_v) * 0.5

    # Wrap in a clean normalized container
    norm = bpy.data.objects.new(f"{name_prefix}_Norm", None)
    bpy.context.collection.objects.link(norm)
    root.parent = norm
    root.scale = (scale_f, scale_f, scale_f)
    root.location = (-center.x * scale_f, -center.y * scale_f, -center.z * scale_f)

    convert_imported_materials_to_toon(imported)

    if outline_thickness > 0.0:
        out_mat = get_outline_mat()
        for o in imported:
            if o.type == "MESH":
                o.data.materials.append(out_mat)
                mod = o.modifiers.new("InkOutline", "SOLIDIFY")
                mod.thickness = outline_thickness / scale_f
                mod.offset = 1.0; mod.use_flip_normals = True
                mod.material_offset = len(o.data.materials) - 1
                mod.use_rim = False

    return norm, imported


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
# CLOUD DECK, METABALL AIR/FOG & 3-PANE OVAL AIRCRAFT WINDOW CUTAWAY
# =========================================================================
def build_cloud_deck(n_frames, sunset=False):
    root = bpy.data.objects.new("CloudDeckRoot", None); bpy.context.collection.objects.link(root)
    cmat = make_toon_mat("Mat_CloudV2", "#FFE2B5" if sunset else "#FFFFFF", "#D48442" if sunset else "#B8D6F0")
    spots = [
        (-8, -4, -3.5, 2.2), (7, 2, -3.8, 2.6), (-4, 12, -3.2, 2.8),
        (10, 16, -3.6, 2.4), (-12, 20, -3.0, 3.0), (2, -12, -3.5, 2.5),
    ]
    for cx, cy, cz, cs in spots:
        for ox, oy, oz, r in [(-1.0, 0, 0, 0.78), (0, 0.3, 0.28, 1.08), (1.0, -0.2, 0.05, 0.82)]:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=10, radius=r * cs, location=(cx + ox * cs, cy + oy * cs, cz + oz * cs))
            cl = bpy.context.active_object; shade_smooth(cl); cl.data.materials.append(cmat); add_outline(cl, 0.032); cl.parent = root
    root.location = (0, 8.0, 0); root.keyframe_insert("location", frame=1)
    root.location = (0, -8.0, 0); root.keyframe_insert("location", frame=n_frames)
    return root


def build_three_pane_cutaway(n_frames, explode_gap=0.22, crack_outer=False, show_hole_glow=False):
    root = bpy.data.objects.new("ThreePaneCutaway", None); bpy.context.collection.objects.link(root)
    alu_mat = make_toon_mat("Mat_AluFrame", "#B8C6D4", "#637384", "#FFFFFF")
    inner_g = make_pane_glass_mat("Mat_InnerPane", "#E8F7FF", alpha=0.28)
    mid_g = make_pane_glass_mat("Mat_MidPane", "#7CD4FF", alpha=0.42)
    outer_g = make_pane_glass_mat("Mat_OuterPane", "#38A8F5", alpha=0.48)
    hole_ring = make_emissive_mat("Mat_HoleGlow", "#FFD83D", strength=1.8) if show_hole_glow else make_toon_mat("Mat_HoleRim", "#22272E", "#101318")

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.75 - explode_gap, 0, 1.85))
    p_in = bpy.context.active_object; p_in.scale = (0.06, 1.55, 2.25); p_in.data.materials.append(inner_g); add_outline(p_in, 0.014); p_in.parent = root

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0, 1.85))
    p_mid = bpy.context.active_object; p_mid.scale = (0.14, 1.55, 2.25); p_mid.data.materials.append(mid_g); add_outline(p_mid, 0.016); p_mid.parent = root

    bpy.ops.mesh.primitive_torus_add(major_radius=0.14, minor_radius=0.042, location=(0.0, 0.0, 1.05), rotation=(0, math.pi / 2, 0))
    hr = bpy.context.active_object; shade_smooth(hr); hr.data.materials.append(hole_ring); add_outline(hr, 0.010); hr.parent = root

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.75 + explode_gap, 0, 1.85))
    p_out = bpy.context.active_object; p_out.scale = (0.20, 1.55, 2.25); p_out.data.materials.append(outer_g); add_outline(p_out, 0.018); p_out.parent = root

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0, 0.62))
    sill = bpy.context.active_object; sill.scale = (2.2 + explode_gap * 2.2, 1.85, 0.24); sill.data.materials.append(alu_mat); add_outline(sill, 0.016); sill.parent = root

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
# 9 UPGRADED V2 SCENES USING REAL COMPLETE 3D AIRLINER & RIGGED HUMAN GLB
# =========================================================================
def setup_scene(scene_idx, n_frames):
    scene = clear_scene()
    scene.frame_start = 1
    scene.frame_end = n_frames
    sid = TIMELINE["scenes"][scene_idx]["id"]

    if sid == "hook_window":
        set_world_gradient(scene, "#96D8FA", "#1C7CD6")
        add_sun(rot_deg=(42, 18, 32), energy=3.4)
        build_cloud_deck(n_frames, sunset=False)
        plane, _ = import_glb_normalized(AIRPLANE_GLB, "Airliner", target_size=8.2, outline_thickness=0.025)
        plane.location = (0, 0, 0.4); plane.rotation_euler = (0, math.radians(-4), math.radians(22))
        plane.keyframe_insert("location", frame=1); plane.keyframe_insert("rotation_euler", frame=1)
        plane.location = (0, 1.5, 0.7); plane.rotation_euler = (0, math.radians(3), math.radians(16))
        plane.keyframe_insert("location", frame=n_frames); plane.keyframe_insert("rotation_euler", frame=n_frames)
        add_tracked_camera((11.5, -10.5, 4.2), (9.5, -7.5, 3.2), (0, 0, 0.4), (0.2, 0.8, 0.5), n_frames, lens=36)

    elif sid == "cabin_pressure":
        set_world_gradient(scene, "#78C8FA", "#135EA8")
        add_sun(rot_deg=(42, 18, 32), energy=3.4)
        build_cloud_deck(n_frames, sunset=False)
        plane, _ = import_glb_normalized(AIRPLANE_GLB, "Airliner", target_size=8.5, outline_thickness=0.024)
        plane.location = (0, 0, 0.3)
        add_tracked_camera((-11.0, -7.5, 3.2), (-9.2, -3.5, 2.2), (0, 0.2, 0.3), (0, 0.6, 0.3), n_frames, lens=38)

    elif sid == "three_panes":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 16, 32), energy=3.3)
        build_three_pane_cutaway(n_frames, explode_gap=0.25, show_hole_glow=False)
        add_tracked_camera((-1.6, -5.8, 2.5), (1.2, -5.6, 2.3), (0.0, 0.0, 1.75), (0.0, 0.0, 1.75), n_frames, lens=44)

    elif sid == "scratch_pane":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 16, 32), energy=3.3)
        build_three_pane_cutaway(n_frames, explode_gap=0.22)
        human, _ = import_glb_normalized(CHAR_GLB, "Passenger", target_size=2.5, outline_thickness=0.014)
        human.location = (-1.65, 0.0, 1.65)
        human.rotation_euler = (0, 0, math.radians(-70))
        add_tracked_camera((-0.9, -7.2, 2.3), (-0.7, -6.6, 2.1), (-0.85, 0.0, 1.65), (-0.85, 0.0, 1.65), n_frames, lens=42)

    elif sid == "bleed_hole":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 16, 32), energy=3.3)
        build_three_pane_cutaway(n_frames, explode_gap=0.22, show_hole_glow=True)
        add_tracked_camera((-0.6, -4.2, 1.55), (-0.2, -3.1, 1.25), (0.0, 0.0, 1.15), (0.0, 0.0, 1.05), n_frames, lens=50)

    elif sid == "pressure_route":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 16, 32), energy=3.3)
        build_three_pane_cutaway(n_frames, explode_gap=0.22, show_hole_glow=True)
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
        add_metaball_air((0.45, 0.0, 1.65), n_frames, count=14, r_range=(0.13, 0.26), dir_vec=(-0.85, 0.0, -0.45), spread=0.40, base_hex="#DFF6FF", shadow_hex="#8AC8EB")
        add_tracked_camera((-0.4, -5.2, 2.0), (0.2, -4.6, 1.8), (0.1, 0.0, 1.55), (0.0, 0.0, 1.45), n_frames, lens=46)

    elif sid == "sunset_outro":
        set_world_gradient(scene, "#F28D35", "#3D1E3B")
        add_sun(rot_deg=(28, 22, 42), energy=3.6)
        build_cloud_deck(n_frames, sunset=True)
        plane, _ = import_glb_normalized(AIRPLANE_GLB, "Airliner", target_size=8.2, outline_thickness=0.025)
        plane.location = (0, -0.5, 0.5); plane.rotation_euler = (0, math.radians(6), math.radians(-22))
        plane.keyframe_insert("location", frame=1); plane.keyframe_insert("rotation_euler", frame=1)
        plane.location = (0, 1.5, 0.9); plane.rotation_euler = (0, math.radians(-4), math.radians(-14))
        plane.keyframe_insert("location", frame=n_frames); plane.keyframe_insert("rotation_euler", frame=n_frames)
        add_tracked_camera((11.5, 8.8, 4.0), (9.5, 11.2, 3.2), (0, 0.0, 0.5), (0, 1.2, 0.7), n_frames, lens=36)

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
            print(f"[AIRPLANE V2 PREVIEW] Scene {idx:02d} ({sc_meta['id']}) -> {out_p}", flush=True)
        else:
            sc_dir = os.path.join(FRAMES_DIR, f"{idx:02d}_{sc_meta['id']}")
            os.makedirs(sc_dir, exist_ok=True)
            scene.render.filepath = os.path.join(sc_dir, "frame_")
            bpy.ops.render.render(animation=True)
            print(f"[AIRPLANE V2 FULL] Scene {idx:02d} ({sc_meta['id']}) -> {n_frames} frames", flush=True)


if __name__ == "__main__":
    main()
