"""Recreate constitution/ (the Constitution of Barbados, as in force) and its commits.

Run from the repository root, with standard-library Python (pdftotext is used by --check only):

    python tools/constitution/append.py --src DIR             # write constitution/ (current text)
    python tools/constitution/append.py --src DIR --commit    # write and commit the four versions on HEAD
    python tools/constitution/append.py --src DIR --check     # compare the files with the sources

What it does:

1. Reads the English text of "Barbados 1966 (rev. 2026)" from the Constitute Project: the
   Constitution of Barbados (the Schedule to the Barbados Independence Order 1966) as amended to
   the Constitution (Amendment) Act, 2026 (Act 2026-4). It is saved as
   DIR/Barbados_2026.service.json unless that file is already there. No official consolidation
   of the text after 2007 can be downloaded: the Statutes Online service of the Parliament of
   Barbados still serves the L.R.O. 2007 edition that this repository holds as the version before.
2. Splits it into one file per section (constitution/sec-NNN.md; a lettered section is
   sec-034a.md), constitution/preamble.md and one file per schedule (constitution/schedule-NN.md),
   the layout the rest of the repository uses. Each file starts with "# ", the number and the
   marginal note as the source prints them; subsection and paragraph labels are written as the
   printed Constitution has them: (1), (4A), (a), (i); schedule paragraphs as 1., 2.
3. Applies CORRECTIONS: the places where that edition departs from the official text of the
   amending Act that made the provision.
4. --commit: makes four commits on HEAD, oldest first. Each is the text as in force on its day;
   the earlier three are the current text with the later amendments taken out again, exactly as
   the amending Acts word them:
     a. 2021-11-30, the Constitution (Amendment) (No. 2) Act, 2021 (Act 2021-22): Barbados a
        parliamentary republic with a President (appointed day fixed by S.I. 2021 No. 83);
        the text also carries every amendment made since the L.R.O. 2007 edition.
     b. 2021-12-29, the Constitution (Amendment) (No. 3) Act, 2021 (Act 2021-35): section 79.
     c. 2025-12-18, the Constitution (Amendment) Act, 2025 (Act 2025-32): sections 45A-45C, 53A
        and paragraph 2 of the Third Schedule.
     d. 2026-03-02, the Constitution (Amendment) Act, 2026 (Act 2026-4): sections 45 and 45D.
   Author: the amending Act, dated noon in Barbados on the in-force day; committer: Lexifina, dated
   the time of committing.
5. --check: (a) every file equals the source text with only the listed corrections applied
   (whitespace normalised); (b) the provisions an Act enacted whole (Chapter IV, ss. 15, 26, 35,
   45A-45D, 53A, 63, 96, the schedules) equal the Act word for word, and the words the reversals
   put back or take out are as the Acts print them; (c) word 4-grams of each version found in the
   official texts: the L.R.O. 2007 edition already in this repository (git history, with the
   substitutions of section 30 of Act 2021-22 applied) and the amending Acts of 2009 to 2026 as the
   Parliament of Barbados publishes them (downloaded to DIR/acts/, text taken with pdftotext -layout).
"""
import argparse, hashlib, json, os, re, subprocess, sys, urllib.parse, urllib.request
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "constitution")
CCP_URL = "https://www.constituteproject.org/service/html?cons_id=Barbados_2026&lang=en"
CCP_PAGE = "https://www.constituteproject.org/constitution/Barbados_2026?lang=en"
LRO_COMMIT = "6f9d4aac88ea4a93ccc8398be0a76d31c630af3e"  # the L.R.O. 2007 edition in this repository
SO = "https://barbadosparliament-laws.com/uploads/"  # Statutes Online, Parliament of Barbados
SI_83 = SO + "statutory_instruments/Proclamation%20under%20s%203%20of%20the%20Constitution%20%28Amendment%29%20%28No%202%29%20Act%20%282021-22%29%2C%202021%20No%2083.pdf"
# (file in DIR/acts, URL, Act, sections it changed). The last three are the versions after 2021-11-30.
ACTS = [
    ("2009.pdf", SO + "Barbados-act/Constitution%20%28Amendment%29%20Bill%2C%202009.pdf", "Act 2009-11", "s. 79G"),
    ("2010.pdf", SO + "Barbados-act/Constitution%20%28Amendment%29%20Bill%2C%202010.pdf", "Act 2010-2", "s. 98A"),
    ("2018-15.pdf", SO + "Barbados-act/Act%202018%20-%2015.pdf", "Act 2018-15", "ss. 37, 38, 44"),
    ("2019-15.pdf", SO + "Barbados-act/Act%202019%20-%2015.pdf", "Act 2019-15", "ss. 15, 26, 78"),
    ("2019-16.pdf", SO + "Barbados-act/Act%202019%20-%2016.pdf", "Act 2019-16",
     "ss. 31, 84, 89-91, 93A-97, 99, 100, 102, 104, 112, 112A, 113, 117"),
    ("2020-2.pdf", SO + "Barbados-act/Act%202020-2.pdf", "Act 2020-2", "ss. 101, 102"),
    ("2021-18.pdf", SO + "Barbados-act/Act%202021-18.pdf", "Act 2021-18", "ss. 29, 67, 68"),
    ("2021-22.pdf", SO + "Barbados-act/Act%202021-22.pdf", "Act 2021-22",
     "the republic: ss. 4, 28-34H (Chapter IV), 35, 41, 44, 49, 58, 63, 78, 117, the schedules; s. 30 throughout"),
    ("2021-35.pdf", SO + "Barbados-act/Act%202021-35.pdf", "Act 2021-35", "s. 79"),
    ("2025-32.pdf", SO + "gazette/Gazette_December_18_2025_Part_A_VOL_CLX_No_135_with_Bill_%26_Acts%233233.pdf",
     "Act 2025-32", "ss. 45A-45C, 53A, Third Schedule para. 2 (Official Gazette, 18 December 2025)"),
    ("2026-4.pdf", SO + "gazette/Gazette_March_3_2026_Part_A_VOL_CLXI_No_29_with_Act_%234.pdf",
     "Act 2026-4", "ss. 45, 45D (Official Gazette, 3 March 2026: corrected copy of Act 2026-3)"),
]
UA = {"User-Agent": "Mozilla/5.0 (compatible; lexifina-law-archive; +https://github.com/lexifina)"}
COMMITTER = ("Lexifina", "barbados-law@lexifina.com")
RETRIEVED = "2026-12-09"

