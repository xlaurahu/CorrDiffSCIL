"""Build the GitHub Pages site (docs/) from the repo's Markdown guides.

Run from the repo root:

    uv run --no-project --with markdown --with pymdown-extensions --with pygments \
        python website/build.py

The .md files stay the source of truth: re-run this after editing any of them.
Images are made separately by website/make_assets.py. Styling lives in
website/static/ and is copied into docs/ on every build.
"""
import html
import re
import shutil
from pathlib import Path

import markdown
from pygments.formatters import HtmlFormatter

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
STATIC = Path(__file__).resolve().parent / "static"

REPO = "https://github.com/xlaurahu/CorrDiffSCIL"
BLOB = f"{REPO}/blob/main/"
TREE = f"{REPO}/tree/main/"

NAV = [
    ("index.html", "Home"),
    ("deploy.html", "Deploy NIM"),
    ("cluster-access.html", "Cluster Access"),
    ("expose.html", "Public Endpoint"),
    ("hosted-inference.html", "Hosted Inference"),
    ("case-studies.html", "Case Studies"),
    ("troubleshooting.html", "Troubleshooting"),
]

# Where links to a repo .md file (optionally with an anchor) should point on the site.
MD_PAGES = {
    "Kubernetes.md": "cluster-access.html",
    "ExposeNIMPublicly.md": "expose.html",
    "HostedInference.md": "hosted-inference.html",
    "troubleshoot.md": "troubleshooting.html",
}
README_ANCHORS = {
    "gpu-access-deploy-your-own-nim": "deploy.html",
    "gpu-access-deploy-your-nvidia-nim": "deploy.html",
    "non-gpu-access-hosted-inference": "hosted-inference.html",
}

FOLDER_ICON = (
    '<svg class="folder-icon" viewBox="0 0 24 24" aria-hidden="true">'
    '<path d="M3 6.75A1.75 1.75 0 0 1 4.75 5h4.19c.46 0 .9.18 1.23.51L11.5 6.84'
    'c.14.14.33.22.53.22h7.22c.97 0 1.75.78 1.75 1.75v8.44c0 .97-.78 1.75-1.75 1.75'
    'H4.75A1.75 1.75 0 0 1 3 17.25V6.75Z"/></svg>'
)
GITHUB_ICON = (
    '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 0C3.58 0 0 3.58 0 8c0 '
    '3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-'
    '2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 '
    '1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82'
    '-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 '
    '.27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 '
    '3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 '
    '0 0 0 16 8c0-4.42-3.58-8-8-8Z"/></svg>'
)

ALERT_TITLES = {"NOTE": "Note", "TIP": "Tip", "IMPORTANT": "Important",
                "WARNING": "Warning", "CAUTION": "Caution"}


# --------------------------------------------------------------------------- markdown

def render_markdown(text):
    """Markdown -> (html, toc entries). Drops the first H1 and promotes headings so the
    largest remaining one is an <h2> (the page header already provides the H1)."""
    text = re.sub(r"\A\s*# .*\n", "", text, count=1)
    levels = [len(m.group(1)) for m in re.finditer(r"^(#{1,6}) ", text, re.M)
              if not _inside_fence(text, m.start())]
    shift = 2 - min(levels) if levels else 0
    if shift > 0:
        text = _shift_headings(text, shift)
    text = text.replace(":movie_camera: ", "")
    text = _pad_fences(text)
    # Markdown merges blockquotes separated only by blank lines; a comment between them
    # keeps back-to-back alerts ([!WARNING] then [!TIP]) as separate callouts.
    text = re.sub(r"^(>\s*\[!\w+\])", r"<!-- -->\n\n\1", text, flags=re.M)

    md = markdown.Markdown(extensions=[
        "tables", "toc", "attr_list", "sane_lists",
        "pymdownx.superfences", "pymdownx.highlight", "pymdownx.betterem",
    ], extension_configs={
        "toc": {"permalink": False},
        "pymdownx.highlight": {"use_pygments": True, "guess_lang": False, "css_class": "highlight"},
    })
    body = md.convert(text)
    toc = [(t["level"], t["id"], t["name"]) for t in _flatten(md.toc_tokens) if t["level"] in (2, 3)]
    return postprocess(body), toc


