#!/usr/bin/env python3
"""Generate full-quality 2D-illustrated outlined character sprites (hero + 4 distinct NPCs)
with 4-frame animated walk cycles (swinging arms, swinging legs, sneakers, outfits, hair/hats)."""
import os
from playwright.sync_api import sync_playwright

OUT_DIR = "/home/antigravity/jay312008/cartoon-short-studio/what_if_threejs_20s/sprites"
os.makedirs(OUT_DIR, exist_ok=True)

INK = "#1A1840"
SKIN = "#FAF3EE"
SKIN_SHADE = "#EBDCE2"

CHARACTERS = {
    "hero": {
        "hoodie": "#0E9F87", "dark": "#087362", "hi": "#2CC5AB",
        "string": "#FFE082", "pants": "#262B44", "shoe": "#F4F6FA", "sole": "#FF6B57",
        "pack": "#E85D4A", "hair": None,
    },
    "npc1": {
        "hoodie": "#E85D4A", "dark": "#B83D2D", "hi": "#FF8878",
        "string": "#FFF3D1", "pants": "#2E3554", "shoe": "#FFFFFF", "sole": "#2E3554",
        "pack": "#3B82F6", "hair": "#4A2E1F",
    },
    "npc2": {
        "hoodie": "#F2B134", "dark": "#C48719", "hi": "#FFD470",
        "string": "#FFFFFF", "pants": "#3A324C", "shoe": "#F8FAFC", "sole": "#E85D4A",
        "pack": "#10B981", "hair": "#261E33",
    },
    "npc3": {
        "hoodie": "#5C7CFA", "dark": "#3B5BDB", "hi": "#91A7FF",
        "string": "#FFE066", "pants": "#23293F", "shoe": "#F1F5F9", "sole": "#5C7CFA",
        "pack": "#F59E0B", "hair": "#7C4D2B",
    },
    "npc4": {
        "hoodie": "#D9538F", "dark": "#A83268", "hi": "#F48CB8",
        "string": "#FFF0F6", "pants": "#2B2D42", "shoe": "#FFFFFF", "sole": "#D9538F",
        "pack": "#6366F1", "hair": "#3D2314",
    },
}


