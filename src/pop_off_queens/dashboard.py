"""One-page index brief. Aggregates only; the raw catalogue stays in the local warehouse."""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path

from pop_off_queens.config import load_config
from pop_off_queens.score import COMPONENT_METRICS, _live_metrics, _metric_value

GITHUB_URL = "https://github.com/SurivivalOfTheFittest/pop_off"


def _num(value, digits=0) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:,.{digits}f}"
    return f"{int(value):,}"


def _compact(value) -> str:
    """Short form for a big count on a row. Smaller counts stay exact."""
    if value is None:
        return "-"
    number = int(value)
    sign = "-" if number < 0 else ""
    magnitude = abs(number)
    if magnitude < 10_000:
        return f"{sign}{magnitude:,}"
    for suffix, scale in (("B", 1_000_000_000), ("M", 1_000_000), ("K", 1_000)):
        if magnitude >= scale:
            scaled = magnitude / scale
            text = f"{scaled:.1f}".rstrip("0").rstrip(".")
            return f"{sign}{text}{suffix}"
    return f"{sign}{magnitude:,}"


def _pct(value) -> str:
    if value is None:
        return "-"
    return f"{value * 100:.1f}%"


def _iso(value) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def _long_date(value) -> str:
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return f"{value.day} {value.strftime('%B')} {value.year}"
    return str(value)


def _esc(value) -> str:
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _attr(value) -> str:
    return _esc(value).replace('"', "&quot;")


def _signed_pct(value) -> str:
    if value is None:
        return "-"
    return f"{value * 100:+.1f}%"


def _nav(current: str) -> str:
    links = []
    for key, href, label in (
        ("ranking", "index.html", "Rankings"),
        ("sounds", "sounds.html", "Sounds"),
        ("methodology", "methodology.html", "Methodology"),
    ):
        mark = ' aria-current="page"' if key == current else ""
        links.append(f'<a href="{href}"{mark}>{label}</a>')
    links.append(
        f'<a class="github" href="{GITHUB_URL}" aria-label="GitHub">'
        '<svg viewBox="0 0 16 16" width="18" height="18" aria-hidden="true">'
        '<path fill="currentColor" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8z"/>'
        "</svg></a>"
    )
    return (
        '<nav class="sections" aria-label="Sections">'
        + "".join(links)
        + "</nav>"
    )


def _theme_boot_script() -> str:
    return """(function () {
  document.documentElement.setAttribute("data-theme", "night-purple");
  try { localStorage.setItem("popoff-theme", "night-purple"); } catch (err) {}
})();"""


def _mast(current: str, when: str) -> str:
    dateline = f'<p class="dateline">{when}</p>' if when else ""
    return f"""<header class="mast">
  <div class="mast-bar">
    <div class="mast-brand">
      <h1 class="logo"><a href="index.html">Pop Off!</a></h1>
      <div class="mast-meta">
        <p class="logo-chart">The daily pop chart.</p>
        {dateline}
      </div>
    </div>
    {_nav(current)}
  </div>
</header>"""


SITE_URL = "https://mahi-pop-off.web.app"
PAGE_SHARE = {
    "ranking": ("index.html", "Daily pop chart of streaming reach, momentum and fan engagement across 35 artists."),
    "sounds": ("sounds.html", "TikTok sound leaderboard behind the Pop Off rankings."),
    "methodology": ("methodology.html", "How the Pop Off score is calculated."),
}


