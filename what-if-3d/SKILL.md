---
name: what-if-3d
description: "Produces 2.5D hybrid What-If animated story videos in Blender + FFmpeg inspired by TOI-Histoire: warm sunlit 3D Blender environments with living city crowds, depth of field, and soft shadows, combined with crisp 2D-illustrated outlined cartoon character cutouts placed inside the 3D world."
---

# What-If 3D Hybrid Animation Skill

This skill produces viral **2.5D hybrid "What If" animated story videos** using **Blender 4.0+ (EEVEE)**, **Playwright/SVG** (for crisp 2D-illustrated character cutouts), **edge-tts** (voiceover + timestamps), and **FFmpeg** (assembly, SFX, music, and MP4 encoding).

Included in this skill package:
- `references/toi_screenshots/` — 10 visual reference screenshots defining the exact lighting, camera framing, 3D environment richness, and 2D-in-3D hybrid aesthetic.
- `references/style_preview_4shot.jpg` — 4-shot style lock preview with our original emerald-hoodie character.
- `scripts/gen_sprites.py` — Vector-crisp 2D character sprite generator (transparent PNGs with thick dark-indigo ink outlines).
- `scripts/build_scene_template.py` — Reusable Blender 4.0 EEVEE Mediterranean boulevard + 2.5D character cutout template.

---

## 1. Visual Style Lock (2.5D Hybrid Architecture)

### A. 3D Environments (Warm Soft-Lit PBR — NO Black Outlines on Buildings)
- **Exterior Boulevard:** Warm Mediterranean/coastal town street with cream, ochre, terracotta, sage, and peach stucco buildings; recessed wooden doors & louvered shutters; **vertical striped fabric awnings** (coral, mustard, berry, teal) with iron support rods; tiled sandstone sidewalks; asphalt road with white crosswalk & dashed lines; palm trees; vintage dark-green street lamps; overhead festive bunting; stone plaza fountains.
- **Cozy Lived-In Interiors:** Warm cream walls with terracotta/sage wainscoting, wooden tables, props (plates, pots, spoons, fridge), hallway coat racks, framed wall art, and sunlit windows.
- **Lighting & Color Management:**
  - `view_transform = 'Standard'`, `exposure = -0.18` (prevents pastel washout and keeps warm Mediterranean colors punchy).
  - Golden-hour directional Sun (`#FFE6BC`, strength `4.2`, soft angle `2.2°`) casting long diagonal shadows across the street.
  - Warm-horizon to cerulean-sky world gradient (`Strength = 1.05`).
  - **Shallow Depth of Field (DoF):** `f/2.0–f/4.0` focused on the active character so backgrounds blur cinematically.

### B. Living City Rule (MANDATORY — Never Empty Streets!)
- **Never render an empty ghost town** unless the story explicitly requires everyone to have vanished.
- Always populate exterior scenes with:
  - **4–10 Background NPCs** (distinct 2D-illustrated outlined citizens in varied outfits: hats, jackets, bags, different hair/heights) walking along both sidewalks or standing near shopfronts/fountains.
  - **City Activity & Props:** Café tables & chairs under awnings, parked scooters/cars, street signs, trash bins, potted plants, and distant pedestrians.

### C. 2D-Illustrated Outlined Character Cutouts in 3D Space
- Characters are rendered at `1024×1024` transparent PNGs via crisp vector SVG (`scripts/gen_sprites.py`) and mapped onto upright 3D planes in Blender (`blend_method = 'CLIP'`, `shadow_method = 'CLIP'`, pure `Emission` strength `1.05` with black `Base Color` so ink outlines stay razor-sharp while casting **real 3D ground shadows**).
- **Original Hero Design:** Round off-white head (`#FAF3EE`), thick dark-indigo ink outline (`#1A1840`), glossy dark-navy oval eyes with 2 white specular highlights, expressive eyebrows/mouth, emerald-teal hoodie (`#0E9F87`) with gold drawstrings, coral-red backpack, dark pants, and sneakers.

### D. Movement-Direction Alignment Rule (No Moonwalking!)
- **Always match sprite facing direction to world-space movement vector:**
  - If the camera is at `+X` looking toward `-X`, moving **screen-right** is `+Y` (or `-Y` if camera is at `-X` looking toward `+X`).
  - Verify on a 2-frame test that a side-profile sprite facing screen-right actually translates toward screen-right! Never let a character slide backwards.
  - Front-facing walk sprites move toward the camera; back-facing walk sprites move away from the camera.

---

## 2. Camera, Framing & Pacing
- **Aspect Ratio:** `16:9` (`1280×720` or `1920×1080`, `24fps` — animated on 2s at `12fps` duplicated to `24fps` for classic cartoon feel & 2× faster renders).
- **Shot Variety (cut every 2.5–4.5s):**
  1. Wide street establishing shot (hero + NPCs walking along the sunlit boulevard)
  2. Side-tracking walk shot (camera tracks smoothly beside hero passing striped awnings & pedestrians)
  3. Medium close-up (chest-up, shallow DoF `f/2.0`, expressive reaction poses: worried, shocked, grinning, thinking)
  4. 2D Insert Card (phone notification screen, sunburst reaction close-up, numeric HUD counter)
  5. Cozy interior conversation/action shot.

---

## 3. Production Pipeline
1. **10-Second Style Test First:** Always render a 10s test clip + 4-shot contact sheet before committing to a full episode.
2. **Audio-First Sync:** Generate energetic narration (`edge-tts`), extract word-level timestamps, build `timeline.json`, and sync every scene cut, pose swap, SFX, and music bed.
3. **Parallel Blender Rendering:** Split frames across multiple Blender workers (`start_frame`, `end_frame`, `step=2`), skipping already-rendered frames so renders are resumable.
4. **FFmpeg Assembly & QA:** Mux frames + voiceover + music/SFX into H.264 `yuv420p` MP4 and inspect a multi-scene QA contact sheet before delivery.
