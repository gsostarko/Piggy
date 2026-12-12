"""Portable PDF and CSV reports; no native PDF dependencies."""
import csv
import io
import re
import unicodedata
from datetime import datetime
from core import SPICES, totals


def report_filename(name, timestamp=None, extension="pdf"):
    """Preserve the event name, excluding characters invalid in document names."""
    if extension not in ("pdf", "csv"):
        raise ValueError("Nepodržan format izvještaja.")
    name = unicodedata.normalize("NFC", str(name))
    name = "".join(c if not unicodedata.category(c).startswith("C") else " " for c in name)
    name = re.sub(r'[<>:"/\\|?*]+', "-", name)
    name = " ".join(name.split()).strip(" .-") or "Kolinje"
    # Bound UTF-8 bytes for Android document providers, leaving room for suffix.
    name = name.encode("utf-8")[:180].decode("utf-8", "ignore").rstrip(" .-") or "Kolinje"
    stamp = (timestamp if timestamp is not None else datetime.now()).strftime("%Y%m%d-%H%M")
    return f"{name}-{stamp}.{extension}"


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
    return history_pdf([event], single=True)


def history_pdf(events, single=False):
    """A4 landscape, original-style rates and actual saved amounts; paginated."""
    chars = "ČčĆćĐđŠšŽž"
    glyphs = "Ccaron ccaron Cacute cacute Dcroat dcroat Scaron scaron Zcaron zcaron"
    mapping = {c: 128+i for i,c in enumerate(chars)}
    def safe(value):
        raw = bytearray()
        for c in str(value):
            if c in mapping:
                raw.append(mapping[c])
            elif 32 <= ord(c) <= 126:
                raw.append(ord(c))
            elif c in "\\n\\r":
                raw.append(32)
            else:
                raw.append(63)
        return "<"+raw.hex()+">"
    def text(s,x,y,size=10,bold=False):
        return f"BT /{'F2' if bold else 'F1'} {size} Tf 1 0 0 1 {x:.1f} {y:.1f} Tm {safe(s)} Tj ET\n"
    def rect(x,y,w,h,fill=None):
        p = f"{x} {y} {w} {h} re "
        return (f"{fill} rg "+p+"f\n0.86 0.81 0.81 RG "+p+"S\n") if fill else "0.86 0.81 0.81 RG "+p+"S\n"
    def n(v):
        return f"{v:.1f}".replace(".",",")
    cols = [30,110,52,52,52,52,52,68,64,64,64,64,64]
    heads = ["#","Recept","Sol %","Papar %","Ljuta %","Slatka %","Luk %","Meso g","Sol g","Papar g","Ljuta g","Slatka g","Luk g"]
    def table_row(values,y,header=False):
        x=24
        out=""
        for v,w in zip(values,cols):
            out+=rect(x,y,w,22,"0.95 0.90 0.91" if header else None)
            out+="0.16 0.12 0.13 rg\n"+text(v,x+4,y+7,9,header)
            x+=w
        return out
    pages=[]
    all_batches=[]
    for event in events:
        batches=event["batches"]
        all_batches.extend(batches)
        for start in range(0,max(1,len(batches)),16):
            chunk=batches[start:start+16]
            stream="0.46 0.14 0.23 rg\n"+text("KOLINJE  /  VAGARSKI LIST",24,550,19,True)
            stream+="0.16 0.12 0.13 rg\n"+text(event["name"][:100],24,525,13,True)
            stream+=text("ID: "+event["id"]+"    |    "+str(event.get("created",""))[:10],24,506,9)
            stream+=table_row(heads,472,True)
            y=450
            for i,b in enumerate(chunk,start+1):
                stream+=table_row([i,b["recipe"]["name"][:20],*[n(v) for v in b["recipe"]["rates"]],n(b["meat_g"]),*[n(v) for v in b["spices_g"]]],y)
                y-=22
            if start+16>=len(batches):
                t=totals(batches)
                stream+=table_row(["","UKUPNO",*[""]*5,n(t["meat_g"]),*[n(v) for v in t["spices_g"]]],y,True)
                stream+=text("SVEUKUPNO SMJESA (g): "+n(t["total_g"]),24,y-25,12,True)
            pages.append(stream)
    if not single or not pages:
        t=totals(all_batches)
        stream="0.46 0.14 0.23 rg\n"+text("KOLINJE  /  UKUPNA EVIDENCIJA",24,550,20,True)
        stream+="0.16 0.12 0.13 rg\n"+text(f"Broj kolinja: {len(events)}    |    Broj vaganja: {len(all_batches)}",24,515,12)
        for i,(name,value) in enumerate(zip(["Meso",*SPICES,"Ukupna smjesa"],[t["meat_g"],*t["spices_g"],t["total_g"]])):
            y=470-i*42
            stream+=rect(24,y,390,34,"0.95 0.90 0.91" if i==6 else None)
            stream+="0.16 0.12 0.13 rg\n"+text(name,36,y+12,12,i==6)+text(n(value)+" g",280,y+12,12,True)
        pages.insert(0,stream)
    encoding=f"/Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding /Differences [128 /"+glyphs.replace(" "," /")+"] >>"
    objs=[b"<< /Type /Catalog /Pages 2 0 R >>",b""]
    for font in ("Helvetica","Helvetica-Bold"):
        objs.append(f"<< /Type /Font /Subtype /Type1 /BaseFont /{font} {encoding} >>".encode())
    kids=[]
    for j,stream in enumerate(pages,1):
        p=len(objs)+1
        kids.append(f"{p} 0 R")
        stream+="0.4 0.4 0.4 rg\n"+text(f"Stranica {j}/{len(pages)}",24,22,9)
        data=stream.encode("ascii")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {p+1} 0 R >>".encode())
        objs.append(f"<< /Length {len(data)} >>\nstream\n".encode()+data+b"endstream")
    objs[1]=f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(kids)}] >>".encode()
    out=bytearray(b"%PDF-1.4\n")
    offsets=[0]
    for i,obj in enumerate(objs,1):
        offsets.append(len(out))
        out.extend(f"{i} 0 obj\n".encode()+obj+b"\nendobj\n")
    xref=len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(out)