def _html_page(current: str, page_name: str, body: str, when: str) -> str:
    path, description = PAGE_SHARE[current]
    page_url = f"{SITE_URL}/{path}"
    image_url = f"{SITE_URL}/og.png"
    title = f"Pop Off — {page_name}"
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="night-purple">
<head>
<meta charset="utf-8">
<meta name="robots" content="noindex, nofollow">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{description}">
<meta property="og:type" content="website">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta property="og:url" content="{page_url}">
<meta property="og:image" content="{image_url}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{description}">
<meta name="twitter:image" content="{image_url}">
<script>
{_theme_boot_script()}
</script>
<style>
  :root,
  html[data-theme="dark"],
  html[data-theme="night-purple"] {{
    --ink: #f4eef8;
    --muted: #b7adc6;
    --line: #3c3350;
    --accent: #c9a6ef;
    --accent-soft: #2c2440;
    --sheet: #14111c;
    --card: #1e1929;
    --up: #6dcea0;
    --down: #e39aa4;
    --track: #322a42;
    --hover: #282233;
    --shadow: 0 16px 36px rgba(0, 0, 0, 0.38);
    --tip: #f4eef8;
    --tip-line: #c9a6ef;
    --tip-ink: #14111c;
    --sans: "Helvetica Neue", Helvetica, Arial, sans-serif;
    --serif: "Iowan Old Style", "Palatino Linotype", Palatino, "Times New Roman", serif;
    --page: min(1320px, calc(100vw - 24px));
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    min-height: 100vh;
    color: var(--ink);
    font-family: var(--sans);
    font-size: 15px;
    font-weight: 500;
    line-height: 1.45;
    background: var(--sheet);
    padding: 0 0 40px;
  }}
  main {{
    position: relative;
    z-index: 1;
    width: var(--page);
    margin: 0.85rem auto 48px;
    padding: 0;
    background: transparent;
  }}
  .sheet {{
    background: transparent;
    padding: 0 8px 28px;
  }}
  .mast {{
    position: sticky;
    top: 0;
    z-index: 20;
    margin: 0;
    padding: 0;
    background: var(--card);
    border: 0;
    border-bottom: 1px solid var(--line);
    border-radius: 0;
    box-shadow: none;
  }}
  .mast-bar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.55rem 1.2rem;
    flex-wrap: wrap;
    width: var(--page);
    margin: 0 auto;
    padding: 0.62rem 8px;
  }}
  .mast-brand {{
    min-width: 0;
    display: flex;
    align-items: center;
    gap: 0.75rem;
    flex-wrap: wrap;
  }}
  .mast-meta {{
    display: flex;
    flex-direction: column;
    justify-content: center;
    min-width: 0;
    gap: 0.08rem;
  }}
  .logo {{
    margin: 0;
    color: var(--accent);
    font-family: var(--serif);
    font-weight: 700;
    font-size: clamp(1.45rem, 2.4vw, 1.7rem);
    letter-spacing: -0.03em;
    line-height: 1;
  }}
  .logo a {{
    color: inherit;
    text-decoration: none;
  }}
  .logo-chart {{
    margin: 0;
    color: var(--ink);
    font-family: var(--sans);
    font-size: 0.82rem;
    font-weight: 600;
    letter-spacing: 0;
    line-height: 1.2;
  }}
  .sections {{
    display: flex;
    justify-content: flex-end;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.2rem 1.15rem;
    margin: 0 0 0 auto;
    padding: 0;
    background: transparent;
  }}
  .sections a {{
    color: var(--muted);
    text-decoration: none;
    font-weight: 600;
    font-size: 0.92rem;
    letter-spacing: 0;
    text-transform: none;
    padding: 0.15rem 0;
    border: 0;
    background: none;
    font-family: var(--sans);
    cursor: pointer;
  }}
  .sections a:hover {{ color: var(--ink); }}
  .sections a[aria-current="page"] {{
    color: var(--accent);
    text-decoration: underline;
    text-decoration-thickness: 2px;
    text-underline-offset: 0.28em;
  }}
  .sections a.github {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 0.1rem;
    border: 0;
    border-radius: 0;
    color: var(--ink);
    background: transparent;
  }}
  .sections a.github svg {{
    display: block;
    width: 1.05rem;
    height: 1.05rem;
  }}
  .dateline {{
    margin: 0;
    padding: 0;
    background: transparent;
    color: var(--muted);
    font-family: var(--sans);
    font-size: 0.74rem;
    font-weight: 500;
    line-height: 1.2;
  }}
  .prose {{
    max-width: 46rem;
    margin: 0.2rem 0 0;
  }}
  .prose h2 {{
    display: block;
    margin: 0.2rem 0 0.7rem;
  }}
  .prose h3 {{
    margin: 1.35rem 0 0.45rem;
    font-size: 1.05rem;
    letter-spacing: -0.02em;
  }}
  .prose p,
  .prose li {{
    color: var(--ink);
    font-size: 0.98rem;
    font-weight: 500;
    line-height: 1.55;
  }}
  .prose p {{ margin: 0 0 0.75rem; }}
  .prose ul {{
    margin: 0 0 0.85rem;
    padding: 0 0 0 1.15rem;
  }}
  .prose li {{ margin: 0.28rem 0; }}
  .prose a {{
    color: var(--accent);
    font-weight: 700;
  }}
  .about {{
    margin: 0.15rem 0 1.5rem;
  }}
  .about-layout {{
    display: grid;
    grid-template-columns: minmax(0, 44rem) minmax(18rem, 24rem);
    justify-content: space-between;
    gap: 1.6rem 2.4rem;
    align-items: start;
  }}
  .about h2 {{
    display: block;
    margin: 0 0 0.35rem;
    font-family: var(--serif);
    font-size: 2rem;
    font-weight: 700;
    letter-spacing: -0.03em;
  }}
  .about p.about-byline {{
    margin: 0 0 1.2rem;
    max-width: none;
    color: var(--muted);
    font-size: 0.92rem;
    font-weight: 400;
    letter-spacing: 0.01em;
  }}
  .about h3 {{
    margin: 0 0 0.75rem;
    color: var(--ink);
    font-family: var(--serif);
    font-size: 1.28rem;
    font-weight: 700;
    letter-spacing: -0.02em;
  }}
  .about p {{
    margin: 0 0 1rem;
    max-width: 44rem;
    color: var(--ink);
    font-size: 1.02rem;
    font-weight: 400;
    line-height: 1.7;
  }}
  .about-photo {{
    margin: 0;
  }}
  .about-photo img {{
    display: block;
    width: 100%;
    height: auto;
    border: 1px solid var(--line);
    border-radius: 12px;
  }}
  .method-arch-run {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0.7rem 1rem;
    margin: 0.85rem 0 0.45rem;
    padding: 0;
    list-style: none;
  }}
  .method-arch-run li {{
    display: grid;
    grid-template-columns: 1.2rem minmax(0, 1fr);
    gap: 0.5rem;
    align-items: start;
    margin: 0;
  }}
  .method-arch-run svg {{
    width: 18px;
    height: 18px;
    margin-top: 0.1rem;
    color: var(--accent);
    fill: currentColor;
  }}
  .method-arch-run b {{
    display: block;
    font-size: 0.86rem;
    font-weight: 650;
  }}
  .method-arch-run span {{
    display: block;
    margin-top: 0.08rem;
    color: var(--muted);
    font-size: 0.8rem;
    line-height: 1.35;
  }}
  .about-contact {{
    margin-top: 2.1rem;
    padding-top: 1.35rem;
    border-top: 1px solid var(--line);
  }}
  .about-links {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.85rem 1.25rem;
    margin: 0.15rem 0 0;
  }}
  .about-links a {{
    color: var(--accent);
    font-weight: 600;
    text-decoration: none;
  }}
  .about-links a:hover {{ text-decoration: underline; }}
  .method {{
    margin: 0.15rem 0 1.5rem;
  }}
  .method h2 {{
    display: block;
    margin: 0 0 0.18rem;
    font-size: 1.35rem;
  }}
  .method h3 {{
    margin: 0 0 0.45rem;
    color: var(--ink);
    font-family: var(--serif);
    font-size: 1.35rem;
    font-weight: 700;
    letter-spacing: -0.03em;
    scroll-margin-top: 6.5rem;
  }}
  .method-hero {{
    margin: 0.15rem 0 0.95rem;
  }}
  .method-section {{
    margin: 0 0 1.05rem;
  }}
  .method-pair {{
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: 0.9rem 1.6rem;
    margin: 0 0 1.05rem;
    align-items: start;
  }}
  .method-pair .method-section {{
    margin: 0;
  }}
  .method-kicker {{
    margin: -0.25rem 0 0.75rem;
    color: var(--muted);
    font-size: 0.86rem;
    font-weight: 600;
  }}
  .method p,
  .method li {{
    color: var(--ink);
    font-size: 0.95rem;
    font-weight: 500;
    line-height: 1.5;
  }}
  .method p {{ margin: 0 0 0.55rem; max-width: none; }}
  .method p.method-lead {{
    max-width: none;
    color: var(--muted);
    font-size: 0.95rem;
    line-height: 1.5;
  }}
  .method a {{
    color: var(--accent);
    font-weight: 700;
  }}
  .method-kpis {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.65rem;
    margin: 0.9rem 0 0.4rem;
  }}
  .method-kpi {{
    padding: 0.7rem 0.8rem;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 14px;
  }}
  .method-kpi span {{
    display: block;
    color: var(--muted);
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
  }}
  .method-kpi b {{
    display: block;
    margin-top: 0.2rem;
    font-size: 1.05rem;
    font-weight: 700;
  }}
  .method-bars {{
    display: grid;
    gap: 0.7rem;
    margin: 0.15rem 0 0.55rem;
  }}
  .method-bar {{
    display: grid;
    gap: 0.18rem;
  }}
  .method-bar-top {{
    display: flex;
    justify-content: space-between;
    gap: 0.75rem;
    align-items: baseline;
  }}
  .method-bar span {{
    font-size: 0.9rem;
    font-weight: 650;
  }}
  .method-bar b {{
    color: var(--accent);
    text-align: right;
    font-variant-numeric: tabular-nums;
    font-weight: 700;
  }}
  .method-bar p {{
    margin: 0;
    max-width: none;
    color: var(--muted);
    font-size: 0.82rem;
  }}
  .method-track {{
    height: 4px;
    background: var(--track);
    border-radius: 999px;
    overflow: hidden;
  }}
  .method-steps {{
    display: grid;
    gap: 0.55rem;
    margin: 0.15rem 0 0;
    padding: 0;
    list-style: none;
  }}
  .method-steps li {{
    position: relative;
    margin: 0;
    padding: 0 0 0.15rem 0.9rem;
  }}
  .method-steps li::before {{
    content: "";
    position: absolute;
    left: 0.15rem;
    top: 0.42rem;
    width: 0.38rem;
    height: 0.38rem;
    border-radius: 50%;
    background: var(--accent);
  }}
  .method-steps li:not(:last-child)::after {{
    content: "";
    position: absolute;
    left: 0.32rem;
    top: 0.9rem;
    bottom: -0.45rem;
    width: 1px;
    background: var(--line);
  }}
  .method-steps b {{
    display: block;
    margin-bottom: 0.08rem;
    font-size: 0.92rem;
  }}
  .method-steps span {{
    display: block;
    color: var(--muted);
    font-size: 0.84rem;
    line-height: 1.4;
  }}
  .method-points {{
    display: grid;
    gap: 0.6rem;
    margin: 0.15rem 0 0;
    padding: 0;
    list-style: none;
  }}
  .method-points li {{
    margin: 0;
  }}
  .method-points b {{
    display: block;
    margin-bottom: 0.08rem;
    font-size: 0.92rem;
  }}
  .method-points span {{
    display: block;
    color: var(--muted);
    font-size: 0.84rem;
    line-height: 1.4;
  }}
  .method-panel {{
    padding: 0.72rem 0.95rem 0.8rem;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 16px;
  }}
  .method-pipe {{
    display: grid;
    grid-template-columns: repeat(8, minmax(0, 1fr));
    gap: 0.55rem 0.7rem;
    margin: 0.7rem 0 0;
    padding: 0;
    list-style: none;
  }}
  .method-pipe li {{
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 0.12rem;
    margin: 0;
    padding: 0 0.85rem 0 0;
  }}
  .method-pipe li:not(:last-child)::after {{
    content: "";
    position: absolute;
    top: 0.52rem;
    left: 1.35rem;
    right: 0.2rem;
    height: 1px;
    background: var(--line);
  }}
  .method-pipe-logo {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 1.15rem;
    height: 1.15rem;
    color: var(--accent);
  }}
  .method-pipe-logo svg {{
    width: 16px;
    height: 16px;
  }}
  .method-pipe-logo svg[fill="currentColor"] {{
    fill: currentColor;
  }}
  .method-pipe b {{
    display: block;
    font-size: 0.86rem;
  }}
  .method-pipe em {{
    display: block;
    color: var(--muted);
    font-style: normal;
    font-size: 0.74rem;
    font-weight: 600;
    line-height: 1.3;
  }}
  .method-run {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.45rem 1.1rem;
    margin: 0;
    padding: 0;
    list-style: none;
  }}
  .method-run li {{
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    margin: 0;
    color: var(--muted);
    font-size: 0.88rem;
  }}
  .method-run svg {{
    width: 16px;
    height: 16px;
    color: var(--accent);
    fill: currentColor;
  }}
  .method-run b {{
    color: var(--ink);
    font-weight: 650;
  }}
  .method-track i {{
    display: block;
    height: 100%;
    background: var(--accent);
    border-radius: 999px;
  }}
  .method-table-wrap {{
    overflow-x: auto;
    margin: 0.55rem 0 0.4rem;
    border: 1px solid var(--line);
    border-radius: 16px;
    background: var(--card);
  }}
  .method table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.88rem;
  }}
  .method th,
  .method td {{
    padding: 0.55rem 0.7rem;
    border-bottom: 1px solid var(--line);
    text-align: left;
    vertical-align: top;
    font-weight: 500;
  }}
  .method th {{
    color: var(--muted);
    font-size: 0.7rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    white-space: nowrap;
  }}
  .method tr:last-child td {{ border-bottom: 0; }}
  .method-flow {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.55rem;
    margin: 0.6rem 0 0.3rem;
    padding: 0;
    list-style: none;
  }}
  .method-flow li {{
    margin: 0;
    padding: 0.7rem 0.75rem;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 14px;
  }}
  .method-flow b {{
    display: block;
    margin-bottom: 0.2rem;
    color: var(--accent);
    font-size: 0.78rem;
    letter-spacing: 0.04em;
    text-transform: uppercase;
  }}
  .method p.method-note {{
    color: var(--muted);
    font-size: 0.86rem;
  }}
  .method-arch-wrap p.method-note {{
    max-width: none;
  }}
  .method-toc {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem 0.85rem;
    margin: 0.85rem 0 0.2rem;
  }}
  .method-toc a {{
    color: var(--muted);
    font-size: 0.82rem;
    font-weight: 700;
    text-decoration: none;
  }}
  .method-toc a:hover {{ color: var(--accent); }}
  .method-grid {{
    display: grid;
    grid-template-columns: minmax(0, 1.05fr) minmax(0, 0.95fr);
    gap: 0.85rem;
    margin: 0 0 1.15rem;
  }}
  .method-card {{
    padding: 1rem 1.05rem 0.95rem;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 16px;
  }}
  .method-card h4 {{
    margin: 0 0 0.4rem;
    color: var(--accent);
    font-size: 0.74rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
  }}
  .method-card p:last-child {{ margin-bottom: 0; }}
  .method-checks {{
    display: grid;
    gap: 0.85rem;
    margin: 0.15rem 0 0;
    padding: 0;
    list-style: none;
  }}
  .method-checks li {{
    margin: 0;
  }}
  .method-checks b {{
    display: block;
    margin-bottom: 0.15rem;
    font-size: 0.95rem;
  }}
  .method-checks p {{
    margin: 0;
    max-width: none;
    color: var(--muted);
    font-size: 0.9rem;
  }}
  .method-arch-wrap {{
    margin: 0 0 1.1rem;
  }}
  .method-arch-icon {{
    display: inline-flex;
    color: var(--accent);
    margin-bottom: 0.35rem;
  }}
  .method-arch-icon svg {{
    width: 22px;
    height: 22px;
    display: block;
  }}
  .method-fold {{
    margin-top: 0.15rem;
    border-top: 1px solid var(--line);
  }}
  .method-fold details {{
    border-bottom: 1px solid var(--line);
  }}
  .method-fold summary {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    padding: 0.72rem 0.15rem;
    cursor: pointer;
    font-size: 0.98rem;
    font-weight: 650;
    list-style: none;
  }}
  .method-fold summary::-webkit-details-marker {{ display: none; }}
  .method-fold summary::after {{
    content: "";
    width: 0.45rem;
    height: 0.45rem;
    border-right: 1.5px solid var(--muted);
    border-bottom: 1.5px solid var(--muted);
    transform: rotate(45deg);
    flex: none;
  }}
  .method-fold details[open] summary::after {{
    transform: rotate(-135deg);
  }}
  .method-fold details p {{
    max-width: none;
  }}
  .method-formula {{
    margin: 0;
    color: var(--ink);
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 0.82rem;
    line-height: 1.55;
    white-space: pre-wrap;
  }}
  .method-pill {{
    display: inline-block;
    padding: 0.12rem 0.45rem;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.03em;
    white-space: nowrap;
  }}
  .method-pill.is-live {{
    color: var(--up);
    background: color-mix(in srgb, var(--up) 16%, transparent);
  }}
  .method-pill.is-out {{
    color: var(--muted);
    background: var(--track);
  }}
  .method-cover {{
    display: grid;
    gap: 0.42rem;
    margin: 0.55rem 0 0.35rem;
  }}
  .method-cover-row {{
    display: grid;
    grid-template-columns: 12.5rem minmax(0, 1fr) 5.4rem;
    gap: 0.65rem;
    align-items: center;
  }}
  .method-cover-row span {{
    font-size: 0.86rem;
    font-weight: 600;
  }}
  .method-cover-row b {{
    text-align: right;
    font-variant-numeric: tabular-nums;
    font-size: 0.86rem;
  }}
  .method-arch {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.55rem;
    margin: 0.15rem 0 0.35rem;
    padding: 0;
    list-style: none;
  }}
  .method-arch > li {{
    position: relative;
    display: flex;
    flex-direction: column;
    margin: 0;
    padding: 0.85rem 0.9rem 0.8rem;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 14px;
    text-align: left;
  }}
  .method-arch > li:not(:last-child)::after {{
    content: "›";
    position: absolute;
    top: 50%;
    right: -0.48rem;
    transform: translateY(-50%);
    color: var(--muted);
    font-size: 1.1rem;
    line-height: 1;
  }}
  .method-arch > li:nth-child(4n)::after,
  .method-arch > li:last-child::after {{ content: none; }}
  .method-arch b {{
    display: block;
    margin: 0.18rem 0 0.28rem;
    font-size: 0.92rem;
  }}
  .method-arch p {{
    margin: 0;
    max-width: none;
    color: var(--muted);
    font-size: 0.82rem;
  }}
  .method-arch-tech {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.3rem 0.45rem;
    margin: auto 0 0;
    padding: 0.55rem 0 0;
    list-style: none;
  }}
  .method-arch-tech li {{
    display: inline-flex;
    align-items: center;
    gap: 0.28rem;
    margin: 0;
    color: var(--accent);
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.02em;
  }}
  .method-arch-tech svg {{
    width: 13px;
    height: 13px;
    fill: currentColor;
  }}
  .method table.method-metrics {{
    min-width: 52rem;
  }}
  .method td.method-num,
  .method th.method-num {{
    text-align: right;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}
  .weight-list {{
    list-style: none;
    margin: 0.4rem 0 1rem;
    padding: 0;
    display: grid;
    gap: 0.45rem;
  }}
  .weight-list li {{
    display: flex;
    justify-content: space-between;
    gap: 1rem;
    margin: 0;
    padding: 0.55rem 0.8rem;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 12px;
  }}
  .weight-list b {{
    color: var(--accent);
    font-variant-numeric: tabular-nums;
  }}
  h2 {{
    display: inline-block;
    margin: 1.15rem 0 0.75rem;
    padding: 0;
    color: var(--ink);
    font-family: var(--serif);
    font-weight: 700;
    font-size: 1.35rem;
    letter-spacing: -0.03em;
  }}
  .chart-hero {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.75rem;
    margin: 0.15rem 0 0.75rem;
  }}
  .chart-lead {{
    margin: 0;
    color: var(--muted);
    font-size: 0.98rem;
    font-weight: 500;
  }}
  .hero-pill {{
    margin: 0;
    padding: 0.38rem 0.8rem;
    border: 1px solid var(--line);
    border-radius: 999px;
    background: var(--card);
    color: var(--muted);
    font-size: 0.82rem;
    font-weight: 600;
    white-space: nowrap;
  }}
  .top-stage {{
    display: grid;
    grid-template-columns: minmax(0, 42rem) minmax(18rem, 1fr);
    align-items: stretch;
    gap: 0.85rem 1rem;
    margin: 0 0 0.85rem;
  }}
  .podium {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0.75rem;
    width: 100%;
    margin: 0;
  }}
  .podium-card {{
    display: flex;
    flex-direction: column;
    min-width: 0;
    overflow: hidden;
    background: transparent;
    border: 0;
    border-radius: 0;
  }}
  .podium-photo {{
    position: relative;
    display: block;
    flex: 0 0 auto;
    width: 100%;
    aspect-ratio: 1 / 1;
    overflow: hidden;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 16px;
  }}
  .podium-photo .art {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    max-width: none;
    border-radius: 16px;
    background: var(--card);
  }}
  .podium-photo .art img {{
    position: absolute;
    inset: 0;
    display: block;
    width: 100%;
    height: 100%;
    max-width: none;
    object-fit: cover;
    object-position: center;
    transform: none;
    border-radius: 16px;
  }}
  .podium-photo .art[data-artist="ariana_grande"] img {{
    object-position: 50% 8%;
  }}
  .podium-photo .buddy {{
    display: none;
  }}
  .podium-rank {{
    position: absolute;
    z-index: 2;
    top: 0.45rem;
    left: 0.45rem;
    padding: 0.14rem 0.42rem;
    border-radius: 999px;
    background: rgba(28, 22, 48, 0.72);
    color: #fff;
    font-size: 0.74rem;
    font-weight: 700;
  }}
  .podium-meta {{
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    grid-template-rows: auto auto auto;
    align-items: start;
    gap: 0.12rem 0.55rem;
    padding: 0.48rem 0.05rem 0.15rem;
  }}
  .podium-meta h3 {{
    grid-column: 1;
    grid-row: 1;
    margin: 0;
    min-width: 0;
    font-size: 0.98rem;
    letter-spacing: -0.02em;
    line-height: 1.2;
  }}
  .podium-mom {{
    grid-column: 1 / -1;
    grid-row: 2;
    margin: 0;
    color: var(--muted);
    font-size: 0.78rem;
    font-weight: 500;
    line-height: 1.25;
  }}
  .podium-mom.up {{ color: var(--up); }}
  .podium-mom.down {{ color: var(--down); }}
  .podium-score {{
    grid-column: 2;
    grid-row: 1;
    margin: 0;
    color: var(--accent);
    font-size: 1.35rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    line-height: 1.2;
    text-align: right;
  }}
  .podium-bar {{
    grid-column: 1 / -1;
    grid-row: 3;
    height: 5px;
    margin-top: 0.38rem;
    background: var(--track);
    border-radius: 999px;
    overflow: hidden;
  }}
  .podium-bar span {{
    display: block;
    height: 100%;
    background: var(--bar-color, var(--accent));
    border-radius: 999px;
  }}
  .top-reach {{
    display: flex;
    flex-direction: column;
    min-width: 0;
    min-height: 0;
    height: 100%;
    margin: 0;
    padding: 0.72rem 0.95rem 0.45rem;
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 16px;
  }}
  .top-reach-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.45rem 0.8rem;
    flex-wrap: nowrap;
    margin: 0 0 0.4rem;
  }}
  .top-reach h2 {{
    display: block;
    flex: 1 1 auto;
    min-width: 0;
    margin: 0;
    font-size: 1.12rem;
    cursor: help;
    text-decoration: underline dotted;
    text-underline-offset: 0.22em;
  }}
  .top-reach-legend {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.35rem 1rem;
    margin: 0 0 0.4rem;
    padding: 0;
    list-style: none;
  }}
  .top-reach-legend li {{
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    color: var(--ink);
    font-size: 0.82rem;
    font-weight: 600;
  }}
  .top-reach-swatch {{
    width: 0.85rem;
    height: 0.18rem;
    border-radius: 999px;
    background: var(--line-color, var(--accent));
  }}
  .top-reach-toggle {{
    display: inline-flex;
    flex: none;
    padding: 0.12rem;
    border: 1px solid var(--line);
    border-radius: 999px;
    background: var(--sheet);
  }}
  .top-reach-toggle button {{
    margin: 0;
    padding: 0.18rem 0.62rem;
    border: 0;
    border-radius: 999px;
    background: transparent;
    color: var(--muted);
    font: 700 0.74rem var(--sans);
    cursor: pointer;
  }}
  .top-reach-toggle button[aria-pressed="true"] {{
    background: var(--accent-soft);
    color: var(--ink);
  }}
  .top-reach svg {{
    display: block;
    width: 100%;
    flex: 1 1 auto;
    height: 0;
    min-height: 0;
  }}
  .top-reach-grid {{
    stroke: var(--line);
    stroke-width: 1;
  }}
  .top-reach-axis {{
    fill: var(--muted);
    font-family: var(--sans);
    font-size: 11px;
    font-weight: 500;
  }}
  .top-reach-line {{
    fill: none;
    stroke-width: 2.4;
    stroke-linecap: round;
    stroke-linejoin: round;
  }}
  .top-reach-gap {{
    fill: none;
    stroke-width: 2.2;
    stroke-linecap: round;
    stroke-dasharray: 1.4 7;
  }}
  .top-reach-latest {{
    stroke: var(--card);
    stroke-width: 1.4;
  }}
  .top-reach-hover {{
    stroke: var(--card);
    stroke-width: 1.4;
    pointer-events: none;
  }}
  .top-reach-hover[hidden] {{ display: none; }}
  .top-reach-hit {{
    fill: transparent;
    cursor: pointer;
  }}
  .rank-intro {{
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    gap: 1rem;
    margin: 0.7rem 0 0.45rem;
  }}
  .rank-copy {{ min-width: 0; }}
  .rank-intro h2 {{
    display: block;
    margin: 0 0 0.18rem;
  }}
  .rank-count {{
    margin: 0;
    color: var(--muted);
    font-size: 0.86rem;
  }}
  .search-wrap {{ display: block; }}
  .artist-search {{
    width: min(16rem, 70vw);
    padding: 0.48rem 0.85rem;
    border: 1px solid var(--line);
    border-radius: 999px;
    background: var(--card);
    color: var(--ink);
    font: 500 0.9rem var(--sans);
  }}
  .visually-hidden {{
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0 0 0 0);
  }}
  .score-line {{
    margin: 0 0 0.85rem;
    width: 100%;
    color: var(--muted);
    font-size: 0.88rem;
    font-weight: 500;
    line-height: 1.55;
  }}
  .tip-pop {{
    position: fixed;
    z-index: 30;
    max-width: 16.5rem;
    padding: 0.4rem 0.65rem;
    background: var(--tip);
    color: var(--tip-ink);
    border: 1px solid var(--tip-line);
    border-radius: 8px;
    font-family: var(--sans);
    font-size: 0.82rem;
    font-weight: 500;
    line-height: 1.35;
    pointer-events: none;
  }}
  .tip-pop[hidden] {{ display: none; }}
  .board-scroll {{
    margin: 0.2rem 0 0;
    overflow-x: auto;
  }}
  .board {{
    background: var(--card);
    width: 100%;
    min-width: 70rem;
    border: 1px solid var(--line);
    border-radius: 18px;
    overflow: hidden;
  }}
  .rows {{
    list-style: none;
    margin: 0;
    padding: 0;
  }}
  .cols {{
    display: grid;
    width: 100%;
    grid-template-columns:
      2.5rem
      2.2rem
      11.5rem
      repeat(9, minmax(5.2rem, 1fr));
    column-gap: 0.5rem;
    align-items: center;
  }}
  .board-head {{
    padding: 0.7rem 0.75rem 0.55rem;
    background: transparent;
    color: var(--muted);
    border-bottom: 1px solid var(--line);
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
  }}
  .board-head span {{ text-align: right; white-space: normal; }}
  .board-head span:nth-child(1),
  .board-head span:nth-child(2),
  .board-head span:nth-child(3) {{ text-align: left; }}
  .board-head .reach-head {{ text-align: center; }}
  .board-head [data-tip] {{
    cursor: help;
    text-decoration: underline dotted;
    text-underline-offset: 0.22em;
  }}
  .peer {{
    padding: 0;
    border-bottom: 1px solid var(--line);
    background: transparent;
  }}
  .peer[hidden] {{ display: none; }}
  .peer .cols {{
    padding: 0.42rem 0.75rem;
  }}
  .peer:hover {{ background: var(--hover); }}
  .rank {{
    color: var(--muted);
    font-weight: 500;
    font-variant-numeric: tabular-nums;
  }}
  .art {{
    position: relative;
    width: 2.35rem;
    height: 2.35rem;
    display: block;
    overflow: hidden;
    border-radius: 999px;
    background: var(--accent-soft);
  }}
  .art img {{
    position: absolute;
    inset: 0;
    z-index: 1;
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: 50% 22%;
    transform: scale(1.18);
    transform-origin: 50% 22%;
    display: block;
    pointer-events: none;
    user-select: none;
  }}
  .art img ~ .buddy {{ visibility: hidden; }}
  .who {{
    min-width: 0;
    display: flex;
    align-items: center;
    gap: 0.45rem;
    font-weight: 700;
    font-size: 0.98rem;
    letter-spacing: -0.02em;
    line-height: 1.15;
    color: var(--ink);
    white-space: nowrap;
  }}
  .buddy {{
    width: 100%;
    height: 100%;
    display: grid;
    place-items: center;
    color: var(--accent);
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.02em;
  }}
  .score {{
    justify-self: end;
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    gap: 0.22rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    text-align: right;
    font-size: 1rem;
    color: var(--accent);
  }}
  .score-bar {{
    display: block;
    width: 3.4rem;
    height: 4px;
    background: var(--track);
    border-radius: 999px;
    overflow: hidden;
  }}
  .score-bar span {{
    display: block;
    height: 100%;
    background: var(--accent);
    border-radius: 999px;
  }}
  .peer-toggle {{
    width: 100%;
    margin: 0;
    padding: 0;
    border: 0;
    background: none;
    color: inherit;
    font-family: inherit;
    text-align: left;
    cursor: pointer;
  }}
  .caret {{
    display: inline-block;
    width: 0.42rem;
    height: 0.42rem;
    margin-left: 0.35rem;
    border-right: 2px solid var(--muted);
    border-bottom: 2px solid var(--muted);
    transform: translateY(-0.15rem) rotate(45deg);
    flex: none;
  }}
  .peer.is-open .caret {{ transform: translateY(0.1rem) rotate(-135deg); }}
  .metric {{
    justify-self: end;
    margin: 0;
    padding: 0;
    border: 0;
    background: none;
    color: inherit;
    font: inherit;
    font-weight: 400;
    font-variant-numeric: tabular-nums;
    cursor: default;
    text-decoration: none;
    white-space: nowrap;
  }}
  .metric.named {{
    cursor: help;
    text-decoration: underline dotted;
    text-underline-offset: 0.18em;
  }}
  a.metric {{
    cursor: pointer;
    color: var(--ink);
    text-decoration: none;
  }}
  .metric b {{
    font-weight: 400;
    color: var(--ink);
    font-variant-numeric: tabular-nums;
  }}
  .metric.up b {{ color: var(--up); }}
  .metric.down b {{ color: var(--down); }}
  .spark svg {{
    width: min(100%, 280px);
    height: 42px;
    background: none;
    border: 0;
    border-radius: 0;
  }}
  .board .spark {{
    display: block;
    justify-self: stretch;
    width: 100%;
    max-width: 100%;
    min-width: 0;
  }}
  .board .spark svg {{
    width: 100%;
    height: 32px;
    display: block;
    margin: 0 auto;
    background: none;
    border: 0;
    border-radius: 0;
  }}
  .spark {{ color: var(--accent); }}
  .peer:has(.metric.up) .spark {{ color: var(--up); }}
  .peer:has(.metric.down) .spark {{ color: var(--down); }}
  .spark polyline,
  .spark circle {{
    stroke: currentColor;
    fill: currentColor;
  }}
  .spark polyline {{ fill: none; }}
  .spark polyline[stroke="#2f8f5b"],
  .spark circle[fill="#2f8f5b"] {{ stroke: var(--up); fill: var(--up); }}
  .spark polyline[stroke="#c45c6a"],
  .spark circle[fill="#c45c6a"] {{ stroke: var(--down); fill: var(--down); }}
  .spark polyline[stroke="#6b3d9a"],
  .spark circle[fill="#6b3d9a"] {{ stroke: var(--accent); fill: var(--accent); }}
  .spark polyline {{ fill: none; }}
  .board .spark-scale {{
    display: none;
    margin: 0;
    padding: 0 0.8rem 0.45rem;
  }}
  .board .peer.is-open .spark-scale {{
    display: block;
  }}
  .spark-scale {{
    color: var(--muted);
    font-size: 0.92rem;
  }}
  .note {{
    color: var(--ink);
    font-size: 0.95rem;
    font-weight: 700;
    line-height: 1.45;
    max-width: none;
    margin: 0.75rem 0 0;
    padding: 0.7rem 0.95rem;
    border: 1px solid var(--line);
    border-radius: 14px;
    background: var(--card);
    box-shadow: none;
  }}
  main svg {{
    width: 100%;
    height: auto;
    background: transparent;
    border: 0;
    border-radius: 0;
  }}
  .reach {{
    list-style: none;
    margin: 1rem 0 0;
    padding: 0;
  }}
  .reach li {{
    display: flex;
    justify-content: space-between;
    gap: 1rem;
    padding: 0.4rem 0.2rem;
    border-top: 2px dotted var(--line);
    font-variant-numeric: tabular-nums;
    font-weight: 600;
  }}
  .reach .name {{ min-width: 0; font-weight: 700; }}
    .reach a {{ color: var(--accent); font-weight: 600; }}
  .sounds-page {{ margin: 0.15rem 0 0; }}
  .sounds-lead {{
    margin: 0.15rem 0 0.85rem;
    width: 100%;
    max-width: none;
    color: var(--muted);
    font-size: 0.95rem;
    font-weight: 500;
    line-height: 1.5;
    white-space: nowrap;
  }}
  .sounds-intro {{ margin-top: 0; }}
  .sounds-toolbar {{
    display: flex;
    align-items: center;
    margin: 0 0 0.55rem;
  }}
  .sounds-toggle {{
    display: inline-flex;
    padding: 0.12rem;
    border: 1px solid var(--line);
    border-radius: 999px;
    background: var(--sheet);
  }}
  .sounds-toggle button {{
    margin: 0;
    padding: 0.28rem 0.72rem;
    border: 0;
    border-radius: 999px;
    background: transparent;
    color: var(--muted);
    font: 700 0.78rem var(--sans);
    cursor: pointer;
  }}
  .sounds-toggle button[aria-pressed="true"] {{
    background: var(--accent-soft);
    color: var(--ink);
  }}
  .sounds-search {{
    width: min(16rem, 70vw);
    padding: 0.48rem 0.85rem;
    border: 1px solid var(--line);
    border-radius: 999px;
    background: var(--card);
    color: var(--ink);
    font: 500 0.9rem var(--sans);
  }}
  .sounds-count {{
    margin: 0;
    color: var(--muted);
    font-size: 0.86rem;
  }}
  .sound-creations-head {{
    grid-column: 4 / 6;
    text-align: right;
  }}
  .sound-board {{
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 18px;
    overflow: hidden;
  }}
  .sound-board[hidden] {{ display: none; }}
  .sound-head-row,
  .sound-row,
  .sound-artist-main {{
    display: grid;
    grid-template-columns: 2.1rem 2.35rem minmax(9rem, 1.3fr) minmax(6rem, 1fr) 8.6rem;
    column-gap: 0.65rem;
    align-items: center;
  }}
  .sound-head-row {{
    padding: 0.62rem 0.75rem 0.48rem;
    color: var(--muted);
    border-bottom: 1px solid var(--line);
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
  }}
  .sound-head-row span:last-child {{ text-align: right; }}
  .sound-list {{
    list-style: none;
    margin: 0;
    padding: 0;
  }}
  .sound-row,
  .sound-artist {{
    border-bottom: 1px solid var(--line);
  }}
  .sound-row:last-child,
  .sound-artist:last-child {{ border-bottom: 0; }}
  .sound-row {{
    padding: 0.42rem 0.75rem;
  }}
  .sound-row:hover,
  .sound-artist:hover {{ background: var(--hover); }}
  .sound-row[hidden],
  .sound-artist[hidden] {{ display: none; }}
  .sound-rank {{
    color: var(--muted);
    font-weight: 500;
    font-variant-numeric: tabular-nums;
  }}
  .sound-copy {{
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 0.08rem;
  }}
  .sound-title {{
    color: var(--accent);
    font-weight: 700;
    font-size: 0.95rem;
    line-height: 1.2;
    text-decoration: none;
  }}
  .sound-title:hover {{ text-decoration: underline; }}
  .sound-artist-name,
  .sound-sub {{
    color: var(--muted);
    font-size: 0.78rem;
    font-weight: 600;
    line-height: 1.2;
  }}
  .sound-bar {{
    display: block;
    height: 8px;
    background: var(--track);
    border-radius: 999px;
    overflow: hidden;
  }}
  .sound-bar span {{
    display: block;
    height: 100%;
    background: var(--accent);
    border-radius: 999px;
  }}
  .sound-bar.is-empty {{ background: transparent; }}
  .sound-count {{
    justify-self: end;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    text-align: right;
    color: var(--ink);
  }}
  .sound-count.is-missing,
  .sound-count.is-idle {{
    color: var(--muted);
    font-size: 0.78rem;
    font-weight: 700;
    white-space: nowrap;
  }}
  .sound-artist-main {{
    width: 100%;
    padding: 0.42rem 0.75rem;
    border: 0;
    background: transparent;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }}
  .sound-artist-main:disabled {{ cursor: default; }}
  .sound-artist-name {{
    color: var(--ink);
    font-size: 0.95rem;
    font-weight: 700;
  }}
  .sound-breakdown {{
    list-style: none;
    margin: 0;
    padding: 0 0.75rem 0.45rem 5.1rem;
  }}
  .sound-breakdown[hidden] {{ display: none; }}
  .sound-breakdown li {{
    display: grid;
    grid-template-columns: minmax(0, 1fr) 8.6rem;
    gap: 0.65rem;
    padding: 0.28rem 0;
    border-top: 1px solid var(--line);
  }}
  .sound-empty {{
    margin: 0.8rem 0 0;
    color: var(--muted);
  }}
  @media (max-width: 1080px) {{
    .top-stage {{
      grid-template-columns: 1fr;
      gap: 0.7rem;
    }}
    .podium {{
      width: min(100%, 42rem);
    }}
    .top-reach {{ height: auto; }}
    .top-reach svg {{ height: auto; min-height: 0; }}
    .method-pipe {{ grid-template-columns: repeat(4, minmax(0, 1fr)); }}
    .method-pipe li:nth-child(4n)::after {{ content: none; }}
  }}
  @media (max-width: 820px) {{
    main {{ width: auto; margin: 0.7rem 12px 32px; }}
    .sheet {{ padding: 0.2rem 4px 4px; }}
    .mast-bar {{
      width: auto;
      padding: 0.55rem 12px;
      align-items: flex-start;
    }}
    .mast-brand {{ gap: 0.45rem 0.65rem; }}
    .sections {{ justify-content: flex-end; }}
    .chart-hero,
    .rank-intro {{ grid-template-columns: 1fr; display: grid; }}
    .top-stage {{
      grid-template-columns: 1fr;
      gap: 0.7rem;
    }}
    .top-reach {{ padding: 0.75rem 0.75rem 0.65rem; height: auto; }}
    .top-reach h2 {{ font-size: 1.02rem; }}
    .top-reach svg {{ height: auto; min-height: 0; }}
    .podium {{
      width: min(100%, 42rem);
      gap: 0.5rem;
    }}
    .podium-meta h3 {{ font-size: 0.82rem; min-height: 2.4em; }}
    .podium-score {{ font-size: 1.05rem; }}
    .podium-mom {{ font-size: 0.7rem; }}
    .hero-pill {{ justify-self: start; }}
    .method-kpis,
    .method-flow,
    .method-grid,
    .method-steps,
    .method-bars,
    .method-pair,
    .method-pipe,
    .about-layout {{ grid-template-columns: 1fr; }}
    .method-pipe li:not(:last-child)::after {{ content: none; }}
    .method-pipe li {{
      display: grid;
      grid-template-columns: 1.35rem minmax(0, 1fr);
      column-gap: 0.65rem;
      padding: 0 0 0.85rem;
    }}
    .method-pipe li:not(:last-child)::before {{
      content: "";
      position: absolute;
      left: 0.48rem;
      top: 1.2rem;
      bottom: 0;
      width: 1px;
      background: var(--line);
    }}
    .method-pipe-logo {{ grid-row: 1 / span 2; }}
    .method-pipe b,
    .method-pipe em {{ grid-column: 2; }}
    .about-photo {{ max-width: 22rem; order: -1; }}
    .method-arch-run {{ grid-template-columns: 1fr; }}
    .method-arch {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    .method-arch > li:not(:last-child)::after {{ content: none; }}
    .method-cover-row {{ grid-template-columns: 7.5rem minmax(0, 1fr) 4.6rem; }}
  }}
  @media (max-width: 420px) {{
    .artist-search {{ width: 100%; }}
    .sounds-lead {{ white-space: normal; }}
    .method-kpis,
    .method-flow,
    .method-arch,
    .method-grid {{ grid-template-columns: 1fr; }}
    .method-arch > li:not(:last-child)::after {{ content: none; }}
    .method-cover-row {{ grid-template-columns: minmax(0, 1fr) 4.6rem; }}
    .method-cover-row > span:first-child {{ grid-column: 1; grid-row: 1; }}
    .method-cover-row b {{ grid-column: 2; grid-row: 1; }}
    .method-cover-row .method-track {{ grid-column: 1 / -1; grid-row: 2; }}
    .sounds-search {{ width: 100%; }}
    .sound-head-row,
    .sound-row,
    .sound-artist-main {{
      grid-template-columns: 1.6rem 2.2rem minmax(0, 1fr) auto;
      row-gap: 0.28rem;
    }}
    .sound-creations-head {{ grid-column: 4; }}
    .sound-copy {{ grid-column: 3; }}
    .sound-count {{ grid-column: 4; grid-row: 1; }}
    .sound-row .sound-bar,
    .sound-artist-main .sound-bar {{
      display: block;
      grid-column: 3 / 5;
      grid-row: 2;
    }}
    .sound-breakdown {{ padding-left: 4.4rem; }}
    .top-reach h2 {{ font-size: 0.92rem; }}
    .top-reach-toggle button {{ padding: 0.16rem 0.48rem; }}
  }}
</style>
</head>
<body>
{_mast(current, when)}
<main>
  <div class="sheet">
{body}
  </div>
</main>
<script>
(function () {{
  document.querySelectorAll(".peer-toggle").forEach(function (button) {{
    button.addEventListener("click", function () {{
      var peer = button.closest(".peer");
      var open = peer.classList.toggle("is-open");
      button.setAttribute("aria-expanded", open ? "true" : "false");
    }});
  }});
  var pop = document.createElement("div");
  pop.className = "tip-pop";
  pop.setAttribute("role", "tooltip");
  pop.hidden = true;
  document.body.appendChild(pop);
  function showTip(el) {{
    var text = el.getAttribute("data-tip");
    if (!text) return;
    pop.textContent = text;
    pop.hidden = false;
    var box = el.getBoundingClientRect();
    var width = pop.offsetWidth;
    var height = pop.offsetHeight;
    var left = box.left + box.width / 2 - width / 2;
    left = Math.max(8, Math.min(left, window.innerWidth - width - 8));
    var top = box.top - height - 8;
    if (top < 8) top = box.bottom + 8;
    pop.style.left = left + "px";
    pop.style.top = top + "px";
  }}
  function hideTip() {{ pop.hidden = true; }}
  document.addEventListener("mouseover", function (event) {{
    var tipEl = event.target.closest("[data-tip]");
    if (tipEl) showTip(tipEl);
  }});
  document.addEventListener("mouseout", function (event) {{
    var tipEl = event.target.closest("[data-tip]");
    if (!tipEl) return;
    var next = event.relatedTarget;
    if (next && tipEl.contains(next)) return;
    hideTip();
  }});
  document.addEventListener("focusin", function (event) {{
    var tipEl = event.target.closest("[data-tip]");
    if (tipEl) showTip(tipEl);
  }});
  document.addEventListener("focusout", function (event) {{
    var tipEl = event.target.closest("[data-tip]");
    if (tipEl) hideTip();
  }});
  var search = document.querySelector(".artist-search");
  if (search) {{
    search.addEventListener("input", function () {{
      var q = search.value.trim().toLowerCase();
      var shown = 0;
      document.querySelectorAll(".rows .peer").forEach(function (peer) {{
        var name = (peer.getAttribute("data-name") || "").toLowerCase();
        var match = !q || name.indexOf(q) !== -1;
        peer.hidden = !match;
        if (match) shown += 1;
      }});
      var count = document.querySelector(".rank-count");
      if (count) {{
        count.textContent = shown + " of " + count.getAttribute("data-total") + " artists";
      }}
    }});
  }}
  var lockedArt = {json.dumps(_artist_crops(), separators=(",", ":"))};
  function clamp(value, low, high) {{ return Math.max(low, Math.min(high, value)); }}
  function artOf(key) {{
    var saved = lockedArt[key] || {{}};
    return {{
      x: clamp(Number(saved.x == null ? 50 : saved.x), 0, 100),
      y: clamp(Number(saved.y == null ? 22 : saved.y), 0, 100),
      s: clamp(Number(saved.s == null ? 1.18 : saved.s), 1, 3)
    }};
  }}
  function paintArt(frame) {{
    var img = frame.querySelector("img");
    if (!img) return;
    if (frame.closest(".podium-photo")) {{
      img.style.objectFit = "cover";
      img.style.objectPosition = frame.getAttribute("data-artist") === "ariana_grande" ? "50% 8%" : "center";
      img.style.transformOrigin = "center";
      img.style.transform = "none";
      return;
    }}
    var pos = artOf(frame.getAttribute("data-artist"));
    img.style.objectFit = "cover";
    img.style.objectPosition = pos.x + "% " + pos.y + "%";
    img.style.transformOrigin = pos.x + "% " + pos.y + "%";
    img.style.transform = "scale(" + pos.s + ")";
  }}
  document.querySelectorAll(".art[data-artist]").forEach(paintArt);
  var chartRoot = document.querySelector(".top-reach[data-chart]");
  if (chartRoot) {{
    var payload = JSON.parse(chartRoot.getAttribute("data-chart"));
    var svg = chartRoot.querySelector("svg");
    var mode = "absolute";
    var hoverDot = null;
    function parseDay(iso) {{
      var parts = iso.split("-");
      return Date.UTC(+parts[0], +parts[1] - 1, +parts[2]);
    }}
    function dayGap(a, b) {{
      return Math.round((parseDay(b) - parseDay(a)) / 86400000);
    }}
    function compactCount(value) {{
      var scaled = value / 1000000;
      if (Math.abs(value) >= 1000000) return scaled.toFixed(1).replace(/\\.0$/, "") + "M";
      return Math.round(value / 1000) + "K";
    }}
    function shortDate(iso) {{
      var parts = iso.split("-");
      var months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
      return Number(parts[2]) + " " + months[Number(parts[1]) - 1];
    }}
    function longDate(iso) {{
      var parts = iso.split("-");
      var months = ["January","February","March","April","May","June","July","August","September","October","November","December"];
      return Number(parts[2]) + " " + months[Number(parts[1]) - 1] + " " + parts[0];
    }}
    function plotted(point) {{
      return mode === "indexed" ? point.index : point.listeners;
    }}
    function axisLabel(value) {{
      return mode === "indexed" ? String(Math.round(value)) : compactCount(value);
    }}
    function axisTicks(low, high) {{
      var span = Math.max(high - low, mode === "indexed" ? 1 : 1000000);
      var pad = span * 0.08;
      var lo = low - pad;
      var hi = high + pad;
      var candidates;
      var align = null;
      if (mode === "indexed") {{
        candidates = [5, 10, 20, 25, 50];
      }} else {{
        var magnitude = Math.pow(10, Math.floor(Math.log10(span)));
        var grain = magnitude / 2;
        align = grain;
        candidates = [1, 2, 3, 4, 5, 10].map(function (factor) {{ return grain * factor; }});
      }}
      var chosen = [];
      for (var i = 0; i < candidates.length; i += 1) {{
        var step = candidates[i];
        var start = align ? Math.floor(lo / align) * align : Math.floor(lo / step) * step;
        while (start > lo) start -= step;
        var ticks = [];
        var value = start;
        var guard = 0;
        while (value < hi - step * 1e-6 && guard < 16) {{
          ticks.push(value);
          value += step;
          guard += 1;
        }}
        ticks.push(value);
        chosen = ticks;
        if (ticks.length >= 3 && ticks.length <= 6 && ticks[0] <= lo && ticks[ticks.length - 1] >= hi - 1) {{
          break;
        }}
      }}
      return chosen.map(function (tick) {{ return Math.round(tick); }});
    }}
    function tipText(series, point) {{
      var raw = Math.round(point.listeners).toLocaleString("en-US");
      if (mode === "indexed") {{
        return series.name + " · " + longDate(point.date) + " · " + point.index.toFixed(1) + " index · " + raw + " monthly listeners";
      }}
      return series.name + " · " + longDate(point.date) + " · " + raw + " monthly listeners";
    }}
    function segments(points) {{
      var groups = [];
      var current = [];
      points.forEach(function (point, index) {{
        if (index && dayGap(points[index - 1].date, point.date) > 1) {{
          if (current.length) groups.push(current);
          current = [];
        }}
        current.push(point);
      }});
      if (current.length) groups.push(current);
      return groups;
    }}
    function draw() {{
      if (!svg || !payload.series.length) return;
      var box = svg.getBoundingClientRect();
      var width = 720;
      var measured = box.height > 80 ? box.height : 220;
      var height = Math.max(180, Math.round(width * measured / Math.max(box.width, 1)));
      var left = 58, right = 16, topPad = 14, bottom = 36;
      var plotW = width - left - right;
      var plotH = height - topPad - bottom;
      var start = payload.start;
      var end = payload.end;
      var spanDays = Math.max(dayGap(start, end), 1);
      var values = [];
      payload.series.forEach(function (series) {{
        series.points.forEach(function (point) {{ values.push(plotted(point)); }});
      }});
      if (!values.length) return;
      var low = Math.min.apply(null, values);
      var high = Math.max.apply(null, values);
      var yTicks = axisTicks(low, high);
      var yMin = yTicks[0];
      var yMax = yTicks[yTicks.length - 1];
      var ySpan = Math.max(yMax - yMin, 1);
      function xAt(iso) {{
        return left + plotW * dayGap(start, iso) / spanDays;
      }}
      function yAt(value) {{
        return topPad + plotH * (1 - (value - yMin) / ySpan);
      }}
      var bits = [];
      yTicks.forEach(function (value) {{
        var y = yAt(value);
        bits.push('<line class="top-reach-grid" x1="' + left.toFixed(1) + '" y1="' + y.toFixed(1) + '" x2="' + (width - right).toFixed(1) + '" y2="' + y.toFixed(1) + '"/>');
        bits.push('<text class="top-reach-axis" x="' + (left - 8).toFixed(1) + '" y="' + (y + 3.5).toFixed(1) + '" text-anchor="end">' + axisLabel(value) + "</text>");
      }});
      payload.ticks.forEach(function (iso, index) {{
        var anchor = index === 0 ? "start" : (index === payload.ticks.length - 1 ? "end" : "middle");
        bits.push('<text class="top-reach-axis" x="' + xAt(iso).toFixed(1) + '" y="' + (height - 12).toFixed(1) + '" text-anchor="' + anchor + '">' + shortDate(iso) + "</text>");
      }});
      payload.series.forEach(function (series) {{
        var groups = segments(series.points);
        for (var gap = 1; gap < groups.length; gap += 1) {{
          var before = groups[gap - 1][groups[gap - 1].length - 1];
          var after = groups[gap][0];
          bits.push('<line class="top-reach-gap" stroke="' + series.color + '" x1="' + xAt(before.date).toFixed(1) + '" y1="' + yAt(plotted(before)).toFixed(1) + '" x2="' + xAt(after.date).toFixed(1) + '" y2="' + yAt(plotted(after)).toFixed(1) + '"/>');
        }}
        groups.forEach(function (group) {{
          if (group.length < 2) return;
          var pts = group.map(function (point) {{
            return xAt(point.date).toFixed(1) + "," + yAt(plotted(point)).toFixed(1);
          }});
          bits.push('<polyline class="top-reach-line" stroke="' + series.color + '" points="' + pts.join(" ") + '"/>');
        }});
        if (series.points.length) {{
          var latest = series.points[series.points.length - 1];
          bits.push('<circle class="top-reach-latest" cx="' + xAt(latest.date).toFixed(1) + '" cy="' + yAt(plotted(latest)).toFixed(1) + '" r="3.6" fill="' + series.color + '"/>');
        }}
        series.points.forEach(function (point) {{
          bits.push('<circle class="top-reach-hit" cx="' + xAt(point.date).toFixed(1) + '" cy="' + yAt(plotted(point)).toFixed(1) + '" r="9" data-tip="' + tipText(series, point).replace(/&/g, "&amp;").replace(/"/g, "&quot;") + '" data-series="' + series.key + '" data-date="' + point.date + '"/>');
        }});
      }});
      bits.push('<circle class="top-reach-hover" cx="0" cy="0" r="4.2" fill="none" hidden="true"/>');
      svg.setAttribute("viewBox", "0 0 " + width + " " + height);
      svg.innerHTML = bits.join("");
      hoverDot = svg.querySelector(".top-reach-hover");
    }}
    function showHover(hit) {{
      if (!hoverDot || !hit) return;
      hoverDot.removeAttribute("hidden");
      hoverDot.setAttribute("cx", hit.getAttribute("cx"));
      hoverDot.setAttribute("cy", hit.getAttribute("cy"));
      var series = payload.series.find(function (item) {{ return item.key === hit.getAttribute("data-series"); }});
      hoverDot.setAttribute("fill", series ? series.color : "var(--accent)");
    }}
    function hideHover() {{
      if (hoverDot) hoverDot.setAttribute("hidden", "true");
    }}
    chartRoot.querySelectorAll("[data-mode]").forEach(function (button) {{
      button.addEventListener("click", function () {{
        mode = button.getAttribute("data-mode") === "indexed" ? "indexed" : "absolute";
        chartRoot.querySelectorAll("[data-mode]").forEach(function (other) {{
          other.setAttribute("aria-pressed", other === button ? "true" : "false");
        }});
        hideHover();
        draw();
      }});
    }});
    svg.addEventListener("mouseover", function (event) {{
      var hit = event.target.closest(".top-reach-hit");
      if (hit) showHover(hit);
    }});
    svg.addEventListener("mouseout", function (event) {{
      var hit = event.target.closest(".top-reach-hit");
      if (!hit) return;
      var next = event.relatedTarget;
      if (next && hit.contains(next)) return;
      hideHover();
    }});
    window.addEventListener("resize", draw);
    draw();
    requestAnimationFrame(draw);
  }}
  var soundsPage = document.querySelector(".sounds-page");
  if (soundsPage && soundsPage.querySelector("[data-sound-board]")) {{
    var soundView = "song";
    var soundSearch = soundsPage.querySelector(".sounds-search");
    var soundCount = soundsPage.querySelector(".sounds-count");
    var soundEmpty = soundsPage.querySelector(".sound-empty");
    function applySounds() {{
      var query = (soundSearch && soundSearch.value || "").trim().toLowerCase();
      var shown = 0;
      soundsPage.querySelectorAll("[data-sound-board]").forEach(function (board) {{
        var active = board.getAttribute("data-sound-board") === soundView;
        board.hidden = !active;
        board.querySelectorAll(".sound-row, .sound-artist").forEach(function (row) {{
          var hay = (row.getAttribute("data-search") || "").toLowerCase();
          var match = !query || hay.indexOf(query) !== -1;
          row.hidden = !active || !match;
          if (active && match) shown += 1;
        }});
      }});
      if (soundCount) {{
        var total = soundView === "artist"
          ? Number(soundCount.getAttribute("data-artists") || 0)
          : Number(soundCount.getAttribute("data-songs") || 0);
        var noun = soundView === "artist" ? "artists" : "songs";
        soundCount.textContent = shown + " of " + total + " " + noun;
      }}
      if (soundEmpty) soundEmpty.hidden = shown !== 0;
    }}
    soundsPage.querySelectorAll("[data-sound-view]").forEach(function (button) {{
      button.addEventListener("click", function () {{
        soundView = button.getAttribute("data-sound-view") === "artist" ? "artist" : "song";
        soundsPage.querySelectorAll("[data-sound-view]").forEach(function (other) {{
          other.setAttribute("aria-pressed", other === button ? "true" : "false");
        }});
        applySounds();
      }});
    }});
    if (soundSearch) soundSearch.addEventListener("input", applySounds);
    soundsPage.querySelectorAll(".sound-artist-main").forEach(function (button) {{
      button.addEventListener("click", function () {{
        if (button.disabled) return;
        var item = button.closest(".sound-artist");
        var open = item.classList.toggle("is-open");
        button.setAttribute("aria-expanded", open ? "true" : "false");
        var breakdown = item.querySelector(".sound-breakdown");
        if (breakdown) breakdown.hidden = !open;
      }});
    }});
    applySounds();
  }}
}})();
</script>
</body>
</html>
"""


def render_pages(
    primary: list[dict],
    listeners: list[dict],
    sounds: list[dict] | None = None,
) -> dict[str, str]:
    primary = sorted(primary, key=lambda row: (row["index_rank"], row["artist_name"]))
    by_listener: dict[str, list[dict]] = {}
    for row in listeners:
        by_listener.setdefault(row["artist_key"], []).append(row)
    rows_html = "\n".join(
        _rank_row(row, by_listener.get(row["artist_key"], []))
        for row in primary
    )
    when = _long_date(primary[0]["snapshot_date"])
    sound_html = _sounds_section(sounds or [], primary)
    source_pill = "Kworb & TikTok" if sound_html else "Kworb"
    if not sound_html:
        sound_html = (
            '<div class="sounds-page">\n'
            '  <p class="sounds-lead">Explore the TikTok sound data behind the Pop Off rankings, '
            "covering singles released within the past four months.</p>\n"
            '  <p class="note">No sound readings for this snapshot. A missing reading stays blank.</p>\n'
            "</div>"
        )
    count = len(primary)
    sections = {
        "index.html": (
            "ranking",
            "Ranking",
            f"""  <div class="chart-hero">
    <p class="chart-lead">Streaming reach, momentum and fan engagement.</p>
    <p class="hero-pill">{count} artists · {source_pill}</p>
  </div>
  <div class="top-stage">
  {_podium(primary)}
  {_top_listeners_chart(primary, by_listener)}
  </div>
  <div class="rank-intro">
    <div class="rank-copy">
      <h2>Artist rankings</h2>
      <p class="rank-count" data-total="{count}">{count} of {count} artists</p>
    </div>
    <label class="search-wrap">
      <span class="visually-hidden">Search artists</span>
      <input class="artist-search" type="search" placeholder="Search artists…" autocomplete="off">
    </label>
  </div>
  <div class="board-scroll">
  <div class="board">
    {_board_head()}
    <ol class="rows">
    {rows_html}
    </ol>
  </div>
  </div>""",
        ),
        "sounds.html": ("sounds", "TikTok sounds", sound_html),
    }


    return {name: _html_page(current, page_name, body, when) for name, (current, page_name, body) in sections.items()}


def render_static_pages() -> dict[str, str]:
    """Methodology. This page does not read a snapshot."""
    return {
        "methodology.html": _html_page("methodology", "Methodology", _methodology_page(), ""),
    }


def _weight_items(row: dict) -> list[tuple[str, int]]:
    weights = row.get("component_weights") or {}
    order = (
        "consumption",
        "momentum",
        "intensity",
        "release_heat",
        "catalogue",
        "social_heat",
    )
    labels = {
        "consumption": "Streaming reach",
        "momentum": "Momentum",
        "intensity": "Streams per listener",
        "release_heat": "Song performance",
        "catalogue": "Catalogue engagement",
        "social_heat": "TikTok sounds",
    }
    live = [key for key in order if isinstance(weights.get(key), (int, float))]
    if not live:
        return []
    percents = _share_percents([float(weights[key]) for key in live])
    return [(labels[key], pct) for key, pct in zip(live, percents)]


def _source_link(path: str, label: str) -> str:
    href = f"{GITHUB_URL}/blob/index-release-heat/{path}"
    return f'<a href="{_attr(href)}">{_esc(label)}</a>'


def _arch_icon(kind: str) -> str:
    icons = {
        "sources": '<circle cx="12" cy="12" r="8"/><path d="M4 12h16M12 4c2.4 2.6 2.4 13.4 0 16M12 4c-2.4 2.6-2.4 13.4 0 16"/>',
        "ingest": '<path d="M12 4v10"/><path d="M8 10l4 4 4-4"/><path d="M5 18h14"/>',
        "warehouse": '<ellipse cx="12" cy="7" rx="7" ry="3"/><path d="M5 7v10c0 1.7 3.1 3 7 3s7-1.3 7-3V7"/>',
        "transform": '<path d="M4 7h10"/><path d="M10 3l4 4-4 4"/><path d="M20 17H10"/><path d="M14 13l-4 4 4 4"/>',
        "score": '<path d="M8 8l-4 4 4 4"/><path d="M16 8l4 4-4 4"/>',
        "validate": '<path d="M5 12.5l4 4 10-10"/>',
        "report": '<rect x="5" y="4" width="14" height="16" rx="2"/><path d="M8 9h8M8 13h8M8 17h5"/>',
        "publish": '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3z"/><path d="M12 12l8-4.5M12 12v9M12 12L4 7.5"/>',
    }
    return (
        '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" '
        'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        f"{icons[kind]}</svg>"
    )


def _weight_pct(weight: float) -> str:
    pct = round(weight * 100, 2)
    if abs(pct - round(pct)) < 1e-9:
        return f"{pct:.0f}%"
    return f"{pct:.2f}%"


def _pipe_mark(kind: str) -> str:
    if kind in {"python", "bigquery", "dbt", "firebase", "scheduler", "cloudrun"}:
        return _about_icon(kind)
    return _arch_icon(kind)


def _methodology_page() -> str:
    config = load_config()
    weights = config.schemes["primary"]
    locked = (
        ("consumption", "Streaming reach", "Daily streams and monthly listeners."),
        ("momentum", "Momentum", "Percentage change in monthly listeners over the observation period."),
        ("intensity", "Streams per listener", "Daily streams divided by monthly listeners."),
        ("release_heat", "Song performance", "Stream share of the best-performing eligible song."),
        ("catalogue", "Catalogue engagement", "Share of streams outside the recent single and biggest older track."),
        ("social_heat", "TikTok sounds", "Videos using eligible singles released within the previous four calendar months."),
    )
    bars = "".join(
        '<div class="method-bar">'
        '<div class="method-bar-top">'
        f"<span>{_esc(label)}</span>"
        f"<b>{_weight_pct(weights[key])}</b>"
        "</div>"
        f'<span class="method-track"><i style="width:{100 * weights[key] / max(weights[item[0]] for item in locked):.0f}%"></i></span>'
        f"<p>{_esc(note)}</p>"
        "</div>"
        for key, label, note in locked
    )
    metric_rows = (
        ("Daily streams", "Streaming reach", "Consistent", "Kworb artist-header daily streams.", "Percentile rank among the tracked artists."),
        ("Monthly listeners", "Streaming reach", "Consistent", "Kworb monthly listeners on the snapshot date.", "Percentile rank among the tracked artists."),
        ("Momentum", "Momentum", "Consistent", "Percentage change from the first observation date shared by every tracked artist to the last such date before the snapshot.", "Percentile rank of that change. Snapshot-day listeners are not used."),
        ("Streams per listener", "Streams per listener", "Consistent", "Daily streams divided by monthly listeners.", "Percentile rank among the tracked artists."),
        ("Song performance", "Song performance", "Consistent", "The larger of the recent single's stream share and the biggest other lead song's stream share.", "The two shares are not added. A feature is not treated as the other lead song. The result is then percentile-ranked."),
        ("Catalogue engagement", "Catalogue engagement", "Consistent", "Share of listed track streams remaining after the recent single and the single biggest older track.", "That older track can be a feature. The result is then percentile-ranked."),
        ("TikTok sounds", "TikTok sounds", "Conditional", "Videos on configured sound pages for singles released in the four calendar months before the snapshot.", "On a collected day, an artist with no eligible single scores as zero videos. An unread page excludes the metric for every artist."),
    )
    metric_html = "".join(
        "<tr>"
        f"<td>{_esc(name)}</td>"
        f"<td>{_esc(piece)}</td>"
        f"<td>{_esc(kind)}</td>"
        f"<td>{_esc(definition)}</td>"
        f"<td>{_esc(transform)}</td>"
        "</tr>"
        for name, piece, kind, definition, transform in metric_rows
    )
    pipe = (
        ("sources", "Kworb · TikTok", "Collect"),
        ("python", "Python", "Ingest"),
        ("bigquery", "BigQuery", "Warehouse"),
        ("bigquery", "BigQuery SQL", "Transform"),
        ("python", "Python", "Score"),
        ("dbt", "dbt", "Validate"),
        ("python", "Python", "Report"),
        ("firebase", "Firebase", "Publish"),
    )
    pipe_html = "".join(
        "<li>"
        f'<span class="method-pipe-logo">{_pipe_mark(kind)}</span>'
        f"<b>{_esc(stage)}</b>"
        f"<em>{_esc(tech)}</em>"
        "</li>"
        for kind, tech, stage in pipe
    )
    run_html = "".join(
        "<li>"
        f"{_about_icon(kind)}"
        f"<b>{_esc(name)}</b>"
        f"{_esc(copy)}"
        "</li>"
        for kind, name, copy in (
            ("scheduler", "Cloud Scheduler", "starts the daily run"),
            ("cloudrun", "Cloud Run", "runs the pipeline"),
        )
    )
    return f"""  <article class="method">
    <div class="method-hero">
      <h2>Methodology</h2>
      <p class="method-lead">Pop Off ranks artists daily based on streaming performance, momentum and fan engagement. Each artist receives a weighted score out of 100 based on their performance relative to other artists on the chart.</p>
    </div>
    <div class="method-pair">
      <section class="method-section" aria-labelledby="score-composition">
        <h3 id="score-composition">Score composition</h3>
        <div class="method-bars">{bars}</div>
        <p class="method-note">If a category is unavailable, its weight is redistributed proportionally across the remaining categories.</p>
      </section>
      <section class="method-section" aria-labelledby="how-scores-work">
        <h3 id="how-scores-work">How scores are calculated</h3>
        <ol class="method-steps">
          <li><b>Raw metrics</b><span>Collect streaming and engagement data.</span></li>
          <li><b>Percentile ranks</b><span>Convert each metric into a percentile rank across artists.</span></li>
          <li><b>Weighted score</b><span>Combine category scores using their assigned weights.</span></li>
          <li><b>Final ranking</b><span>Rank artists by their overall score.</span></li>
        </ol>
      </section>
    </div>
    <section class="method-section" aria-labelledby="architecture">
      <h3 id="architecture">Behind the scenes</h3>
      <div class="method-panel">
        <ul class="method-run">{run_html}</ul>
        <ol class="method-pipe">{pipe_html}</ol>
      </div>
    </section>
    <div class="method-pair">
      <section class="method-section" aria-labelledby="reliability">
        <h3 id="reliability">Data quality</h3>
        <ul class="method-points">
          <li><b>Missing data</b><span>Metrics are scored only when data is available for all tracked artists.</span></li>
          <li><b>Independent validation</b><span>Scores are calculated independently in Python and dbt. Any mismatch stops the pipeline.</span></li>
          <li><b>Automated tests</b><span>Verify scoring rules, data handling and snapshot reloads.</span></li>
          <li><b>Sensitivity analysis</b><span>Compare the published rankings against an equal-weight alternative.</span></li>
        </ul>
      </section>
      <section class="method-section" aria-labelledby="limitations">
        <h3 id="limitations">Limitations</h3>
        <ul class="method-points">
          <li><b>Relative performance</b><span>Scores depend on the group of artists being tracked.</span></li>
          <li><b>Data coverage</b><span>Rankings exclude radio, touring, ticket sales and private industry data.</span></li>
          <li><b>Data availability</b><span>Missing values are not imputed. Unavailable metrics are excluded consistently across artists.</span></li>
          <li><b>Weight selection</b><span>Weights are manually assigned, not statistically estimated.</span></li>
        </ul>
      </section>
    </div>
    <div class="method-fold">
      <details>
        <summary>Detailed scoring formula</summary>
        <p>Rankings show raw values. The score uses percentile ranks of those values, not the raw counts. Each metric is ranked among the tracked artists. Rank 1 is the lowest value, and ties take that lower rank. The percentile is 0 for the lowest value and 100 for a unique highest value. A tied highest value stays below 100. A category score is the average of its scored metric percentiles. The published score is the weighted average of the category scores. If a category is unavailable, the remaining weights are redistributed proportionally. Chart rank follows that score. Scores that match to 10 decimal places share a rank.</p>
        <p class="method-formula">percentile = 100 × (rank − 1) / (n − 1)
component score = mean of scored metric percentiles
index = sum of weight × component score</p>
        <p>An artist reaches 100 only by leading every scored category. The weights in {_source_link("config/weights.yml", "config/weights.yml")} are assigned manually, not statistically estimated. Scores can change when the tracked artists change, even if an artist's own figures do not. The ranking is a same-day comparison and is not a forecast.</p>
      </details>
      <details>
        <summary>Metric definitions</summary>
        <p>The table lists each raw input. Each scored input is then converted to a percentile rank. Streaming reach averages the daily-stream percentile and the monthly-listener percentile. TikTok sounds are included only when every tracked artist can be scored.</p>
        <div class="method-table-wrap">
          <table class="method-metrics">
            <thead><tr><th>Metric</th><th>Component</th><th>Use</th><th>Raw value</th><th>Score</th></tr></thead>
            <tbody>{metric_html}</tbody>
          </table>
        </div>
      </details>
      <details>
        <summary>Edge cases and data limitations</summary>
        <p>A category remains in the score if at least one of its metrics is available for every tracked artist. Missing values are not imputed.</p>
        <p>Momentum requires at least two observation dates on which every tracked artist has a monthly-listener reading. The observation period starts on the first such date and ends on the last such date before the snapshot. Missing dates are not imputed. If fewer than two complete dates exist, momentum is unavailable and the category is excluded.</p>
        <p>Song performance and catalogue engagement use the listed Kworb track rows. Daily streams for streaming reach and streams per listener come from the artist header. Kworb's song table stops at 500 rows. A longer catalogue is accepted when the page itself stops at that limit.</p>
        <p>TikTok sound pages are listed in {_source_link("config/tiktok_sounds.yml", "config/tiktok_sounds.yml")}. A day or chart-week release counts when that date falls inside the four calendar months before the snapshot. A month-only release date counts when that month falls inside the window. An unknown date does not count. An unread TikTok page excludes TikTok sounds for every artist that day.</p>
      </details>
      <details>
        <summary>Engineering and tests</summary>
        <p>Tracked artists, weights, single phrases, and the sound list are stored in config. Raw snapshots remain in the warehouse, and the mart is rebuilt from them. Reloading a date replaces that partition, so a rerun does not duplicate the day.</p>
        <p>Python and dbt score the same inputs independently. A full score run compares the index, rank, and component scores, and stops if they disagree by more than 0.0001. dbt also checks that each mart key is present and unique, and that the scheme is primary or equal.</p>
        <p>Daily runs rewrite Rankings and Sounds from the scored mart. Methodology stays unchanged unless that page is updated separately. Shared images, fonts, and crop settings are left in place.</p>
        <p>The test suite covers the percentile rule, missing-data handling, song-share selection, frontline matching, TikTok windows, momentum endpoints, the Kworb 500-row cap, and snapshot reloads. These tests check the scoring rules. They do not confirm that a public page was complete on a given day.</p>
        <p class="method-note">Implementation details are in {_source_link("src/pop_off_queens/score.py", "score.py")}, {_source_link("src/pop_off_queens/sql/int_artist_daily.sql", "int_artist_daily.sql")}, {_source_link("dbt/models/marts/fct_engagement_index.sql", "fct_engagement_index.sql")}, {_source_link("src/pop_off_queens/pipeline.py", "pipeline.py")}, and {_source_link("docs/orchestration.md", "docs/orchestration.md")}.</p>
      </details>
    </div>
  </article>"""


def _arch_tech(items: tuple[tuple[str, str], ...]) -> str:
    chips = []
    for kind, label in items:
        icon = _about_icon(kind) if kind in {"python", "bigquery", "dbt"} else ""
        chips.append(f"<li>{icon}{_esc(label)}</li>")
    return f'<ul class="method-arch-tech">{"".join(chips)}</ul>'


def _about_icon(kind: str) -> str:
    icons = {
        "python": '<path d="M14.25.18l.9.2.73.26.59.3.45.32.34.34.25.34.16.33.1.3.04.26.02.2-.01.13V8.5l-.05.63-.13.55-.21.46-.26.38-.3.31-.33.25-.35.19-.35.14-.33.1-.3.07-.26.04-.21.02H8.77l-.69.05-.59.14-.5.22-.41.27-.33.32-.27.35-.2.36-.15.37-.1.35-.07.32-.04.27-.02.21v3.06H3.17l-.21-.03-.28-.07-.32-.12-.35-.18-.36-.26-.36-.36-.35-.46-.32-.59-.28-.73-.21-.88-.14-1.05-.05-1.23.06-1.22.16-1.04.24-.87.32-.71.36-.57.4-.44.42-.33.42-.24.4-.16.36-.1.32-.05.24-.01h.16l.06.01h8.16v-.83H6.18l-.01-2.75-.02-.37.05-.34.11-.31.17-.28.25-.26.31-.23.38-.2.44-.18.51-.15.58-.12.64-.1.71-.06.77-.04.84-.02 1.27.05zm-6.3 1.98l-.23.33-.08.41.08.41.23.34.33.22.41.09.41-.09.33-.22.23-.34.08-.41-.08-.41-.23-.33-.33-.22-.41-.09-.41.09zm13.09 3.95l.28.06.32.12.35.18.36.27.36.35.35.47.32.59.28.73.21.88.14 1.04.05 1.23-.06 1.23-.16 1.04-.24.86-.32.71-.36.57-.4.45-.42.33-.42.24-.4.16-.36.09-.32.05-.24.02-.16-.01h-8.22v.82h5.84l.01 2.76.02.36-.05.34-.11.31-.17.29-.25.25-.31.24-.38.2-.44.17-.51.15-.58.13-.64.09-.71.07-.77.04-.84.01-1.27-.04-1.07-.14-.9-.2-.73-.25-.59-.3-.45-.33-.34-.34-.25-.34-.16-.33-.1-.3-.04-.25-.02-.2.01-.13v-5.34l.05-.64.13-.54.21-.46.26-.38.3-.32.33-.24.35-.2.35-.14.33-.1.3-.06.26-.04.21-.02.13-.01h5.84l.69-.05.59-.14.5-.21.41-.28.33-.32.27-.35.2-.36.15-.36.1-.35.07-.32.04-.28.02-.21V6.07h2.09l.14.01zm-6.47 14.25l-.23.33-.08.41.08.41.23.33.33.23.41.08.41-.08.33-.23.23-.33.08-.41-.08-.41-.23-.33-.33-.23-.41-.08-.41.08z"/>',
        "bigquery": '<path d="M5.676 10.595h2.052v5.244a5.892 5.892 0 0 1-2.052-2.088v-3.156zm18.179 10.836a.504.504 0 0 1 0 .708l-1.716 1.716a.504.504 0 0 1-.708 0l-4.248-4.248a.206.206 0 0 1-.007-.007c-.02-.02-.028-.045-.043-.066a10.736 10.736 0 0 1-6.334 2.065C4.835 21.599 0 16.764 0 10.799S4.835 0 10.8 0s10.799 4.835 10.799 10.8c0 2.369-.772 4.553-2.066 6.333.025.017.052.028.074.05l4.248 4.248zm-5.028-10.632a8.015 8.015 0 1 0-8.028 8.028h.024a8.016 8.016 0 0 0 8.004-8.028zm-4.86 4.98a6.002 6.002 0 0 0 2.04-2.184v-1.764h-2.04v3.948zm-4.5.948c.442.057.887.08 1.332.072.4.025.8.025 1.2 0V7.692H9.468v9.035z"/>',
        "dbt": '<path d="M17.9004 9.3763a8.1488 8.1488 0 0 0-3.0421-3.1206l1.7708.8385a10.2874 10.2874 0 0 1 3.74 3.0007l3.234-5.9295a2.8546 2.8546 0 0 0-.0611-2.9604C22.7566.0371 21.2112-.3409 19.9754.3327l-5.8749 3.2101a4.3612 4.3612 0 0 1-4.1761 0L4.1769.408a2.8545 2.8545 0 0 0-2.9592.0632c-1.1673.7853-1.5452 2.33-.8723 3.5655L3.55 9.9106a4.3612 4.3612 0 0 1 0 4.1772l-3.1272 5.743a2.86 2.86 0 0 0 .085 2.9974c.794 1.1438 2.3225 1.5054 3.5448.8385l6.0581-3.3049a10.2877 10.2877 0 0 1-3.0051-3.7454l-.8374-1.7708a8.148 8.148 0 0 0 3.1206 3.0421l10.5832 5.779c1.2213.666 2.7481.3055 3.5426-.8363a2.8699 2.8699 0 0 0 .0796-3.0018L17.9004 9.3763zm3.3801-7.7351c.6022 0 1.0904.4882 1.0904 1.0904s-.4882 1.0904-1.0904 1.0904-1.0904-.4882-1.0904-1.0904.4882-1.0904 1.0904-1.0904zM2.7442 3.822c-.6022 0-1.0904-.4882-1.0904-1.0904s.4882-1.0904 1.0904-1.0904 1.0904.4882 1.0904 1.0904S3.3464 3.822 2.7442 3.822zm0 18.5363c-.6022 0-1.0904-.4882-1.0904-1.0904 0-.6022.4882-1.0904 1.0904-1.0904s1.0904.4882 1.0904 1.0904c0 .6022-.4882 1.0904-1.0904 1.0904zm10.3585-11.4489c-1.2008-.0035-2.177.9672-2.1805 2.1679a2.1738 2.1738 0 0 0 .7052 1.6091c-1.4872-.2091-2.5234-1.5843-2.3142-3.0716.2091-1.4872 1.5843-2.5234 3.0716-2.3142a2.7194 2.7194 0 0 1 2.3142 2.3142 2.1623 2.1623 0 0 0-1.5963-.7054zm8.1778 11.4489c-.6022 0-1.0904-.4882-1.0904-1.0904 0-.6022.4882-1.0904 1.0904-1.0904s1.0904.4882 1.0904 1.0904c0 .6022-.4882 1.0904-1.0904 1.0904z"/>',
        "cloudrun": '<path d="M8.9 2.63L12.02 12h9.36z"/><path d="M21.38 12h-9.36L8.9 21.38zM3.44 21.38l3.13-1.57L8.9 12H5.78z"/><path d="M3.44 2.63L5.78 12H8.9L6.57 4.19z"/>',
        "scheduler": '<path d="M20 21a1 1 0 0 1-.7-.29l-2-2a1 1 0 0 1 1.41-1.41l2 2a1 1 0 0 1 0 1.41A1 1 0 0 1 20 21M4 21a1 1 0 0 1-.7-1.71l2-2a1 1 0 0 1 1.42 0a1 1 0 0 1 0 1.41l-2 2A1 1 0 0 1 4 21"/><path d="m5.47 17.13l-1.22 1.22a11 11 0 0 0 1.42 1.41l1.22-1.22Zm14.26 1.18l-1-1a1.2 1.2 0 0 0-.23-.16l-1.34 1.34a1.2 1.2 0 0 0 .16.23l1 1a11 11 0 0 0 1.41-1.41"/><path d="M12 21a9 9 0 1 1 9-9a9 9 0 0 1-9 9m0-2a7 7 0 1 0-7-7a7 7 0 0 0 7 7"/><path d="M12 17a5 5 0 0 0 5-5a5 5 0 0 0-5-5v5l-4.08 2.91A5 5 0 0 0 12 17"/><path d="M4 6.07a1 1 0 0 1-.71-1.71l2-2a1 1 0 0 1 1.42 0a1 1 0 0 1 0 1.41l-2 2a1 1 0 0 1-.71.3m16 0a1 1 0 0 1-.71-.3l-2-2a1 1 0 0 1 0-1.41a1 1 0 0 1 1.42 0l2 2A1 1 0 0 1 20 6.07"/>',
        "firebase": '<path d="M3.89 15.672L6.255.461A.542.542 0 017.27.288l2.543 4.771zm16.794 3.692l-2.25-14a.54.54 0 00-.919-.295L3.316 19.365l7.856 4.427a1.621 1.621 0 001.588 0zM14.3 7.147l-1.82-3.482a.542.542 0 00-.96 0L3.53 17.984z"/>',
    }
    return (
        f'<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="currentColor">'
        f"{icons[kind]}</svg>"
    )


def _photo_stamp(artist_key: str) -> str:
    path = Path(__file__).resolve().parents[2] / "dashboard" / "stickers" / "artists" / f"{artist_key}.jpg"
    try:
        return str(int(path.stat().st_mtime))
    except OSError:
        return "0"


def _artist_crops() -> dict[str, dict[str, float]]:
    """Locked ranking-photo crops. Refresh always uses this file."""
    path = Path(__file__).resolve().parents[2] / "dashboard" / "stickers" / "artists" / "crops.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(payload, dict):
        return {}
    crops: dict[str, dict[str, float]] = {}
    for key, value in payload.items():
        if not isinstance(value, dict):
            continue
        try:
            crops[str(key)] = {
                "x": float(value["x"]),
                "y": float(value["y"]),
                "s": float(value["s"]),
            }
        except (KeyError, TypeError, ValueError):
            continue
    return crops


def _crop_style(artist_key: str, *, podium: bool = False) -> str:
    crop = _artist_crops().get(artist_key) or {"x": 50.0, "y": 22.0, "s": 1.18}
    x = max(0.0, min(100.0, crop["x"]))
    y = max(0.0, min(100.0, crop["y"]))
    scale = max(1.0, min(3.0, crop["s"]))
    if podium:
        position = "50% 8%" if artist_key == "ariana_grande" else "center"
        return (
            "object-fit:cover;"
            f"object-position:{position};"
            "transform:none"
        )
    return (
        f"object-position:{x}% {y}%;"
        f"transform-origin:{x}% {y}%;"
        f"transform:scale({scale})"
    )


def _portrait(row: dict, *, podium: bool = False) -> str:
    """Chart art. A photo lands at stickers/artists/{artist_key}.jpg."""
    key = _attr(row["artist_key"])
    parts = str(row["artist_name"]).split()
    letters = "".join(part[0] for part in parts[:2]) if len(parts) > 1 else str(row["artist_name"])[:2]
    style = _crop_style(row["artist_key"], podium=podium)
    return (
        f'<span class="art" data-artist="{key}">'
        f'<img src="stickers/artists/{key}.jpg?v={_photo_stamp(row["artist_key"])}" alt="" draggable="false" '
        f'style="{style}" onerror="this.remove()">'
        f'<span class="buddy" aria-hidden="true">{_esc(letters.upper())}</span>'
        f"</span>"
    )


_TIPS = {
    "momentum": "How much monthly listeners rose or fell before this day.",
    "single": "The newest lead song's share of today's streams. Song performance keeps the larger of this and the top song and does not add them.",
    "top": "The biggest other lead song, not a feature. Song performance uses it only when its share is larger than the single.",
    "listener": "Daily streams divided by monthly listeners.",
    "videos": "TikTok videos that used this artist's singles from the past four months as a sound.",
    "catalogue": "Streams left after the single and the biggest older track, as a share of the day.",
    "likes": "The heart total on the TikTok profile. Likes are not in the score.",
    "reach": "Monthly listeners on each captured day of the past month, on this artist's own scale. Days that were not read are not added.",
    "score": "The weighted mix of this row, not a sum of the numbers. Likes are not in it.",
}


def _board_head() -> str:
    labels = (
        ("", None),
        ("#", None),
        ("Artist", None),
        ("Momentum", _TIPS["momentum"]),
        ("Single", _TIPS["single"]),
        ("Top song", _TIPS["top"]),
        ("Streams per listener", _TIPS["listener"]),
        ("TikTok sounds", _TIPS["videos"]),
        ("Catalogue engagement", _TIPS["catalogue"]),
        ("Likes", _TIPS["likes"]),
        ("Reach", _TIPS["reach"]),
        ("Score", _TIPS["score"]),
    )
    cells = []
    for label, tip in labels:
        klass = ' class="reach-head"' if label == "Reach" else ""
        if tip:
            cells.append(f'<span{klass} tabindex="0" data-tip="{_attr(tip)}">{label}</span>')
        else:
            cells.append(f"<span{klass}>{label}</span>")
    return '<div class="cols board-head">\n      ' + "\n      ".join(cells) + "\n    </div>"


def _metric(value: str, label: str, detail: str | None = None, tone: str = "") -> str:
    klass = f"metric {tone}".strip()
    extra = ""
    if detail:
        klass = f"{klass} named"
        extra = f' tabindex="0" data-tip="{_attr(detail)}"'
    return (
        f'<span class="{klass}"{extra} aria-label="{_attr(value)} {label}"><b>{value}</b></span>'
    )


def _momentum_tone(value) -> str:
    if not isinstance(value, (int, float)):
        return ""
    if value > 0:
        return "up"
    if value < 0:
        return "down"
    return ""


def _spark_color(row: dict) -> str:
    return "currentColor"


def _score_bar(value) -> str:
    width = 0.0 if not isinstance(value, (int, float)) else max(0.0, min(100.0, float(value)))
    return f'<span class="score-bar" aria-hidden="true"><span style="width:{width:.1f}%"></span></span>'


def _podium(primary: list[dict]) -> str:
    cards = []
    for row in primary:
        if int(row["index_rank"]) > 3:
            continue
        name = _esc(row["artist_name"])
        momentum = row.get("listener_momentum")
        tone = _momentum_tone(momentum)
        mom = _signed_pct(momentum)
        mom_html = (
            f'<p class="podium-mom {tone}">{mom} momentum</p>'
            if mom != "-"
            else '<p class="podium-mom">momentum —</p>'
        )
        score = row["engagement_index"]
        width = 0.0 if not isinstance(score, (int, float)) else max(0.0, min(100.0, float(score)))
        color = _top_line_color(int(row["index_rank"]))
        cards.append(
            f'<article class="podium-card">'
            f'<div class="podium-photo">'
            f'<span class="podium-rank">#{int(row["index_rank"])}</span>'
            f"{_portrait(row, podium=True)}"
            f"</div>"
            f'<div class="podium-meta">'
            f"<h3>{name}</h3>"
            f'<p class="podium-score" style="color:{color}">{_num(score, 1)}</p>'
            f"{mom_html}"
            f'<div class="podium-bar" aria-hidden="true" style="--bar-color:{color}">'
            f'<span style="width:{width:.1f}%"></span></div>'
            f"</div></article>"
        )
    return f'<section class="podium" aria-label="Top three">{"".join(cards)}</section>'


_TOP_LINE_COLORS = ("#c9a6ef", "#7ec8ff", "#f0c36a")


def _top_line_color(rank: int) -> str:
    return _TOP_LINE_COLORS[(max(rank, 1) - 1) % len(_TOP_LINE_COLORS)]


def _chart_date_ticks(start: date, end: date) -> list[date]:
    """Real window dates, spaced so the axis is readable without inventing days."""
    ticks = [start]
    cursor = start + timedelta(days=5)
    while cursor < end:
        ticks.append(cursor)
        cursor += timedelta(days=5)
    if ticks[-1] != end:
        if (end - ticks[-1]).days < 3 and len(ticks) > 1:
            ticks[-1] = end
        else:
            ticks.append(end)
    return ticks


def _axis_ticks(low: float, high: float, *, indexed: bool) -> list[float]:
    """A few round axis values that cover the series."""
    if high < low:
        low, high = high, low
    span = high - low
    if span <= 0:
        span = 10.0 if indexed else 1_000_000.0
        high = low + span
    pad = span * 0.08
    lo = low - pad
    hi = high + pad
    if indexed:
        candidates = [5.0, 10.0, 20.0, 25.0, 50.0]
        align = None
    else:
        magnitude = 10 ** math.floor(math.log10(span))
        grain = magnitude / 2
        align = grain
        candidates = [grain * factor for factor in (1, 2, 3, 4, 5, 10)]
    chosen: list[float] = []
    for step in candidates:
        if step <= 0:
            continue
        start = math.floor(lo / (align or step)) * (align or step)
        while start > lo:
            start -= step
        ticks: list[float] = []
        value = start
        while value < hi - step * 1e-6 and len(ticks) < 16:
            ticks.append(value)
            value += step
        ticks.append(value)
        chosen = [float(round(tick)) for tick in ticks]
        if 3 <= len(chosen) <= 6 and chosen[0] <= lo and chosen[-1] >= hi - 1:
            break
    return chosen


def _chart_count_label(value: float) -> str:
    number = int(round(value))
    if abs(number) >= 1_000_000:
        scaled = number / 1_000_000
        text = f"{scaled:.1f}".rstrip("0").rstrip(".")
        return f"{text}M"
    if abs(number) >= 1_000:
        return f"{number / 1_000:.0f}K"
    return str(number)


def _chart_segments(captured: list[dict]) -> list[list[dict]]:
    """Split a captured series wherever an unread day sits between readings."""
    groups: list[list[dict]] = []
    current: list[dict] = []
    previous: date | None = None
    for row in captured:
        day = _day(row["snapshot_date"])
        if day is None:
            continue
        if previous is not None and (day - previous).days > 1:
            if current:
                groups.append(current)
            current = []
        current.append(row)
        previous = day
    if current:
        groups.append(current)
    return groups


def _month_window(series: list[dict], snapshot) -> tuple[list[dict], date | None, date | None]:
    """Captured listener days in the same past-month window as the ranking sparks."""
    ordered = sorted(series, key=lambda item: item["snapshot_date"])
    end = _day(snapshot) or (_day(ordered[-1]["snapshot_date"]) if ordered else None)
    if end is None:
        return [], None, None
    start = end - timedelta(days=29)
    captured = []
    for row in ordered:
        day = _day(row["snapshot_date"])
        listeners = row.get("monthly_listeners")
        if day is None or not isinstance(listeners, (int, float)):
            continue
        if start <= day <= end:
            captured.append(row)
    return captured, start, end


def _top_listeners_chart(primary: list[dict], by_listener: dict[str, list[dict]]) -> str:
    """Monthly listeners for the published top three, captured days only."""
    top = [row for row in primary if int(row["index_rank"]) <= 3][:3]
    if not top:
        return ""
    snapshot = top[0].get("snapshot_date")
    series_by_rank: list[tuple[dict, list[dict], str]] = []
    start = end = None
    values: list[float] = []
    payload_series: list[dict] = []
    for index, row in enumerate(top):
        captured, window_start, window_end = _month_window(
            by_listener.get(row["artist_key"], []),
            snapshot or row.get("snapshot_date"),
        )
        if window_start is not None:
            start, end = window_start, window_end
        color = _top_line_color(int(row["index_rank"]))
        series_by_rank.append((row, captured, color))
        values.extend(float(item["monthly_listeners"]) for item in captured)
        baseline = float(captured[0]["monthly_listeners"]) if captured else None
        points = []
        for item in captured:
            day = _day(item["snapshot_date"])
            listeners = float(item["monthly_listeners"])
            if day is None:
                continue
            indexed = None if not baseline else 100.0 * listeners / baseline
            points.append(
                {
                    "date": _iso(day),
                    "listeners": listeners,
                    "index": indexed,
                }
            )
        payload_series.append(
            {
                "key": row["artist_key"],
                "name": row["artist_name"],
                "color": color,
                "points": points,
            }
        )
    if start is None or end is None or not values:
        return (
            '<section class="top-reach" aria-label="Monthly listeners for the top three">'
            '<div class="top-reach-head">'
            '<h2 tabindex="0" data-tip="No captured listener days for the top three in the past month.">'
            "Monthly listeners · Last 30 days</h2>"
            "</div></section>"
        )
    width, height = 720, 248
    left, right, top_pad, bottom = 58, 16, 14, 36
    plot_w = width - left - right
    plot_h = height - top_pad - bottom
    low, high = min(values), max(values)
    y_ticks = _axis_ticks(low, high, indexed=False)
    y_min = y_ticks[0]
    y_max = y_ticks[-1]
    y_span = max(y_max - y_min, 1.0)
    span_days = max((end - start).days, 1)
    tick_days = _chart_date_ticks(start, end)

    def x_at(day: date) -> float:
        return left + plot_w * (day - start).days / span_days

    def y_at(value: float) -> float:
        return top_pad + plot_h * (1 - (value - y_min) / y_span)

    grid = []
    for value in y_ticks:
        y = y_at(value)
        grid.append(
            f'<line class="top-reach-grid" x1="{left:.1f}" y1="{y:.1f}" '
            f'x2="{width - right:.1f}" y2="{y:.1f}"/>'
        )
        grid.append(
            f'<text class="top-reach-axis" x="{left - 8:.1f}" y="{y + 3.5:.1f}" '
            f'text-anchor="end">{_chart_count_label(value)}</text>'
        )
    date_labels = []
    for index, day in enumerate(tick_days):
        if index == 0:
            anchor = "start"
        elif index == len(tick_days) - 1:
            anchor = "end"
        else:
            anchor = "middle"
        date_labels.append(
            f'<text class="top-reach-axis" x="{x_at(day):.1f}" y="{height - 12:.1f}" '
            f'text-anchor="{anchor}">{day.day} {day.strftime("%b")}</text>'
        )
    lines = []
    legend = []
    names = []
    for row, captured, color in series_by_rank:
        name = str(row["artist_name"])
        names.append(name)
        legend.append(
            f'<li><span class="top-reach-swatch" style="--line-color:{color}" aria-hidden="true"></span>'
            f"{_esc(name)}</li>"
        )
        groups = _chart_segments(captured)
        for previous, nxt in zip(groups, groups[1:]):
            left_day = _day(previous[-1]["snapshot_date"])
            right_day = _day(nxt[0]["snapshot_date"])
            if left_day is None or right_day is None:
                continue
            lines.append(
                f'<line class="top-reach-gap" stroke="{color}" '
                f'x1="{x_at(left_day):.1f}" y1="{y_at(float(previous[-1]["monthly_listeners"])):.1f}" '
                f'x2="{x_at(right_day):.1f}" y2="{y_at(float(nxt[0]["monthly_listeners"])):.1f}"/>'
            )
        for group in groups:
            coords: list[str] = []
            for item in group:
                day = _day(item["snapshot_date"])
                if day is None:
                    continue
                coords.append(f"{x_at(day):.1f},{y_at(float(item['monthly_listeners'])):.1f}")
            if len(coords) >= 2:
                lines.append(
                    f'<polyline class="top-reach-line" stroke="{color}" points="{" ".join(coords)}"/>'
                )
        if captured:
            last = captured[-1]
            last_day = _day(last["snapshot_date"])
            if last_day is not None:
                lines.append(
                    f'<circle class="top-reach-latest" cx="{x_at(last_day):.1f}" '
                    f'cy="{y_at(float(last["monthly_listeners"])):.1f}" r="3.6" fill="{color}"/>'
                )
        for item in captured:
            day = _day(item["snapshot_date"])
            if day is None:
                continue
            listeners = int(item["monthly_listeners"])
            tip = f"{name} · {_long_date(day)} · {_num(listeners)} monthly listeners"
            lines.append(
                f'<circle class="top-reach-hit" cx="{x_at(day):.1f}" '
                f'cy="{y_at(float(item["monthly_listeners"])):.1f}" r="9" '
                f'data-tip="{_attr(tip)}" data-series="{_attr(row["artist_key"])}" '
                f'data-date="{_attr(_iso(day))}"/>'
            )
    who = ", ".join(names[:-1]) + f", and {names[-1]}" if len(names) > 1 else names[0]
    label = (
        f"Monthly listeners for {who} on captured days of the past month, "
        f"{_iso(start)} to {_iso(end)}. Unread days are not observations. "
        "A dotted line only bridges the last reading and the next one."
    )
    note = (
        f"Captured days {_iso(start)} to {_iso(end)}. "
        "Unread days are not observations. A dotted line only bridges the last reading and the next one."
    )
    payload = {
        "start": _iso(start),
        "end": _iso(end),
        "ticks": [_iso(day) for day in tick_days],
        "series": payload_series,
    }
    svg = (
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{_attr(label)}">'
        f"{''.join(grid)}{''.join(date_labels)}{''.join(lines)}</svg>"
    )
    return (
        f'<section class="top-reach" aria-label="Monthly listeners for the top three" '
        f'data-chart="{_attr(json.dumps(payload, separators=(",", ":")))}">'
        '<div class="top-reach-head">'
        f'<h2 tabindex="0" data-tip="{_attr(note)}">Monthly listeners · Last 30 days</h2>'
        '<div class="top-reach-toggle" role="group" aria-label="Monthly listeners">'
        '<button type="button" data-mode="absolute" aria-pressed="true">Absolute</button>'
        '<button type="button" data-mode="indexed" aria-pressed="false">Indexed</button>'
        "</div></div>"
        f'<ul class="top-reach-legend">{"".join(legend)}</ul>'
        f"{svg}</section>"
    )


def _rank_row(row: dict, series: list[dict]) -> str:
    name = _esc(row["artist_name"])
    svg, note = _listener_svg(
        series,
        _spark_color(row),
        row["artist_name"],
        snapshot=row.get("snapshot_date"),
        month=True,
    )
    spark = f'<span class="spark">{svg}</span>' if svg else '<span class="spark"></span>'
    scale = f'<p class="spark-scale">{note}</p>' if note else ""
    klass = "peer"
    score = row["engagement_index"]
    return (
        f'<li class="{klass}" data-name="{_attr(row["artist_name"])}">'
        f'<div class="cols">'
        f"{_portrait(row)}"
        f'<span class="rank">{row["index_rank"]}</span>'
        f'<button type="button" class="peer-toggle who" aria-expanded="false" aria-label="Show reach for {name}">'
        f"<span>{name}</span><span class=\"caret\" aria-hidden=\"true\"></span>"
        f"</button>"
        f'{_metric(_signed_pct(row.get("listener_momentum")), "momentum", tone=_momentum_tone(row.get("listener_momentum")))}'
        f'{_metric(_pct(row.get("release_heat")), "single", _single_name(row))}'
        f'{_metric(_pct(row.get("top_song_share")), "top song", _top_name(row))}'
        f'{_metric(_intensity(row), "per listener")}'
        f'{_metric(_compact(row.get("tiktok_creations")), "sound videos")}'
        f'{_metric(_pct(row.get("catalogue_bench_share")), "catalogue")}'
        f"{_likes_metric(row)}"
        f"{spark}"
        f'<span class="score">{_num(score, 1)}{_score_bar(score)}</span>'
        f"</div>"
        f"{scale}"
        f"</li>"
    )


def _likes_metric(row: dict) -> str:
    shown = _compact(row.get("tiktok_likes"))
    handle = str(row.get("tiktok_handle") or "").strip().lstrip("@")
    if not handle:
        return _metric(shown, "likes")
    url = f"https://www.tiktok.com/@{handle}"
    name = row.get("artist_name") or handle
    full = _num(row.get("tiktok_likes"))
    return (
        f'<a class="metric" href="{_attr(url)}" target="_blank" rel="noopener noreferrer" '
        f'aria-label="{_attr(full)} likes. Open {_attr(name)} on TikTok">'
        f"<b>{shown}</b></a>"
    )


def _single_name(row: dict) -> str:
    title = str(row.get("frontline_titles") or "").split("|")[0].strip()
    if not title:
        title = str(row.get("latest_release_title") or "").strip()
    if not title:
        return "No single is named for this row."
    return f"The single is {title}."


def _top_name(row: dict) -> str:
    title = str(row.get("top_song_title") or "").strip()
    if not title:
        return "No other lead song is named for this row."
    return f"The top song is {title}."


def _share_percents(weights: list[float]) -> list[int]:
    scaled = [value * 100 for value in weights]
    floors = [int(value) for value in scaled]
    leftover = 100 - sum(floors)
    order = sorted(range(len(scaled)), key=lambda index: scaled[index] - floors[index], reverse=True)
    for index in range(max(leftover, 0)):
        floors[order[index % len(floors)]] += 1
    return floors


def _day(value) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _listener_svg(
    series: list[dict],
    color: str,
    name: str,
    snapshot=None,
    month: bool = False,
) -> tuple[str, str]:
    """Draw captured listener days. A month window does not bridge unread days."""
    ordered = sorted(series, key=lambda item: item["snapshot_date"])
    if month:
        end = _day(snapshot) or (_day(ordered[-1]["snapshot_date"]) if ordered else None)
        if end is None:
            return "", ""
        start = end - timedelta(days=29)
        ordered = [row for row in ordered if start <= (_day(row["snapshot_date"]) or end) <= end]
    if not ordered:
        return "", ""
    start = _day(ordered[0]["snapshot_date"]) if not month else start
    end = _day(ordered[-1]["snapshot_date"]) if not month else end
    if start is None or end is None:
        return "", ""
    values = [row["monthly_listeners"] for row in ordered]
    low, high = min(values), max(values)
    span = max(high - low, 1)
    width, height = 240, 42
    span_days = max((end - start).days, 1)
    dots = []
    points: list[str] = []
    for row in ordered:
        day = _day(row["snapshot_date"])
        if day is None:
            continue
        x = 4 + (width - 8) * (day - start).days / span_days
        y = 6 + (height - 12) * (1 - (row["monthly_listeners"] - low) / span)
        points.append(f"{x:.1f},{y:.1f}")
        dots.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="{color}"/>')
    # One line through the captured days. Missing days are not given a point.
    lines = ""
    if len(points) >= 2:
        lines = (
            f'<polyline fill="none" stroke="{color}" stroke-width="2.5" '
            f'vector-effect="non-scaling-stroke" stroke-linecap="round" stroke-linejoin="round" '
            f'points="{" ".join(points)}"/>'
        )
    scale = f"{_listeners_label(low)} to {_listeners_label(high)}"
    if month:
        label = (
            f"Monthly listeners for {name} on captured days of the past month, "
            f"{_iso(start)} to {_iso(end)}, own scale {scale}"
        )
        note = (
            f"{len(dots)} captured days from {_iso(ordered[0]['snapshot_date'])} to {_iso(ordered[-1]['snapshot_date'])}, {scale}. "
            "Monthly listeners on this artist's own scale. Days that were not read are left open."
        )
    else:
        label = f"Monthly listeners for {name}, own scale {scale}"
        note = (
            f"{_iso(ordered[0]['snapshot_date'])} to {_iso(ordered[-1]['snapshot_date'])}, {scale}. "
            "Monthly listeners on this artist's own scale."
        )
    svg = (
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{_attr(label)}">'
        f"{lines}{''.join(dots)}</svg>"
    )
    return svg, note


def _spark(series: list[dict], color: str, name: str) -> str:
    svg, note = _listener_svg(series, color, name)
    if not svg:
        return ""
    return f'<span class="spark">{svg}<span class="spark-scale">{note}</span></span>'


def _listeners_label(value: int) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    return f"{value / 1_000:.0f}K"


def _sound_count(value) -> tuple[str, str]:
    if isinstance(value, int) and not isinstance(value, bool):
        return _num(value), ""
    return "Not read", " is-missing"


def _sound_bar(value, maximum: int) -> str:
    if not isinstance(value, int) or isinstance(value, bool) or maximum <= 0:
        return '<span class="sound-bar is-empty" aria-hidden="true"></span>'
    width = max(0.0, min(100.0, 100 * value / maximum))
    return (
        f'<span class="sound-bar" aria-hidden="true">'
        f'<span style="width:{width:.1f}%"></span></span>'
    )


def _sound_title(row: dict) -> str:
    title = _esc(row["track_title"])
    url = str(row.get("source_url") or "").strip()
    if not url:
        return f'<span class="sound-title">{title}</span>'
    return (
        f'<a class="sound-title" href="{_attr(url)}" target="_blank" rel="noopener noreferrer">'
        f"{title}</a>"
    )


def _sounds_section(sounds: list[dict], primary: list[dict]) -> str:
    if not sounds:
        return ""
    by_key = {row["artist_key"]: row for row in primary}
    by_artist: dict[str, list[dict]] = {}
    for row in sounds:
        by_artist.setdefault(row["artist_key"], []).append(row)

    songs = []
    for row in sounds:
        artist = by_key.get(row["artist_key"]) or {
            "artist_key": row["artist_key"],
            "artist_name": str(row["artist_key"]).replace("_", " ").title(),
        }
        songs.append((row, artist))
    songs.sort(
        key=lambda item: (
            not isinstance(item[0].get("video_count"), int) or isinstance(item[0].get("video_count"), bool),
            -(item[0]["video_count"] if isinstance(item[0].get("video_count"), int) and not isinstance(item[0].get("video_count"), bool) else 0),
            str(item[0]["track_title"]).lower(),
            str(item[1]["artist_name"]).lower(),
        )
    )
    song_max = max(
        (
            row["video_count"]
            for row, _artist in songs
            if isinstance(row.get("video_count"), int) and not isinstance(row.get("video_count"), bool)
        ),
        default=0,
    )

    song_items = []
    song_rank = 0
    for row, artist in songs:
        count = row.get("video_count")
        counted = isinstance(count, int) and not isinstance(count, bool)
        if counted:
            song_rank += 1
            rank_label = str(song_rank)
        else:
            rank_label = "–"
        shown, count_class = _sound_count(count)
        search = f'{row["track_title"]} {artist["artist_name"]}'
        song_items.append(
            f'<li class="sound-row" data-search="{_attr(search)}">'
            f'<span class="sound-rank">{rank_label}</span>'
            f"{_portrait(artist)}"
            f'<span class="sound-copy">{_sound_title(row)}'
            f'<span class="sound-sub">{_esc(artist["artist_name"])}</span></span>'
            f"{_sound_bar(count, song_max)}"
            f'<span class="sound-count{count_class}">{shown}</span>'
            f"</li>"
        )

    ranked_artists = []
    for artist in primary:
        rows = by_artist.get(artist["artist_key"]) or []
        if not rows:
            continue
        complete = all(
            isinstance(row.get("video_count"), int) and not isinstance(row.get("video_count"), bool)
            for row in rows
        )
        total = sum(row["video_count"] for row in rows) if complete else None
        ranked_artists.append((artist, rows, total))
    ranked_artists.sort(
        key=lambda item: (
            item[2] is None,
            -(item[2] or 0),
            str(item[0]["artist_name"]).lower(),
        )
    )
    artist_max = max((total for _artist, _rows, total in ranked_artists if total is not None), default=0)

    def artist_block(artist: dict, rows: list[dict], total: int | None, rank_label: str) -> str:
        search_bits = [artist["artist_name"]]
        ordered = sorted(
            rows,
            key=lambda row: (
                not isinstance(row.get("video_count"), int) or isinstance(row.get("video_count"), bool),
                -(row["video_count"] if isinstance(row.get("video_count"), int) and not isinstance(row.get("video_count"), bool) else 0),
                str(row["track_title"]).lower(),
            ),
        )
        bits = []
        for row in ordered:
            search_bits.append(str(row["track_title"]))
            shown, count_class = _sound_count(row.get("video_count"))
            bits.append(
                f"<li>{_sound_title(row)}"
                f'<span class="sound-count{count_class}">{shown}</span></li>'
            )
        shown, count_class = _sound_count(total)
        sub = f'{len(rows)} song{"s" if len(rows) != 1 else ""}'
        return (
            f'<li class="sound-artist" data-search="{_attr(" ".join(search_bits))}">'
            f'<button type="button" class="sound-artist-main" aria-expanded="false">'
            f'<span class="sound-rank">{rank_label}</span>'
            f"{_portrait(artist)}"
            f'<span class="sound-copy"><span class="sound-artist-name">{_esc(artist["artist_name"])}</span>'
            f'<span class="sound-sub">{_esc(sub)}</span></span>'
            f"{_sound_bar(total, artist_max)}"
            f'<span class="sound-count{count_class}">{shown}</span>'
            f"</button>"
            f'<ul class="sound-breakdown" hidden>{"".join(bits)}</ul>'
            f"</li>"
        )

    artist_items = []
    artist_rank = 0
    for artist, rows, total in ranked_artists:
        if total is None:
            rank_label = "–"
        else:
            artist_rank += 1
            rank_label = str(artist_rank)
        artist_items.append(artist_block(artist, rows, total, rank_label))

    song_total = len(songs)
    artist_total = len(ranked_artists)
    return f"""<div class="sounds-page">
  <p class="sounds-lead">Explore the TikTok sound data behind the Pop Off rankings, covering singles released within the past four months.</p>
  <div class="rank-intro sounds-intro">
    <div class="rank-copy">
      <h2>TikTok Sounds</h2>
      <p class="sounds-count" data-songs="{song_total}" data-artists="{artist_total}">{song_total} of {song_total} songs</p>
    </div>
    <label class="search-wrap">
      <span class="visually-hidden">Search songs or artists</span>
      <input class="sounds-search" type="search" placeholder="Search songs or artists…" autocomplete="off">
    </label>
  </div>
  <div class="sounds-toolbar">
    <div class="sounds-toggle" role="group" aria-label="Sound rankings">
      <button type="button" data-sound-view="song" aria-pressed="true">By song</button>
      <button type="button" data-sound-view="artist" aria-pressed="false">By artist</button>
    </div>
  </div>
  <div class="sound-board" data-sound-board="song">
    <div class="sound-head-row"><span></span><span></span><span>Song</span><span class="sound-creations-head">Video creations</span></div>
    <ol class="sound-list">{"".join(song_items)}</ol>
  </div>
  <div class="sound-board" data-sound-board="artist" hidden>
    <div class="sound-head-row"><span></span><span></span><span>Artist</span><span class="sound-creations-head">Video creations</span></div>
    <ol class="sound-list">{"".join(artist_items)}</ol>
  </div>
  <p class="sound-empty" hidden>No matching songs or artists.</p>
</div>"""


def _intensity(row: dict) -> str:
    value = row.get("streams_per_listener")
    if value is None:
        listeners = row.get("monthly_listeners")
        streams = row.get("streams_daily")
        if not listeners or streams is None:
            return "-"
        value = streams / listeners
    return f"{value:.3f}"