# (file, source text, official text, authority). Each must occur exactly once.
CORRECTIONS = [
    ("schedule-01", "Oath of Allegiance", "Oaths of Allegiance", "Act 2021-22, First Schedule"),
    ("sec-045d", "the member shall forthwith vacate his seat", "the member shall forthwith after vacate his seat",
     "Act 2026-4, s. 3 (as printed)"),
]

# Act 2026-4, s. 2 and s. 3, undone for the versions before 2 March 2026.
H_2026 = ("(h) if he having been a candidate of a political party and elected to the house as a candidate of "
          "that political party, resigns from that political party, is expelled by that party or crosses the floor.")
# Act 2025-32, s. 4, undone for the versions before 18 December 2025: Third Schedule para. 2 as Act 2021-22 made it.
SCHED3_2 = ("be not more than 120 per cent, nor less than 80 per cent, of the total",
            "be not more than 110 per cent, nor less than 90 per cent, of the total")
# Act 2021-35, s. 2, undone for the version before 29 December 2021: (text now, text before), in order.
UNDO_2021_35 = [
    ("instituted by any other person or authority;\n\n(c)",                      # s. 2(a)(i): "and" after (b)
     "instituted by any other person or authority; and\n\n(c)"),
    ("by himself or any other person or authority; and\n\n(d) to enter into an agreement, in such circumstances "
     "and on such terms and conditions as may be prescribed by or under any law, with such person as may be so "
     "prescribed, in lieu of instituting and undertaking any such criminal proceedings against the person, "
     "provided that the High Court considers the agreement to be in the interest of justice.\n",  # s. 2(a)(ii), (iii)
     "by himself or any other person or authority.\n"),
    ("paragraphs (b), (c) and (d) of subsection (2)", "paragraphs (b) and (c) of subsection (2)"),  # s. 2(b)
]


class Node:
    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.parent, self.kids = tag, dict(attrs), parent, []

    def text(self):
        return "".join(k if isinstance(k, str) else k.text() for k in self.kids)


