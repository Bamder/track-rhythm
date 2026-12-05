from importlib import import_module

from app.game.input.base import InputSource

# "mode" -> "module:class". Lazy imports keep keyboard-only sessions from
# loading PIL / torch / the gesture detector.
INPUT_SOURCES: dict[str, str] = {
    "keyboard": "app.game.input.keyboard.source:KeyboardSource",
    "gesture": "app.game.input.gesture.source:GestureSource",
}


def available_modes() -> list[str]:
    return sorted(INPUT_SOURCES)


def create_input_source(mode: str) -> InputSource:
    target = INPUT_SOURCES.get(mode)
    if target is None:
        raise ValueError(f"Unknown input mode: {mode}")

    module_name, class_name = target.split(":", 1)
    source_type = getattr(import_module(module_name), class_name)
    return source_type()
