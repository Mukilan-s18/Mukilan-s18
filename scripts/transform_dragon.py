#!/usr/bin/env python3
import math
import re
import sys
import xml.etree.ElementTree as ET


def extract_keyframe_block(svg: str, name: str) -> str:
    marker = f"@keyframes {name}"
    start = svg.find(marker)
    if start == -1:
        return ""
    brace_open = svg.find("{", start)
    if brace_open == -1:
        return ""
    depth = 1
    idx = brace_open + 1
    while depth > 0 and idx < len(svg):
        if svg[idx] == "{":
            depth += 1
        elif svg[idx] == "}":
            depth -= 1
        idx += 1
    return svg[brace_open + 1 : idx - 1]


def parse_waypoints(kf_body: str):
    pts = []
    for pcts_str, trans in re.findall(r"([^}{]+)\{transform:translate\(([^)]+)\)\}", kf_body):
        coords = [float(v.replace("px", "").strip()) for v in trans.split(",")]
        x, y = coords[0], coords[1]
        for p_str in pcts_str.split(","):
            p_val = float(p_str.replace("%", "").strip())
            pts.append((p_val, x, y))
    pts.sort(key=lambda item: item[0])
    return pts


def build_rotation_keyframes(pts, rot_name: str) -> str:
    if len(pts) < 2:
        return f"@keyframes {rot_name}{{0%,100%{{transform:rotate(0deg)}}}}"

    # Collect raw directional segments (skipping zero-distance pauses)
    segments = []
    for i in range(len(pts) - 1):
        t0, x0, y0 = pts[i]
        t1, x1, y1 = pts[i + 1]
        dx = x1 - x0
        dy = y1 - y0
        if abs(dx) > 0.1 or abs(dy) > 0.1:
            raw_deg = round(math.degrees(math.atan2(dy, dx)))
            segments.append((t0, t1, raw_deg))

    if not segments:
        return f"@keyframes {rot_name}{{0%,100%{{transform:rotate(0deg)}}}}"

    # Snap/unfold angles continuously so turns always take the shortest path (+/-90 deg)
    start_angle = segments[0][2]
    cur_angle = start_angle
    frames = []  # (pct, angle)

    for idx, (t0, t1, target_deg) in enumerate(segments):
        delta = (target_deg - cur_angle + 180) % 360 - 180
        cur_angle += delta

        # Keep straight flight locked onto heading right up until corner approach
        dur = t1 - t0
        turn_in = min(0.08, dur * 0.25)
        hold_end = t1 - min(0.08, dur * 0.25)

        t_start = round(t0 if idx == 0 else t0 + turn_in, 2)
        frames.append((t_start, cur_angle))
        if hold_end > t_start + 0.02:
            frames.append((round(hold_end, 2), cur_angle))

    # Align 100% seamlessly to start_angle mod 360 so loop wraparound never spins
    wraps = round((cur_angle - start_angle) / 360.0)
    end_angle = start_angle + 360 * wraps

    last_t, last_a = frames[-1]
    if last_t < 99.7:
        frames.append((99.7, last_a))
    frames.append((100.0, end_angle))

    # Deduplicate monotonic timestamps
    dedup = {}
    for p, a in frames:
        p_clamped = max(0.0, min(100.0, round(p, 2)))
        dedup[p_clamped] = a
    dedup[0.0] = start_angle

    rules = "".join(f"{p:g}%{{transform:rotate({dedup[p]}deg)}}" for p in sorted(dedup.keys()))
    return f"@keyframes {rot_name}{{{rules}}}"


