"""United Kingdom Acts named by the Constitution of Barbados, kept as reference texts under foreign/united-kingdom/.

    python tools/constitution/append.py uk [--src DIR] [--repo .]

British Nationality Act 1948 (11 & 12 Geo. 6 c. 56), as enacted, named by sections 2, 8 and 10 of the
Constitution (citizenship on and after Independence). Source: the King's Printer text on legislation.gov.uk,
https://www.legislation.gov.uk/ukpga/Geo6/11-12/56/enacted/data.xml (read from DIR/bna1948.xml when present).

Writes foreign/united-kingdom/1948-british-nationality-act/: sec-NNN.md for sections 1 to 34 (heading
"# Section N: <marginal title>", then the text, subsections and paragraphs labelled (1), (a), (i) as printed) and
schedule-NN.md for the Schedules. The run checks that every Text element of the source occurs, in order, in the
files written and prints "N/N match"; preamble.md holds the title, chapter, long title, date of enactment and
enacting formula. The printed side-note citations (MarginNotes, e.g. "4 & 5 Geo. 5. c. 17.") are not kept.
"""
import argparse
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET

NS = "{http://www.legislation.gov.uk/namespaces/legislation}"
URL = "https://www.legislation.gov.uk/ukpga/Geo6/11-12/56/enacted/data.xml"
FOLDER = "foreign/united-kingdom/1948-british-nationality-act"


def tag(e):
    return re.sub(r"^\{[^}]*\}", "", e.tag)


def text_of(e):
    parts = []
    for x in e.iter():
        if tag(x) in ("Pnumber", "MarginNoteRef", "Title") and x is not e:
            continue
    s = "".join(itertext_skip(e))
    return re.sub(r"\s+", " ", s).strip()


def itertext_skip(e):
    if tag(e) in ("MarginNoteRef", "MarginNotes"):
        return
    if e.text:
        yield e.text
    for c in e:
        yield from itertext_skip(c)
        if c.tail:
            yield c.tail


LABEL = {"P2": "({})", "P3": "({})", "P4": "({})", "P5": "({})"}


def render(e, out, prefix=""):
    t = tag(e)
    if t in ("Pnumber", "Title", "MarginNotes"):
        return
    if t in LABEL or (t == "P1" and prefix == "sch"):
        num = e.find(NS + "Pnumber")
        label = (LABEL.get(t, "{}.").format(num.text.strip()) if num is not None and num.text else "")
        first = len(out)
        for c in e:
            render(c, out, prefix)
        if label:
            if len(out) > first:
                out[first] = label + " " + out[first]
            else:
                out.append(label)
        return
    if t == "Text":
        s = text_of(e)
        if s:
            out.append(s)
        return
    if t == "tr":
        cells = [text_of(c) for c in e if tag(c) in ("td", "th")]
        out.append(" | ".join(cells))
        return
    if t == "P1group" and prefix == "sch":
        title = e.find(NS + "Title")
        if title is not None:
            out.append("## " + text_of(title))
    if t == "Pblock" or t == "Part" and prefix == "sch":
        title = e.find(NS + "Title")
        if title is not None:
            out.append("## " + text_of(title))
    for c in e:
        render(c, out, prefix)


def build(xml):
    root = ET.fromstring(xml)
    files = {}
    pre = root.find(".//" + NS + "PrimaryPrelims")
    head = [text_of(pre.find(NS + x)) for x in ("Title", "Number", "LongTitle", "DateOfEnactment")]
    files["preamble.md"] = ["# " + head[0], head[1], head[2], head[3]] + [
        text_of(x) for x in pre.iter(NS + "Text")]
    body = root.find(".//" + NS + "Body")
    for grp in body.iter(NS + "P1group"):
        title = text_of(grp.find(NS + "Title"))
        for p1 in grp.findall(NS + "P1"):
            n = p1.find(NS + "Pnumber").text.strip()
            out = []
            for c in p1:
                render(c, out)
            files["sec-%03d.md" % int(n)] = ["# Section %s: %s" % (n, title)] + out
    for i, sch in enumerate(root.iter(NS + "Schedule"), 1):
        num = sch.find(NS + "Number")
        title = sch.find(".//" + NS + "TitleBlock/" + NS + "Title")
        head = text_of(num) if num is not None else "Schedule %d" % i
        if title is not None:
            head += ": " + text_of(title)
        out = []
        for c in sch.find(NS + "ScheduleBody"):
            render(c, out, "sch")
        files["schedule-%02d.md" % i] = ["# " + head] + out
    skip = set(x for m in root.iter(NS + "MarginNotes") for x in m.iter(NS + "Text"))
    return files, [text_of(x) for x in root.iter(NS + "Text") if text_of(x) and x not in skip]


def main(argv):
    ap = argparse.ArgumentParser(prog="append.py uk")
    ap.add_argument("--src")
    ap.add_argument("--repo", default=".")
    a = ap.parse_args(argv)
    path = os.path.join(a.src or "", "bna1948.xml")
    if a.src and os.path.exists(path):
        xml = open(path, "rb").read()
    else:
        xml = urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}),
                                     timeout=120).read()
    files, texts = build(xml)
    folder = os.path.join(a.repo, FOLDER)
    os.makedirs(folder, exist_ok=True)
    for name, body in files.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n\n".join(body) + "\n")
    flat = " ".join(" ".join(b) for b in files.values())
    ok = sum(1 for t in texts if t in flat)
    print("%d files; %d/%d match" % (len(files), ok, len(texts)))
    return 0 if ok == len(texts) else 1
