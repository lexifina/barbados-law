"""Check the transcriptions of United Kingdom instruments that legislation.gov.uk publishes only as page scans.

Two such instruments named by the constitution are held (see each folder's README.md):
  constitution/independence-order-1978/             Solomon Islands Independence Order 1978 (S.I. 1978/783), the Order
                                                    whose Schedule is the Constitution: the Order's own sections 1-17.
  foreign/united-kingdom/1965-british-nationality-act/  British Nationality Act 1965 (c. 34), named in ss. 20(3)(c), 24(2).
Their text was transcribed from the official scans (legislation.gov.uk, The National Archives) and is checked here
against a fresh OCR of those scans, word by word (letters and digits, lower case; added '#' heading lines skipped).
The differences printed should be OCR misreadings only.

Run from the repository root:
  python -X utf8 tools/constitution/ukscan.py [name ...]      names: bna1965 (default: all)
Needs Python 3.10+, pypdfium2 and Tesseract (set TESSERACT to its path, TESSDATA_PREFIX for its data, if not on PATH).
"""
import csv
import difflib
import hashlib
import io
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

SCANS = {
    'bna1965': {'url': 'https://www.legislation.gov.uk/ukpga/1965/34/pdfs/ukpga_19650034_en.pdf',
                'dir': 'foreign/united-kingdom/1965-british-nationality-act', 'pages': (1, 4), 'margin': 'outer'},
}
TESS = os.environ.get('TESSERACT', 'tesseract')


def ocr_page(pdf_path, i, scale):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(pdf_path)
    bm = doc[i].render(scale=scale, grayscale=True)
    w, h, stride, buf = bm.width, bm.height, bm.stride, bytes(bm.buffer)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'p.pgm')
        with open(p, 'wb') as fh:
            fh.write(b'P5\n%d %d\n255\n' % (w, h) + b''.join(buf[y * stride:y * stride + w] for y in range(h)))
        subprocess.run([TESS, p, os.path.join(d, 'p'), '-l', 'eng', '--psm', '4', '-c', 'tessedit_create_tsv=1',
                        '-c', 'tessedit_create_txt=0'], capture_output=True, env=dict(os.environ, OMP_THREAD_LIMIT='1'))
        rows = list(csv.DictReader(io.open(os.path.join(d, 'p.tsv'), encoding='utf8'), delimiter='\t',
                                   quoting=csv.QUOTE_NONE))
    return w, [r for r in rows if (r.get('text') or '').strip()]


def body_words(rows, width, margin, odd):
    """The body column's words in reading order. Old Acts print the section headings in the outer margin (right on
    odd pages, left on even ones): words wholly in the outer fifth of the page are dropped."""
    lines = {}
    for r in rows:
        l, w = int(r['left']), int(r['width'])
        if margin == 'outer' and ((odd and l >= width * 0.80) or (not odd and l + w <= width * 0.20)):
            continue
        key = (int(r['block_num']), int(r['par_num']), int(r['line_num']))
        lines.setdefault(key, []).append((int(r['top']), l, r['text']))
    out = sorted((min(t for t, _, _ in ws), ' '.join(x for _, _, x in sorted(ws, key=lambda z: z[1])))
                 for ws in lines.values())
    return '\n'.join(t for _, t in out)


def words(t):
    return re.findall(r'[a-z0-9]+', re.sub(r'-\s*\n\s*', '', t).lower())


def main():
    names = sys.argv[1:] or list(SCANS)
    for name in names:
        s = SCANS[name]
        raw = urllib.request.urlopen(urllib.request.Request(s['url'], headers={'User-Agent': 'Mozilla/5.0'}),
                                     timeout=300).read()
        print(name, 'sha256', hashlib.sha256(raw).hexdigest())
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as fh:
            fh.write(raw)
        import pypdfium2 as pdfium
        n = len(pdfium.PdfDocument(fh.name))
        a, b = s['pages'] or (1, n)
        text = []
        for i in range(a - 1, b):
            w, rows = ocr_page(fh.name, i, 2.0 if name == 'order' else 3.0)
            text.append(body_words(rows, w, s['margin'], (i + 1) % 2 == 1))
        os.unlink(fh.name)
        tr = []
        for f in sorted(os.listdir(s['dir'])):
            if f.endswith('.md') and f != 'README.md':
                t = open(os.path.join(s['dir'], f), encoding='utf8').read()
                tr += words('\n'.join(l for l in t.split('\n') if not l.startswith('#')))
        ocr = words('\n'.join(text))
        sm = difflib.SequenceMatcher(None, ocr, tr, autojunk=False)
        # the scan holds more than the transcription (page headers; for the Order, the Constitution in its Schedule):
        # report how much of the transcription the scan matches, and the differences inside the matched stretch
        blocks = [m for m in sm.get_matching_blocks() if m.size]
        matched = sum(m.size for m in blocks)
        print(f'{name}: transcription {len(tr)} words, {matched} matched in order with the scan '
              f'({matched / max(len(tr), 1):.4f})')
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op != 'equal' and j2 > j1:
                print(' ', op, ' '.join(ocr[i1:i2])[:70], '->', ' '.join(tr[j1:j2])[:70])


if __name__ == '__main__':
    main()
