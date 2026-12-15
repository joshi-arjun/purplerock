import ast
import difflib
import inspect
import re
from typing import List, Set

import manim
from purplerock.engine import manim_kit


_MANIM_CLASSES = {
    name: obj
    for name, obj in vars(manim).items()
    if inspect.isclass(obj) and name not in {"Scene", "Mobject", "VMobject", "VGroup", "Group"}
}
_KIT_FUNCS = {
    name: obj
    for name, obj in vars(manim_kit).items()
    if inspect.isfunction(obj) and obj.__module__ == manim_kit.__name__
}
_SCENE_ATTRS = set(dir(manim.Scene))
_GENERIC_MOBJECT_ATTRS = set(dir(manim.VMobject))


def _extract_symbols(code: str) -> tuple[Set[str], Set[str]]:
    """Extract referenced symbol names and called method names from Python source."""
    names: Set[str] = set()
    called_methods: Set[str] = set()

    try:
        tree = ast.parse(code)
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                names.add(node.id)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                called_methods.add(node.func.attr)
    except SyntaxError:
        names.update(re.findall(r"\b([A-Za-z_][A-Za-z0-9_]*)\b", code))
        called_methods.update(re.findall(r"\.([a-z_][a-zA-Z0-9_]*)\s*\(", code))

    return names, called_methods


def _format_sig(obj: object, name: str) -> str:
    try:
        sig = inspect.signature(obj)
        return f"  - {name}{sig}"
    except Exception:
        return f"  - {name}(...)"


def build_live_api_context(code: str, error_text: str = "") -> str:
    """
    Inspect both the installed Manim library and manim_kit at runtime for symbols
    used in `code`, surfacing real signatures + close matches for invalid calls.
    """
    names, called_methods = _extract_symbols(code)
    matched_classes = [
        _MANIM_CLASSES[n] for n in sorted(names) if n in _MANIM_CLASSES
    ][:6]
    matched_kit = [n for n in sorted(names) if n in _KIT_FUNCS]

    if not matched_classes and not matched_kit and not error_text:
        return ""

    lines: List[str] = [f"LIVE INSTALLED MANIM VERSION: {getattr(manim, '__version__', 'unknown')}"]

    if "Mobject.__getattr__" in error_text or "getter()" in error_text:
        lines.append(
            "DIAGNOSTIC NOTE: In ManimCE, calling a non-existent get_<name>(...) method triggers "
            "Mobject.__getattr__ and raises `getter() got an unexpected keyword argument`. "
            "Check the exact method names below."
        )

    if matched_kit:
        lines.append("\nLive `manim_kit` helper signatures:")
        for fn_name in matched_kit:
            lines.append(_format_sig(_KIT_FUNCS[fn_name], fn_name))

    for cls in matched_classes:
        all_public = [
            a for a in dir(cls)
            if not a.startswith("_") and callable(getattr(cls, a, None))
        ]
        all_public_set = set(all_public)

        suspicious_suggestions: List[str] = []
        for m in sorted(called_methods):
            if m not in all_public_set and m not in _SCENE_ATTRS:
                close = difflib.get_close_matches(m, all_public, n=3, cutoff=0.55)
                if close:
                    sigs = ", ".join(_format_sig(getattr(cls, c, None), c).strip("- ") for c in close)
                    suspicious_suggestions.append(f"  ! `{m}` is NOT on {cls.__name__}. Did you mean: {sigs}")

        domain_methods = [
            a for a in all_public
            if a not in _GENERIC_MOBJECT_ATTRS
        ][:18]

        if suspicious_suggestions or domain_methods:
            lines.append(f"\nClass `{cls.__name__}`:")
            lines.append(_format_sig(cls.__init__, "__init__"))
            lines.extend(suspicious_suggestions)
            for dm in domain_methods:
                lines.append(_format_sig(getattr(cls, dm, None), dm))

    return "\n".join(lines)