class Tree(HTMLParser):
    VOID = {"br", "img", "hr", "meta", "link", "input"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root", {}, None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        n = Node(tag, attrs, self.cur)
        self.cur.kids.append(n)
        if tag not in self.VOID:
            self.cur = n

    def handle_endtag(self, tag):
        c = self.cur
        while c is not self.root and c.tag != tag:
            c = c.parent
        if c is not self.root:
            self.cur = c.parent

    def handle_data(self, d):
        self.cur.kids.append(d)

    def handle_comment(self, d):
        pass


def clean(t):
    return re.sub(r"\s+", " ", t).strip()


def blocks(html):
    """Linear list of (kind, depth, label, text); kind is chapter, part, title or text."""
    tr = Tree()
    tr.feed(html)
    out = []

    def walk(n, depth, label):
        for k in n.kids:
            if isinstance(k, str) or k.tag == "h1":
                continue
            cls = k.attrs.get("class", "") or ""
            if k.tag == "h2":
                out.append(("chapter", 0, "", clean(k.text())))
            elif k.tag == "h3" or (k.tag == "p" and "content" not in cls and k.parent.tag == "div"):
                t = clean(k.text())
                out.append(("part" if t.startswith("PART ") else "title", 0, "", t))
            elif k.tag == "p" and "content" in cls:
                out.append(("text", depth, label, clean(k.text())))
                label = ""
            elif k.tag == "li":
                m = re.search(r"list-style-type:\s*'([^']*)'", k.attrs.get("style", "") or "")
                lab = m.group(1).strip() if m else ""
                first = next((c for c in k.kids if not isinstance(c, str)), None)
                if lab and first is not None and first.tag in ("ol", "ul"):
                    out.append(("carry", depth + 1, lab, ""))  # "7.(1) ...": a paragraph that opens with a list
                walk(k, depth + 1, lab)
            elif k.tag in ("ol", "ul"):
                walk(k, depth, "")
            else:
                walk(k, depth, label)
                if k.tag == "div":
                    label = ""
    walk(tr.root, 0, "")
    return out


SCHED = ["FIRST", "SECOND", "THIRD"]


def sections(html):
    """[[file stem, title, chapter, part, [paragraphs]]] in source order.

    In a section every list label is a subsection or paragraph label: (1), (a), (i).
    In a schedule the outermost labels are paragraph numbers (1., 2.)."""
    res, chap, part, sched, carry = [], "", "", False, ""
    for kind, depth, label, text in blocks(html):
        if kind == "carry":
            carry = label + ("." if sched and depth == 1 else "")
            continue
        if kind == "chapter":
            chap, part = text, ""
            m = re.match(r"(FIRST|SECOND|THIRD) SCHEDULE", text)
            if m:
                sched = True
                res.append(["schedule-%02d" % (SCHED.index(m.group(1)) + 1), text, "", "", []])
            elif text == "Preamble":
                res.append(["preamble", text, "", "", []])
        elif kind == "part":
            part = text
        elif kind == "title":
            m = re.match(r"(\d+)([A-Z]?)\.\s", text)
            if not m or sched:
                raise ValueError(text)
            res.append(["sec-%03d%s" % (int(m.group(1)), m.group(2).lower()), text, chap, part, []])
        elif kind == "text" and res:
            lab = "" if not label else (label + ". " if sched and depth == 1 else "(%s) " % label)
            res[-1][4].append(carry + lab + text)
            carry = ""
        elif kind == "text":
            raise ValueError(text)
    return res


def render(sec):
    return "# " + sec[1] + "\n\n" + "\n\n".join(sec[4]) + "\n"


def corrected(secs):
    """{stem: text} with CORRECTIONS applied: the current text (version c)."""
    files = {s[0]: render(s) for s in secs}
    for stem, old, new, _ in CORRECTIONS:
        assert files[stem].count(old) == 1, (stem, old)
        files[stem] = files[stem].replace(old, new)
    return files


def before_2026(files):
    """Version c: Act 2026-4 taken out (s. 45(1)(g) ends with a full stop again; no s. 45(1)(h), no s. 45D)."""
    f = dict(files)
    t = f["sec-045"]
    old = ";\n\n" + H_2026 + "\n"
    assert t.count(old) == 1
    f["sec-045"] = t.replace(old, ".\n")
    del f["sec-045d"]
    return f


def before_2025_32(files):
    """Version b: Act 2025-32 taken out (no ss. 45A-45C or 53A; Third Schedule para. 2 as in 2021)."""
    f = dict(files)
    for k in ("sec-045a", "sec-045b", "sec-045c", "sec-053a"):
        del f[k]
    assert f["schedule-03"].count(SCHED3_2[0]) == 1
    f["schedule-03"] = f["schedule-03"].replace(*SCHED3_2)
    return f


def before_2021_35(files):
    """Version a: Act 2021-35 taken out of section 79 (no s. 79(2)(d); "(b) and (c)" in s. 79(3))."""
    f = dict(files)
    t = f["sec-079"]
    for old, new in UNDO_2021_35:
        assert t.count(old) == 1, old
        t = t.replace(old, new)
    f["sec-079"] = t
    return f


def fetch(url, path):
    if not os.path.exists(path):
        u = urllib.parse.quote(url, safe=":/?=&%")
        req = urllib.request.Request(u, headers=UA)
        with urllib.request.urlopen(req, timeout=180) as r, open(path, "wb") as f:
            f.write(r.read())
    return open(path, "rb").read()


def load_source(src):
    raw = fetch(CCP_URL, os.path.join(src, "Barbados_2026.service.json"))
    return json.loads(raw.decode("utf-8"))["html"], hashlib.sha256(raw).hexdigest()


def act_hashes(src):
    os.makedirs(os.path.join(src, "acts"), exist_ok=True)
    out = {}
    for name, url, act, _ in ACTS + [("si-2021-83.pdf", SI_83, "S.I. 2021 No. 83", "")]:
        try:
            out[act] = hashlib.sha256(fetch(url, os.path.join(src, "acts", name))).hexdigest()
        except Exception:
            out[act] = "(not fetched)"
    return out


VERSION_TEXT = {
    "a": ["Version: as amended to the Constitution (Amendment) (No. 2) Act, 2021 (Act 2021-22), in force",
          "2021-11-30, the appointed day fixed by S.I. 2021 No. 83."],
    "b": ["Version: as amended to the Constitution (Amendment) (No. 3) Act, 2021 (Act 2021-35), in force",
          "2021-12-29 (section 79(2)(d): agreements in lieu of prosecution)."],
    "c": ["Version: as amended to the Constitution (Amendment) Act, 2025 (Act 2025-32), in force 2025-12-18",
          "(sections 45A to 45C: a Speaker elected from outside the House; section 53A: Ministers may attend",
          "either House; Third Schedule paragraph 2: constituencies within 80 to 120 per cent of the average)."],
    "d": ["Version: as amended to the Constitution (Amendment) Act, 2026 (Act 2026-4), in force 2026-03-02",
          "(section 45(1)(h) and section 45D: a member who resigns from or is expelled by the party he was",
          "elected for, or crosses the floor, vacates his seat). The Statutes Online service of the Parliament",
          "of Barbados lists no later Act amending the Constitution as of " + RETRIEVED + "; the draft Constitution",
          "of Barbados Bill, 2024 of the Constitutional Reform Commission has not been enacted."],
}
CHAP_ORDER = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]