def _inside_fence(text, pos):
    return text[:pos].count("```") % 2 == 1


def _pad_fences(text):
    """Put blank lines around top-level ``` fences. GitHub tolerates a fence glued to a
    paragraph or to a following `---`; Python-Markdown would wrap it in <p> or turn it
    into a setext heading."""
    out, fence = [], False
    for line in text.split("\n"):
        if line.startswith("```"):
            if not fence and out and out[-1].strip():
                out.append("")
            out.append(line)
            if fence:
                out.append("")
            fence = not fence
            continue
        out.append(line)
    return "\n".join(out)


def _shift_headings(text, shift):
    out, fence = [], False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            fence = not fence
        if not fence and re.match(r"#{1,6} ", line):
            line = "#" * shift + line
        out.append(line)
    return "\n".join(out)


def _flatten(tokens):
    for t in tokens:
        yield t
        yield from _flatten(t["children"])


def rewrite_href(href):
    if href.startswith("#") or href.startswith("mailto:"):
        return href
    m = re.match(r"(?:https://github\.com/xlaurahu/CorrDiffSCIL/blob/main/)?([^#?]+\.md)(#.*)?$", href)
    if m:
        name, anchor = m.group(1), (m.group(2) or "")
        if name == "README.md":
            return README_ANCHORS.get(anchor.lstrip("#"), "index.html")
        if name in MD_PAGES:
            return MD_PAGES[name] + anchor
    if not re.match(r"[a-z]+:", href):  # repo-relative file -> GitHub page for it
        return BLOB + href
    return href


def postprocess(body):
    # GitHub-style alerts:  > [!NOTE] ...  ->  styled callouts
    def alert(m):
        inner = m.group(1)
        a = re.match(r"\s*<p>\[!(\w+)\]\s*", inner)
        if not a or a.group(1) not in ALERT_TITLES:
            return m.group(0)
        kind = a.group(1)
        inner = "<p>" + inner[a.end():]
        inner = re.sub(r"\A<p>\s*</p>", "", inner)
        return (f'<div class="callout callout-{kind.lower()}">'
                f'<p class="callout-title">{ALERT_TITLES[kind]}</p>{inner}</div>')
    body = re.sub(r"<blockquote>(.*?)</blockquote>", alert, body, flags=re.S)

    def link(m):
        href = rewrite_href(html.unescape(m.group(1)))
        ext = href.startswith("http")
        attrs = ' target="_blank" rel="noopener"' if ext else ""
        return f'<a href="{html.escape(href)}"{attrs}'
    body = re.sub(r'<a href="([^"]*)"', link, body)
    body = re.sub(r"<table>", '<div class="table-wrap"><table>', body)
    body = body.replace("</table>", "</table></div>")
    return body


# --------------------------------------------------------------------------- layout

def related_files(items, heading="Related files"):
    """items: (label, url, description). Rendered as cards with a folder icon."""
    if not items:
        return ""
    cards = "".join(
        f'<a class="file-card" href="{url}" target="_blank" rel="noopener">{FOLDER_ICON}'
        f'<span class="file-text"><span class="file-name">{html.escape(label)}</span>'
        f'<span class="file-desc">{html.escape(desc)}</span></span>'
        f'<span class="file-cta">View &amp; download on GitHub&nbsp;&rarr;</span></a>'
        for label, url, desc in items)
    return (f'<section class="related"><h2 id="related-files">{heading}</h2>'
            f'<div class="file-grid">{cards}</div></section>')


def toc_html(toc, extra=()):
    entries = list(toc) + list(extra)
    if len(entries) < 2:
        return ""
    lis = "".join(f'<li class="toc-l{lvl}"><a href="#{i}">{html.escape(html.unescape(n))}</a></li>'
                  for lvl, i, n in entries)
    return f'<nav class="toc" aria-label="On this page"><p class="toc-title">On this page</p><ul>{lis}</ul></nav>'