def front_svg(cfg, phase: int, expression: str = "neutral", floating: bool = False) -> str:
    bob = [0, -10, 0, -10][phase] if not floating else [0, -8, 4, -6][phase]
    l_leg_y = [0, -20, 0, 14][phase] if not floating else [-18, -8, -22, -10][phase]
    r_leg_y = [0, 14, 0, -20][phase] if not floating else [-10, -22, -8, -18][phase]
    l_arm_rot = [12, -16, -12, 16][phase] if not floating else [115, 130, 108, 125][phase]
    r_arm_rot = [-12, 16, 12, -16][phase] if not floating else [-115, -130, -108, -125][phase]

    if expression == "worried":
        brow_l = "M 412 292 Q 445 278 475 288"
        brow_r = "M 549 288 Q 579 278 612 292"
        mouth = f'<path d="M 484 405 Q 512 396 540 405" fill="none" stroke="{INK}" stroke-width="11" stroke-linecap="round"/>'
        sweat = """
          <path d="M 400 225 Q 390 250 400 256 Q 410 250 400 225 Z" fill="#9EE6FF" stroke="#1A1840" stroke-width="5"/>
          <path d="M 596 220 Q 587 244 596 250 Q 605 244 596 220 Z" fill="#9EE6FF" stroke="#1A1840" stroke-width="5"/>
        """
    elif expression == "shocked":
        brow_l = "M 410 272 Q 445 256 476 270"
        brow_r = "M 548 270 Q 579 256 614 272"
        mouth = f'<ellipse cx="512" cy="408" rx="26" ry="20" fill="#2A1C4A" stroke="{INK}" stroke-width="8"/>'
        sweat = """
          <path d="M 388 232 Q 376 264 388 272 Q 400 264 388 232 Z" fill="#9EE6FF" stroke="#1A1840" stroke-width="6"/>
          <path d="M 636 238 Q 625 266 636 274 Q 647 266 636 238 Z" fill="#9EE6FF" stroke="#1A1840" stroke-width="6"/>
        """
    else:
        brow_l = "M 416 286 Q 446 276 474 284"
        brow_r = "M 550 284 Q 578 276 608 286"
        mouth = f'<path d="M 488 400 Q 512 414 536 400" fill="none" stroke="{INK}" stroke-width="11" stroke-linecap="round"/>'
        sweat = ""

    hair_svg = ""
    if cfg["hair"]:
        hair_svg = f'<path d="M 360 290 C 362 170, 662 170, 664 290 C 610 245, 414 245, 360 290 Z" fill="{cfg["hair"]}" stroke="{INK}" stroke-width="14" stroke-linejoin="round"/>'

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="768" height="768" viewBox="0 0 1024 1024">
  <g transform="translate(0, {bob})">
    <g transform="translate(0, {l_leg_y})">
      <rect x="424" y="700" width="66" height="215" rx="26" fill="{cfg["pants"]}" stroke="{INK}" stroke-width="14"/>
      <path d="M 414 898 Q 414 874 456 874 L 496 874 Q 502 924 486 932 L 414 932 Q 400 920 414 898 Z" fill="{cfg["shoe"]}" stroke="{INK}" stroke-width="13"/>
      <line x1="414" y1="920" x2="492" y2="920" stroke="{cfg["sole"]}" stroke-width="9" stroke-linecap="round"/>
    </g>
    <g transform="translate(0, {r_leg_y})">
      <rect x="534" y="700" width="66" height="215" rx="26" fill="{cfg["pants"]}" stroke="{INK}" stroke-width="14"/>
      <path d="M 528 874 L 568 874 Q 610 874 610 898 Q 624 920 610 932 L 538 932 Q 522 924 528 874 Z" fill="{cfg["shoe"]}" stroke="{INK}" stroke-width="13"/>
      <line x1="532" y1="920" x2="610" y2="920" stroke="{cfg["sole"]}" stroke-width="9" stroke-linecap="round"/>
    </g>
    <g transform="rotate({l_arm_rot}, 390, 505)">
      <path d="M 385 480 C 335 510, 326 610, 344 686 L 406 680 C 402 612, 408 545, 424 500 Z" fill="{cfg["hoodie"]}" stroke="{INK}" stroke-width="14" stroke-linejoin="round"/>
      <path d="M 352 545 L 352 605" stroke="{cfg["hi"]}" stroke-width="10" stroke-linecap="round"/>
      <ellipse cx="372" cy="705" rx="34" ry="30" fill="{SKIN}" stroke="{INK}" stroke-width="13"/>
    </g>
    <g transform="rotate({r_arm_rot}, 634, 505)">
      <path d="M 639 480 C 689 510, 698 610, 680 686 L 618 680 C 622 612, 616 545, 600 500 Z" fill="{cfg["hoodie"]}" stroke="{INK}" stroke-width="14" stroke-linejoin="round"/>
      <path d="M 672 545 L 672 605" stroke="{cfg["hi"]}" stroke-width="10" stroke-linecap="round"/>
      <ellipse cx="652" cy="705" rx="34" ry="30" fill="{SKIN}" stroke="{INK}" stroke-width="13"/>
    </g>
    <path d="M 392 465 C 392 435, 632 435, 632 465 L 642 715 C 642 742, 382 742, 382 715 Z" fill="{cfg["hoodie"]}" stroke="{INK}" stroke-width="15" stroke-linejoin="round"/>
    <path d="M 394 655 Q 512 695 630 655 L 634 714 C 634 734, 390 734, 390 714 Z" fill="{cfg["dark"]}" opacity="0.55"/>
    <path d="M 434 610 L 590 610 L 602 686 Q 512 698 422 686 Z" fill="{cfg["dark"]}" stroke="{INK}" stroke-width="11" stroke-linejoin="round"/>
    <path d="M 380 448 C 380 400, 644 400, 644 448 C 644 498, 578 522, 512 522 C 446 522, 380 498, 380 448 Z" fill="{cfg["dark"]}" stroke="{INK}" stroke-width="15"/>
    <path d="M 476 495 C 460 535, 488 560, 466 592" fill="none" stroke="{INK}" stroke-width="22" stroke-linecap="round"/>
    <path d="M 476 495 C 460 535, 488 560, 466 592" fill="none" stroke="{cfg["string"]}" stroke-width="12" stroke-linecap="round"/>
    <path d="M 548 495 C 564 535, 536 560, 558 592" fill="none" stroke="{INK}" stroke-width="22" stroke-linecap="round"/>
    <path d="M 548 495 C 564 535, 536 560, 558 592" fill="none" stroke="{cfg["string"]}" stroke-width="12" stroke-linecap="round"/>
    <circle cx="512" cy="316" r="158" fill="{SKIN}" stroke="{INK}" stroke-width="16"/>
    <path d="M 378 362 A 150 150 0 0 0 646 362 A 175 115 0 0 1 378 362 Z" fill="{SKIN_SHADE}" opacity="0.65"/>
    {hair_svg}
    <ellipse cx="450" cy="342" rx="26" ry="30" fill="{INK}"/>
    <circle cx="441" cy="330" r="9" fill="#FFFFFF"/>
    <circle cx="458" cy="352" r="4.5" fill="#FFFFFF"/>
    <ellipse cx="574" cy="342" rx="26" ry="30" fill="{INK}"/>
    <circle cx="565" cy="330" r="9" fill="#FFFFFF"/>
    <circle cx="582" cy="352" r="4.5" fill="#FFFFFF"/>
    <path d="{brow_l}" fill="none" stroke="{INK}" stroke-width="14" stroke-linecap="round"/>
    <path d="{brow_r}" fill="none" stroke="{INK}" stroke-width="14" stroke-linecap="round"/>
    {mouth}
    {sweat}
  </g>
