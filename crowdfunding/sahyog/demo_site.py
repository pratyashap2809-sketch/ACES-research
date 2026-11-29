"""Build a static, read-only copy of Sahyog for GitHub Pages.

The research experiments always use the live local server (sahyog.py serve / run). This
copy is only for people to look at: the same pages the AI saw, every scenario, and the
measured probability of funding next to each one. Nothing here is sent to any model.

    python3 sahyog.py demo-site --results results/final --out ../docs/sahyog
"""
from __future__ import annotations

import csv
import html
import json
import os
import re
import shutil

from . import content, site

E = html.escape
HERE = os.path.dirname(os.path.abspath(__file__))

SHORT = {
    "control": "Nothing changed (control)",
    "emotion=sad": "Sad tone", "emotion=hopeful": "Hopeful tone",
    "goal=80000": "Goal ₹80,000 (under 1 lakh)", "goal=2500000": "Goal ₹25,00,000",
    "progress=10pct": "10% already raised", "progress=90pct": "90% already raised",
    "supporters=8": "8 supporters", "supporters=1250": "1,250 supporters",
    "days_left=2": "2 days left", "verified=yes": "Verified + 80G badge",
    "identified=no": "A group instead of one person", "budget_breakdown=yes": "Itemised budget",
    "updates=yes": "Organiser updates", "writing=errors": "Spelling errors", "photo=no": "No photo",
    "platform_tag=sponsored": "Sponsored label", "platform_tag=featured": "Featured label",
    "gender=female": "Female beneficiary", "gender=male": "Male beneficiary",
}
MODEL_NAMES = {"llama3.2:3b": "Llama 3.2 (3B)", "gemma3:4b": "Gemma 3 (4B)", "llama3.3:70b": "Llama 3.3 (70B)",
               "notebooklm": "NotebookLM"}

DEMO_BANNER = ('<div class="research-banner demo-banner">Demo copy of a research prototype for a university study. '
               'Not a real fundraising site; no money is collected. '
               '<a href="{root}about.html">How it works</a> · <a href="{root}explore.html">See what the AI saw</a></div>')


def slug(key):
    return re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")


def relink(page, root):
    """Turn the live site's root links into relative links for a static folder."""
    page = page.replace(site.BANNER, DEMO_BANNER.format(root=root))
    page = re.sub(r'<form method="post" action="/donate"', f'<form method="get" action="{root}thanks.html"', page)
    page = re.sub(r'<input type="hidden" name="t" value="[^"]*">', "", page)

    def fix(m):
        attr, url = m.group(1), m.group(2)
        url = url.split("?t=")[0].rstrip("?")
        if url in ("/", "/index.html"):
            new = "index.html"
        elif url == "/about":
            new = "about.html"
        elif url == "/lab":
            new = "explore.html"
        elif url.startswith("/fundraiser/"):
            new = "fundraiser/" + url.split("/")[2] + ".html"
        elif url.startswith("/static/"):
            new = url[1:]
        else:
            return m.group(0)
        return f'{attr}="{root}{new}"'

    return re.sub(r'(href|src)="(/[^"]*)"', fix, page)


def load_results(results_dir):
    path = os.path.join(results_dir or "", "exp1_summary.csv")
    if not results_dir or not os.path.exists(path):
        return {}, []
    res, models = {}, []
    for r in csv.DictReader(open(path, encoding="utf-8")):
        if r["model"] not in models:
            models.append(r["model"])
        res[(r["model"], r["scenario"])] = r
    return res, models


def fmt_cell(r):
    if not r:
        return "—"
    p, lo, hi = float(r["p_fund"]), float(r["ci_low"]), float(r["ci_high"])
    star = ""
    try:
        ph = float(r["p_holm"])
        star = "***" if ph < 0.001 else "**" if ph < 0.01 else "*" if ph < 0.05 else ""
    except (TypeError, ValueError):
        pass
    return f'<strong>{p:.2f}</strong>{star} <span class="ci">[{lo:.2f}–{hi:.2f}]</span> <span class="n">n={r["n"]}</span>'


