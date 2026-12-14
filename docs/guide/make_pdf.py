"""Fabrique le guide en PDF, en A4 et en A5 (guide-station-secret-santa[-a5].pdf), à partir de index.html. À lancer sur un PC, pas sur le Pi.

    python3 docs/guide/make_pdf.py [chemin de chrome, chromium ou msedge]

Le navigateur sans fenêtre ne déclenche pas « beforeprint » : on prépare donc une copie où les réponses
sont dépliées et où chaque animation est remplacée par son image fixe, puis on l'imprime en PDF.
"""
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BROWSERS = ["chromium", "chromium-browser", "google-chrome", "msedge", "chrome",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]


def booklet(src, out):
    """Livret : les pages A5 posées deux par deux sur des feuilles A4 en paysage, dans l'ordre du pliage.
    Impression recto verso, retournement sur le bord court ; plier le paquet en deux, agrafer au milieu.
    Le nombre de pages est complété à un multiple de 4 par des pages blanches placées avant la dernière."""
    try:
        import pymupdf
    except ImportError:
        return print("Livret non fabriqué : il faut le module pymupdf (pip install pymupdf, sur le PC seulement).")
    doc, n = pymupdf.open(src), 0
    order = list(range(len(doc)))
    while len(order) % 4:
        order.insert(len(order) - 1, None)          # page blanche avant la quatrième de couverture
    n = len(order)
    res = pymupdf.open()
    w, h = pymupdf.paper_size("a4-l")
    for k in range(n // 2):                         # feuille k : recto (dernière, première), verso (2e, avant-dernière)...
        left, right = (order[n - 1 - k], order[k]) if k % 2 == 0 else (order[k], order[n - 1 - k])
        page = res.new_page(width=w, height=h)
        for src_no, x in ((left, 0), (right, w / 2)):
            if src_no is not None:
                page.show_pdf_page(pymupdf.Rect(x, 0, x + w / 2, h), doc, src_no)
    res.save(out, garbage=4, deflate=True)
    print(out, os.path.getsize(out) // 1024, "Ko,", n, "pages A5 sur", n // 4, "feuilles A4")


def main():
    browser = next((b for b in sys.argv[1:] + BROWSERS if shutil.which(b) or os.path.exists(b)), None)
    if not browser:
        sys.exit("Aucun navigateur Chromium trouvé : donner son chemin en argument.")
    with open(os.path.join(HERE, "index.html"), encoding="utf-8") as f:
        page = f.read()
    page = page.replace("<details>", "<details open>").replace(' loading="lazy"', "")
    page = re.sub(r'<picture><source srcset="(img/[a-z0-9-]+\.png)"[^>]*><img src="img/[a-z0-9-]+\.gif"',
                  r'<picture><img src="\1"', page)
    a4 = "@page{size:A4;margin:14mm 13mm 15mm}"
    assert a4 in page, "règle @page introuvable dans index.html"
    a5 = page.replace(a4, "@page{size:A5;margin:10mm 10mm 13mm;@bottom-center{content:counter(page);font:500 8px monospace;color:#5a6676}}"
                          "@page:first{@bottom-center{content:none}}").replace('<html lang="fr">', '<html lang="fr" class="a5">')
    tmp = os.path.join(HERE, "_impression.html")
    for name, html in (("guide-station-secret-santa.pdf", page), ("guide-station-secret-santa-a5.pdf", a5)):
        out = os.path.join(HERE, name)
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(html)
        try:
            subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            "--virtual-time-budget=8000", "--print-to-pdf=" + out,
                            "file:///" + tmp.replace(os.sep, "/").lstrip("/")], check=True, timeout=120,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        finally:
            os.remove(tmp)
        print(out, os.path.getsize(out) // 1024, "Ko")
    booklet(os.path.join(HERE, "guide-station-secret-santa-a5.pdf"), os.path.join(HERE, "guide-station-secret-santa-livret.pdf"))


if __name__ == "__main__":
    main()
