from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps


def font(size: int):
    for name in (
        "DejaVuSans.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def wrap(text: str, draw: ImageDraw.ImageDraw, face, width: int) -> list[str]:
    lines = [""]
    for word in text.split():
        candidate = (lines[-1] + " " + word).strip()
        if draw.textlength(candidate, font=face) > width and lines[-1]:
            lines.append(word)
        else:
            lines[-1] = candidate
    return lines


def render_card(
    text: str,
    title: str,
    sources: str,
    target: Path,
    background: Path | None = None,
    transparent: bool = False,
) -> Path:
    image = Image.new(
        "RGBA" if transparent else "RGB",
        (1080, 1920),
        (6, 15, 27, 155) if transparent else "#0b1524",
    )
    if background:
        with Image.open(background) as asset:
            original = asset.convert("RGB")
            image = ImageOps.fit(original, (1080, 1920)).filter(
                ImageFilter.GaussianBlur(24)
            )
            photo = ImageOps.contain(original, (1080, 920))
        overlay = Image.new("RGBA", image.size, (6, 15, 27, 150))
        image = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")
        image.paste(photo, ((1080 - photo.width) // 2, 200 + (920 - photo.height) // 2))
    draw = ImageDraw.Draw(image)
    draw.rectangle((64, 98, 74, 158), fill="#30dfad")
    draw.text((104, 100), "GEOFLASH / INTERNATIONAL", font=font(32), fill="#30dfad")
    has_visual = background is not None or transparent
    face = font(56 if has_visual else 66)
    y = 1150 if has_visual else 450
    for line in wrap(text, draw, face, 930)[: 6 if has_visual else 11]:
        draw.text((70, y), line, font=face, fill="white")
        y += 74 if has_visual else 86
    draw.line((70, 1650, 1010, 1650), fill="#30dfad", width=3)
    for index, line in enumerate(wrap("Sources : " + sources, draw, font(24), 930)[:3]):
        draw.text((70, 1680 + index * 32), line, font=font(24), fill="#bdcde0")
    draw.text(
        (70, 1830),
        "Voix générée par IA · Synthèse éditoriale",
        font=font(23),
        fill="#bdcde0",
    )
    if background or transparent:
        draw.text(
            (70, 1795),
            "VISUEL D’ILLUSTRATION / ARCHIVES",
            font=font(22),
            fill="#bdcde0",
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target)
    return target