def readme(secs, files, version, hashes):
    rows, cur = [], None
    for s in secs:
        if not s[0].startswith("sec-") or s[0] not in files:
            continue
        m = re.match(r"CHAPTER ([IVX]+)\. (.*)", s[2])
        num = s[1].split(".")[0]
        if m.group(1) != cur:
            rows.append([m.group(1), m.group(2), num, num])
            cur = m.group(1)
        else:
            rows[-1][3] = num
    nsec = sum(1 for k in files if k.startswith("sec-"))
    lines = [
        "# The Constitution of Barbados",
        "",
        "The Constitution of Barbados, the Schedule to the Barbados Independence Order 1966, in force from",
        "30 November 1966. From 30 November 2021 Barbados is a parliamentary republic: the Constitution",
        "(Amendment) (No. 2) Act, 2021 (Act 2021-22) replaced the Governor-General with a President",
        "(Chapter IV) and changed \"Governor-General\" to \"President\", \"Her Majesty\" to \"the State\" and \"Crown\"",
        "to \"State\" throughout. English is its only language.",
        "",
    ]
    lines += VERSION_TEXT[version]
    lines += [
        "",
        "%d section files, `preamble.md` and %d schedule files: `sec-NNN.md` (`sec-034a.md` for section 34A),"
        % (nsec, sum(1 for k in files if k.startswith("schedule"))),
        "`schedule-NN.md`. Each starts with the section number and marginal note as printed (a year and",
        "number in brackets is the amending Act the marginal note cites); labels are written as printed:",
        "(1), (4A), (a), (i).",
        "",
        "| Chapter | Heading | Sections |",
        "|---|---|---|",
    ]
    lines += ["| %s | %s | %s–%s |" % tuple(r) if r[2] != r[3] else "| %s | %s | %s |" % tuple(r[:3]) for r in rows]
    lines += [
        "",
        "## Sources (retrieved %s)" % RETRIEVED,
        "",
        "- Text: Constitute Project, \"Barbados 1966 (rev. 2026)\", %s" % CCP_PAGE,
        "  (service file %s, sha256 `%s`). No official consolidation after the L.R.O. 2007 edition" % (CCP_URL, hashes["ccp"]),
        "  can be downloaded; that edition is the version before this one in this repository.",
        "- Checked against the official texts of the amending Acts as the Parliament of Barbados publishes them",
        "  on its Statutes Online service (the Acts, or the Official Gazette that printed them):",
        "",
        "| Act | Changed | PDF | sha256 |",
        "|---|---|---|---|",
    ]
    for name, url, act, what in ACTS:
        lines.append("| %s | %s | %s | `%s` |" % (act, what, url, hashes.get(act, "")))
    lines += [
        "",
        "- Appointed day of Act 2021-22: S.I. 2021 No. 83 (proclamation of 12 November 2021, published",
        "  22 November 2021), %s (sha256 `%s`)." % (SI_83, hashes.get("S.I. 2021 No. 83", "")),
        "- Section 2(b) of Act 2021-35 amends \"subsection (3)\" of section 79; the words it replaces, \"(b) and",
        "  (c)\", are in subsection (4), where this text (like the Constitute edition) has the change.",
        "",
        "Rebuilt with `tools/constitution/append.py`.",
    ]
    if version != "d":
        lines += ["", "This version is the current text with the later amendments taken out as the amending Acts word them."]
    rows = [c for c in CORRECTIONS if c[0] in files]
    if rows:
        lines += [
            "",
            "## Where this text follows the official Act, not the Constitute edition",
            "",
            "The words below are as the amending Act prints them:",
            "",
            "| File | Constitute edition | This text | Authority |",
            "|---|---|---|---|",
        ]
        for stem, old, new, why in rows:
            lines.append("| %s | %s | %s | %s |" % (stem, old.strip(), new.strip(), why))
    return "\n".join(lines) + "\n"


