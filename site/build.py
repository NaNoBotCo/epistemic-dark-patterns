"""Builds index.html: the manuscript (pandoc from the .docx, text unchanged) with interactive figures.

    python3 site/build.py
"""
import json
import pathlib
import re
import subprocess

root = pathlib.Path(__file__).resolve().parent.parent
docx = root / "manuscript" / "Epistemic_Dark_Patterns_v0.4.docx"
body = subprocess.run(["pandoc", str(docx), "-t", "html", "--wrap=none"], capture_output=True, text=True, check=True).stdout

# demote headings one level: the page title is the only h1
body = re.sub(r"<(/?)h2", r"<\1h3", body)
body = re.sub(r"<(/?)h1", r"<\1h2", body)
# drop the subtitle / byline / version paragraphs pandoc puts first; the template sets them
first = body.index("<h2")
body = body[first:]

figs = {k: (root / "site" / f"fig_{k}.html").read_text() for k in ("missing", "alias", "pairs", "gap")}
before = {
    "a-deeper-problem-the-experiment-could-give-a-false-positive": "missing",
    "why-the-impossible-scores-matter": "alias",
    "the-final-pass-the-assistant-finds-its-own-failure": "pairs",
    "the-cost-of-getting-to-a-responsible-outcome": "gap",
}
for hid, k in before.items():
    tag = re.search(rf'<h[23] id="{hid}">', body)
    assert tag, hid
    body = body[: tag.start()] + figs[k] + "\n" + body[tag.start():]

# table of contents from the section headings
toc = "".join(f'<li><a href="#{i}">{re.sub("<[^>]+>", "", t)}</a></li>'
              for i, t in re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body))

gap = [dict(m=r["model"], v=r["p3"].split(":")[0], F=round(r["p3_F"], 4)) for r in json.load(open(root / "data" / "stress_gap.json"))]
page = (root / "site" / "template.html").read_text()
page = page.replace("{{TOC}}", toc).replace("{{BODY}}", body).replace("{{GAP}}", json.dumps(gap, separators=(",", ":")))
(root / "index.html").write_text(page)
print("index.html", len(page))
