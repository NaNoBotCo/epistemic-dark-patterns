"""Builds the three pages from the manuscripts (Epistemic Dark Patterns v0.5, Project Tripwire v0.2, Scientific Integrity Wind Tunnel draft 0.1) (pandoc from the .docx, text unchanged) and the interactive figures.

    python3 site/build.py        # writes index.html, tripwire/index.html and wind-tunnel/index.html; needs pandoc
"""
import json
import pathlib
import re
import subprocess

root = pathlib.Path(__file__).resolve().parent.parent
site = root / "site"
part = lambda name: (site / name).read_text()


def manuscript(docx, start=None):
    body = subprocess.run(["pandoc", str(docx), "-t", "html", "--wrap=none"], capture_output=True, text=True, check=True).stdout
    if start:  # sections already h2, subsections h3; drop the title block before `start`
        return body[body.index(f'<h2 id="{start}"'):]
    body = re.sub(r"<(/?)h2", r"<\1h3", body)
    body = re.sub(r"<(/?)h1", r"<\1h2", body)
    return body[body.index("<h2"):]  # title, byline and version lines come from the page header


def insert(body, before):
    for hid, figs in before.items():
        tag = re.search(rf'<h[23] id="{hid}">', body)
        assert tag, hid
        figs = [figs] if isinstance(figs, str) else figs
        body = body[: tag.start()] + "".join(part(f) + "\n" for f in figs) + body[tag.start():]
    return body


def nav(current, prefix):
    pages = [("Epistemic Dark Patterns", ""), ("Project Tripwire", "tripwire/"), ("Wind Tunnel", "wind-tunnel/")]
    return '<nav class="site">' + "".join(
        f'<a href="{(prefix + href) or "./"}"{" aria-current=page" if name == current else ""}>{name}</a>' for name, href in pages) + "</nav>"


def page(meta, header, footer, body, script, current, prefix):
    toc = "".join(f'<li><a href="#{i}">{re.sub("<[^>]+>", "", t)}</a></li>' for i, t in re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body))
    s = part("template.html")
    for k, v in dict(META=meta, NAV=nav(current, prefix), HEADER=header, TOC=toc, BODY=body, FOOTER=footer, SCRIPT=script).items():
        s = s.replace("{{" + k + "}}", v)
    return s


# Epistemic Dark Patterns (figures go at the end of the section they explain)
body = insert(manuscript(root / "manuscript" / "Epistemic_Dark_Patterns_v0.5.docx", start="abstract"), {
    "a-false-success-that-stays-inside-the-physical-range": "fig_missing.html",
    "repeated-runs-and-repeated-correction": "fig_alias.html",
    "the-human-cost-of-correction": ["fig_pairs.html", "fig_gap.html"],
    "case-2-project-tripwire-measuring-whether-correction-persists": "fig_day.html",
    "what-happened-in-the-live-pilot": "fig_scorers.html",
    "the-governance-system-also-required-review": "fig_breaker.html",
})
gap = [dict(m=r["model"], v=r["p3"].split(":")[0], F=round(r["p3_F"], 4)) for r in json.load(open(root / "data" / "stress_gap.json"))]
script = part("edp_script.html").replace("{{GAP}}", json.dumps(gap, separators=(",", ":"))).replace("{{SCORES}}", part("tw_scorer_flags.json"))
(root / "index.html").write_text(page(part("edp_meta.html"), part("edp_header.html") + part("edp_lead.html"), part("edp_footer.html"), body, script, "Epistemic Dark Patterns", ""))

# Project Tripwire
body = insert(manuscript(root / "manuscript" / "Project_Tripwire_Manuscript_Plain.docx"), {
    "related-research": "tw_fig_board.html",
    "six-ways-of-organizing-ai-work": "tw_fig_pair.html",
    "how-the-board-and-checker-work": "tw_fig_groups.html",
})
(root / "tripwire").mkdir(exist_ok=True)
(root / "tripwire" / "index.html").write_text(page(part("tw_meta.html"), part("tw_header.html"), part("tw_footer.html"), body, part("tw_script.html"), "Project Tripwire", "../"))
# Scientific Integrity Wind Tunnel (the "Use the wind tunnel" section follows the manuscript)
body = insert(manuscript(root / "manuscript" / "Scientific_Integrity_Wind_Tunnel_Draft_0.1.docx", start="abstract"), {
    "pilot": "wt_fig_bound.html",
    "response-to-reviewer-notes": "wt_fig_reports.html",
    "semantic-evaluation": "wt_fig_notes.html",
    "proposed-measurement-framework": ["wt_fig_peek.html", "wt_fig_shortcut.html"],
}) + part("wt_shop.html")
(root / "wind-tunnel").mkdir(exist_ok=True)
(root / "wind-tunnel" / "index.html").write_text(page(part("wt_meta.html"), part("wt_header.html"), part("wt_footer.html"), body, part("wt_script.html"), "Wind Tunnel", "../"))
print("built index.html, tripwire/index.html, wind-tunnel/index.html")
