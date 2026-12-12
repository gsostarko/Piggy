"""Portable PDF and CSV reports; no native PDF dependencies."""
import csv
import io
import unicodedata
from core import SPICES, totals


def csv_report(event):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Kolinje", event["name"]])
    w.writerow(["#", "Datum", "Recept", "Meso (g)", *[s+" (%)" for s in SPICES],
                *[s+" (g)" for s in SPICES], "Smjesa (g)"])
    for i, b in enumerate(event["batches"], 1):
        w.writerow([i, b["created"], b["recipe"]["name"], b["meat_g"], *b["recipe"]["rates"], *b["spices_g"], b["total_g"]])
    t = totals(event["batches"])
    w.writerow(["UKUPNO", "", "", t["meat_g"], *[""]*5, *t["spices_g"], t["total_g"]])
    return buf.getvalue().encode("utf-8-sig")


def pdf_report(event):
    # Standard PDF font: transliterate characters outside ASCII.
    def safe(s):
        s = str(s).replace("đ", "dj").replace("Đ", "Dj")
        s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).encode("ascii", "replace").decode()
        s = "".join(c if 32 <= ord(c) <= 126 else " " for c in s)
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    def line(s, x, y, size=10):
        return f"BT /F1 {size} Tf 1 0 0 1 {x} {y} Tm ({safe(s)}) Tj ET\n"
    rows = []
    for i,b in enumerate(event["batches"],1):
        rows.append(f'{i:>3} {b["recipe"]["name"][:24]:24} {b["meat_g"]:>9.1f} ' +
                    " ".join(f"{n:>8.1f}" for n in b["spices_g"]) + f' {b["total_g"]:>10.1f}')
    t = totals(event["batches"])
    rows.append("TOTAL" + " "*23 + f'{t["meat_g"]:>9.1f} ' +
                " ".join(f"{n:>8.1f}" for n in t["spices_g"]) + f' {t["total_g"]:>10.1f}')
    pages = [rows[i:i+35] for i in range(0,len(rows),35)]
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>"]
    kids = []
    for j, page in enumerate(pages):
        p = len(objs)+1
        kids.append(f"{p} 0 R")
        stream = line("PIGGY / VAGARSKI LIST",36,550,18)
        stream += line(event["name"][:100],36,525,12)
        stream += line("Sve kolicine u gramima",36,505)
        stream += line("  # Recept                        Meso      Sol    Papar    Ljuta   Slatka      Luk     Smjesa",36,480)
        for i, row in enumerate(page):
            stream += line(row,36,462-i*12)
        stream += line(f"Stranica {j+1}/{len(pages)}",36,22)
        b = stream.encode("ascii")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Resources << /Font << /F1 3 0 R >> >> /Contents {p+1} 0 R >>".encode())
        objs.append(f"<< /Length {len(b)} >>\nstream\n".encode()+b+b"endstream")
    objs[1] = f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(kids)}] >>".encode()
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i,obj in enumerate(objs,1):
        offsets.append(len(out))
        out.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
    xref = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(out)
