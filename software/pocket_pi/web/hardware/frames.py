"""Display buffer and winter/tree artwork adapted from Desk Mate oled.py."""
import random
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

WIDTH = 128
HEIGHT = 64
PAGES = HEIGHT // 8
CHARACTER_IMAGES = {"chiikawa": "standing.png", "usagi": "standing.png", "hachiware": "idle.png"}


def pixel(frame, x, y):
    if 0 <= x < WIDTH and 0 <= y < HEIGHT:
        frame[(y // 8) * WIDTH + x] |= 1 << (y % 8)


@lru_cache(maxsize=8)
def climate_frame(temperature, humidity):
    """Two high-contrast rows in SSD1306 page order, with placeholders until a fresh sample."""
    image = Image.new("1", (WIDTH, HEIGHT))
    draw = ImageDraw.Draw(image)
    rows = (("TEMP", "--" if temperature is None else f"{temperature:.1f}", "C"),
            ("HUM", "--" if humidity is None else f"{humidity:g}", "%"))
    for row, (label, value, unit) in enumerate(rows):
        top = row * 32
        draw.text((2, top + 9), label, fill=1)
        number = Image.new("1", (46, 16))
        ImageDraw.Draw(number).text((0, 0), f"{value} {unit}", fill=1)
        image.paste(number.resize((92, 32), Image.Resampling.NEAREST), (36, top))
    draw.line((0, 31, WIDTH - 1, 31), fill=1)
    return pack_image(image)


def pack_image(image):
    frame = bytearray(WIDTH * PAGES)
    for y in range(HEIGHT):
        for x in range(WIDTH):
            if image.getpixel((x, y)):
                pixel(frame, x, y)
    return bytes(frame)


@lru_cache(maxsize=3)
def character_frame(character):
    assets = Path(__file__).resolve().parents[3] / "assets" / "private_characters"
    with Image.open(assets / character / CHARACTER_IMAGES[character]) as source:
        sprite = source.convert("RGBA")
    sprite = sprite.crop(sprite.getchannel("A").getbbox())
    sprite.thumbnail((WIDTH - 4, HEIGHT - 2), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (WIDTH, HEIGHT))
    canvas.paste(sprite, ((WIDTH - sprite.width) // 2, (HEIGHT - sprite.height) // 2), sprite)
    return pack_image(canvas.convert("L").point(lambda level: 255 if level >= 132 else 0))


def winter_background():
    frame = bytearray(WIDTH * PAGES)
    for x in range(WIDTH):
        pixel(frame, x, 60 + (x // 8) % 2)
    for center_y, radius in ((39, 7), (52, 8)):
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                if (radius - 1) ** 2 <= dx ** 2 + dy ** 2 <= radius ** 2:
                    pixel(frame, 64 + dx, center_y + dy)
    for x, y in ((62, 38), (66, 38), (65, 41), (66, 41), (64, 51), (64, 54)):
        pixel(frame, x, y)
    for x in range(54, 75):
        pixel(frame, x, 32)
    for x in range(59, 70):
        for y in range(26, 32):
            pixel(frame, x, y)
    return frame


def tree_background():
    frame = bytearray(WIDTH * PAGES)
    texture = random.Random(31)
    for tip, bottom, spread in ((15, 30, 10), (21, 39, 17), (29, 47, 23), (38, 55, 29)):
        for y in range(tip, bottom + 1):
            edge = max(0, (y - tip) * spread // (bottom - tip) + texture.choice((-1, 0, 0, 1)))
            for x in range(64 - edge, 65 + edge):
                shimmer = texture.random()
                if abs(x - 64) >= edge - 1 or shimmer < (.50 if x <= 64 else .29):
                    pixel(frame, x, y)
    for x in range(11, 118):
        ground = 61 - int(2 * (1 - abs(64 - x) / 56))
        pixel(frame, x, ground)
        if x % 3:
            pixel(frame, x, ground + 1)
    for y in range(54, 60):
        for x in range(61, 68):
            pixel(frame, x, y)
    for x, y in ((63, 22), (57, 28), (68, 26), (52, 39), (72, 35), (76, 41), (45, 49), (62, 47), (82, 50)):
        pixel(frame, x, y)
        pixel(frame, x + 1, y)
    return frame


def reveal_tree(frame, growth):
    top = round(58 - 44 * min(1, max(0, growth)))
    start = (top // 8) * WIDTH
    section = frame.copy()
    section[:start] = bytes(start)
    mask = (255 << (top % 8)) & 255
    for index in range(start, start + WIDTH):
        section[index] &= mask
    return section


def draw_tree_star(frame):
    for step in range(-4, 5):
        pixel(frame, 64 + step, 10)
        pixel(frame, 64, 10 + step)
        if abs(step) <= 2:
            pixel(frame, 64 + step, 10 + step)
            pixel(frame, 64 + step, 10 - step)


def snow_frame(background, flakes, tick):
    frame = background.copy()
    for x, start_y, speed in flakes:
        y = (start_y + tick * speed) % 64 - 4
        pixel(frame, x, y)
        if speed == 2:
            pixel(frame, x, y - 1)
    return frame