DRAGON_DEFS = """<defs id="dragon-defs">
  <linearGradient id="dragonGold" x1="0%" y1="0%" x2="100%" y2="100%">
    <stop offset="0%" stop-color="#f7efd2"/>
    <stop offset="40%" stop-color="#ded39e"/>
    <stop offset="78%" stop-color="#9b8042"/>
    <stop offset="100%" stop-color="#544320"/>
  </linearGradient>
  <linearGradient id="dragonArmor" x1="0%" y1="0%" x2="100%" y2="0%">
    <stop offset="0%" stop-color="#2c2313"/>
    <stop offset="55%" stop-color="#544320"/>
    <stop offset="100%" stop-color="#8c7238"/>
  </linearGradient>
  <linearGradient id="dragonScaleDark" x1="0%" y1="0%" x2="0%" y2="100%">
    <stop offset="0%" stop-color="#171a21"/>
    <stop offset="50%" stop-color="#2f2616"/>
    <stop offset="100%" stop-color="#0d1117"/>
  </linearGradient>
  <linearGradient id="wingMembraneTop" x1="0%" y1="100%" x2="60%" y2="0%">
    <stop offset="0%" stop-color="#544320" stop-opacity="0.96"/>
    <stop offset="65%" stop-color="#261f12" stop-opacity="0.92"/>
    <stop offset="100%" stop-color="#0d1117" stop-opacity="0.88"/>
  </linearGradient>
  <linearGradient id="wingMembraneBot" x1="0%" y1="0%" x2="60%" y2="100%">
    <stop offset="0%" stop-color="#544320" stop-opacity="0.96"/>
    <stop offset="65%" stop-color="#261f12" stop-opacity="0.92"/>
    <stop offset="100%" stop-color="#0d1117" stop-opacity="0.88"/>
  </linearGradient>
  <linearGradient id="fireGrad" x1="0%" y1="50%" x2="100%" y2="50%">
    <stop offset="0%" stop-color="#ffffff"/>
    <stop offset="30%" stop-color="#fde68a"/>
    <stop offset="65%" stop-color="#f97316"/>
    <stop offset="100%" stop-color="#dc2626" stop-opacity="0"/>
  </linearGradient>
  <radialGradient id="eyeEmber" cx="50%" cy="50%" r="50%">
    <stop offset="0%" stop-color="#fef08a"/>
    <stop offset="45%" stop-color="#ef4444"/>
    <stop offset="100%" stop-color="#7f1d1d"/>
  </radialGradient>
</defs>"""


