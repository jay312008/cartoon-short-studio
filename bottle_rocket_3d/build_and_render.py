import bpy
import bmesh
import json
import math
import os
import sys
from mathutils import Vector, Euler

# Parse CLI args after "--"
argv = sys.argv
if "--" in argv:
    argv = argv[argv.index("--") + 1 :]
else:
    argv = []

MODE = argv[0] if len(argv) > 0 else "preview"  # "preview" or "full"
SCENE_FILTER = argv[1] if len(argv) > 1 else "all"  # "all" or scene index 0..11

ROOT = "/home/antigravity/jay312008/cartoon-short-studio"
TIMELINE_PATH = os.path.join(ROOT, "bottle_rocket_short", "timeline.json")
OUT_BASE = os.path.join(ROOT, "bottle_rocket_3d")
PREVIEW_DIR = os.path.join(OUT_BASE, "preview_3d")
FRAMES_DIR = os.path.join(OUT_BASE, "frames_3d")
os.makedirs(PREVIEW_DIR, exist_ok=True)
os.makedirs(FRAMES_DIR, exist_ok=True)

with open(TIMELINE_PATH) as f:
    TIMELINE = json.load(f)

FPS = 24  # Smooth, crisp animation & fast CPU render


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
    scene.eevee.use_bloom = False
    scene.eevee.shadow_cube_size = "1024"
    scene.eevee.shadow_cascade_size = "1024"
    scene.eevee.use_soft_shadows = False

    # Critical rule from SKILL.md: Standard view transform for crisp cel colors!
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    # Vertical 9:16 resolution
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
# MATERIALS (EXACT EEVEE CEL-SHADING FROM PRODUCTION GUIDE)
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


def make_toon_mat(name, base_hex, shadow_hex, hi_hex=None, shadow_cut=0.42, hi_cut=0.86, alpha=1.0):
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

    e0 = ramp.color_ramp.elements[0]
    e0.position = 0.0
    e0.color = hex_to_rgba(shadow_hex)
    e1 = ramp.color_ramp.elements[1]
    e1.position = shadow_cut
    e1.color = hex_to_rgba(base_hex)
    if hi_hex:
        e2 = ramp.color_ramp.elements.new(hi_cut)
        e2.color = hex_to_rgba(hi_hex)

    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0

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


def make_clear_plastic_mat():
    name = "Mat_ClearPlastic"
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

    # Crisp rim highlight + translucent pale cyan interior
    col_ramp = nt.nodes.new("ShaderNodeValToRGB")
    col_ramp.color_ramp.interpolation = "CONSTANT"
    col_ramp.color_ramp.elements[0].position = 0.0
    col_ramp.color_ramp.elements[0].color = hex_to_rgba("#BFE8FA")
    col_ramp.color_ramp.elements[1].position = 0.62
    col_ramp.color_ramp.elements[1].color = hex_to_rgba("#FFFFFF")

    alpha_ramp = nt.nodes.new("ShaderNodeValToRGB")
    alpha_ramp.color_ramp.interpolation = "CONSTANT"
    alpha_ramp.color_ramp.elements[0].position = 0.0
    alpha_ramp.color_ramp.elements[0].color = (0.20, 0.20, 0.20, 1.0)
    alpha_ramp.color_ramp.elements[1].position = 0.58
    alpha_ramp.color_ramp.elements[1].color = (0.72, 0.72, 0.72, 1.0)
    e2 = alpha_ramp.color_ramp.elements.new(0.84)
    e2.color = (0.95, 0.95, 0.95, 1.0)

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


def make_cutting_mat_material():
    name = "Mat_CuttingMat"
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

    def axis_grid(val_socket, spacing=1.0, width=0.032):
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

    # Shadow receiver via Diffuse -> ShaderToRGB -> Constant Ramp
    diff = nt.nodes.new("ShaderNodeBsdfDiffuse")
    diff.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    sh_ramp = nt.nodes.new("ShaderNodeValToRGB")
    sh_ramp.color_ramp.interpolation = "CONSTANT"
    sh_ramp.color_ramp.elements[0].position = 0.0
    sh_ramp.color_ramp.elements[0].color = hex_to_rgba("#1C4866")  # cast shadow on mat
    sh_ramp.color_ramp.elements[1].position = 0.38
    sh_ramp.color_ramp.elements[1].color = hex_to_rgba("#347A9E")  # lit mat blue-teal
    nt.links.new(diff.outputs["BSDF"], s2r.inputs["Shader"])
    nt.links.new(s2r.outputs["Color"], sh_ramp.inputs["Fac"])

    # Mix grid lines (crisp translucent white) over lit/shadow mat
    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.inputs["B"].default_value = hex_to_rgba("#CFEBF7")
    # Multiply grid strength by 0.55 so grid stays clean
    grid_str = nt.nodes.new("ShaderNodeMath")
    grid_str.operation = "MULTIPLY"
    grid_str.inputs[1].default_value = 0.60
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
        # Warm amber studio vignette centered on screen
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
# OUTLINE & MESH HELPERS
# =========================================================================
def add_outline(obj, thickness=0.018):
    # Apply scale first so Solidify inverted-hull outline is uniform!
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
    ldata.angle = math.radians(1.0)  # Hard cel-shaded shadow edge
    lobj = bpy.data.objects.new("KeySun", ldata)
    bpy.context.collection.objects.link(lobj)
    lobj.location = location
    lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    return lobj


