"""Names for Windows virtual-key codes used in the settings."""

from __future__ import annotations

_SPECIAL = {
    "BACKSPACE": 0x08,
    "TAB": 0x09,
    "PAUSE": 0x13,
    "CAPSLOCK": 0x14,
    "SPACE": 0x20,
    "PAGEUP": 0x21,
    "PAGEDOWN": 0x22,
    "END": 0x23,
    "HOME": 0x24,
    "INSERT": 0x2D,
    "DELETE": 0x2E,
    "NUMLOCK": 0x90,
    "SCROLLLOCK": 0x91,
}

# Keys offered in the settings dialog for the on/off hotkey.
HOTKEY_CHOICES = (
    [f"F{i}" for i in range(1, 13)]
    + ["PAUSE", "SCROLLLOCK", "INSERT", "HOME", "END", "PAGEUP", "PAGEDOWN"]
    + [f"NUMPAD{i}" for i in range(10)]
)


def vk_from_name(name: str) -> int | None:
    """Return the virtual-key code for a key name such as "F8", "5" or "Q"."""
    n = name.strip().upper().replace(" ", "").replace("_", "")
    if not n:
        return None
    if len(n) == 1 and (n.isdigit() or "A" <= n <= "Z"):
        return ord(n)
    if n[0] == "F" and n[1:].isdigit() and 1 <= int(n[1:]) <= 24:
        return 0x6F + int(n[1:])
    if n.startswith("NUMPAD") and len(n) == 7 and n[6].isdigit():
        return 0x60 + int(n[6])
    return _SPECIAL.get(n)


def parse_slot_keys(text: str) -> list[int] | None:
    """Parse the 9 hotbar keys.

    "123456789" gives one key for each character. "F1,F2,...,F9" or
    "Q W E ..." (comma or space separated) gives one key for each name.
    The result is None if the text does not give exactly 9 valid keys.
    """
    raw = text.strip()
    if "," in raw or " " in raw:
        tokens = [t for t in raw.replace(",", " ").split() if t]
    else:
        tokens = list(raw)
    if len(tokens) != 9:
        return None
    vks = [vk_from_name(t) for t in tokens]
    if any(v is None for v in vks):
        return None
    return vks  # type: ignore[return-value]


def pynput_vk(key: object) -> int | None:
    """Get the virtual-key code from a pynput key object."""
    vk = getattr(key, "vk", None)
    if vk is None:
        value = getattr(key, "value", None)
        vk = getattr(value, "vk", None)
    return vk