# All dragon parts are drawn around local center (0, 0) facing East (+X).
DRAGON_HEAD = """<g class="s s0">
  <g transform="translate(8, 8)">
    <g class="d-rot d-rot-0">
      <!-- Articulated Bat-like Dragon Wings with subtle wingbeat flap -->
      <g>
        <animateTransform attributeName="transform" type="scale" values="1,1; 1,0.72; 1,1" dur="0.52s" repeatCount="indefinite"/>
        <!-- Upper / Left Wing (-Y) -->
        <path d="M 0,-4 C -3,-13 -9,-21 -15,-23 C -16,-17 -21,-16 -27,-14 C -23,-10 -22,-6 -26,-3.5 C -19,-5 -14,-3 -9,-2.5 Z" fill="url(#wingMembraneTop)" stroke="#ded39e" stroke-width="0.55" stroke-linejoin="round"/>
        <path d="M 0,-4 L -9,-16 L -15,-23" fill="none" stroke="url(#dragonGold)" stroke-width="1.45" stroke-linecap="round"/>
        <path d="M -9,-16 L -27,-14 M -9,-16 L -26,-3.5 M -5,-10 L -18,-6" fill="none" stroke="#9b8042" stroke-width="0.65" stroke-linecap="round" opacity="0.9"/>
        <polygon points="-9,-16 -5.5,-18.5 -7,-14" fill="#f7efd2" stroke="#544320" stroke-width="0.3"/>

        <!-- Lower / Right Wing (+Y) -->
        <path d="M 0,4 C -3,13 -9,21 -15,23 C -16,17 -21,16 -27,14 C -23,10 -22,6 -26,3.5 C -19,5 -14,3 -9,2.5 Z" fill="url(#wingMembraneBot)" stroke="#ded39e" stroke-width="0.55" stroke-linejoin="round"/>
        <path d="M 0,4 L -9,16 L -15,23" fill="none" stroke="url(#dragonGold)" stroke-width="1.45" stroke-linecap="round"/>
        <path d="M -9,16 L -27,14 M -9,16 L -26,3.5 M -5,10 L -18,6" fill="none" stroke="#9b8042" stroke-width="0.65" stroke-linecap="round" opacity="0.9"/>
        <polygon points="-9,16 -5.5,18.5 -7,14" fill="#f7efd2" stroke="#544320" stroke-width="0.3"/>
      </g>

      <!-- Armored Neck Base (rounded ball-joint overlap for seamless corner turns) -->
      <path d="M -11,-4.5 L -4,-5.5 L -4,5.5 L -11,4.5 C -14,2.5 -14,-2.5 -11,-4.5 Z" fill="url(#dragonScaleDark)" stroke="#9b8042" stroke-width="0.6"/>
      <path d="M -9.5,-3.2 L -6,-4.2 L -6,4.2 L -9.5,3.2 C -11.5,1.6 -11.5,-1.6 -9.5,-3.2 Z" fill="url(#dragonArmor)" stroke="#ded39e" stroke-width="0.35"/>

      <!-- Forward Dragonfire Breath Stream (+X) -->
      <g transform="translate(11.5, 0)">
        <path d="M 0,-1.4 Q 5,-4.2 12,-1.2 Q 16,0 12,1.2 Q 5,4.2 0,1.4 Z" fill="url(#fireGrad)" opacity="0.95">
          <animate attributeName="d" values="M 0,-1.3 Q 5,-3.6 11,-1.0 Q 15,0 11,1.0 Q 5,3.6 0,1.3 Z; M 0,-1.8 Q 7,-5.2 15,-1.5 Q 19,0 15,1.5 Q 7,5.2 0,1.8 Z; M 0,-1.3 Q 5,-3.6 11,-1.0 Q 15,0 11,1.0 Q 5,3.6 0,1.3 Z" dur="0.45s" repeatCount="indefinite"/>
        </path>
        <ellipse cx="4" cy="0" rx="3.2" ry="0.9" fill="#ffffff" opacity="0.9">
          <animate attributeName="rx" values="2.5;4.5;2.5" dur="0.45s" repeatCount="indefinite"/>
        </ellipse>
      </g>

      <!-- Sculpted Dragon Skull, Jaw & Cheek Horns -->
      <path d="M -6,-5 C -2,-6.8 3,-6 7,-4 L 12.5,-2.2 C 13.8,-1.5 14,-0.5 13.5,0 C 14,0.5 13.8,1.5 12.5,2.2 L 7,4 C 3,6 -2,6.8 -6,5 C -7.5,2.5 -7.5,-2.5 -6,-5 Z" fill="url(#dragonArmor)" stroke="#0d1117" stroke-width="0.7"/>
      <!-- Cheek Spikes & Jaw Armor -->
      <path d="M -3,-5.4 L -7,-8.2 L -5,-3.8 Z" fill="url(#dragonGold)" stroke="#544320" stroke-width="0.4"/>
      <path d="M -3,5.4 L -7,8.2 L -5,3.8 Z" fill="url(#dragonGold)" stroke="#544320" stroke-width="0.4"/>

      <!-- Snout Plate & Nasal Ridge -->
      <path d="M 3,-3.2 L 12,-1.8 C 13.2,-1.1 13.2,1.1 12,1.8 L 3,3.2 C 4.5,1.2 4.5,-1.2 3,-3.2 Z" fill="url(#dragonScaleDark)" stroke="#9b8042" stroke-width="0.5"/>
      <!-- Nasal Horn -->
      <polygon points="8.5,-0.9 13.5,0 8.5,0.9" fill="url(#dragonGold)" stroke="#544320" stroke-width="0.35"/>
      <!-- Nostrils -->
      <circle cx="10.8" cy="-1.2" r="0.45" fill="#f97316"/>
      <circle cx="10.8" cy="1.2" r="0.45" fill="#f97316"/>

      <!-- Swept-back Ridged Antler Horns -->
      <path d="M -1,-3.8 C -5,-7.5 -10,-9.5 -16,-7.5 C -11,-7 -6,-5 -3,-2.5 Z" fill="url(#dragonGold)" stroke="#544320" stroke-width="0.5"/>
      <path d="M -1,3.8 C -5,7.5 -10,9.5 -16,7.5 C -11,7 -6,5 -3,2.5 Z" fill="url(#dragonGold)" stroke="#544320" stroke-width="0.5"/>

      <!-- Central Golden Skull Crest Spines -->
      <polygon points="-7,0 -3.5,-1.6 -2,0 -3.5,1.6" fill="#ded39e" stroke="#544320" stroke-width="0.35"/>
      <polygon points="-2,0 2.5,-1.5 4.2,0 2.5,1.5" fill="#f7efd2" stroke="#544320" stroke-width="0.35"/>

      <!-- Fierce Armored Brow Ridges & Glowing Ruby-Ember Slit Eyes -->
      <path d="M 0,-3.8 L 5.2,-2.7 L 4,-4.4 Z" fill="#ded39e" stroke="#0d1117" stroke-width="0.35"/>
      <path d="M 0,3.8 L 5.2,2.7 L 4,4.4 Z" fill="#ded39e" stroke="#0d1117" stroke-width="0.35"/>
      <ellipse cx="2.5" cy="-2.7" rx="1.6" ry="0.95" transform="rotate(-12 2.5 -2.7)" fill="url(#eyeEmber)">
        <animate attributeName="opacity" values="0.85;1;0.85" dur="1.1s" repeatCount="indefinite"/>
      </ellipse>
      <ellipse cx="2.5" cy="2.7" rx="1.6" ry="0.95" transform="rotate(12 2.5 2.7)" fill="url(#eyeEmber)">
        <animate attributeName="opacity" values="0.85;1;0.85" dur="1.1s" repeatCount="indefinite"/>
      </ellipse>
      <line x1="1.9" y1="-2.7" x2="3.2" y2="-2.7" stroke="#0d1117" stroke-width="0.55" stroke-linecap="round"/>
      <line x1="1.9" y1="2.7" x2="3.2" y2="2.7" stroke="#0d1117" stroke-width="0.55" stroke-linecap="round"/>
    </g>
  </g>
</g>"""

