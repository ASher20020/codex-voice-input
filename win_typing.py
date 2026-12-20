from __future__ import annotations

import ctypes
import struct


user32 = ctypes.WinDLL("user32", use_last_error=True)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_uint),
        ("time", ctypes.c_uint),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_long),
        ("dy", ctypes.c_long),
        ("mouseData", ctypes.c_uint),
        ("dwFlags", ctypes.c_uint),
        ("time", ctypes.c_uint),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_uint),
        ("wParamL", ctypes.c_ushort),
        ("wParamH", ctypes.c_ushort),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("ki", KEYBDINPUT),
        ("mi", MOUSEINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_uint),
        ("union", INPUT_UNION),
    ]


def type_unicode_text(text: str) -> None:
    clean_text = text.replace("\r", " ").replace("\n", " ")
    if not clean_text:
        return

    encoded = clean_text.encode("utf-16-le")
    code_units = struct.unpack(f"<{len(encoded) // 2}H", encoded)
    key_unicode = 0x0004
    input_keyboard = 1

    for offset in range(0, len(code_units), 256):
        chunk = code_units[offset : offset + 256]
        events = (INPUT * (len(chunk) * 2))()
        for index, code_unit in enumerate(chunk):
            for event_index, flags in (
                (index * 2, key_unicode),
                (index * 2 + 1, key_unicode | 0x0002),
            ):
                events[event_index].type = input_keyboard
                events[event_index].union.ki = KEYBDINPUT(
                    0, code_unit, flags, 0, 0
                )
        sent = user32.SendInput(len(events), events, ctypes.sizeof(INPUT))
        if sent != len(events):
            raise ctypes.WinError(ctypes.get_last_error())
