"""Native & supersampled uniform 40x40 rounded-square app-tile icons for Xiaoyu Desktop Widget."""
from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageTk

ASSETS_DIR = Path(__file__).parent / "assets"


def _make_canvas(size: int = 40, scale: int = 4) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), s


def _finish(img: Image.Image, size: int = 40) -> ImageTk.PhotoImage:
    resized = img.resize((size, size), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(resized)


def _rounded_mask(box_size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (box_size, box_size), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([0, 0, box_size - 1, box_size - 1], radius=radius, fill=255)
    return mask


def _build_native_badge(
    filename: str,
    size: int = 40,
    scale: int = 4,
    pad: int = 8,
    radius: int = 34,
    full_bleed: bool = False,
    bg_fill: str = "#f4f7fc",
    outline: str = "#60a5fa",
    inner_ratio: float = 0.74,
) -> Image.Image | None:
    """Render a native icon inside the exact same rounded-square app badge as utility icons."""
    p = ASSETS_DIR / filename
    if not p.exists():
        return None
    try:
        src = Image.open(p).convert("RGBA")
        img, d, s = _make_canvas(size, scale)
        box = s - 2 * pad

        if full_bleed:
            fitted = src.resize((box, box), Image.Resampling.LANCZOS)
            mask = _rounded_mask(box, radius)
            img.paste(fitted, (pad, pad), mask)
            d.rounded_rectangle([pad, pad, s - pad, s - pad], radius=radius, outline=outline, width=4)
        else:
            # Tightly trim transparent/near-transparent margins (alpha > 60)
            alpha = src.getchannel("A")
            bbox = alpha.point(lambda v: 255 if v > 60 else 0).getbbox() or src.getbbox()
            if bbox:
                src = src.crop(bbox)
            d.rounded_rectangle(
                [pad, pad, s - pad, s - pad], radius=radius, fill=bg_fill, outline=outline, width=4
            )
            target = int(box * inner_ratio)
            w, h = src.size
            if w > 0 and h > 0:
                ratio = min(target / w, target / h)
                nw, nh = max(1, int(round(w * ratio))), max(1, int(round(h * ratio)))
                src = src.resize((nw, nh), Image.Resampling.LANCZOS)
            ox = (s - src.width) // 2
            oy = (s - src.height) // 2
            img.paste(src, (ox, oy), src)
        return img
    except Exception:
        return None


def render_icon_images(size: int = 40) -> dict[str, Image.Image]:
    """Return uniform PIL RGBA images (size x size) for all 6 app tiles."""
    scale = 4
    pad = 8
    radius = 34
    raw: dict[str, Image.Image] = {}

    # 1. AstrBot (native blue star on crisp ice-light rounded square)
    ab = _build_native_badge(
        "astrbot.png", size=size, scale=scale, pad=pad, radius=radius,
        full_bleed=False, bg_fill="#eef5ff", outline="#38bdf8", inner_ratio=0.76,
    )
    if ab is not None:
        raw["astrbot"] = ab

    # 2. NeroNet (native 256x256 full-bleed logo clipped to exact same rounded square)
    nn = _build_native_badge(
        "neronet.png", size=size, scale=scale, pad=pad, radius=radius,
        full_bleed=True, outline="#e06c75",
    )
    if nn is not None:
        raw["neronet"] = nn

    # 3. Antigravity (native rainbow A on crisp light rounded square)
    ag = _build_native_badge(
        "antigravity.png", size=size, scale=scale, pad=pad, radius=radius,
        full_bleed=False, bg_fill="#f4f6fb", outline="#818cf8", inner_ratio=0.72,
    )
    if ag is not None:
        raw["antigravity"] = ag

    # 4. Restart (amber rounded square + circular arrow)
    img, d, s = _make_canvas(size, scale)
    d.rounded_rectangle([pad, pad, s - pad, s - pad], radius=radius, fill="#3b2f17", outline="#f59e0b", width=4)
    d.arc([38, 38, s - 38, s - 38], start=35, end=315, fill="#fbbf24", width=12)
    d.polygon([(s - 36, 36), (s - 66, 40), (s - 42, 66)], fill="#fbbf24")
    raw["restart"] = img

    # 5. Logs folder (gold rounded square + folder)
    img, d, s = _make_canvas(size, scale)
    d.rounded_rectangle([pad, pad, s - pad, s - pad], radius=radius, fill="#332815", outline="#eab308", width=4)
    d.rounded_rectangle([36, 46, 78, 70], radius=8, fill="#f59e0b")
    d.rounded_rectangle([36, 58, s - 36, s - 38], radius=12, fill="#fbbf24")
    raw["logs"] = img

    # 6. LAN Monitor Web (emerald rounded square + globe)
    img, d, s = _make_canvas(size, scale)
    d.rounded_rectangle([pad, pad, s - pad, s - pad], radius=radius, fill="#123128", outline="#10b981", width=4)
    d.ellipse([38, 38, s - 38, s - 38], outline="#34d399", width=8)
    d.ellipse([58, 38, s - 58, s - 38], outline="#34d399", width=5)
    d.line([38, s // 2, s - 38, s // 2], fill="#34d399", width=6)
    raw["web"] = img

    return {k: v.resize((size, size), Image.Resampling.LANCZOS) for k, v in raw.items()}


def load_button_icons(size: int = 40) -> dict[str, ImageTk.PhotoImage]:
    return {k: ImageTk.PhotoImage(im) for k, im in render_icon_images(size=size).items()}
