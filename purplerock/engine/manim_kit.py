from typing import Iterable, List, Optional
import textwrap
import numpy as np
from manim import *

# --- Classic 3Blue1Brown Pure Black Palette ---
PR_BG = "#000000"
PR_BLUE = "#58C4DD"     # Manim BLUE_C
PR_GOLD = "#F0AC5F"     # Warm gold (GOLD_C)
PR_YELLOW = "#FFFF00"   # Highlight accent
PR_TEAL = "#5CD0B3"     # TEAL_C
PR_CORAL = "#FC6255"    # RED_C
PR_PURPLE = "#9A72AC"   # PURPLE_C
PR_TEXT = "#ECECEC"     # Soft white (reduces harsh glare on #000000)
PR_MUTED = "#888888"    # Neutral gray


def setup_scene(scene: Scene, header_text: Optional[str] = None) -> Optional[VGroup]:
    """Configure pure black background and optionally pin a top-left breadcrumb header."""
    scene.camera.background_color = PR_BG
    if not header_text:
        return None

    label = Text(header_text, font_size=22, color=PR_MUTED)
    label.to_corner(UL, buff=0.38)
    if label.width > 12.0:
        label.scale_to_fit_width(12.0)

    underline = Line(
        LEFT * 6.5, RIGHT * 6.5, stroke_width=1.0, color=PR_MUTED, stroke_opacity=0.30
    )
    underline.next_to(label, DOWN, buff=0.14).set_x(0)

    header = VGroup(label, underline)
    scene.add(header)
    return header


def safe_fit(
    mob: Mobject, max_width: float = 12.2, max_height: float = 5.5
) -> Mobject:
    """Scale down oversized mobjects so nothing ever clips off-screen."""
    if mob.width > max_width:
        mob.scale_to_fit_width(max_width)
    if mob.height > max_height:
        mob.scale_to_fit_height(max_height)
    return mob


def place_in_stage(mob: Mobject, zone: str = "center") -> Mobject:
    """Fit and snap a mobject cleanly inside the safe stage below the header."""
    anchors = {
        "center": DOWN * 0.35,
        "left": LEFT * 3.2 + DOWN * 0.35,
        "right": RIGHT * 3.2 + DOWN * 0.35,
        "top": UP * 1.35,
        "bottom": DOWN * 2.0,
    }
    max_w = 5.8 if zone in {"left", "right"} else 12.2
    max_h = 2.4 if zone in {"top", "bottom"} else 5.4
    safe_fit(mob, max_width=max_w, max_height=max_h)
    mob.move_to(anchors.get(zone, DOWN * 0.35))

    # Clamp inside safe bounding box: x in [-6.5, 6.5], y in [-3.6, 2.55]
    if mob.get_top()[1] > 2.55:
        mob.shift(DOWN * (mob.get_top()[1] - 2.55))
    if mob.get_bottom()[1] < -3.6:
        mob.shift(UP * (-3.6 - mob.get_bottom()[1]))
    if mob.get_right()[0] > 6.5:
        mob.shift(LEFT * (mob.get_right()[0] - 6.5))
    if mob.get_left()[0] < -6.5:
        mob.shift(RIGHT * (-6.5 - mob.get_left()[0]))
    return mob


def split_stage(
    left_mob: Mobject, right_mob: Mobject, buff: float = 0.7
) -> tuple[Mobject, Mobject]:
    """Arrange two mobjects side-by-side cleanly without overlap."""
    safe_fit(left_mob, max_width=5.8, max_height=5.3)
    safe_fit(right_mob, max_width=5.8, max_height=5.3)
    pair = Group(left_mob, right_mob).arrange(RIGHT, buff=buff)
    safe_fit(pair, max_width=12.4, max_height=5.4)
    pair.move_to(DOWN * 0.35)
    return left_mob, right_mob


def clear_stage(
    scene: Scene,
    keep: Optional[Iterable[Mobject]] = None,
    run_time: float = 0.4,
) -> None:
    """Fade out everything except pinned objects, always consuming exact run_time."""
    keep_set = set(keep or [])
    to_remove = [m for m in scene.mobjects if m not in keep_set]
    if to_remove:
        scene.play(FadeOut(*to_remove), run_time=run_time)
    else:
        scene.wait(run_time)


def play_title_card(
    scene: Scene,
    title: str,
    subtitle: str = "",
    duration: float = 3.0,
    run_time: Optional[float] = None,
) -> None:
    """Clean animated section/level transition card consuming exact duration/run_time."""
    total = run_time if run_time is not None else duration
    t_in = min(0.8, total * 0.28)
    t_out = min(0.5, total * 0.20)
    t_hold = max(0.1, total - t_in - t_out)

    title_mob = Text(title, font_size=46, color=PR_TEXT, weight=BOLD)
    safe_fit(title_mob, max_width=11.5, max_height=2.2)

    accent = Line(LEFT * 3.0, RIGHT * 3.0, color=PR_GOLD, stroke_width=3)
    group = VGroup(title_mob, accent).arrange(DOWN, buff=0.25)

    if subtitle:
        sub_mob = Text(subtitle, font_size=26, color=PR_BLUE)
        safe_fit(sub_mob, max_width=11.0, max_height=1.5)
        group.add(sub_mob)
        group.arrange(DOWN, buff=0.28)

    group.move_to(ORIGIN)
    scene.play(FadeIn(group, shift=UP * 0.2), run_time=t_in)
    scene.wait(t_hold)
    scene.play(FadeOut(group), run_time=t_out)

