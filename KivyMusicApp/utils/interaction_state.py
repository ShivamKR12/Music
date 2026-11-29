"""Reset transient button/ripple feedback when a screen or overlay is dismissed.

KivyMD paints press/ripple state directly into a widget's canvas. If a widget is
hidden while a menu, sheet or new screen opens, that canvas group can survive
the transition and show a stale highlight when the user navigates back.
Clearing the feedback on navigation guarantees a clean slate on every return.
"""

from __future__ import annotations

_RIPPLE_GROUPS = (
    "circular_ripple_behavior",
    "rectangular_ripple_behavior",
    "m3_ripple_behavior",
    "state_layer_instruction",
    "State_layer_instruction",
)


def reset_transient_feedback(widget) -> None:
    """Clear one widget's pressed state layer without walking its subtree.

    KivyMD's `StateLayerBehavior._on_release()` leaves a hover layer on desktop
    and can be skipped entirely when a grabbed touch ends outside the widget.
    Calling this from `on_touch_up` / off-widget `on_touch_move` guarantees the
    highlight disappears the moment the finger lifts or leaves the control.
    """
    if widget is None:
        return
    try:
        widget._state = 0.0
    except Exception:
        pass
    try:
        widget.state_layer_color = [0, 0, 0, 0]
    except Exception:
        pass
    for attr in ("hovering", "hover_visible"):
        try:
            setattr(widget, attr, False)
        except Exception:
            pass


def clear_press_feedback(widget) -> None:
    """Clear pressed/rippling state on ``widget`` and all its descendants."""
    if widget is None:
        return
    try:
        walk = list(widget.walk())
    except Exception:
        walk = [widget]

    for w in walk:
        try:
            if hasattr(w, "state") and getattr(w, "state", "normal") != "normal":
                w.state = "normal"
        except Exception:
            pass
        try:
            if hasattr(w, "_doing_ripple"):
                w._doing_ripple = False
                w._finishing_ripple = False
                w._fading_out = False
                w._ripple_rad = 0
        except Exception:
            pass
        try:
            color = getattr(w, "ripple_color", None)
            if color is not None and len(color) >= 4:
                w.ripple_color = [color[0], color[1], color[2], 0.0]
        except Exception:
            pass
        try:
            if hasattr(w, "state_layer_color"):
                w.state_layer_color = [0, 0, 0, 0]
            if hasattr(w, "_state"):
                w._state = 0
            if hasattr(w, "anim_complete") and callable(w.anim_complete):
                w.anim_complete()
        except Exception:
            pass
        for canvas in (getattr(w, "canvas", None),):
            if canvas is None:
                continue
            for group in _RIPPLE_GROUPS:
                for layer in (getattr(canvas, "before", None), getattr(canvas, "after", None)):
                    if layer is None:
                        continue
                    try:
                        layer.remove_group(group)
                    except Exception:
                        pass
