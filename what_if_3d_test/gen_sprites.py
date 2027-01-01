#!/usr/bin/env python3
"""Generate crisp 2D-illustrated outlined cartoon character sprites (transparent PNGs)
for placement inside the 3D Blender world (2.5D hybrid TOI-inspired style, original character)."""
import os
from playwright.sync_api import sync_playwright

OUT_DIR = "/home/antigravity/jay312008/cartoon-short-studio/what_if_3d_test/sprites"
os.makedirs(OUT_DIR, exist_ok=True)

INK = "#1A1840"
SKIN = "#FAF3EE"
SKIN_SHADE = "#EBDCE2"
HOODIE = "#0E9F87"        # Original emerald-teal hoodie (distinct from TOI's blue)
HOODIE_DARK = "#087362"
HOODIE_HI = "#2CC5AB"
STRING = "#FFE082"        # Warm cream-gold drawstrings
PANTS = "#262B44"
SHOE = "#F4F6FA"
SHOE_SOLE = "#FF6B57"
BACKPACK = "#E85D4A"      # Coral-red backpack


def front_walk_svg(phase: int, expression: str = "neutral") -> str:
    # 4-frame walk cycle: leg/arm offsets and gentle bob
    bob = [0, -10, 0, -10][phase]
    l_leg_y = [0, -18, 0, 12][phase]
    r_leg_y = [0, 12, 0, -18][phase]
    l_arm_rot = [8, -12, -8, 14][phase]
    r_arm_rot = [-8, 14, 8, -12][phase]

    # Expression tweaks
    if expression == "worried":
        brow_l = "M 412 292 Q 445 278 475 288"
        brow_r = "M 549 288 Q 579 278 612 292"
        mouth = "M 484 405 Q 512 396 540 405"
        sweat = """
          <path d="M 400 225 Q 390 250 400 256 Q 410 250 400 225 Z" fill="#9EE6FF" stroke="#1A1840" stroke-width="5"/>
          <path d="M 442 205 Q 434 226 442 232 Q 450 226 442 205 Z" fill="#9EE6FF" stroke="#1A1840" stroke-width="5"/>
          <path d="M 596 220 Q 587 244 596 250 Q 605 244 596 220 Z" fill="#9EE6FF" stroke="#1A1840" stroke-width="5"/>
          <path d="M 632 270 Q 624 292 632 298 Q 640 292 632 270 Z" fill="#9EE6FF" stroke="#1A1840" stroke-width="5"/>
        """
    elif expression == "shocked":
        brow_l = "M 410 272 Q 445 256 476 270"
        brow_r = "M 548 270 Q 579 256 614 272"
        mouth = '<ellipse cx="512" cy="408" rx="26" ry="20" fill="#2A1C4A" stroke="#1A1840" stroke-width="8"/>'
        sweat = """
          <path d="M 388 232 Q 376 264 388 272 Q 400 264 388 232 Z" fill="#9EE6FF" stroke="#1A1840" stroke-width="6"/>
          <path d="M 636 238 Q 625 266 636 274 Q 647 266 636 238 Z" fill="#9EE6FF" stroke="#1A1840" stroke-width="6"/>
        """
    else:
        brow_l = "M 416 286 Q 446 276 474 284"
        brow_r = "M 550 284 Q 578 276 608 286"
        mouth = "M 488 400 Q 512 414 536 400"
        sweat = ""

    mouth_el = mouth if mouth.startswith("<") else f'<path d="{mouth}" fill="none" stroke="{INK}" stroke-width="11" stroke-linecap="round"/>'

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">
  <g transform="translate(0, {bob})">
    <!-- Legs -->
    <g transform="translate(0, {l_leg_y})">
      <rect x="424" y="700" width="66" height="210" rx="26" fill="{PANTS}" stroke="{INK}" stroke-width="14"/>
      <path d="M 414 892 Q 414 868 456 868 L 496 868 Q 502 918 486 926 L 414 926 Q 400 914 414 892 Z" fill="{SHOE}" stroke="{INK}" stroke-width="13"/>
      <line x1="414" y1="914" x2="492" y2="914" stroke="{SHOE_SOLE}" stroke-width="9" stroke-linecap="round"/>
    </g>
    <g transform="translate(0, {r_leg_y})">
      <rect x="534" y="700" width="66" height="210" rx="26" fill="{PANTS}" stroke="{INK}" stroke-width="14"/>
      <path d="M 528 868 L 568 868 Q 610 868 610 892 Q 624 914 610 926 L 538 926 Q 522 918 528 868 Z" fill="{SHOE}" stroke="{INK}" stroke-width="13"/>
      <line x1="532" y1="914" x2="610" y2="914" stroke="{SHOE_SOLE}" stroke-width="9" stroke-linecap="round"/>
    </g>

    <!-- Left Arm -->
    <g transform="rotate({l_arm_rot}, 390, 505)">
      <path d="M 385 480 C 335 510, 326 610, 344 686 L 406 680 C 402 612, 408 545, 424 500 Z" fill="{HOODIE}" stroke="{INK}" stroke-width="14" stroke-linejoin="round"/>
      <path d="M 352 545 L 352 605" stroke="{HOODIE_HI}" stroke-width="10" stroke-linecap="round"/>
      <ellipse cx="372" cy="705" rx="34" ry="30" fill="{SKIN}" stroke="{INK}" stroke-width="13"/>
    </g>

    <!-- Right Arm -->
    <g transform="rotate({r_arm_rot}, 634, 505)">
      <path d="M 639 480 C 689 510, 698 610, 680 686 L 618 680 C 622 612, 616 545, 600 500 Z" fill="{HOODIE}" stroke="{INK}" stroke-width="14" stroke-linejoin="round"/>
      <path d="M 672 545 L 672 605" stroke="{HOODIE_HI}" stroke-width="10" stroke-linecap="round"/>
      <ellipse cx="652" cy="705" rx="34" ry="30" fill="{SKIN}" stroke="{INK}" stroke-width="13"/>
    </g>

    <!-- Torso / Hoodie -->
    <path d="M 392 465 C 392 435, 632 435, 632 465 L 642 715 C 642 742, 382 742, 382 715 Z" fill="{HOODIE}" stroke="{INK}" stroke-width="15" stroke-linejoin="round"/>
    <!-- Hoodie shading -->
    <path d="M 394 655 Q 512 695 630 655 L 634 714 C 634 734, 390 734, 390 714 Z" fill="{HOODIE_DARK}" opacity="0.55"/>
    <!-- Kangaroo pocket -->
    <path d="M 434 610 L 590 610 L 602 686 Q 512 698 422 686 Z" fill="{HOODIE_DARK}" stroke="{INK}" stroke-width="11" stroke-linejoin="round"/>
    <!-- Hood collar -->
    <path d="M 380 448 C 380 400, 644 400, 644 448 C 644 498, 578 522, 512 522 C 446 522, 380 498, 380 448 Z" fill="{HOODIE_DARK}" stroke="{INK}" stroke-width="15"/>
    <!-- Drawstrings -->
    <path d="M 476 495 C 460 535, 488 560, 466 592" fill="none" stroke="{INK}" stroke-width="22" stroke-linecap="round"/>
    <path d="M 476 495 C 460 535, 488 560, 466 592" fill="none" stroke="{STRING}" stroke-width="12" stroke-linecap="round"/>
    <path d="M 548 495 C 564 535, 536 560, 558 592" fill="none" stroke="{INK}" stroke-width="22" stroke-linecap="round"/>
    <path d="M 548 495 C 564 535, 536 560, 558 592" fill="none" stroke="{STRING}" stroke-width="12" stroke-linecap="round"/>

    <!-- Round Head -->
    <circle cx="512" cy="316" r="158" fill="{SKIN}" stroke="{INK}" stroke-width="16"/>
    <!-- Subtle inner cheek/bottom shade -->
    <path d="M 378 362 A 150 150 0 0 0 646 362 A 175 115 0 0 1 378 362 Z" fill="{SKIN_SHADE}" opacity="0.65"/>
    <!-- Soft blush -->
    <ellipse cx="426" cy="378" rx="22" ry="11" fill="#F8A5B0" opacity="0.35"/>
    <ellipse cx="598" cy="378" rx="22" ry="11" fill="#F8A5B0" opacity="0.35"/>

    <!-- Eyes (glossy dark navy with 2 specular highlights) -->
    <ellipse cx="450" cy="342" rx="26" ry="30" fill="{INK}"/>
    <circle cx="441" cy="330" r="9" fill="#FFFFFF"/>
    <circle cx="458" cy="352" r="4.5" fill="#FFFFFF"/>

    <ellipse cx="574" cy="342" rx="26" ry="30" fill="{INK}"/>
    <circle cx="565" cy="330" r="9" fill="#FFFFFF"/>
    <circle cx="582" cy="352" r="4.5" fill="#FFFFFF"/>

    <!-- Eyebrows -->
    <path d="{brow_l}" fill="none" stroke="{INK}" stroke-width="14" stroke-linecap="round"/>
    <path d="{brow_r}" fill="none" stroke="{INK}" stroke-width="14" stroke-linecap="round"/>

    <!-- Mouth -->
    {mouth_el}
    {sweat}
  </g>
