"""Build web-sized images for the GitHub Pages site into docs/assets/.

Run from the repo root:  uv run --with pillow python website/make_assets.py
Re-run whenever a source figure changes. Originals stay untouched.
"""
import subprocess
from pathlib import Path
from io import BytesIO

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "assets"


def save_webp(img, dest, max_w):
    dest.parent.mkdir(parents=True, exist_ok=True)
    img = img.convert("RGB")
    if img.width > max_w:
        img = img.resize((max_w, round(img.height * max_w / img.width)), Image.LANCZOS)
    img.save(dest, "WEBP", quality=86, method=6)
    print(f"{dest.relative_to(ROOT)}  {img.width}x{img.height}  {dest.stat().st_size // 1024} KB")


def open_tracked(rel):
    """Open a file from disk, or from git HEAD if it was deleted locally."""
    p = ROOT / rel
    if p.exists():
        return Image.open(p)
    blob = subprocess.run(["git", "-C", str(ROOT), "show", f"HEAD:{rel}"],
                          capture_output=True, check=True).stdout
    return Image.open(BytesIO(blob))


# 1. Hurricane Helene animation: 5 frames, each three 4800x3000 panels side by side.
gif = Image.open(ROOT / "HurricaneHele.gif")
panels = ["wind", "precip", "vorticity"]
for i in range(gif.n_frames):
    gif.seek(i)
    frame = gif.convert("RGB")
    w = frame.width // 3
    for j, name in enumerate(panels):
        save_webp(frame.crop((j * w, 0, (j + 1) * w, frame.height)),
                  OUT / "helene" / f"{name}_{i}.webp", 1600)

# 2. Case-study figures.
figures = {
    "Hurricane Helene/HurrHele_CONUS_Precp_9_26_15.png": ("helene/conus_precip.webp", 1800),
    "Hurricane Helene/HurrHele_CONUS_Temp_9_26_15.png": ("helene/conus_temp.webp", 1800),
    "Hurricane Helene/HurrHele_CONUS_Windspeed_9_26_15.png": ("helene/conus_wind.webp", 1800),
    "Hurricane Helene/HurrHele_Prediction_track.png": ("helene/track.webp", 1600),
    "Tennessee Valley/corrdiff_precip_initial.png": ("tennessee/initial.webp", 1800),
    "Tennessee Valley/Corrdiff_summed_precip.png": ("tennessee/corrdiff_daily.webp", 1800),
    "Tennessee Valley/Mrms_summed_precip.png": ("tennessee/mrms_daily.webp", 1664),
    "Tennessee Valley/totalsumprecp.png": ("tennessee/comparison.webp", 1800),
    "Tennessee Valley/corrdiff_city_timeseries.png": ("tennessee/city_timeseries.webp", 900),
}
for src, (dest, max_w) in figures.items():
    save_webp(open_tracked(src), OUT / dest, max_w)

for h in range(3, 25, 3):
    save_webp(Image.open(ROOT / f"Tennessee Valley/HourlyPrecp_mm_day/corrdiff_precip_H{h:02d}.png"),
              OUT / "tennessee" / f"hourly_mmday_{h:02d}.webp", 1400)
    save_webp(Image.open(ROOT / f"Tennessee Valley/HourlyPrecp_mm_hr/corrdiff_precip_K{h:02d}.png"),
              OUT / "tennessee" / f"hourly_mmhr_{h:02d}.webp", 1400)
