#!/usr/bin/env python3
"""Blender 4.0 EEVEE 2.5D Hybrid Style Test (10 seconds, 16:9 1280x720 @ 24fps).
Warm sunlit Mediterranean 3D environment + crisp 2D-illustrated outlined character cutouts
casting real 3D shadows, with shallow Depth of Field (TOI-Histoire inspired, original hero)."""
import bpy
import math
import os
import sys
from mathutils import Vector

BASE_DIR = "/home/antigravity/jay312008/cartoon-short-studio/what_if_3d_test"
SPRITE_DIR = os.path.join(BASE_DIR, "sprites")
OUT_FRAMES = os.path.join(BASE_DIR, "frames_10s")
OUT_PREVIEW = os.path.join(BASE_DIR, "preview_4shot")
os.makedirs(OUT_FRAMES, exist_ok=True)
os.makedirs(OUT_PREVIEW, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def setup_render(width=1280, height=720, samples=16):
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE'
    sc.eevee.taa_render_samples = samples
    sc.eevee.use_gtao = True
    sc.eevee.gtao_distance = 1.2
    sc.eevee.use_bloom = True
    sc.eevee.bloom_intensity = 0.08
    sc.eevee.bloom_threshold = 0.85
    sc.eevee.use_soft_shadows = True
    sc.eevee.shadow_cube_size = '1024'
    sc.eevee.shadow_cascade_size = '2048'
    sc.render.resolution_x = width
    sc.render.resolution_y = height
    sc.render.resolution_percentage = 100
    sc.render.fps = 24
    sc.render.image_settings.file_format = 'JPEG'
    sc.render.image_settings.quality = 94
    sc.view_settings.view_transform = 'Standard'
    sc.view_settings.look = 'None'
    sc.view_settings.exposure = -0.18


def make_pbr_mat(name, color, roughness=0.72, metallic=0.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


def make_striped_awning_mat(name, col_a, col_b, stripes=7.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.82
    tex = nt.nodes.new("ShaderNodeTexCoord")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = 'BANDS'
    wave.bands_direction = 'Y'
    wave.inputs["Scale"].default_value = stripes
    wave.inputs["Distortion"].default_value = 0.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = 'CONSTANT'
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*col_a, 1.0)
    ramp.color_ramp.elements[1].position = 0.5
    ramp.color_ramp.elements[1].color = (*col_b, 1.0)
    nt.links.new(tex.outputs["Object"], wave.inputs["Vector"])
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def make_tile_mat(name, col_tile, col_mortar, scale=4.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.78
    tex = nt.nodes.new("ShaderNodeTexCoord")
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = scale
    brick.inputs["Mortar Size"].default_value = 0.025
    brick.inputs["Mortar Smooth"].default_value = 0.1
    brick.inputs["Color1"].default_value = (*col_tile, 1.0)
    brick.inputs["Color2"].default_value = (col_tile[0]*0.93, col_tile[1]*0.92, col_tile[2]*0.90, 1.0)
    brick.inputs["Mortar"].default_value = (*col_mortar, 1.0)
    nt.links.new(tex.outputs["Object"], brick.inputs["Vector"])
    nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def make_sprite_mat(name, img_path):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.blend_method = 'CLIP'
    mat.shadow_method = 'CLIP'
    mat.alpha_threshold = 0.4
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(img_path, check_existing=True)
    # Mix slight warm lighting with emission so 2D cartoon ink stays crisp & vibrant
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    bsdf.inputs["Roughness"].default_value = 1.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.0
    bsdf.inputs["Emission Strength"].default_value = 1.05
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def add_box(name, loc, scale, mat, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(mat)
    return obj


def add_cyl(name, loc, radius, depth, mat, rot=(0, 0, 0), verts=16):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(mat)
    return obj


def setup_world_and_lighting():
    sc = bpy.context.scene
    world = bpy.data.worlds.new("WarmMediterraneanSky")
    sc.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.05
    # Warm horizon to soft cerulean sky gradient
    tex = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.98, 0.88, 0.74, 1.0)
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = (0.56, 0.78, 0.96, 1.0)
    nt.links.new(tex.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Golden-hour directional Sun casting long diagonal shadows across the boulevard
    sun_data = bpy.data.lights.new("GoldenSun", type='SUN')
    sun_data.energy = 4.2
    sun_data.color = (1.0, 0.91, 0.76)
    sun_data.angle = math.radians(2.2)
    sun_obj = bpy.data.objects.new("GoldenSun", sun_data)
    sc.collection.objects.link(sun_obj)
    sun_obj.rotation_euler = (math.radians(52), math.radians(-18), math.radians(34))


def build_mediterranean_street():
    # Materials
    m_road = make_pbr_mat("RoadAsphalt", (0.46, 0.40, 0.42), roughness=0.88)
    m_paint = make_pbr_mat("RoadPaint", (0.96, 0.94, 0.90), roughness=0.65)
    m_curb = make_pbr_mat("CurbStone", (0.86, 0.78, 0.66), roughness=0.80)
    m_sidewalk = make_tile_mat("SidewalkTiles", (0.90, 0.76, 0.58), (0.68, 0.54, 0.42), scale=1.8)
    m_wood_door = make_pbr_mat("WoodDoor", (0.48, 0.24, 0.16), roughness=0.72)
    m_shutter = make_pbr_mat("WoodShutter", (0.42, 0.22, 0.14), roughness=0.75)
    m_iron = make_pbr_mat("DarkIron", (0.14, 0.22, 0.20), roughness=0.45, metallic=0.4)
    m_lamp_glow = make_pbr_mat("LampGlow", (1.0, 0.95, 0.80), roughness=0.2)
    m_trunk = make_pbr_mat("PalmTrunk", (0.46, 0.32, 0.20), roughness=0.90)
    m_leaf = make_pbr_mat("PalmLeaf", (0.28, 0.52, 0.24), roughness=0.68)
    m_window_glass = make_pbr_mat("WindowGlass", (0.28, 0.38, 0.48), roughness=0.18)

    wall_colors = [
        ("StuccoCream", (0.95, 0.88, 0.76)),
        ("StuccoOchre", (0.92, 0.74, 0.44)),
        ("StuccoPeach", (0.93, 0.76, 0.64)),
        ("StuccoSage", (0.78, 0.84, 0.76)),
        ("StuccoTerracotta", (0.86, 0.58, 0.46)),
    ]
    wall_mats = [make_pbr_mat(n, c, roughness=0.84) for n, c in wall_colors]

    awning_mats = [
        make_striped_awning_mat("AwningCoral", (0.92, 0.38, 0.24), (0.98, 0.96, 0.92), 6.5),
        make_striped_awning_mat("AwningMustard", (0.96, 0.74, 0.20), (0.98, 0.96, 0.92), 6.5),
        make_striped_awning_mat("AwningBerry", (0.72, 0.28, 0.46), (0.98, 0.96, 0.92), 6.5),
        make_striped_awning_mat("AwningTeal", (0.18, 0.56, 0.52), (0.98, 0.96, 0.92), 6.5),
    ]

    # Road (along Y axis from Y=-12 to Y=70)
    add_box("Road", (0, 28, -0.05), (7.6, 86, 0.1), m_road)
    # Crosswalk stripes at Y=6
    for i in range(-3, 4):
        add_box(f"Crosswalk_{i}", (i * 0.95, 6.0, 0.006), (0.48, 2.2, 0.012), m_paint)
    # Dashed road center lines
    for y in range(-6, 60, 5):
        if 3 <= y <= 9:
            continue
        add_box(f"Dash_{y}", (0, y, 0.006), (0.16, 2.2, 0.012), m_paint)

    # Raised tiled sidewalks on left (X=-5.8) and right (X=+5.8)
    add_box("Sidewalk_L", (-5.8, 28, 0.06), (4.0, 86, 0.14), m_sidewalk)
    add_box("Sidewalk_R", (5.8, 28, 0.06), (4.0, 86, 0.14), m_sidewalk)
    add_box("Curb_L", (-3.85, 28, 0.08), (0.18, 86, 0.18), m_curb)
    add_box("Curb_R", (3.85, 28, 0.08), (0.18, 86, 0.18), m_curb)

    # Buildings lining both sides of the boulevard
    for side in (-1, 1):
        for idx in range(9):
            y_pos = -4.0 + idx * 7.2
            b_h = 7.4 + (idx % 3) * 1.4
            b_w = 5.0
            b_d = 7.0
            x_center = side * 10.2
            wall_m = wall_mats[(idx + (0 if side == -1 else 2)) % len(wall_mats)]
            add_box(f"Bldg_{side}_{idx}", (x_center, y_pos, b_h / 2), (b_w, b_d, b_h), wall_m)
            # Roof trim
            add_box(f"RoofTrim_{side}_{idx}", (x_center - side * 0.1, y_pos, b_h + 0.12), (b_w + 0.3, b_d + 0.1, 0.25), m_curb)

            face_x = side * 7.7
            # Ground-floor door + 2 shuttered windows
            add_box(f"Door_{side}_{idx}", (face_x - side * 0.05, y_pos - 1.8, 1.35), (0.16, 1.3, 2.45), m_wood_door)
            for w_off in (0.6, 2.4):
                add_box(f"Win_{side}_{idx}_{w_off}", (face_x - side * 0.05, y_pos + w_off, 1.75), (0.16, 1.25, 1.45), m_shutter)
            # Striped awnings above door and windows
            for a_i, a_off in enumerate((-1.8, 0.6, 2.4)):
                awn_m = awning_mats[(idx + a_i) % len(awning_mats)]
                awn_x = face_x - side * 0.55
                add_box(f"Awning_{side}_{idx}_{a_i}", (awn_x, y_pos + a_off, 2.75), (1.15, 1.65, 0.08), awn_m,
                        rot=(0, side * math.radians(-22), 0))
                # Support rods
                for r_off in (-0.7, 0.7):
                    add_cyl(f"Rod_{side}_{idx}_{a_i}_{r_off}", (face_x - side * 0.35, y_pos + a_off + r_off, 2.48),
                            0.02, 0.85, m_iron, rot=(0, side * math.radians(48), 0), verts=8)

            # Upper-floor windows
            for u_off in (-1.8, 0.6, 2.4):
                add_box(f"UpWin_{side}_{idx}_{u_off}", (face_x - side * 0.05, y_pos + u_off, 4.9), (0.14, 1.1, 1.45), m_window_glass)
                add_box(f"UpFrame_{side}_{idx}_{u_off}", (face_x - side * 0.12, y_pos + u_off, 4.15), (0.28, 1.3, 0.14), m_curb)

    # Palm trees & vintage street lamps along the sidewalks
    for side in (-1, 1):
        for p_idx, y_pos in enumerate((2.0, 12.5, 23.0, 34.0, 45.0)):
            px = side * 4.55
            # Palm trunk (3 tilted segments)
            add_cyl(f"PalmTrunk_{side}_{p_idx}", (px, y_pos, 2.8), 0.20, 5.6, m_trunk,
                    rot=(math.radians(3), side * math.radians(-4), 0), verts=10)
            # Palm fronds
            top = Vector((px - side * 0.2, y_pos + 0.15, 5.55))
            for f_i in range(7):
                ang = f_i * (2 * math.pi / 7)
                fx = top.x + math.cos(ang) * 1.15
                fy = top.y + math.sin(ang) * 1.15
                add_box(f"Frond_{side}_{p_idx}_{f_i}", (fx, fy, top.z - 0.12), (2.2, 0.42, 0.06), m_leaf,
                        rot=(0, math.radians(18), ang))

        # Vintage dark-green street lamps
        for l_idx, y_pos in enumerate((7.5, 18.0, 29.0, 40.0)):
            lx = side * 4.25
            add_cyl(f"LampBase_{side}_{l_idx}", (lx, y_pos, 0.35), 0.16, 0.7, m_iron, verts=10)
            add_cyl(f"LampPost_{side}_{l_idx}", (lx, y_pos, 2.1), 0.065, 3.6, m_iron, verts=10)
            add_box(f"LampHead_{side}_{l_idx}", (lx, y_pos, 4.05), (0.34, 0.34, 0.48), m_lamp_glow)
            add_box(f"LampCap_{side}_{l_idx}", (lx, y_pos, 4.35), (0.44, 0.44, 0.10), m_iron)

    # Overhead festive bunting banners across the street
    flag_cols = [
        make_pbr_mat("FlagRed", (0.90, 0.34, 0.28), 0.75),
        make_pbr_mat("FlagYellow", (0.96, 0.78, 0.24), 0.75),
        make_pbr_mat("FlagTeal", (0.22, 0.68, 0.62), 0.75),
        make_pbr_mat("FlagCream", (0.98, 0.94, 0.86), 0.75),
    ]
    for b_y in (10.0, 22.0, 35.0):
        for f_i in range(-6, 7):
            fx = f_i * 1.05
            sag = 0.025 * (36 - f_i * f_i)
            add_box(f"Bunting_{b_y}_{f_i}", (fx, b_y, 6.2 - sag), (0.68, 0.04, 0.58), flag_cols[abs(f_i) % len(flag_cols)])


def create_character_plane(name, img_path, height=1.82):
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, 0, 0))
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (height, height, 1.0)
    # Stand upright facing -Y (front camera)
    obj.rotation_euler = (math.radians(90), 0, 0)
    mat = make_sprite_mat(f"Mat_{name}", img_path)
    obj.data.materials.append(mat)
    return obj


def set_camera_look_at(cam, loc, target, lens=42.0, dof_dist=None, fstop=2.8):
    cam.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    cam.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = lens
    if dof_dist is not None:
        cam.data.dof.use_dof = True
        cam.data.dof.focus_distance = dof_dist
        cam.data.dof.aperture_fstop = fstop
    else:
        cam.data.dof.use_dof = False


def render_10s_test(mode="preview", start_frame=0, end_frame=240, step=1):
    clear_scene()
    setup_render(width=1280, height=720, samples=8 if mode == "full" else 16)
    setup_world_and_lighting()
    build_mediterranean_street()

    # Camera
    cam_data = bpy.data.cameras.new("MainCam")
    cam = bpy.data.objects.new("MainCam", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam

    # Pre-load sprite materials
    front_mats = [make_sprite_mat(f"Front_{i}", os.path.join(SPRITE_DIR, f"hero_front_walk_{i}.png")) for i in range(4)]
    side_mats = [make_sprite_mat(f"Side_{i}", os.path.join(SPRITE_DIR, f"hero_side_walk_{i}.png")) for i in range(4)]
    worried_mat = make_sprite_mat("Worried", os.path.join(SPRITE_DIR, "hero_worried.png"))
    shocked_mat = make_sprite_mat("Shocked", os.path.join(SPRITE_DIR, "hero_shocked.png"))

    hero = create_character_plane("Hero", os.path.join(SPRITE_DIR, "hero_front_walk_0.png"), height=1.85)

    sc = bpy.context.scene

    def set_hero_mat(m):
        hero.data.materials.clear()
        hero.data.materials.append(m)

    if mode == "preview":
        # Render 4 crisp keyframe stills covering all 3 shots for instant visual QA
        shots = [
            ("shot1_wide_street.jpg", (0.0, 2.8, 0.94), (math.radians(90), 0, 0), front_mats[1],
             (0.0, -3.2, 2.15), (0.0, 6.0, 1.35), 36.0, 6.0, 4.0),
            ("shot2_side_awnings.jpg", (5.4, 10.0, 1.05), (math.radians(90), 0, math.radians(-90)), side_mats[0],
             (1.3, 10.0, 1.35), (7.5, 10.0, 1.55), 44.0, 4.1, 3.2),
            ("shot3_closeup_worried.jpg", (0.0, 2.5, 0.94), (math.radians(90), 0, 0), worried_mat,
             (0.18, 0.15, 1.38), (0.0, 2.5, 1.28), 58.0, 2.35, 2.2),
            ("shot4_closeup_shocked.jpg", (0.0, 2.5, 0.94), (math.radians(90), 0, 0), shocked_mat,
             (-0.15, 0.45, 1.36), (0.0, 2.5, 1.28), 64.0, 2.05, 2.0),
        ]
        for fname, h_loc, h_rot, h_mat, c_loc, c_tgt, lens, dof_d, fstop in shots:
            hero.location = Vector(h_loc)
            hero.rotation_euler = h_rot
            set_hero_mat(h_mat)
            set_camera_look_at(cam, c_loc, c_tgt, lens=lens, dof_dist=dof_d, fstop=fstop)
            sc.render.filepath = os.path.join(OUT_PREVIEW, fname)
            bpy.ops.render.render(write_still=True)
        print("PREVIEW_DONE")
        return

    # Full 10-second render (240 frames @ 24fps), supports parallel frame slices & step
    total_frames = 240
    f_start = max(0, start_frame)
    f_end = min(total_frames, end_frame)
    for f in range(f_start, f_end, step):
        out_path = os.path.join(OUT_FRAMES, f"frame_{f:04d}.jpg")
        if os.path.exists(out_path):
            continue
        t = f / 24.0
        if f < 84:
            # Shot 1 (0.0 - 3.5s): Wide boulevard establishing shot, hero walks forward down road
            u = f / 83.0
            hy = 5.6 - u * 3.8
            hero.location = Vector((0.0, hy, 0.94))
            hero.rotation_euler = (math.radians(90), 0, 0)
            set_hero_mat(front_mats[(f // 4) % 4])
            cy = -2.8 - u * 0.6
            set_camera_look_at(cam, (0.0, cy, 2.15), (0.0, hy + 2.5, 1.30), lens=36.0, dof_dist=(hy - cy), fstop=4.0)
        elif f < 168:
            # Shot 2 (3.5 - 7.0s): Side-tracking walk past striped awnings & shutters
            u = (f - 84) / 83.0
            hy = 7.2 + u * 6.5
            hero.location = Vector((5.4, hy, 1.05))
            hero.rotation_euler = (math.radians(90), 0, math.radians(-90))
            set_hero_mat(side_mats[(f // 4) % 4])
            set_camera_look_at(cam, (1.35, hy - 0.15, 1.36), (7.5, hy, 1.52), lens=44.0, dof_dist=4.05, fstop=3.2)
        else:
            # Shot 3 (7.0 - 10.0s): Shallow-DoF medium close-up, slow push-in, worried -> shocked!
            u = (f - 168) / 71.0
            hero.location = Vector((0.0, 2.5, 0.94))
            hero.rotation_euler = (math.radians(90), 0, 0)
            set_hero_mat(worried_mat if u < 0.55 else shocked_mat)
            cy = 0.05 + u * 0.45
            set_camera_look_at(cam, (0.14 * (1 - u), cy, 1.38), (0.0, 2.5, 1.28),
                               lens=56.0 + u * 8.0, dof_dist=(2.5 - cy), fstop=2.0)

        sc.render.filepath = out_path
        bpy.ops.render.render(write_still=True)
        if (f + 1) % 20 == 0:
            print(f"[WHAT-IF-3D TEST] Rendered frame {f+1}/{total_frames}", flush=True)
    print(f"SLICE_DONE {f_start}-{f_end}")


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    mode = argv[0] if len(argv) >= 1 and argv[0] in ("preview", "full") else "preview"
    s_f = int(argv[1]) if len(argv) >= 2 else 0
    e_f = int(argv[2]) if len(argv) >= 3 else 240
    st = int(argv[3]) if len(argv) >= 4 else 1
    render_10s_test(mode, s_f, e_f, st)