def write(files, secs, version, hashes):
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        os.remove(os.path.join(OUT, f))
    for stem, text in files.items():
        with open(os.path.join(OUT, stem + ".md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    with open(os.path.join(OUT, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(readme(secs, files, version, hashes))


def git(*args, env=None):
    return subprocess.run(["git", "-c", "user.name=" + COMMITTER[0], "-c", "user.email=" + COMMITTER[1]] + list(args),
                          cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8", env=env).stdout.strip()


def commit(author, email, date, message):
    # The author date is the in-force day (noon in Barbados); the committer date is the time of committing.
    env = dict(os.environ, GIT_AUTHOR_NAME=author, GIT_AUTHOR_EMAIL=email, GIT_AUTHOR_DATE=date,
               GIT_COMMITTER_NAME=COMMITTER[0], GIT_COMMITTER_EMAIL=COMMITTER[1])
    env.pop("GIT_COMMITTER_DATE", None)
    git("add", "-A", "--sparse", "constitution")
    git("commit", "-q", "-m", message, env=env)
    return git("rev-parse", "HEAD")


MSG_A = """The Constitution of Barbados: as amended by the Constitution (Amendment) (No. 2) Act, 2021 (Act 2021-22), in force 2021-11-30

Barbados becomes a parliamentary republic. Act 2021-22 replaces Chapter IV (the Governor-General) with
Chapter IV, The President (sections 28 to 34H), replaces sections 35 and 63, amends sections 4, 41,
44, 49, 58, 78 and 117, substitutes the three schedules and, by its section 30, changes "Governor-General"
to "President", "Her Majesty" to "the State", "Crown" to "State" and "Police Force" to "Police Service"
throughout. The text also carries the amendments made since the L.R.O. 2007 edition (the version before):
Acts 2009-11, 2010-2, 2018-15, 2019-15, 2019-16, 2020-2 and 2021-18.

{nsec} section files, the preamble and 3 schedules, with the marginal notes as headings. Sections 34A
to 34H are new; sections 39, 41C, 93A, 93B and 100A, which the 2007 text layer ran into the sections
before them, get files of their own. Text: Constitute Project, "Barbados 1966 (rev. 2026)", with the
later Acts 2021-35, 2025-32 and 2026-4 taken out as they word them; checked against the official text of
each amending Act (Statutes Online, Parliament of Barbados) and the L.R.O. 2007 edition. No official
consolidation after 2007 is published.

Kind: constitution
In-force: 2021-11-30
In-force-basis: appointed day fixed by proclamation, S.I. 2021 No. 83 (section 14 of the Act was in force from 11 October 2021)
Text-source: Constitute Project HTML, checked against the amending Acts (PDF text layer)
Source: {ccp}
Source-sha256: {h_ccp}
Amending-act: {act}
Amending-act-sha256: {h_act}"""

MSG_B = """The Constitution of Barbados: section 79 as amended by the Constitution (Amendment) (No. 3) Act, 2021 (Act 2021-35), in force 2021-12-29

Section 79(2)(d): the Director of Public Prosecutions may enter into an agreement in lieu of instituting
criminal proceedings, where a law so prescribes and the High Court considers it in the interest of
justice; the words "(b) and (c)" become "(b), (c) and (d)". Applied as section 2 of the Act directs
(it names subsection (3); the words are in subsection (4)).

Kind: constitution
In-force: 2021-12-29
In-force-basis: commencement printed in the Act ([Commencement: 29th December, 2021]); assent 23 December 2021
Text-source: PDF text layer
Source: {act}
Source-sha256: {h_act}"""

MSG_C = """The Constitution of Barbados: sections 45A to 45C and 53A inserted by the Constitution (Amendment) Act, 2025 (Act 2025-32), in force 2025-12-18

Sections 45A to 45C: the House of Assembly elects as Speaker a person who is not a member of either
House, who is then deemed a member with a casting vote; vacation and removal of the Speaker and
Deputy Speaker. Section 53A: a Minister may attend and speak in the House he is not a member of on
matters of his portfolio, without a vote. Third Schedule, paragraph 2: constituencies within 80 to
120 per cent of the average number of voters (was 90 to 110). Applied as sections 2 to 4 of the Act
direct; text as printed in the Official Gazette of 18 December 2025.

Kind: constitution
In-force: 2025-12-18
In-force-basis: commencement printed in the Act ([Commencement: 18th December, 2025]); assent 18 December 2025
Text-source: PDF text layer
Source: {act}
Source-sha256: {h_act}"""

MSG_D = """The Constitution of Barbados: sections 45 and 45D as amended by the Constitution (Amendment) Act, 2026 (Act 2026-4), in force 2026-03-02

Section 45(1)(h) and new section 45D: a member of the House of Assembly elected as a party's candidate
who resigns from or is expelled by that party, or crosses the floor, vacates his seat after the
Speaker's declaration (on resignation or expulsion, unless he goes to court within 14 days). Applied as
sections 2 and 3 of the Act direct, in the corrected copy the Official Gazette printed on 3 March 2026
(first published on 2 March 2026 as Act 2026-3 with an error in section 3). No later Act amending the
Constitution is listed on Statutes Online as of {ret}; the Constitution of Barbados Bill, 2024 has not
been enacted.

Kind: constitution
In-force: 2026-03-02
In-force-basis: commencement printed in the Act ([Commencement: 2nd March, 2026]); assent 2 March 2026
Text-source: PDF text layer
Source: {act}
Source-sha256: {h_act}"""


def norm(t):
    return re.sub(r"\s+", " ", t).strip()


def words(t):
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", t)  # line-end hyphenation in the printed texts
    return re.findall(r"[a-z0-9]+", t.lower())


# Provisions an Act enacted whole, compared word for word with it: (Act, version, files).
WHOLE = [
    ("Act 2019-15", "a", ["sec-015", "sec-026"]),
    ("Act 2019-16", "a", ["sec-096"]),
    ("Act 2021-22", "a", ["sec-028", "sec-029", "sec-030", "sec-031", "sec-032", "sec-033", "sec-034",
                          "sec-034a", "sec-034b", "sec-034c", "sec-034d", "sec-034e", "sec-034f", "sec-034g",
                          "sec-034h", "sec-035", "sec-063", "schedule-01", "schedule-02", "schedule-03"]),
    ("Act 2025-32", "c", ["sec-045a", "sec-045b", "sec-045c", "sec-053a"]),
    ("Act 2026-4", "d", ["sec-045d"]),
]
PRE_REPUBLIC = ["Act 2009-11", "Act 2010-2", "Act 2018-15", "Act 2019-15", "Act 2019-16", "Act 2020-2", "Act 2021-18"]
S30 = (("Governor-General", "President"), ("Her Majesty", "the State"), ("Crown", "State"),
       ("Police Force", "Police Service"))


def act_text(src, act):
    """The Act's text as pdftotext gives it, without running heads; s. 30 of Act 2021-22 applied to older Acts."""
    name = dict((x[2], x[0]) for x in ACTS)[act]
    pdf = os.path.join(src, "acts", name)
    txt = pdf[:-4] + ".txt"
    if not os.path.exists(txt):
        subprocess.run(["pdftotext", "-layout", pdf, txt], check=True)
    t = open(txt, encoding="utf-8", errors="replace").read()
    t = "\n".join(l for l in t.split("\n") if not re.search(r"CONSTITUTION \(AMENDMENT\).*ACT, 20\d\d|L\.R\.O\.", l))
    if act in PRE_REPUBLIC:
        for old, new in S30:
            t = t.replace(old, new)
    return t


def official_words(src):
    """Words of the official texts: the L.R.O. 2007 edition (with s. 30 of Act 2021-22) and the Acts."""
    names = git("ls-tree", "--name-only", LRO_COMMIT, "constitution/").split()
    lro = "\n".join(git("show", LRO_COMMIT + ":" + n) for n in names)
    for old, new in S30:
        lro = lro.replace(old, new)
    return [words(lro)] + [words(act_text(src, x[2])) for x in ACTS]


def differences(body, act):
    """Word differences between a provision and the stretch of the Act that best matches it."""
    import difflib
    pos = {}
    for i in range(len(act) - 4):
        pos.setdefault(tuple(act[i:i + 5]), i)
    starts = [pos[tuple(body[i:i + 5])] - i for i in range(0, max(1, len(body) - 4)) if tuple(body[i:i + 5]) in pos]
    if not starts:
        return ["no match"]
    st = max(set(starts), key=starts.count)
    win = act[max(0, st):st + len(body) + 40]
    if win and body and win[0] != body[0] and re.fullmatch(r"\d+[a-z]?", win[0]):
        win = win[1:]  # "96.(1)": the number the Act prints before the first subsection
    sm = difflib.SequenceMatcher(None, body, win, autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != "equal"]
    last = max(j2 for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag == "equal")
    out = []
    for tag, i1, i2, j1, j2 in ops:
        if j1 >= last and i1 >= len(body):
            continue  # the Act goes on past the provision
        if j1 == 0 and i1 == 0 and tag in ("delete",):
            pass
        if "".join(body[i1:i2]) == "".join(win[j1:j2]):
            continue  # words the PDF text layer runs together ("thisconstitution")
        out.append("%s: text %r / Act %r" % (tag, " ".join(body[i1:i2]), " ".join(win[j1:j2])))
    return out


def check(src, secs, texts):
    files = texts["d"]
    raw = {s[0]: render(s) for s in secs}
    same = sum(norm(raw[k]) == norm(files[k]) for k in raw)
    print("current text: files equal to the source text: %d/%d (the other %d differ only by CORRECTIONS)"
          % (same, len(raw), len(raw) - same))
    on_disk = {f[:-3]: open(os.path.join(OUT, f), encoding="utf-8").read() for f in os.listdir(OUT)
               if f != "README.md"}
    print("files on disk equal to the rebuilt text: %d/%d" %
          (sum(on_disk.get(k) == v for k, v in files.items()), len(files)))
    # (b) provisions enacted whole, against the Act; labels and numbers count as words.
    n = bad = 0
    for act, v, stems in WHOLE:
        aw = words(act_text(src, act))
        for k in stems:
            n += 1
            d = differences(words(texts[v][k].split("\n", 1)[1]), aw)
            if d:
                bad += 1
                print("  %s (%s): %s" % (k, act, "; ".join(d)[:600]))
    print("provisions enacted whole, equal word for word to the Act: %d/%d" % (n - bad, n))
    sub = lambda a, b: " ".join(words(a)) in " ".join(words(act_text(src, b)))
    amend = [(H_2026, "Act 2026-4"), (UNDO_2021_35[1][0].split("\n\n", 1)[1], "Act 2021-35"),
             (SCHED3_2[0], "Act 2025-32"), (SCHED3_2[1], "Act 2021-22")]
    print("amended words (s. 45(1)(h), s. 79(2)(d), Third Schedule para. 2 before and after) as the Acts print them: %d/%d"
          % (sum(sub(a, b) for a, b in amend), len(amend)))
    # (c) word 4-grams of each file found in the official texts.
    grams = set()
    for w in official_words(src):
        grams.update(tuple(w[i:i + 4]) for i in range(len(w) - 3))
    for v in "abcd":
        tot = hit = 0
        low = []
        for k, t in sorted(texts[v].items()):
            w = words(t.split("\n", 1)[1])
            g = [tuple(w[i:i + 4]) for i in range(len(w) - 3)]
            h = sum(x in grams for x in g)
            tot += len(g)
            hit += h
            if g and h / len(g) < 0.9:
                low.append("%s %.2f" % (k, h / len(g)))
        print("version %s: word 4-grams found in the official texts: %d/%d (%.1f%%); files under 90%%: %s"
              % (v, hit, tot, 100 * hit / tot, ", ".join(low) or "none"))


VERSIONS = [  # (version, Act, author email, author date, message)
    ("a", "Act 2021-22", "act-2021-22@barbadosparliament-laws.com.invalid", "2021-11-30T12:00:00-04:00", MSG_A),
    ("b", "Act 2021-35", "act-2021-35@barbadosparliament-laws.com.invalid", "2021-12-29T12:00:00-04:00", MSG_B),
    ("c", "Act 2025-32", "act-2025-32@barbadosparliament-laws.com.invalid", "2025-12-18T12:00:00-04:00", MSG_C),
    ("d", "Act 2026-4", "act-2026-4@barbadosparliament-laws.com.invalid", "2026-03-02T12:00:00-04:00", MSG_D),
]


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "uk":
        # United Kingdom Acts named by the Constitution: see uk_acts.py.
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import uk_acts
        sys.exit(uk_acts.main(sys.argv[2:]))
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--commit", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.src, exist_ok=True)
    html, h_ccp = load_source(a.src)
    hashes = dict(act_hashes(a.src), ccp=h_ccp)
    secs = sections(html)
    texts = {"d": corrected(secs)}
    texts["c"] = before_2026(texts["d"])
    texts["b"] = before_2025_32(texts["c"])
    texts["a"] = before_2021_35(texts["b"])
    urls = dict((x[2], x[1]) for x in ACTS)
    if a.commit:
        made = []
        for v, act, email, date, msg in VERSIONS:
            write(texts[v], secs, v, hashes)
            made.append(commit(act, email, date, msg.format(
                nsec=sum(1 for k in texts[v] if k.startswith("sec-")), ccp=CCP_PAGE, h_ccp=h_ccp,
                act=urls[act], h_act=hashes[act], ret=RETRIEVED)))
        print(" ".join(made))
    else:
        write(texts["d"], secs, "d", hashes)
    if a.check:
        check(a.src, secs, texts)
    print("%d files (%d sections, preamble, 3 schedules)" % (len(texts["d"]), len(texts["d"]) - 4))


if __name__ == "__main__":
    main()