def page(filename, title, body, *, lead="", toc="", wide=False, home=False):
    tabs = "".join(
        f'<a href="{href}"{" aria-current=\"page\"" if href == filename else ""}>{label}</a>'
        for href, label in NAV)
    header = "" if home else (
        f'<header class="page-header"><div class="container"><h1>{html.escape(title)}</h1>'
        f'{f"<p class=lead>{lead}</p>" if lead else ""}</div></header>')
    layout = (f'<div class="container {"" if wide else "docs-layout"}">'
              f'<article class="content">{body}</article>{toc}</div>')
    doc_title = "CorrDiff NIM Guide" if home else f"{title} · CorrDiff NIM Guide"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(doc_title)}</title>
<meta name="description" content="A guide for generating AI weather forecasts with NVIDIA Earth-2 Correction Diffusion (CorrDiff) NIM: deploy it on a GPU cluster or call a hosted endpoint from any Python environment.">
<link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="style.css">
<link rel="stylesheet" href="pygments.css">
<script src="site.js" defer></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<div class="topbar">
  <div class="container topbar-inner">
    <a class="brand" href="index.html"><img src="assets/favicon.svg" alt="" width="26" height="26"><span>CorrDiff NIM Guide</span></a>
    <a class="gh-link" href="{REPO}" target="_blank" rel="noopener">{GITHUB_ICON}<span>GitHub</span></a>
  </div>
  <nav class="tabs" aria-label="Sections"><div class="container tabs-inner">{tabs}</div></nav>
</div>
<main id="main">
{header}
{layout}
</main>
<footer class="footer"><div class="container">
  <p>Earth-2 CorrDiff NIM User Guide · Source and files on <a href="{REPO}" target="_blank" rel="noopener">GitHub</a></p>
  <p class="muted">CorrDiff, NIM and Earth2Studio are NVIDIA products. This guide documents deploying and calling CorrDiff NIM 1.0.0.</p>
</div></footer>
</body>
</html>
"""


def write(filename, content):
    (DOCS / filename).write_text(content, encoding="utf-8")
    print("wrote", f"docs/{filename}")


# --------------------------------------------------------------------------- pages

def md_page(filename, title, source_text, lead, files):
    body, toc = render_markdown(source_text)
    body += related_files(files)
    extra = [(2, "related-files", "Related files")] if files else []
    write(filename, page(filename, title, body, lead=lead, toc=toc_html(toc, extra)))


def readme_section(start, end):
    """README text from the first line starting with `start` up to the line starting with `end`."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    i = re.search(rf"^{re.escape(start)}", text, re.M).start()
    j = re.search(rf"^{re.escape(end)}", text[i:], re.M).start() + i if end else len(text)
    return text[i:j]


def player(src, variables, frames, labels, alt, interval=1100):
    """Image-sequence player (see site.js). src uses {var} and {frame} placeholders."""
    vars_attr = ",".join(f"{k}:{v}" for k, v in variables)
    first = src.format(var=variables[0][0], frame=frames[0])
    return (f'<div class="player" data-src="{src}" data-vars="{html.escape(vars_attr)}" '
            f'data-frames="{",".join(frames)}" data-labels="{html.escape("|".join(labels))}" '
            f'data-interval="{interval}">'
            f'<div class="player-stage"><img src="{first}" alt="{html.escape(alt)}" width="1600" height="1000"></div>'
            f'</div>')


def figure(src, caption, full=None, cls=""):
    link_open = f'<a href="{full}" target="_blank" rel="noopener">' if full else ""
    link_close = "</a>" if full else ""
    return (f'<figure class="fig {cls}">{link_open}<img src="{src}" alt="{html.escape(caption)}" loading="lazy">'
            f'{link_close}<figcaption>{caption}</figcaption></figure>')