def add_camera(loc, target, lens=45.0):
    cdata = bpy.data.cameras.new("Cam")
    cdata.lens = lens
    cdata.clip_end = 300.0
    cobj = bpy.data.objects.new("Cam", cdata)
    bpy.context.collection.objects.link(cobj)
    cobj.location = loc
    direction = Vector(target) - Vector(loc)
    cobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cobj
    return cobj


def make_lathe(name, profile_rz, segs=36, mat=None, outline=0.016):
    """Revolve a list of (radius, z) points around the Z axis."""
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

    # Cap bottom & top if radius > 0.005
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
# REAL 3D ASSET BUILDERS
# =========================================================================
def build_cutting_mat(z=0.0, size=18.0):
    bpy.ops.mesh.primitive_plane_add(size=size, location=(0, 0, z))
    mat_plane = bpy.context.active_object
    mat_plane.name = "CuttingMat"
    mat_plane.data.materials.append(make_cutting_mat_material())
    return mat_plane


def build_cork_and_valve(parent=None, with_valve=True, valve_z_offset=0.0, scale=1.0):
    root = bpy.data.objects.new("CorkRoot", None)
    bpy.context.collection.objects.link(root)
    if parent:
        root.parent = parent

    cork_mat = make_toon_mat("Mat_Cork", "#434A54", "#23272E", "#656E7A")
    # Tapered 3D rubber stopper (z = 0 to 0.85)
    cork_prof = [
        (0.01, 0.0), (0.42, 0.0), (0.45, 0.06), (0.52, 0.78),
        (0.49, 0.85), (0.14, 0.85), (0.12, 0.10), (0.01, 0.10),
    ]
    cork = make_lathe("RubberCork", cork_prof, segs=32, mat=cork_mat, outline=0.018)
    cork.parent = root

    if with_valve:
        brass_mat = make_toon_mat("Mat_Brass", "#E8BE4A", "#A67A1E", "#FFF1A8")
        valve_prof = [
            (0.01, 0.35), (0.125, 0.35), (0.125, 1.05),
            (0.145, 1.08), (0.125, 1.12), (0.145, 1.16), (0.125, 1.20),
            (0.145, 1.24), (0.125, 1.28), (0.145, 1.32), (0.125, 1.36),
            (0.125, 1.52), (0.09, 1.52), (0.08, 1.38), (0.01, 1.38),
        ]
        valve = make_lathe("BrassValve", valve_prof, segs=24, mat=brass_mat, outline=0.012)
        valve.location.z = valve_z_offset
        valve.parent = root

    root.scale = (scale, scale, scale)
    return root