DRAGON_BODY_1 = """<g class="s s1">
  <g transform="translate(8, 8)">
    <g class="d-rot d-rot-1">
      <!-- Muscular Armored Torso & Lateral Clawed Accents -->
      <path d="M -9,-5.2 L -1,-6.4 L 7,-5.5 C 12.5,-3 12.5,3 7,5.5 L -1,6.4 L -9,5.2 L -11.5,0 Z" fill="url(#dragonScaleDark)" stroke="#9b8042" stroke-width="0.65"/>
      <path d="M -6,-4 L 0,-5 L 6,-4 L 8,0 L 6,4 L 0,5 L -6,4 Z" fill="url(#dragonArmor)" stroke="#ded39e" stroke-width="0.4"/>
      <!-- Dorsal Spine Plates -->
      <polygon points="-8,0 -4,-2.2 -1,0 -4,2.2" fill="url(#dragonGold)" stroke="#544320" stroke-width="0.35"/>
      <polygon points="-1,0 3.5,-2.2 7,0 3.5,2.2" fill="url(#dragonGold)" stroke="#544320" stroke-width="0.35"/>
      <!-- Side Armor Spikes -->
      <polygon points="-2,-6 1,-8.5 3,-5.5" fill="#ded39e" stroke="#544320" stroke-width="0.35"/>
      <polygon points="-2,6 1,8.5 3,5.5" fill="#ded39e" stroke="#544320" stroke-width="0.35"/>
    </g>
  </g>
</g>"""

DRAGON_BODY_2 = """<g class="s s2">
  <g transform="translate(8, 8)">
    <g class="d-rot d-rot-2">
      <!-- Tapered Lower Body / Mid-Tail Armor -->
      <path d="M -9,-3.8 L 0,-5 L 8.5,-4.4 L 10.5,0 L 8.5,4.4 L 0,5 L -9,3.8 L -11,0 Z" fill="url(#dragonScaleDark)" stroke="#9b8042" stroke-width="0.6"/>
      <path d="M -6,-2.6 L 1,-3.6 L 6.5,-3 L 8,0 L 6.5,3 L 1,3.6 L -6,2.6 Z" fill="url(#dragonArmor)" stroke="#9b8042" stroke-width="0.35"/>
      <!-- Dorsal Spines -->
      <polygon points="-7,0 -3,-1.7 0,0 -3,1.7" fill="url(#dragonGold)" stroke="#544320" stroke-width="0.35"/>
      <polygon points="0,0 4,-1.8 7,0 4,1.8" fill="url(#dragonGold)" stroke="#544320" stroke-width="0.35"/>
    </g>
  </g>
</g>"""

DRAGON_TAIL_3 = """<g class="s s3">
  <g transform="translate(8, 8)">
    <g class="d-rot d-rot-3">
      <!-- Whip Tail & Barbed Golden Spear Tip (-X) -->
      <path d="M 10.5,0 L 7,-3.6 L -3,-1.6 L -3,1.6 L 7,3.6 Z" fill="url(#dragonScaleDark)" stroke="#9b8042" stroke-width="0.55"/>
      <path d="M 8,0 L 5,-2.2 L -2,-0.9 L -2,0.9 L 5,2.2 Z" fill="url(#dragonArmor)"/>
      <!-- Barbed Spade Tail Fin -->
      <path d="M -1,0 L -6,-5.2 L -4,-1.6 L -14.5,0 L -4,1.6 L -6,5.2 Z" fill="url(#dragonGold)" stroke="#0d1117" stroke-width="0.55" stroke-linejoin="round"/>
      <polygon points="-4,0 -7.5,-1.5 -12.5,0 -7.5,1.5" fill="#f7efd2" opacity="0.85"/>
    </g>
  </g>
</g>"""