HELENE_PLAYER = lambda: player(
    "assets/helene/{var}_{frame}.webp",
    [("wind", "Wind speed"), ("precip", "Precipitation"), ("vorticity", "Vorticity")],
    ["0", "1", "2", "3", "4"],
    ["Sep 26 · 18:00", "Sep 26 · 21:00", "Sep 27 · 00:00", "Sep 27 · 03:00", "Sep 27 · 06:00"],
    "CorrDiff 3 km downscaled forecast of Hurricane Helene",
)


def build_home():
    body = f"""
<section class="hero">
  <div class="hero-text">
    <p class="eyebrow">NVIDIA Earth-2 · CorrDiff NIM 1.0.0</p>
    <h1>High-resolution AI weather forecasts with CorrDiff</h1>
    <p class="hero-lead">A practical guide to running NVIDIA's Correction Diffusion (CorrDiff) model: deploy your own NIM on a GPU cluster, or send forecasts to a hosted endpoint from any Python environment, no GPU required.</p>
    <div class="hero-actions">
      <a class="btn btn-primary" href="deploy.html">Deploy your own NIM</a>
      <a class="btn btn-secondary" href="hosted-inference.html">Use hosted inference</a>
    </div>
  </div>
  <div class="hero-media card">
    {HELENE_PLAYER()}
    <p class="media-caption"><strong>Hurricane Helene, September 2024.</strong> CorrDiff 3&nbsp;km downscaled wind speed, precipitation and vorticity over the Gulf of Mexico as the storm approached landfall. <a href="case-studies.html#hurricane-helene">Read the case study&nbsp;&rarr;</a></p>
  </div>
</section>

<section class="section">
  <h2 class="section-title">Choose your path</h2>
  <div class="path-grid">
    <a class="path-card card" href="deploy.html">
      <span class="path-tag">GPU access</span>
      <h3>Deploy your own NIM</h3>
      <p>For users with a namespace on the NRP Nautilus cluster. Create your NGC credentials, launch the CorrDiff container with <code>kubectl</code>, and run inference from JupyterHub.</p>
      <span class="path-link">Deployment guide &rarr;</span>
    </a>
    <a class="path-card card" href="hosted-inference.html">
      <span class="path-tag">No GPU needed</span>
      <h3>Use a hosted endpoint</h3>
      <p>For users without GPU or Kubernetes access. Set up a Python environment on macOS, Linux or Windows and send forecast requests to an already-running CorrDiff NIM.</p>
      <span class="path-link">Hosted inference guide &rarr;</span>
    </a>
  </div>
</section>

<section class="section">
  <h2 class="section-title">In this guide</h2>
  <div class="link-grid">
    <a class="link-card" href="cluster-access.html"><h3>Cluster Access</h3><p>Install <code>kubectl</code> and <code>kubelogin</code> and connect to NRP Nautilus.</p></a>
    <a class="link-card" href="expose.html"><h3>Public Endpoint</h3><p>Expose your NIM over HTTPS so others can call it without cluster access.</p></a>
    <a class="link-card" href="case-studies.html"><h3>Case Studies</h3><p>Hurricane Helene (2024) and the Lower Ohio River Valley flood (2025).</p></a>
    <a class="link-card" href="troubleshooting.html"><h3>Troubleshooting</h3><p>Fix image-pull and authentication errors when deploying.</p></a>
  </div>
</section>

<section class="section">
  <div class="callout callout-note"><p class="callout-title">Note</p><p>CorrDiff NIM 1.1.0 was released on January 20, 2026 and requires an NVIDIA AI Enterprise subscription. This guide uses version 1.0.0.</p></div>
  <div class="resources">
    <h2 class="section-title">Resources</h2>
    <ul class="resource-list">
      <li><a href="https://www.youtube.com/watch?v=rKQSJZzlZLo" target="_blank" rel="noopener">Video tutorial: deploying CorrDiff NIM</a></li>
      <li><a href="https://docs.nvidia.com/nim/earth-2/corrdiff/latest/overview.html" target="_blank" rel="noopener">NVIDIA NIM documentation</a></li>
      <li><a href="https://build.nvidia.com/nvidia/corrdiff/modelcard" target="_blank" rel="noopener">CorrDiff model card</a></li>
      <li><a href="https://github.com/NVIDIA/earth2studio" target="_blank" rel="noopener">Earth2Studio</a></li>
    </ul>
  </div>
</section>
"""
    write("index.html", page("index.html", "Home", body, wide=True, home=True))