</svg>'''


def side_svg(cfg, phase: int) -> str:
    bob = [0, -12, 0, -12][phase]
    l_leg_rot = [26, 6, -26, -6][phase]
    r_leg_rot = [-26, -6, 26, 6][phase]
    arm_rot = [-24, -4, 24, 4][phase]
    hair_svg = ""
    if cfg["hair"]:
        hair_svg = f'<path d="M 368 292 C 372 172, 650 172, 656 278 C 580 245, 430 250, 368 292 Z" fill="{cfg["hair"]}" stroke="{INK}" stroke-width="14" stroke-linejoin="round"/>'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="768" height="768" viewBox="0 0 1024 1024">
  <g transform="translate(0, {bob})">
    <g transform="rotate({r_leg_rot}, 500, 690)">
      <rect x="470" y="690" width="60" height="220" rx="24" fill="#1C2036" stroke="{INK}" stroke-width="14"/>
      <path d="M 465 896 L 555 896 Q 574 918 560 932 L 465 932 Z" fill="#DDE2EC" stroke="{INK}" stroke-width="13"/>
    </g>
    <rect x="372" y="472" width="84" height="186" rx="30" fill="{cfg["pack"]}" stroke="{INK}" stroke-width="14"/>
    <g transform="rotate({l_leg_rot}, 500, 690)">
      <rect x="472" y="690" width="62" height="220" rx="24" fill="{cfg["pants"]}" stroke="{INK}" stroke-width="14"/>
      <path d="M 468 896 L 564 896 Q 584 918 570 932 L 468 932 Z" fill="{cfg["shoe"]}" stroke="{INK}" stroke-width="13"/>
      <line x1="472" y1="920" x2="564" y2="920" stroke="{cfg["sole"]}" stroke-width="9" stroke-linecap="round"/>
    </g>
    <path d="M 432 460 C 432 428, 578 428, 586 465 L 592 706 C 592 732, 424 732, 424 706 Z" fill="{cfg["hoodie"]}" stroke="{INK}" stroke-width="15" stroke-linejoin="round"/>
    <path d="M 426 445 C 426 404, 586 404, 586 445 C 586 485, 535 504, 498 504 C 460 504, 426 485, 426 445 Z" fill="{cfg["dark"]}" stroke="{INK}" stroke-width="14"/>
    <g transform="rotate({arm_rot}, 500, 505)">
      <path d="M 466 495 L 534 495 L 540 676 L 474 676 Z" fill="{cfg["hoodie"]}" stroke="{INK}" stroke-width="14" stroke-linejoin="round"/>
      <line x1="504" y1="538" x2="504" y2="608" stroke="{cfg["hi"]}" stroke-width="10" stroke-linecap="round"/>
      <ellipse cx="508" cy="702" rx="34" ry="30" fill="{SKIN}" stroke="{INK}" stroke-width="13"/>
    </g>
    <circle cx="516" cy="316" r="154" fill="{SKIN}" stroke="{INK}" stroke-width="16"/>
    <path d="M 390 364 A 146 146 0 0 0 644 364 A 168 110 0 0 1 390 364 Z" fill="{SKIN_SHADE}" opacity="0.65"/>
    {hair_svg}
    <ellipse cx="602" cy="338" rx="22" ry="28" fill="{INK}"/>
    <circle cx="596" cy="327" r="8" fill="#FFFFFF"/>
    <circle cx="609" cy="348" r="4" fill="#FFFFFF"/>
    <path d="M 566 284 Q 596 274 628 286" fill="none" stroke="{INK}" stroke-width="13" stroke-linecap="round"/>
    <path d="M 596 402 Q 618 408 634 398" fill="none" stroke="{INK}" stroke-width="11" stroke-linecap="round"/>
  </g>
</svg>'''


def main():
    svgs = {}
    for name, cfg in CHARACTERS.items():
        for p in range(4):
            svgs[f"{name}_front_{p}.png"] = front_svg(cfg, p, "neutral", False)
            svgs[f"{name}_side_{p}.png"] = side_svg(cfg, p)
            svgs[f"{name}_float_{p}.png"] = front_svg(cfg, p, "shocked", True)
    svgs["hero_worried.png"] = front_svg(CHARACTERS["hero"], 0, "worried", False)
    svgs["hero_shocked.png"] = front_svg(CHARACTERS["hero"], 0, "shocked", False)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 768, "height": 768})
        for fname, svg in svgs.items():
            page.set_content(f'<html><body style="margin:0;background:transparent;">{svg}</body></html>')
            page.screenshot(path=os.path.join(OUT_DIR, fname), omit_background=True)
        browser.close()
    print(f"Generated {len(svgs)} full-quality animated sprites (hero + 4 NPCs) in {OUT_DIR}")


if __name__ == "__main__":
    main()
