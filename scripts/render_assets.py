from __future__ import annotations

import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "docs" / "assets"
FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"

PAPER = "#eef1eb"
PANEL = "#f9fbf7"
INK = "#111a18"
MUTED = "#596762"
TEAL = "#087b78"
MINT = "#7ce3c8"
SIGNAL = "#e25a3d"
AMBER = "#d99a2b"
GRID = "#c8d1cb"
WHITE = "#ffffff"


def load_font(names: list[str], size: int) -> ImageFont.FreeTypeFont:
    for name in names:
        path = FONT_DIR / name
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def display(size: int) -> ImageFont.FreeTypeFont:
    return load_font(["bahnschrift.ttf", "segoeuib.ttf", "arialbd.ttf"], size)


def body(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    names = ["msyhbd.ttc", "msyh.ttc"] if bold else ["msyh.ttc", "segoeui.ttf"]
    return load_font(names, size)


def mono(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return load_font(["consolab.ttf" if bold else "consola.ttf", "consola.ttf"], size)


def blend(start: str, end: str, amount: float) -> tuple[int, int, int]:
    amount = max(0.0, min(1.0, amount))
    first = tuple(int(start[index : index + 2], 16) for index in (1, 3, 5))
    second = tuple(int(end[index : index + 2], 16) for index in (1, 3, 5))
    return tuple(round(first[index] + (second[index] - first[index]) * amount) for index in range(3))


def draw_tracked(draw: ImageDraw.ImageDraw, position: tuple[int, int], text: str, font, fill: str) -> None:
    x, y = position
    for character in text:
        draw.text((x, y), character, font=font, fill=fill)
        x += draw.textlength(character, font=font) + 1


def wrap_pixels(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for character in text:
        candidate = current + character
        if current and draw.textlength(candidate, font=font) > max_width:
            lines.append(current)
            current = character
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def render_poster() -> Path:
    width, height = 1600, 900
    image = Image.new("RGB", (width, height), PAPER)
    draw = ImageDraw.Draw(image)

    draw.rectangle((72, 54, 84, 66), fill=SIGNAL)
    draw.rectangle((92, 54, 104, 66), fill=TEAL)
    draw_tracked(draw, (122, 48), "CODEX VOICE INPUT / LOCAL-FIRST WINDOWS DICTATION", mono(17, True), INK)
    draw.text((1220, 48), "MIT  ·  WINDOWS  ·  V1", font=mono(15, True), fill=MUTED)

    draw.text((70, 166), "把话说完，", font=body(86, True), fill=INK)
    draw.text((70, 275), "文字已经在路上。", font=body(78, True), fill=SIGNAL)
    draw.text((74, 400), "Handy 实时预览，Qwen3-ASR 本地最终识别。", font=body(28), fill="#34433f")
    draw.text((74, 444), "模型在你说话时加载，文字在当前光标处落下。", font=body(25), fill=MUTED)

    draw.line((74, 552, 842, 552), fill=GRID, width=2)
    metrics = [
        ("0.18s", "热态最终识别"),
        ("100%", "回归集术语命中"),
        ("~1.0GB", "最终模型显存"),
    ]
    column_width = 252
    for index, (value, label) in enumerate(metrics):
        x = 74 + index * column_width
        if index:
            draw.line((x - 22, 596, x - 22, 718), fill=GRID, width=2)
        draw.text((x, 592), value, font=display(48), fill=INK)
        draw.text((x, 660), label, font=body(21), fill=MUTED)

    draw.text((74, 790), "AUDIO STAYS LOCAL  ·  NO WEIGHTS IN GIT  ·  localhost:11436", font=mono(16), fill=MUTED)
    draw.text((74, 824), "github.com/ASher20020/codex-voice-input", font=mono(17, True), fill=TEAL)

    panel = (924, 90, 1538, 812)
    draw.rounded_rectangle(panel, radius=10, fill=INK, outline="#2c3a36", width=2)
    draw.text((954, 120), "SIGNAL BENCH / 16 kHz", font=mono(16, True), fill="#86a198")
    draw.rounded_rectangle((1376, 114, 1508, 144), radius=5, fill=MINT)
    draw.text((1392, 120), "LOCAL · READY", font=mono(14, True), fill=INK)

    chart = (954, 174, 1508, 350)
    for x in range(chart[0], chart[2] + 1, 36):
        draw.line((x, chart[1], x, chart[3]), fill="#1d342f", width=1)
    for y in range(chart[1], chart[3] + 1, 28):
        draw.line((chart[0], y, chart[2], y), fill="#1d342f", width=1)
    center_y = 264
    draw.line((chart[0], center_y, chart[2], center_y), fill="#315149", width=1)
    points: list[tuple[int, int]] = []
    for index in range(149):
        t = index / 148
        envelope = 0.25 + 0.75 * abs(math.sin(index * 0.085 + 0.45)) * abs(math.sin(index * 0.031 + 0.15))
        noisy = (math.sin(index * 0.91) * 0.42 + math.sin(index * 1.73 + 0.4) * 0.28) * envelope
        steady = math.sin(index * 0.38) * 0.17 + math.sin(index * 0.72) * 0.08
        y = center_y + (noisy * (1 - t) + steady * t) * 54
        x = chart[0] + round(t * (chart[2] - chart[0]))
        points.append((x, round(y)))
    for index in range(len(points) - 1):
        t = index / (len(points) - 1)
        draw.line((points[index], points[index + 1]), fill=blend(SIGNAL, MINT, t), width=3)
    draw.text((958, 316), "LIVE", font=mono(13, True), fill=SIGNAL)
    draw.text((1445, 316), "FINAL", font=mono(13, True), fill=MINT)

    draw.rounded_rectangle((954, 374, 1508, 504), radius=8, fill="#172724", outline="#315149", width=1)
    draw.text((976, 392), "FINAL TEXT / SENDINPUT", font=mono(15, True), fill=MINT)
    text_font = body(23, True)
    text_lines = [
        "请检查 DeepSeek 的 API 返回结果，",
        "并把 DeepSeek 的 API 账号配置迁移过去。",
    ]
    for index, line in enumerate(text_lines):
        draw.text((976, 426 + index * 35), line, font=text_font, fill=WHITE)
    last_line = text_lines[-1]
    cursor_x = 976 + int(draw.textlength(last_line, font=text_font)) + 4
    draw.rectangle((cursor_x, 427 + (len(text_lines) - 1) * 35, cursor_x + 3, 456 + (len(text_lines) - 1) * 35), fill=SIGNAL)

    rows = [
        ("01", "HANDY + NEMOTRON", "live preview while speaking", MINT),
        ("02", "QWEN3-ASR 0.6B", "preloads during speech · 0.18s final", MINT),
        ("03", "UNICODE SENDINPUT", "text lands in the original window", SIGNAL),
    ]
    for index, (number, title, caption, accent) in enumerate(rows):
        y = 550 + index * 76
        draw.text((958, y + 4), number, font=mono(16, True), fill=accent)
        draw.text((1008, y), title, font=mono(20, True), fill=WHITE)
        draw.text((1008, y + 31), caption, font=mono(14), fill="#8ca69e")
        if index < len(rows) - 1:
            draw.line((968, y + 28, 968, y + 68), fill="#36514a", width=2)

    draw.text((954, 774), "LOAD DURING SPEECH  /  UNLOAD AFTER IDLE", font=mono(13, True), fill="#6f8b82")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output = OUTPUT_DIR / "poster.png"
    image.save(output, optimize=True)
    return output


def render_benchmark() -> Path:
    width, height = 1400, 420
    image = Image.new("RGB", (width, height), INK)
    draw = ImageDraw.Draw(image)
    draw.rectangle((58, 48, 68, 58), fill=SIGNAL)
    draw_tracked(draw, (82, 42), "REGRESSION SNAPSHOT / 14 CASES / RTX 3070 8 GB", mono(16, True), "#9db5ad")
    draw.text((58, 92), "实测基准", font=body(40, True), fill=WHITE)
    draw.text((292, 104), "Synthetic Huihui regression set · not a universal accuracy claim", font=mono(15), fill="#7f9990")

    panels = [
        (58, "CER", "3.5%", "0%", [0.18, 0.0], SIGNAL, MINT),
        (390, "TERM HIT", "90%", "100%", [0.9, 1.0], AMBER, MINT),
        (722, "WARM ASR", "0.36s", "0.18s", [1.0, 0.5], AMBER, MINT),
        (1054, "PRELOAD", "0s", "1.08s", [0.04, 1.0], "#527b72", MINT),
    ]
    for index, (x, label, before, after, values, before_color, after_color) in enumerate(panels):
        draw.line((x, 178, x + 278, 178), fill="#30423e", width=2)
        draw.text((x, 196), label, font=mono(17, True), fill="#8ea8a0")
        draw.text((x, 232), before, font=display(36), fill=before_color)
        draw.text((x + 148, 232), after, font=display(36), fill=after_color)
        draw.text((x + 112, 249), "→", font=body(22), fill="#809990")
        bar_y = 310
        draw.rounded_rectangle((x, bar_y, x + 278, bar_y + 16), radius=4, fill="#253633")
        draw.rounded_rectangle((x, bar_y, x + max(8, int(278 * values[0])), bar_y + 16), radius=4, fill=before_color)
        bar_y = 344
        draw.rounded_rectangle((x, bar_y, x + 278, bar_y + 16), radius=4, fill="#253633")
        draw.rounded_rectangle((x, bar_y, x + max(8, int(278 * values[1])), bar_y + 16), radius=4, fill=after_color)
        draw.text((x, 374), "BEFORE", font=mono(11, True), fill="#69837a")
        draw.text((x + 148, 374), "AFTER / TARGET", font=mono(11, True), fill="#69837a")

    output = OUTPUT_DIR / "benchmark.png"
    image.save(output, optimize=True)
    return output


def main() -> int:
    poster = render_poster()
    benchmark = render_benchmark()
    print(f"Wrote {poster}")
    print(f"Wrote {benchmark}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