def remove_balanced_g(svg: str, class_attr: str) -> str:
    marker = f'<g class="{class_attr}">'
    while True:
        start = svg.find(marker)
        if start == -1:
            return svg
        depth = 1
        idx = start + len(marker)
        while depth > 0 and idx < len(svg):
            next_open = svg.find("<g", idx)
            next_close = svg.find("</g>", idx)
            if next_close == -1:
                return svg
            if next_open != -1 and next_open < next_close:
                # Ensure <g ...> is an element tag, not <grad...
                after = svg[next_open + 2 : next_open + 3]
                if after in (" ", ">", "\n", "\t"):
                    depth += 1
                idx = next_open + 2
            else:
                depth -= 1
                idx = next_close + 4
        svg = svg[:start] + svg[idx:]


def transform_to_dragon(svg_path: str):
    with open(svg_path, "r", encoding="utf-8") as f:
        svg = f.read()

    # 1. Strip any previous custom dragon CSS, defs, or .s elements cleanly
    svg = re.sub(r"/\* DRAGON_CSS_START \*/.*?/\* DRAGON_CSS_END \*/", "", svg, flags=re.DOTALL)
    svg = re.sub(r'<defs id="dragon-defs">.*?</defs>', "", svg, flags=re.DOTALL)

    for k in range(31):
        svg = remove_balanced_g(svg, f"s s{k}")
        svg = re.sub(rf'<rect class="s s{k}"[^/>]*/>', "", svg)

    # 2. Extract animation duration from native snk `.s` CSS rule
    dur_match = re.search(r"\.s\{[^}]*animation:[^;}]*?(\d+(?:\.\d+)?ms)", svg)
    anim_dur = dur_match.group(1) if dur_match else "33700ms"

    # 3. Compute directional rotation keyframes for s0..s3 from snk's translation keyframes
    rot_keyframes = []
    for k in range(4):
        kf_body = extract_keyframe_block(svg, f"s{k}")
        pts = parse_waypoints(kf_body)
        rot_keyframes.append(build_rotation_keyframes(pts, f"drot{k}"))

    # 4. Inject <defs> right after </desc> (or opening <svg ...>)
    if "</desc>" in svg:
        svg = svg.replace("</desc>", f"</desc>{DRAGON_DEFS}", 1)
    else:
        svg = re.sub(r"(<svg[^>]*>)", rf"\1{DRAGON_DEFS}", svg, count=1)

    # 5. Inject directional rotation CSS + clean base styling (preserve child fills!)
    dragon_css = f"""/* DRAGON_CSS_START */
    :root {{
      --cs: #ded39e !important;
    }}
    .s {{
      shape-rendering: geometricPrecision;
      fill: none;
    }}
    .d-rot {{
      transform-box: view-box;
      transform-origin: 0px 0px;
      animation: none linear {anim_dur} infinite;
    }}
    .d-rot.d-rot-0 {{ animation-name: drot0; }}
    .d-rot.d-rot-1 {{ animation-name: drot1; }}
    .d-rot.d-rot-2 {{ animation-name: drot2; }}
    .d-rot.d-rot-3 {{ animation-name: drot3; }}
    {"".join(rot_keyframes)}
    /* DRAGON_CSS_END */"""

    svg = svg.replace("</style>", dragon_css + "\n</style>", 1)

    # 6. Append articulated dragon segments in painter's order: tail -> mid -> torso -> winged head on top!
    dragon_body = f"{DRAGON_TAIL_3}{DRAGON_BODY_2}{DRAGON_BODY_1}{DRAGON_HEAD}"
    svg = svg.replace("</svg>", f"{dragon_body}</svg>", 1)

    # 7. Validate XML before writing
    try:
        ET.fromstring(svg)
    except Exception as e:
        print(f"ERROR: XML validation failed for {svg_path}: {e}")
        raise

    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Transformed {svg_path} into Dark-Fantasy Winged Dragon with directional turning!")


if __name__ == "__main__":
    for path in sys.argv[1:]:
        transform_to_dragon(path)