def build_case_studies():
    hh = "Hurricane%20Helene/"
    tv = "Tennessee%20Valley/"
    hourly = player(
        "assets/tennessee/hourly_{var}_{frame}.webp",
        [("mmday", "mm/day"), ("mmhr", "mm/hr")],
        ["03", "06", "09", "12", "15", "18", "21", "24"],
        [f"+{h} h" for h in range(3, 25, 3)],
        "CorrDiff hourly precipitation forecast over the Lower Ohio River Valley",
        interval=900,
    )
    body = f"""
<div class="case-switch" role="navigation" aria-label="Case studies">
  <a href="#hurricane-helene">Hurricane Helene · Sep 2024</a>
  <a href="#lower-ohio-river-valley-flood">Lower Ohio River Valley Flood · Apr 2025</a>
</div>

<section class="case" id="hurricane-helene">
  <p class="eyebrow">Case study 1 · September 26, 2024</p>
  <h2>Hurricane Helene</h2>
  <h3 id="helene-overview">Overview</h3>
  <p>Hurricane Helene made landfall near Perry, Florida on September 26, 2024 as a Category 4 storm, producing catastrophic rainfall, storm surge, and wind damage across the southeastern United States. The storm's rapid intensification before landfall and its exceptionally broad wind field made it one of the most impactful Atlantic hurricanes in recent history, with extreme precipitation extending hundreds of miles inland into the Appalachians and causing historic flooding in western North Carolina.</p>
  <p>This case study evaluates CorrDiff, NVIDIA's generative AI downscaling model driven by HRRR initial conditions, on its ability to reproduce the spatial structure of precipitation, surface temperature, and wind speed at 15Z on September 26, 2024 (the landfall period), and to track the storm center location against both the HRRR forecast and the observed best track.</p>

  <h3 id="helene-validation">Validation against HRRR and observed truth</h3>
  <p>CorrDiff takes HRRR (High-Resolution Rapid Refresh) output as its initial condition and generates high-resolution downscaled fields. We validate against two references:</p>
  <ul>
    <li><strong>HRRR</strong>: the operational NWP model serving as the low-resolution input baseline, representing what the model starts from.</li>
    <li><strong>Observed truth</strong>: best-track position data and surface observations, representing what actually happened.</li>
  </ul>
  <p>This dual comparison lets us assess whether CorrDiff adds value beyond the HRRR baseline and whether it can faithfully track the storm's structure and movement.</p>

  <h3 id="helene-fields">Downscaled fields at 9/26 15Z</h3>
  <div class="fig-grid">
    {figure("assets/helene/conus_precip.webp", "Precipitation", BLOB + hh + "HurrHele_CONUS_Precp_9_26_15.png")}
    {figure("assets/helene/conus_temp.webp", "Surface temperature", BLOB + hh + "HurrHele_CONUS_Temp_9_26_15.png")}
    {figure("assets/helene/conus_wind.webp", "Wind speed", BLOB + hh + "HurrHele_CONUS_Windspeed_9_26_15.png")}
  </div>

  <h3 id="helene-track">Storm track: CorrDiff vs. HRRR vs. observed</h3>
  {figure("assets/helene/track.webp", "Storm-center track predicted by CorrDiff and HRRR, compared with the observed best track.", BLOB + hh + "HurrHele_Prediction_track.png", "fig-medium")}

  <h3 id="helene-animation">CorrDiff animation</h3>
  <div class="card">{HELENE_PLAYER()}</div>
  <p class="media-caption">3&nbsp;km wind speed, precipitation and vorticity, September 26 18:00 to September 27 06:00. <a href="{BLOB}HurricaneHele.gif" target="_blank" rel="noopener">Original GIF (14&nbsp;MB)</a></p>

  <h3 id="helene-references">References</h3>
  <ul class="resource-list">
    <li><a href="https://ftp.nhc.noaa.gov/atcf/archive/" target="_blank" rel="noopener">NHC Best Track: Hurricane Helene (ATCF archive)</a></li>
    <li><a href="https://rapidrefresh.noaa.gov/hrrr/" target="_blank" rel="noopener">HRRR model, NOAA</a></li>
  </ul>
</section>

<section class="case" id="lower-ohio-river-valley-flood">
  <p class="eyebrow">Case study 2 · April 3, 2025</p>
  <h2>Lower Ohio River Valley Flood</h2>
  <h3 id="ohio-overview">Overview</h3>
  <p>The Lower Ohio River Valley is a flood-prone corridor where converging weather systems and terrain funneling can produce extreme precipitation events within a short window. On April 3, 2025, a significant rainfall event struck this region, raising flood concerns along the Ohio River and its tributaries. This area is particularly sensitive to flash flooding because the river basin drains a large upstream area, meaning even localized heavy rainfall can rapidly translate into dangerous stream rises that threaten communities downstream.</p>
  <p>Accurate, high-resolution precipitation forecasting is critical for early flood warning in this region. We evaluate CorrDiff against observational data to assess whether it can capture the spatial structure and intensity of such high-impact precipitation events.</p>

  <h3 id="ohio-validation">Validation with MRMS 3-hour radar data</h3>
  <p>As the observational benchmark, we use MRMS (Multi-Radar Multi-Sensor) Quantitative Precipitation Estimates at a 3-hour accumulation interval. MRMS is ideal for this validation for two reasons:</p>
  <ol>
    <li><strong>Spatial resolution</strong>: MRMS operates at ~1 km resolution, which closely matches CorrDiff's downscaled output resolution and allows a fair comparison of precipitation spatial patterns, peak intensities, and storm structure.</li>
    <li><strong>Temporal resolution</strong>: the 3-hour QPE product captures sub-daily rainfall evolution, enabling us to track how the precipitation system developed and compare it to CorrDiff's hourly outputs on the same timescale.</li>
  </ol>
  <p>Together, these properties make MRMS the most appropriate validation source for testing whether CorrDiff can realistically reproduce extreme rainfall at the scale relevant to flood forecasting.</p>

  <h3 id="ohio-initial">CorrDiff initial condition</h3>
  {figure("assets/tennessee/initial.webp", "CorrDiff precipitation at the initial time.", BLOB + tv + "corrdiff_precip_initial.png", "fig-medium")}

  <h3 id="ohio-daily">Daily precipitation: CorrDiff vs. MRMS radar</h3>
  <div class="fig-grid fig-grid-2">
    {figure("assets/tennessee/corrdiff_daily.webp", "CorrDiff daily precipitation", BLOB + tv + "Corrdiff_summed_precip.png")}
    {figure("assets/tennessee/mrms_daily.webp", "MRMS radar daily precipitation", BLOB + tv + "Mrms_summed_precip.png")}
  </div>

  <h3 id="ohio-hourly">Hourly precipitation</h3>
  <div class="card">{hourly}</div>
  <p class="media-caption">CorrDiff precipitation every 3 hours of the 24-hour forecast. Switch units between mm/day and mm/hr.</p>

  <h3 id="ohio-comparison">Regional CorrDiff prediction vs. MRMS and other observational products</h3>
  {figure("assets/tennessee/comparison.webp", "Regional total precipitation from CorrDiff compared with MRMS and other observational products.", BLOB + tv + "totalsumprecp.png")}

  <h3 id="ohio-uncertainty">Uncertainty measure with 8 samples</h3>
  {figure("assets/tennessee/city_timeseries.webp", "Precipitation time series at individual cities across the 8 CorrDiff ensemble samples.", BLOB + tv + "corrdiff_city_timeseries.png", "fig-narrow")}

  <h3 id="ohio-references">References</h3>
  <ul class="resource-list">
    <li><a href="https://noaa-mrms-pds.s3.amazonaws.com/index.html#CONUS/RadarOnly_QPE_03H_00.00/20250404/" target="_blank" rel="noopener">MRMS radar-only 3-hour QPE</a></li>
    <li><a href="https://www.weather.gov/lmk/HistoricRainfallFloodingApril2-62025" target="_blank" rel="noopener">CoCoRaHS / NWS: Historic Rainfall and Flooding, April 2–6, 2025</a></li>
    <li><a href="https://icharm.sdsu.edu/" target="_blank" rel="noopener">CMORPH (iCHARM)</a></li>
  </ul>
</section>
"""
    body += related_files([
        ("Hurricane Helene/", TREE + hh, "Notebooks and full-resolution figures for the Hurricane Helene case study."),
        ("Tennessee Valley/", TREE + tv, "Figures, hourly maps and MRMS radar data for the Lower Ohio River Valley flood."),
    ], heading="Case study files")
    toc = toc_html([
        (2, "hurricane-helene", "Hurricane Helene"),
        (3, "helene-fields", "Downscaled fields"),
        (3, "helene-track", "Storm track"),
        (3, "helene-animation", "Animation"),
        (2, "lower-ohio-river-valley-flood", "Lower Ohio River Valley Flood"),
        (3, "ohio-daily", "CorrDiff vs. MRMS"),
        (3, "ohio-hourly", "Hourly precipitation"),
        (3, "ohio-uncertainty", "Uncertainty"),
        (2, "related-files", "Case study files"),
    ])
    write("case-studies.html", page(
        "case-studies.html", "Case Studies", body,
        lead="How well CorrDiff reproduces two high-impact events: a landfalling hurricane and an extreme inland rainfall event.",
        toc=toc))