</svg>'''


def side_walk_svg(phase: int) -> str:
    # Side-profile walking right (like screenshot 6!)
    bob = [0, -12, 0, -12][phase]
    l_leg_rot = [24, 5, -24, -5][phase]
    r_leg_rot = [-24, -5, 24, 5][phase]
    arm_rot = [-22, -4, 22, 4][phase]

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">
  <g transform="translate(0, {bob})">
    <!-- Back Leg -->
    <g transform="rotate({r_leg_rot}, 500, 690)">
      <rect x="470" y="690" width="60" height="215" rx="24" fill="#1C2036" stroke="{INK}" stroke-width="14"/>
      <path d="M 465 890 L 555 890 Q 574 912 560 926 L 465 926 Z" fill="#DDE2EC" stroke="{INK}" stroke-width="13"/>
    </g>

    <!-- Backpack -->
    <rect x="372" y="472" width="84" height="186" rx="30" fill="{BACKPACK}" stroke="{INK}" stroke-width="14"/>
    <rect x="386" y="510" width="22" height="90" rx="10" fill="#FF8C7A" opacity="0.7"/>

    <!-- Front Leg -->
    <g transform="rotate({l_leg_rot}, 500, 690)">
      <rect x="472" y="690" width="62" height="215" rx="24" fill="{PANTS}" stroke="{INK}" stroke-width="14"/>
      <path d="M 468 890 L 564 890 Q 584 912 570 926 L 468 926 Z" fill="{SHOE}" stroke="{INK}" stroke-width="13"/>
      <line x1="472" y1="914" x2="564" y2="914" stroke="{SHOE_SOLE}" stroke-width="9" stroke-linecap="round"/>
    </g>

    <!-- Torso / Hoodie (Side) -->
    <path d="M 432 460 C 432 428, 578 428, 586 465 L 592 706 C 592 732, 424 732, 424 706 Z" fill="{HOODIE}" stroke="{INK}" stroke-width="15" stroke-linejoin="round"/>
    <path d="M 426 445 C 426 404, 586 404, 586 445 C 586 485, 535 504, 498 504 C 460 504, 426 485, 426 445 Z" fill="{HOODIE_DARK}" stroke="{INK}" stroke-width="14"/>
    <!-- Drawstring -->
    <path d="M 556 492 C 574 530, 558 564, 576 592" fill="none" stroke="{INK}" stroke-width="20" stroke-linecap="round"/>
    <path d="M 556 492 C 574 530, 558 564, 576 592" fill="none" stroke="{STRING}" stroke-width="10" stroke-linecap="round"/>

    <!-- Swinging Arm -->
    <g transform="rotate({arm_rot}, 500, 505)">
      <path d="M 466 495 L 534 495 L 540 676 L 474 676 Z" rx="28" fill="{HOODIE}" stroke="{INK}" stroke-width="14" stroke-linejoin="round"/>
      <line x1="504" y1="538" x2="504" y2="608" stroke="{HOODIE_HI}" stroke-width="10" stroke-linecap="round"/>
      <ellipse cx="508" cy="702" rx="34" ry="30" fill="{SKIN}" stroke="{INK}" stroke-width="13"/>
    </g>

    <!-- Round Head (Side 3/4) -->
    <circle cx="516" cy="316" r="154" fill="{SKIN}" stroke="{INK}" stroke-width="16"/>
    <path d="M 390 364 A 146 146 0 0 0 644 364 A 168 110 0 0 1 390 364 Z" fill="{SKIN_SHADE}" opacity="0.65"/>

    <!-- Side Eye & Brow -->
    <ellipse cx="602" cy="338" rx="22" ry="28" fill="{INK}"/>
    <circle cx="596" cy="327" r="8" fill="#FFFFFF"/>
    <circle cx="609" cy="348" r="4" fill="#FFFFFF"/>
    <path d="M 566 284 Q 596 274 628 286" fill="none" stroke="{INK}" stroke-width="13" stroke-linecap="round"/>
    <path d="M 596 402 Q 618 408 634 398" fill="none" stroke="{INK}" stroke-width="11" stroke-linecap="round"/>
  </g>
</svg>'''


def main():
    svgs = {}
    for p in range(4):
        svgs[f"hero_front_walk_{p}.png"] = front_walk_svg(p, "neutral")
        svgs[f"hero_side_walk_{p}.png"] = side_walk_svg(p)
    svgs["hero_worried.png"] = front_walk_svg(0, "worried")
    svgs["hero_shocked.png"] = front_walk_svg(0, "shocked")

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1024, "height": 1024})
        for fname, svg in svgs.items():
            page.set_content(f'<html><body style="margin:0;background:transparent;">{svg}</body></html>')
            out_path = os.path.join(OUT_DIR, fname)
            page.screenshot(path=out_path, omit_background=True)
        browser.close()
    print(f"Generated {len(svgs)} crisp 2D character sprites in {OUT_DIR}")


if __name__ == "__main__":
    main()