def build_bottle_rocket(water_frac=0.0, with_fins=True, with_nose=True, with_cork=False, inverted=False):
    """
    Real 3D cel-shaded 2-liter soda bottle rocket.
    Local coords: neck at z = +2.35, base at z = -1.85 (height ~ 4.2 units).
    If inverted=True, bottle is flipped 180 deg around X so neck points DOWN!
    """
    root = bpy.data.objects.new("BottleRocketRoot", None)
    bpy.context.collection.objects.link(root)

    plastic_mat = make_clear_plastic_mat()
    green_mat = make_toon_mat("Mat_GreenCap", "#3BA846", "#206E29", "#7BE085")
    red_mat = make_toon_mat("Mat_RedFin", "#EF473A", "#B5251B", "#FF8A80")
    yellow_mat = make_toon_mat("Mat_YellowNose", "#F8C927", "#CC8F10", "#FFF099")
    water_mat = make_toon_mat("Mat_Water", "#3CB4FA", "#1C7CC2", "#9CE2FF", alpha=0.86)

    # Clear PET bottle lathe profile (neck at top z=+2.35, base at z=-1.85)
    bottle_prof = [
        (0.01, -1.82), (0.45, -1.85), (0.72, -1.78), (0.82, -1.58),
        (0.84, -1.10), (0.79, -0.95), (0.84, -0.80),  # lower grip rib
        (0.84, 0.35), (0.79, 0.50), (0.84, 0.65),     # upper grip rib
        (0.82, 1.05), (0.68, 1.48), (0.36, 1.85), (0.24, 2.02),
        (0.24, 2.35), (0.20, 2.35),
    ]
    bottle = make_lathe("ClearBottle", bottle_prof, segs=36, mat=plastic_mat, outline=0.022)
    bottle.parent = root

    # Ribbed green neck collar
    collar_prof = [
        (0.22, 1.98), (0.30, 1.98), (0.31, 2.22), (0.22, 2.22),
    ]
    collar = make_lathe("GreenCollar", collar_prof, segs=28, mat=green_mat, outline=0.014)
    collar.parent = root

    # 3 beveled red 3D fins near the neck/shoulder (tail when inverted!)
    if with_fins:
        for k in range(3):
            ang = math.radians(k * 120 + 30)
            bm = bmesh.new()
            # Fin polygon in XZ plane, extruded slightly in Y
            t = 0.045
            pts = [(0.74, 0.85), (1.52, 1.65), (1.52, 2.12), (0.58, 1.60)]
            f_verts = [bm.verts.new((x, -t, z)) for x, z in pts]
            b_verts = [bm.verts.new((x, t, z)) for x, z in pts]
            bm.faces.new(f_verts)
            bm.faces.new(list(reversed(b_verts)))
            for i in range(len(pts)):
                ni = (i + 1) % len(pts)
                bm.faces.new((f_verts[i], f_verts[ni], b_verts[ni], b_verts[i]))
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            mesh = bpy.data.meshes.new(f"RedFin_{k}")
            bm.to_mesh(mesh)
            bm.free()
            fin = bpy.data.objects.new(f"RedFin_{k}", mesh)
            bpy.context.collection.objects.link(fin)
            fin.data.materials.append(red_mat)
            add_outline(fin, 0.016)
            fin.rotation_euler.z = ang
            fin.parent = root

    # Yellow conical 3D nose cone on bottle base (z = -1.82 down to -2.78)
    if with_nose:
        nose_prof = [
            (0.01, -2.78), (0.28, -2.42), (0.62, -2.02), (0.76, -1.78), (0.55, -1.78),
        ]
        nose = make_lathe("YellowNose", nose_prof, segs=32, mat=yellow_mat, outline=0.018)
        nose.parent = root

    # Internal 3D water volume
    water_obj = None
    if water_frac > 0.005:
        h_total = 3.45
        h_fill = h_total * max(0.04, min(0.88, water_frac))
        if not inverted:
            z0 = -1.78
            z1 = z0 + h_fill
            w_prof = [(0.01, z0), (0.72, z0 + 0.08), (0.76, z0 + 0.25), (0.76, z1), (0.01, z1)]
        else:
            # When inverted, gravity pulls water toward neck (z = +2.00 down to z = +2.00 - h_fill)
            z_top = 1.98
            z_bot = z_top - h_fill
            w_prof = [
                (0.01, z_bot), (0.75, z_bot), (0.75, min(1.02, z_top - 0.15)),
                (0.60, 1.44), (0.28, 1.85), (0.20, z_top), (0.01, z_top),
            ]
        water_obj = make_lathe("WaterVolume", w_prof, segs=32, mat=water_mat, outline=0.012)
        water_obj.parent = root

    cork_obj = None
    if with_cork:
        cork_obj = build_cork_and_valve(parent=root, with_valve=True, scale=0.48)
        cork_obj.location = (0, 0, 2.02)

    if inverted:
        root.rotation_euler.x = math.pi

    return root, water_obj, cork_obj


def build_outdoor_world():
    grass_mat = make_toon_mat("Mat_Grass", "#6EC443", "#4A962A", "#95DE64")
    trunk_mat = make_toon_mat("Mat_Trunk", "#8B5A2B", "#5C3818")
    leaf_mat = make_toon_mat("Mat_Leaves", "#4EA832", "#2F751C", "#78CC58")
    cloud_mat = make_toon_mat("Mat_Cloud", "#FFFFFF", "#D4E8F5")

    # Rolling 3D hills mesh
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=36, y_subdivisions=36, size=44, location=(0, 6, -2.6))
    ground = bpy.context.active_object
    ground.name = "RollingHills"
    for v in ground.data.vertices:
        d = math.hypot(v.co.x, v.co.y + 6)
        hill = 1.6 * math.sin(v.co.x * 0.22) * math.cos(v.co.y * 0.18) + max(0, (v.co.y - 2) * 0.14)
        v.co.z += hill * min(1.0, max(0.0, (d - 2.5) / 6.0))
    shade_smooth(ground)
    ground.data.materials.append(grass_mat)

    # Stylized 3D rounded trees in background
    tree_spots = [(-5.8, 9.5, -1.6, 1.1), (-3.4, 12.5, -1.2, 0.9), (4.6, 10.0, -1.5, 1.15), (7.2, 13.5, -1.1, 0.95)]
    for idx, (tx, ty, tz, sc) in enumerate(tree_spots):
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

    # Puffy 3D clouds
    for cx, cy, cz, cs in [(-4.2, 16, 6.2, 1.0), (4.5, 18, 8.0, 1.2), (-2.5, 17, 11.0, 0.85)]:
        for ox, oz, r in [(-0.9, 0, 0.7), (0, 0.3, 0.95), (0.95, 0.05, 0.72)]:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=12, radius=r * cs, location=(cx + ox * cs, cy, cz + oz * cs))
            cl = bpy.context.active_object
            shade_smooth(cl)
            cl.data.materials.append(cloud_mat)
            add_outline(cl, 0.025)


def build_launch_stand(z=-2.55):
    metal_mat = make_toon_mat("Mat_StandMetal", "#B8C4D0", "#768494", "#E6EEF5")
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