def main():
    DOCS.mkdir(exist_ok=True)
    for f in STATIC.iterdir():
        shutil.copy(f, DOCS / f.name) if f.suffix != ".svg" else shutil.copy(f, DOCS / "assets" / f.name)
    (DOCS / ".nojekyll").write_text("")
    (DOCS / "pygments.css").write_text(HtmlFormatter(style="github-dark").get_style_defs(".highlight"))

    deployment = ("corrdiff-nim-deployment.yaml", BLOB + "corrdiff-nim-deployment.yaml",
                  "Kubernetes Deployment and Service for the CorrDiff NIM. Replace <USERNAME> and the namespace before applying.")
    build_home()
    md_page("deploy.html", "Deploy Your Own NIM",
            readme_section("# GPU Access", "# Non-GPU Access"),
            "Run CorrDiff NIM on your own GPU allocation in the NRP Nautilus cluster.",
            [deployment])
    md_page("cluster-access.html", "Cluster Access",
            (ROOT / "Kubernetes.md").read_text(encoding="utf-8"),
            "Install the Kubernetes tools and connect to the NRP Nautilus cluster.",
            [("config", BLOB + "config", "kubectl cluster configuration (YAML) for NRP Nautilus. Save it as ~/.kube/config.")])
    md_page("expose.html", "Expose Your NIM as a Public Endpoint",
            (ROOT / "ExposeNIMPublicly.md").read_text(encoding="utf-8"),
            "Give your running NIM a public HTTPS address so others can call it without cluster access.",
            [("corrdiff-nim-ingress.yaml", BLOB + "corrdiff-nim-ingress.yaml",
              "Kubernetes Ingress confirmed working on this cluster. Replace laurahu with your username.")])
    md_page("hosted-inference.html", "Hosted Inference",
            (ROOT / "HostedInference.md").read_text(encoding="utf-8"),
            "Run CorrDiff inference from any Python environment against an already-running NIM. No GPU, no Kubernetes.",
            [("environment.yml", BLOB + "environment.yml",
              "Conda environment for Windows, with versions pinned to match uv.lock.")])
    build_case_studies()
    md_page("troubleshooting.html", "Troubleshooting",
            (ROOT / "troubleshoot.md").read_text(encoding="utf-8"),
            "Common problems when deploying CorrDiff NIM, and how to fix them.",
            [deployment])


if __name__ == "__main__":
    main()
