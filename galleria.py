#!/usr/bin/env python3
"""Crea posts/bozze.html: anteprima visiva delle bozze (cartelle senza stato.json).

Uso: python3 galleria.py [--tutti]   (--tutti include anche i post già programmati)
     python3 galleria.py --allegati   (JSON con le miniature delle bozze, per la mail)
"""
import base64, html, io, json, sys
from pathlib import Path
from PIL import Image

POSTS = Path(__file__).resolve().parent / "posts"


def img_data(percorso, larghezza=540):
    im = Image.open(percorso).convert("RGB")
    im.thumbnail((larghezza, larghezza * 2))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def blocco(cartella, rete, dati):
    if not dati:
        return f'<div class="col vuota"><h3>{rete}</h3><p>—</p></div>'
    tipo = dati.get("tipo", "post")
    immagini = "".join(
        f'<img src="{img_data(cartella / n)}" alt="{html.escape(n)}"><div class="nome">{html.escape(n)}</div>'
        if (cartella / n).exists() else f'<p class="errore">Immagine mancante: {html.escape(n)}</p>'
        for n in dati.get("immagini", []))
    return (f'<div class="col"><h3>{rete}{" – " + tipo if rete == "Instagram" else ""}</h3>'
            f'{immagini}<pre>{html.escape(dati.get("testo", ""))}</pre></div>')


def allegati(larghezza=480):
    """Stampa in JSON le miniature delle bozze, pronte come allegati per Gmail."""
    out = []
    for cartella in sorted(p for p in POSTS.iterdir() if p.is_dir() and not p.name.startswith("_")):
        if not (cartella / "post.json").exists() or (cartella / "stato.json").exists():
            continue
        p = json.loads((cartella / "post.json").read_text())
        nomi = []
        for rete in ("facebook", "instagram"):
            for n in (p.get(rete) or {}).get("immagini", []):
                if n not in nomi and (cartella / n).exists():
                    nomi.append(n)
        for n in nomi:
            dati = img_data(cartella / n, larghezza).split(",", 1)[1]
            out.append({"filename": f"{cartella.name}__{Path(n).stem}.jpg",
                        "mimeType": "image/jpeg", "content": dati})
    print(json.dumps(out))


def main():
    if "--allegati" in sys.argv:
        return allegati()
    tutti = "--tutti" in sys.argv
    sezioni = []
    for cartella in sorted(p for p in POSTS.iterdir() if p.is_dir() and not p.name.startswith("_")):
        if not (cartella / "post.json").exists():
            continue
        stato = cartella / "stato.json"
        if stato.exists() and not tutti:
            continue
        p = json.loads((cartella / "post.json").read_text())
        etichetta = "bozza" if not stato.exists() else "programmato"
        sezioni.append(
            f'<section><h2>{html.escape(p.get("titolo", cartella.name))}</h2>'
            f'<p class="meta"><b>{cartella.name}</b> · proposto per {html.escape(p.get("quando", "?"))} · {etichetta}</p>'
            f'<div class="righe">{blocco(cartella, "Facebook", p.get("facebook"))}'
            f'{blocco(cartella, "Instagram", p.get("instagram"))}</div></section>')
    pagina = f"""<!DOCTYPE html><html lang="it"><head><meta charset="utf-8">
<title>Bozze social FisGeo</title><style>
body{{font-family:-apple-system,Helvetica,sans-serif;max-width:1200px;margin:2em auto;padding:0 1em;color:#222;background:#f6f6f4}}
section{{background:#fff;border-radius:10px;padding:1em 1.5em;margin-bottom:2em;box-shadow:0 1px 3px #0002}}
.meta{{color:#666}} .righe{{display:flex;gap:2em;flex-wrap:wrap}} .col{{flex:1;min-width:320px}}
img{{max-width:100%;border:1px solid #ddd;border-radius:6px}} .nome{{font-size:.8em;color:#888;margin-bottom:.8em}}
pre{{white-space:pre-wrap;font-family:inherit;background:#fafafa;padding:.8em;border-radius:6px;border:1px solid #eee}}
.errore{{color:#b00}} .vuota{{color:#999}}
</style></head><body><h1>Bozze social FisGeo</h1>
{"".join(sezioni) or "<p>Nessuna bozza.</p>"}
<p class="meta">Per approvare, scrivi a Claude: 'approvo &lt;nome cartella&gt;' oppure chiedi modifiche.</p>
</body></html>"""
    uscita = POSTS / "bozze.html"
    uscita.write_text(pagina)
    print(uscita)


if __name__ == "__main__":
    main()