def build_water_jet(z_start, height=5.5, radius_bot=1.15):
    jet_mat = make_toon_mat("Mat_WaterJet", "#4EC2FF", "#238AD4", "#DCF5FF")
    core_mat = make_toon_mat("Mat_WaterCore", "#FFFFFF", "#B8EAFF")
    prof = [
        (0.01, z_start - height), (radius_bot, z_start - height),
        (radius_bot * 0.58, z_start - height * 0.45), (0.24, z_start), (0.01, z_start),
    ]
    jet = make_lathe("WaterJetOuter", prof, segs=24, mat=jet_mat, outline=0.022)
    c_prof = [
        (0.01, z_start - height), (radius_bot * 0.42, z_start - height), (0.14, z_start), (0.01, z_start),
    ]
    core = make_lathe("WaterJetCore", c_prof, segs=18, mat=core_mat, outline=0.0)
    core.parent = jet
    return jet


# =========================================================================
# 12 SCENE BUILDERS (EACH SETS UP REAL 3D GEOMETRY + KEYFRAME ANIMATION)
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
        rocket, _, _ = build_bottle_rocket(water_frac=0.0, with_fins=True, with_nose=True, inverted=True)
        # Weak hop animation
        rocket.location = (0, 0, 0.25)
        rocket.keyframe_insert("location", frame=1)
        rocket.location = (0, 0, 0.25)
        rocket.keyframe_insert("location", frame=max(2, int(n_frames * 0.40)))
        rocket.location = (0, 0, 1.55)
        rocket.keyframe_insert("location", frame=max(3, int(n_frames * 0.66)))
        rocket.location = (0, 0, 0.45)
        rocket.keyframe_insert("location", frame=n_frames)

        # Tiny white air puff between neck and spigot
        puff_mat = make_toon_mat("Mat_Puff", "#FFFFFF", "#D4E4F0")
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.28, location=(0, 0, -1.65))
        puff = bpy.context.active_object
        shade_smooth(puff)
        puff.data.materials.append(puff_mat)
        add_outline(puff, 0.015)
        puff.scale = (0.01, 0.01, 0.01)
        puff.keyframe_insert("scale", frame=max(1, int(n_frames * 0.38)))
        puff.scale = (1.35, 1.35, 1.05)
        puff.keyframe_insert("scale", frame=max(2, int(n_frames * 0.62)))
        puff.scale = (0.01, 0.01, 0.01)
        puff.keyframe_insert("scale", frame=n_frames)

        cam = add_camera((0.35, -10.8, 0.55), (0, 0, 0.15), lens=44)
        cam.keyframe_insert("location", frame=1)
        cam.location = (0.15, -10.0, 0.70)
        cam.keyframe_insert("location", frame=n_frames)

    elif sid == "water_blast":
        set_world_gradient(scene, "#7DD0FA", "#1878CC")
        add_sun(rot_deg=(45, 15, 30), energy=3.2)
        build_outdoor_world()
        rocket, _, _ = build_bottle_rocket(water_frac=0.35, with_fins=True, with_nose=True, inverted=True)
        # Rocket is rotated pi around X, so rotating jet by pi around X aims it STRAIGHT DOWN out of neck!
        jet = build_water_jet(z_start=-2.25, height=5.8, radius_bot=1.35)
        jet.rotation_euler.x = math.pi
        jet.parent = rocket

        # Blast upward!
        rocket.location = (0, 0, 1.0)
        rocket.keyframe_insert("location", frame=1)
        rocket.location = (0, 0, 3.6)
        rocket.keyframe_insert("location", frame=n_frames)

        # Low-angle dramatic upward camera tracking rocket
        cam = add_camera((0.25, -10.4, -0.4), (0, 0, 1.0), lens=40)
        cam.keyframe_insert("location", frame=1)
        cam.location = (0.25, -9.8, 2.0)
        cam.keyframe_insert("location", frame=n_frames)

    elif sid == "drill_cork":
        set_world_gradient(scene, "#286485", "#1C4966")
        add_sun(rot_deg=(44, -18, 36), energy=3.4)
        build_cutting_mat(z=0.0)
        cork_root = build_cork_and_valve(with_valve=False, scale=1.45)

        # 3D Drill Chuck + Twisted Spiral Steel Bit
        drill_root = bpy.data.objects.new("DrillRoot", None)
        bpy.context.collection.objects.link(drill_root)
        steel_mat = make_toon_mat("Mat_Steel", "#D2DEE8", "#788C9E", "#FFFFFF")
        chuck_mat = make_toon_mat("Mat_Chuck", "#353C47", "#1D2229", "#5C6675")
        orange_mat = make_toon_mat("Mat_Orange", "#F25C2A", "#B83810", "#FF9A75")

        # Spiral bit using twisted cylinder with flute grooves
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.18, depth=2.1, location=(0, 0, 1.05))
        bit = bpy.context.active_object
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.subdivide(number_cuts=14)
        bpy.ops.object.mode_set(mode="OBJECT")
        for v in bit.data.vertices:
            ang = math.atan2(v.co.y, v.co.x)
            flute = 0.68 + 0.32 * math.cos(2 * ang + v.co.z * 6.5)
            r = math.hypot(v.co.x, v.co.y)
            if r > 0.01:
                v.co.x *= flute
                v.co.y *= flute
        shade_smooth(bit)
        bit.data.materials.append(steel_mat)
        add_outline(bit, 0.015)
        bit.parent = drill_root

        chuck_prof = [
            (0.01, 2.05), (0.34, 2.05), (0.58, 2.60), (0.64, 3.55), (0.72, 4.05), (0.01, 4.05),
        ]
        chuck = make_lathe("DrillChuck", chuck_prof, segs=24, mat=chuck_mat, outline=0.018)
        chuck.parent = drill_root

        ring = make_lathe("OrangeRing", [(0.60, 2.75), (0.68, 2.75), (0.68, 3.10), (0.60, 3.10)], segs=24, mat=orange_mat, outline=0.014)
        ring.parent = drill_root

        # Spin + plunge down into cork!
        drill_root.location = (0, 0, 1.55)
        drill_root.rotation_euler = (0, 0, 0)
        drill_root.keyframe_insert("location", frame=1)
        drill_root.keyframe_insert("rotation_euler", frame=1)
        drill_root.location = (0, 0, 0.65)
        drill_root.rotation_euler = (0, 0, math.tau * 7)
        drill_root.keyframe_insert("location", frame=n_frames)
        drill_root.keyframe_insert("rotation_euler", frame=n_frames)

        cam = add_camera((0.85, -7.2, 4.6), (0, 0, 1.65), lens=46)
        cam.keyframe_insert("location", frame=1)
        cam.location = (0.55, -6.5, 4.2)
        cam.keyframe_insert("location", frame=n_frames)

    elif sid == "insert_valve":
        set_world_gradient(scene, "#286485", "#1C4966")
        add_sun(rot_deg=(46, -15, 34), energy=3.4)
        build_cutting_mat(z=0.0)
        cork_root = build_cork_and_valve(with_valve=True, valve_z_offset=0.0, scale=1.65)
        valve_obj = [o for o in cork_root.children if "BrassValve" in o.name][0]

        # Brass valve slides firmly down into the cork!
        valve_obj.location = (0, 0, 0.85)
        valve_obj.keyframe_insert("location", frame=1)
        valve_obj.location = (0, 0, 0.0)
        valve_obj.keyframe_insert("location", frame=max(2, int(n_frames * 0.78)))
        valve_obj.location = (0, 0, 0.0)
        valve_obj.keyframe_insert("location", frame=n_frames)

        cam = add_camera((-0.9, -5.6, 3.7), (0, 0, 1.25), lens=50)
        cam.keyframe_insert("location", frame=1)
        cam.location = (-0.5, -5.0, 3.3)
        cam.keyframe_insert("location", frame=n_frames)

    elif sid == "glue_fins":
        set_world_gradient(scene, "#286485", "#1C4966")
        add_sun(rot_deg=(48, -14, 38), energy=3.4)
        build_cutting_mat(z=0.0)

        # Bottle lying horizontally on cutting mat
        rocket, _, _ = build_bottle_rocket(water_frac=0.0, with_fins=True, with_nose=False, inverted=False)
        rocket.location = (0.45, 0.25, 0.88)
        rocket.rotation_euler = (math.radians(90), math.radians(15), math.radians(-18))

        # 3D Orange-Nozzle Glue Bottle moving along fin seam!
        glue_root = bpy.data.objects.new("GlueBottleRoot", None)
        bpy.context.collection.objects.link(glue_root)
        nozzle_mat = make_toon_mat("Mat_GlueNozzle", "#F24D22", "#B52C0A", "#FF8C6B")
        cream_mat = make_toon_mat("Mat_GlueCream", "#F5ECD8", "#CFC1A3")
        teal_mat = make_toon_mat("Mat_GlueTeal", "#1F808F", "#12525C", "#54B5C4")

        nozzle = make_lathe("GlueNozzle", [(0.03, 0.0), (0.28, 0.85), (0.01, 0.85)], segs=24, mat=nozzle_mat, outline=0.016)
        collar = make_lathe("GlueCollar", [(0.28, 0.85), (0.48, 0.85), (0.48, 1.45), (0.28, 1.45)], segs=24, mat=cream_mat, outline=0.016)
        body = make_lathe("GlueBody", [(0.48, 1.45), (0.62, 1.55), (0.62, 3.2), (0.01, 3.2)], segs=24, mat=teal_mat, outline=0.018)
        for o in (nozzle, collar, body):
            o.parent = glue_root

        glue_root.rotation_euler = (math.radians(-48), math.radians(-38), math.radians(25))
        glue_root.location = (-0.50, -0.45, 1.25)
        glue_root.keyframe_insert("location", frame=1)
        glue_root.location = (-0.10, -1.55, 1.25)
        glue_root.keyframe_insert("location", frame=n_frames)

        # 3D white glue bead along fin seam
        bead_mat = make_toon_mat("Mat_GlueBead", "#FFFFFF", "#D8E4EE")
        bpy.ops.mesh.primitive_cylinder_add(radius=0.075, depth=1.25, location=(-0.30, -1.00, 1.18))
        bead = bpy.context.active_object
        bead.rotation_euler = (math.radians(90), 0, math.radians(-18))
        bead.data.materials.append(bead_mat)
        add_outline(bead, 0.012)

        cam = add_camera((-1.1, -7.2, 6.0), (0.05, -0.35, 0.9), lens=44)

    elif sid == "pour_water":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 14, 32), energy=3.2)

        rocket, water_obj, _ = build_bottle_rocket(water_frac=0.36, with_fins=True, with_nose=False, inverted=False)
        rocket.location = (0, 0, -0.55)

        # Animate water rising smoothly from 5% to 100% of its 1/3 fill!
        if water_obj:
            water_obj.scale = (1.0, 1.0, 0.08)
            water_obj.location.z = -1.62
            water_obj.keyframe_insert("scale", frame=1)
            water_obj.keyframe_insert("location", frame=1)
            water_obj.scale = (1.0, 1.0, 1.0)
            water_obj.location.z = 0.0
            water_obj.keyframe_insert("scale", frame=max(2, int(n_frames * 0.85)))
            water_obj.keyframe_insert("location", frame=max(2, int(n_frames * 0.85)))

        # 3D Clear Pitcher tilted cleanly on top-left pouring into neck
        pitcher_mat = make_clear_plastic_mat()
        pitcher = make_lathe("Pitcher", [(0.01, 0), (0.62, 0), (0.68, 1.45), (0.54, 1.45)], segs=24, mat=pitcher_mat, outline=0.016)
        pitcher.location = (-1.75, 0, 2.85)
        pitcher.rotation_euler = (0, math.radians(118), 0)

        # Smooth curved 3D Bezier water stream from pitcher spout right into bottle neck!
        stream_mat = make_toon_mat("Mat_Stream", "#4AC0FF", "#2088D4", "#B3E8FF")
        scurve = bpy.data.curves.new("PourStream", type="CURVE")
        scurve.dimensions = "3D"
        scurve.bevel_depth = 0.085
        sp = scurve.splines.new("BEZIER")
        sp.bezier_points.add(2)
        spts = [(-0.78, 0, 2.55), (-0.08, 0, 2.42), (0.0, 0, 1.35)]
        for i, pt in enumerate(spts):
            bp = sp.bezier_points[i]
            bp.co = pt
            bp.handle_left_type = "AUTO"
            bp.handle_right_type = "AUTO"
        stream = bpy.data.objects.new("WaterStream", scurve)
        bpy.context.collection.objects.link(stream)
        stream.data.materials.append(stream_mat)

        cam = add_camera((0.0, -10.2, 0.75), (0, 0, 0.55), lens=46)

    elif sid == "plug_flip":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 14, 32), energy=3.2)

        rocket, _, cork_obj = build_bottle_rocket(water_frac=0.36, with_fins=True, with_nose=True, with_cork=True, inverted=False)
        rocket.location = (0, 0, 0.2)

        # Phase 1: cork jams into neck; Phase 2: smooth 180-deg SIDEWAYS (Y-axis) 3D flip!
        if cork_obj:
            cork_obj.location = (0, 0, 2.75)
            cork_obj.keyframe_insert("location", frame=1)
            cork_obj.location = (0, 0, 2.02)
            cork_obj.keyframe_insert("location", frame=max(2, int(n_frames * 0.35)))

        rocket.rotation_euler = (0, 0, 0)
        rocket.keyframe_insert("rotation_euler", frame=max(2, int(n_frames * 0.38)))
        rocket.rotation_euler = (0, math.pi, 0)
        rocket.keyframe_insert("rotation_euler", frame=max(3, int(n_frames * 0.88)))

        cam = add_camera((0.4, -10.4, 0.4), (0, 0, 0.15), lens=46)

    elif sid == "pump_air":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(45, 16, 30), energy=3.2)
        build_cutting_mat(z=-3.15)

        rocket, _, _ = build_bottle_rocket(water_frac=0.36, with_fins=True, with_nose=True, with_cork=True, inverted=True)
        rocket.location = (-0.55, 0, 0.65)

        # Real 3D Orange Bicycle Floor Pump on right!
        orange_mat = make_toon_mat("Mat_PumpOrange", "#F25C2A", "#B5360E", "#FF9A75")
        dark_mat = make_toon_mat("Mat_PumpDark", "#333A45", "#1A1E24")
        steel_mat = make_toon_mat("Mat_PumpSteel", "#DCE5EE", "#8A9AA8")

        barrel = make_lathe("PumpBarrel", [(0.01, -3.15), (0.24, -3.15), (0.24, -0.75), (0.01, -0.75)], segs=24, mat=orange_mat, outline=0.016)
        barrel.location.x = 1.85

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.85, 0, -3.08))
        foot = bpy.context.active_object
        foot.scale = (1.15, 0.45, 0.16)
        foot.data.materials.append(dark_mat)
        add_outline(foot, 0.016)

        # Animated pumping T-handle!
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

        # 3 crisp pump strokes!
        for k in range(7):
            fr = max(1, int(1 + (k / 6.0) * (n_frames - 1)))
            handle_root.location.z = 0.25 if k % 2 == 0 else -0.75
            handle_root.keyframe_insert("location", frame=fr)

        # 3D curved black hose from pump base to bottle valve
        curve_data = bpy.data.curves.new("HoseCurve", type="CURVE")
        curve_data.dimensions = "3D"
        curve_data.bevel_depth = 0.065
        sp = curve_data.splines.new("BEZIER")
        sp.bezier_points.add(2)
        pts = [(1.62, 0, -2.95), (0.55, 0.15, -3.10), (-0.55, 0, -2.02)]
        for idx, pt in enumerate(pts):
            bp = sp.bezier_points[idx]
            bp.co = pt
            bp.handle_left_type = "AUTO"
            bp.handle_right_type = "AUTO"
        hose = bpy.data.objects.new("PumpHose", curve_data)
        bpy.context.collection.objects.link(hose)
        hose.data.materials.append(dark_mat)

        # Rising 3D air bubbles inside bottle water!
        bub_mat = make_toon_mat("Mat_Bubble", "#FFFFFF", "#B8E8FF")
        for b in range(6):
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.09 + (b % 2) * 0.04, location=(-0.55 + math.sin(b * 2.1) * 0.25, -0.15, -1.2))
            bub = bpy.context.active_object
            shade_smooth(bub)
            bub.data.materials.append(bub_mat)
            bub.location.z = -1.25 + (b % 3) * 0.25
            bub.keyframe_insert("location", frame=1)
            bub.location.z = 0.25 + (b % 3) * 0.25
            bub.keyframe_insert("location", frame=n_frames)

        cam = add_camera((0.35, -11.0, 0.25), (0.25, 0, -0.15), lens=46)

    elif sid == "air_spring":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 14, 32), energy=3.2)
        build_cutting_mat(z=-3.15)

        rocket, water_obj, cork_obj = build_bottle_rocket(water_frac=0.36, with_fins=True, with_nose=True, with_cork=True, inverted=True)
        rocket.location = (0, 0, 0.55)

        # 3D glowing yellow compressed air rings inside upper air chamber!
        ring_mat = make_toon_mat("Mat_AirRing", "#FFE054", "#E6A817", "#FFF8BA")
        for r in range(3):
            bpy.ops.mesh.primitive_torus_add(major_radius=0.52, minor_radius=0.055, location=(0, 0, 0.65 + r * 0.48))
            tor = bpy.context.active_object
            shade_smooth(tor)
            tor.data.materials.append(ring_mat)
            add_outline(tor, 0.012)
            tor.scale = (1.0, 1.0, 1.0)
            tor.keyframe_insert("scale", frame=1)
            tor.scale = (1.14, 1.14, 1.14)
            tor.keyframe_insert("scale", frame=max(2, int(n_frames * 0.62)))
            tor.scale = (0.95, 0.95, 0.95)
            tor.keyframe_insert("scale", frame=n_frames)

        # Cork pops out violently at 65%!
        if cork_obj:
            cork_obj.location = (0, 0, 2.02)
            cork_obj.keyframe_insert("location", frame=1)
            cork_obj.location = (0, 0, 2.02)
            cork_obj.keyframe_insert("location", frame=max(2, int(n_frames * 0.64)))
            cork_obj.location = (0, 0, 3.85)
            cork_obj.keyframe_insert("location", frame=n_frames)

        cam = add_camera((0.0, -9.8, 0.45), (0, 0, 0.2), lens=48)

    elif sid == "newton_thrust":
        set_world_gradient(scene, "#49A6BC", "#0D6A87")
        add_sun(rot_deg=(42, 14, 32), energy=3.2)

        rocket, _, _ = build_bottle_rocket(water_frac=0.28, with_fins=True, with_nose=True, inverted=True)
        jet = build_water_jet(z_start=-2.25, height=6.0, radius_bot=1.25)
        jet.rotation_euler.x = math.pi
        jet.parent = rocket

        rocket.location = (0, 0, 0.35)
        rocket.keyframe_insert("location", frame=1)
        rocket.location = (0, 0, 1.65)
        rocket.keyframe_insert("location", frame=n_frames)

        cam = add_camera((0.0, -10.8, 0.25), (0, 0, 0.15), lens=44)

    elif sid == "nasa_reveal":
        # Warm amber/ochre studio lighting shift matching frame_23_2s.png!
        set_world_gradient(scene, "#3D2109", "#B8803B", radial=True)
        add_sun(rot_deg=(46, 22, 38), energy=3.5)

        floor_mat = make_toon_mat("Mat_AmberFloor", "#7A4B1E", "#45260B")
        bpy.ops.mesh.primitive_plane_add(size=24, location=(0, 0, -2.55))
        fl = bpy.context.active_object
        fl.data.materials.append(floor_mat)

        ped_mat = make_toon_mat("Mat_Pedestal", "#5A381A", "#331D0B")
        bpy.ops.mesh.primitive_cylinder_add(radius=1.35, depth=0.65, location=(0, 0, -2.22))
        ped = bpy.context.active_object
        ped.data.materials.append(ped_mat)
        add_outline(ped, 0.02)

        # Real 3D Saturn V Orbital Rocket!
        sat_root = bpy.data.objects.new("SaturnVRoot", None)
        bpy.context.collection.objects.link(sat_root)
        cream_mat = make_toon_mat("Mat_SatCream", "#F2E4CC", "#B89B74", "#FFF8EB")
        blk_mat = make_toon_mat("Mat_SatBlack", "#2E2722", "#14100D")
        terra_mat = make_toon_mat("Mat_SatTerra", "#D95A2B", "#943312", "#FF9266")

        # Stacked stages for crisp cel bands
        s1 = make_lathe("SatStage1", [(0.01, 0), (0.62, 0), (0.62, 1.85), (0.01, 1.85)], segs=32, mat=cream_mat, outline=0.02)
        b1 = make_lathe("SatBand1", [(0.635, 0.35), (0.635, 0.95)], segs=32, mat=blk_mat, outline=0.0)
        b2 = make_lathe("SatBand2", [(0.635, 1.55), (0.635, 1.85)], segs=32, mat=terra_mat, outline=0.0)
        s2 = make_lathe("SatStage2", [(0.62, 1.85), (0.48, 2.75), (0.48, 3.65), (0.01, 3.65)], segs=32, mat=cream_mat, outline=0.02)
        b3 = make_lathe("SatBand3", [(0.50, 2.90), (0.50, 3.25)], segs=32, mat=blk_mat, outline=0.0)
        cone = make_lathe("SatCone", [(0.48, 3.65), (0.20, 4.35), (0.04, 4.95), (0.01, 4.95)], segs=28, mat=cream_mat, outline=0.018)
        for o in (s1, b1, b2, s2, b3, cone):
            o.parent = sat_root

        # 4 swept 3D terracotta fins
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

        # 3D Cel-shaded Ignition Exhaust Flame!
        flame_mat = make_toon_mat("Mat_FlameOut", "#F26E1B", "#C9400A", "#FFD054")
        flame = make_lathe("Flame", [(0.01, -2.2), (0.68, -0.85), (0.48, 0.0), (0.01, 0.0)], segs=24, mat=flame_mat, outline=0.02)
        flame.parent = sat_root

        sat_root.location = (0, 0, -1.35)
        sat_root.keyframe_insert("location", frame=1)
        sat_root.location = (0, 0, 0.35)
        sat_root.keyframe_insert("location", frame=n_frames)

        cam = add_camera((0.8, -11.4, 1.35), (0, 0, 1.15), lens=46)

    elif sid == "outro_soar":
        set_world_gradient(scene, "#9BDDFF", "#1676C9")
        add_sun(rot_deg=(40, 15, 28), energy=3.3)

        # Puffy 3D clouds drifting downward as rocket climbs!
        cloud_mat = make_toon_mat("Mat_SkyCloud", "#FFFFFF", "#D4E8F5")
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

        cloud_root.location = (0, 0, 1.5)
        cloud_root.keyframe_insert("location", frame=1)
        cloud_root.location = (0, 0, -2.5)
        cloud_root.keyframe_insert("location", frame=n_frames)

        rocket, _, _ = build_bottle_rocket(water_frac=0.05, with_fins=True, with_nose=True, inverted=True)
        rocket.location = (0, 0, -0.25)
        rocket.rotation_euler = (math.pi, 0, math.radians(-12))
        rocket.keyframe_insert("location", frame=1)
        rocket.keyframe_insert("rotation_euler", frame=1)
        rocket.location = (0, 0, 0.65)
        rocket.rotation_euler = (math.pi, 0, math.radians(18))
        rocket.keyframe_insert("location", frame=n_frames)
        rocket.keyframe_insert("rotation_euler", frame=n_frames)

        cam = add_camera((0.4, -9.8, 0.25), (0, 0, 0.25), lens=46)

    return scene


def main():
    scenes = TIMELINE["scenes"]
    if SCENE_FILTER == "all":
        indices = list(range(len(scenes)))
    else:
        indices = [int(SCENE_FILTER)]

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
            print(f"[PREVIEW 3D] Scene {idx:02d} ({sc_meta['id']}) -> {out_path}", flush=True)
        else:
            sc_dir = os.path.join(FRAMES_DIR, f"{idx:02d}_{sc_meta['id']}")
            os.makedirs(sc_dir, exist_ok=True)
            scene.render.filepath = os.path.join(sc_dir, "frame_")
            bpy.ops.render.render(animation=True)
            print(f"[FULL 3D] Scene {idx:02d} ({sc_meta['id']}) -> {n_frames} frames", flush=True)


if __name__ == "__main__":
    main()