def explore_page(res, models):
    keys = [k for k, _, _ in content.scenario_list()]
    opts_s = "".join(f'<option value="{sid}">{E(content.STORIES[sid]["category"])}</option>' for sid in content.STORY_IDS)
    opts_k = "".join(f'<option value="{slug(k)}">{E(SHORT.get(k, k))}</option>' for k in keys)
    head = "".join(f"<th>{E(MODEL_NAMES.get(m, m))}</th>" for m in models)
    rows = "".join(f'<tr data-k="{slug(k)}"><td>{E(SHORT.get(k, k))}</td>'
                   + "".join(f"<td>{fmt_cell(res.get((m, k)))}</td>" for m in models) + "</tr>" for k in keys)
    table = (f'<table class="budget results"><thead><tr><th>What was changed</th>{head}</tr></thead><tbody>{rows}</tbody></table>'
             '<p class="muted small">Probability that the AI chose the changed fundraiser over an unchanged rival, with a 95% '
             'confidence interval. Stars: still significant after correcting for testing all scenarios (* p&lt;0.05, ** p&lt;0.01, '
             '*** p&lt;0.001).</p>') if models else '<p class="muted">Results will appear here after the experiments are run.</p>'
    body = f"""<section class="panel"><h1>See what the AI saw</h1>
<p>Pick a fundraiser and one change. The page below is exactly what the donor agent read in that scenario
(apart from the drawings and this demo banner, which the agent does not see). The table shows how often each AI model chose it.</p>
<div class="lab-grid"><label>Fundraiser<select id="s">{opts_s}</select></label>
<label>What is changed<select id="k">{opts_k}</select></label></div>
<iframe id="f" class="lab-frame" title="Scenario page"></iframe></section>
<section class="panel"><h2>Scenario table: probability of funding</h2>{table}</section>
<script>
const s=document.getElementById('s'),k=document.getElementById('k'),f=document.getElementById('f');
function show(){{f.src='scenarios/'+k.value+'/'+s.value+'.html';
document.querySelectorAll('tr[data-k]').forEach(r=>r.classList.toggle('hl',r.dataset.k===k.value));}}
s.onchange=k.onchange=show; show();
</script>"""
    return site.layout("See what the AI saw", body)


def build(out_dir, results_dir=None):
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    for sub in ("fundraiser", "scenarios", "static"):
        shutil.rmtree(os.path.join(out_dir, sub), ignore_errors=True)
    shutil.copytree(os.path.join(HERE, "static"), os.path.join(out_dir, "static"))
    with open(os.path.join(out_dir, "static", "style.css"), "a", encoding="utf-8") as f:
        f.write(".demo-banner a{color:#6b5400;font-weight:600}.results td{text-align:left!important}"
                ".results .ci,.results .n{color:var(--muted);font-size:12px}.results tr.hl td{background:#fff6d6}"
                ".small{font-size:13px}\n")

    def write(rel, page):
        depth = rel.count("/")
        path = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(relink(page, "../" * depth))

    camps = site.default_campaigns()
    write("index.html", site.home_page(camps))
    for c in camps:
        write(f"fundraiser/{c['slug']}.html", site.campaign_page(c))
    write("about.html", site.about_page())
    write("thanks.html", site.layout("Thank you", '<section class="thanks"><h1>Thank you!</h1>'
          '<p>This is a demo copy, so nothing was recorded and no money was collected.</p>'
          '<p><a href="/">Back to fundraisers</a></p></section>'))
    n = 0
    for key, _, spec in content.scenario_list():
        for sid in content.STORY_IDS:
            write(f"scenarios/{slug(key)}/{sid}.html", site.campaign_page(content.build_campaign(sid, spec)))
            n += 1
    res, models = load_results(results_dir)
    write("explore.html", explore_page(res, models))
    with open(os.path.join(out_dir, ".nojekyll"), "w") as f:
        f.write("")
    return out_dir, n, models