def build_derivation_steps(
    tex_strings: List[str], font_size: int = 38, buff: float = 0.42
) -> VGroup:
    """Stack MathTex derivation lines cleanly inside the safe area."""
    items = [MathTex(s, font_size=font_size, color=PR_TEXT) for s in tex_strings]
    group = VGroup(*items).arrange(DOWN, buff=buff, aligned_edge=LEFT)
    place_in_stage(group, zone="center")
    return group


def highlight_step(
    scene: Scene,
    steps_group: VGroup,
    active_index: int,
    run_time: float = 0.5,
) -> None:
    """Dim non-active derivation steps and highlight the current one in gold."""
    anims = []
    for idx, mob in enumerate(steps_group):
        if idx == active_index:
            anims.append(mob.animate.set_opacity(1.0).set_color(PR_GOLD))
        else:
            anims.append(mob.animate.set_opacity(0.35).set_color(PR_TEXT))
    if anims:
        scene.play(*anims, run_time=run_time)


def play_tier_carousel(
    scene: Scene,
    topic: str,
    levels: List[str],
    duration: float = 6.0,
    run_time: Optional[float] = None,
) -> None:
    """
    Smooth horizontal spotlight carousel highlighting each knowledge tier
    right before Level 1 begins, consuming exact duration/run_time.
    """
    import textwrap
    import numpy as np

    total = run_time if run_time is not None else duration
    scene.camera.background_color = PR_BG
    if not levels:
        levels = ["Intuition", "Formalism"]

    n = len(levels)
    t_in = min(0.8, total * 0.14)
    t_out = min(0.6, total * 0.12)
    t_carousel = max(0.6, total - t_in - t_out)
    step_dur = t_carousel / n
    t_move = step_dur * 0.42
    t_hold = step_dur * 0.58
    
    top_title = Text(topic, font_size=34, color=PR_TEXT, weight=BOLD)
    safe_fit(top_title, max_width=11.5, max_height=1.0)
    top_title.to_edge(UP, buff=0.55)

    sub = Text(f"Explained at {n} Different Levels", font_size=22, color=PR_BLUE)
    sub.next_to(top_title, DOWN, buff=0.18)
    header_grp = VGroup(top_title, sub)

    slot_dx = 4.4
    card_items = []
    for idx, lvl in enumerate(levels):
        x_pos = idx * slot_dx
        center_pt = np.array([x_pos, -0.45, 0.0])

        rect = RoundedRectangle(
            width=3.8,
            height=2.5,
            corner_radius=0.2,
            fill_color="#0A0F1E",
            fill_opacity=0.95,
            stroke_color=PR_GOLD if idx == 0 else PR_MUTED,
            stroke_width=3.5 if idx == 0 else 1.5,
            stroke_opacity=1.0 if idx == 0 else 0.4,
        ).move_to(center_pt)

        badge = Text(f"LEVEL {idx + 1}", font_size=18, color=PR_GOLD, weight=BOLD)
        wrapped = textwrap.fill(lvl.strip().title(), width=18)
        lvl_label = Text(wrapped, font_size=24, color=PR_TEXT, line_spacing=1.15)
        if lvl_label.width > 3.2:
            lvl_label.scale_to_fit_width(3.2)
        if lvl_label.height > 1.35:
            lvl_label.scale_to_fit_height(1.35)

        content = VGroup(badge, lvl_label).arrange(DOWN, buff=0.28).move_to(center_pt)
        if idx != 0:
            content.set_opacity(0.38)
        card_items.append((rect, content))

    all_mobs = [header_grp] + [m for pair in card_items for m in pair]
    scene.play(*[FadeIn(m) for m in all_mobs], run_time=t_in)
    scene.wait(t_hold)

    for active_idx in range(1, n):
        anims = []
        for j, (rect, content) in enumerate(card_items):
            target = np.array([(j - active_idx) * slot_dx, -0.45, 0.0])
            is_active = j == active_idx
            anims.append(
                rect.animate.move_to(target).set_stroke(
                    PR_GOLD if is_active else PR_MUTED,
                    width=3.5 if is_active else 1.5,
                    opacity=1.0 if is_active else 0.4,
                )
            )
            anims.append(
                content.animate.move_to(target).set_opacity(1.0 if is_active else 0.38)
            )
        scene.play(*anims, run_time=t_move)
        scene.wait(t_hold)

    scene.play(*[FadeOut(m) for m in all_mobs], run_time=t_out)