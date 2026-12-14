#!/usr/bin/env python3
"""Card grafiche per i post quando non c'è una locandina.

    from grafica import card
    card("out.jpg", etichetta="OPPORTUNITÀ", titolo=["Riga 1", "Riga 2"],
         sottotitolo="...", righe=[("Scadenza", "1 dicembre 2026")], accento=(255, 190, 110))

Formato 1080×1350 (4:5), adatto sia a Facebook sia a Instagram.
"""
from PIL import Image, ImageDraw, ImageFilter, ImageFont

F = "/System/Library/Fonts/Supplemental/"
W, H = 1080, 1350
BLU = (16, 24, 64)
BIANCO = (245, 246, 250)
GRIGIO = (190, 196, 220)


def font(nome, size):
    try:
        return ImageFont.truetype(F + nome, size)
    except OSError:  # Linux/cloud: font di ripiego
        bold = "Bold" in nome or "Black" in nome
        return ImageFont.truetype(
            "/usr/share/fonts/truetype/liberation/LiberationSans-%s.ttf" % ("Bold" if bold else "Regular"), size)


def _a_capo(d, testo, f, larghezza):
    parole, righe, riga = testo.split(), [], ""
    for p in parole:
        prova = f"{riga} {p}".strip()
        if d.textlength(prova, font=f) <= larghezza:
            riga = prova
        else:
            righe.append(riga)
            riga = p
    return righe + [riga] if riga else righe


def card(percorso, etichetta, titolo, sottotitolo="", righe=(), accento=(255, 190, 110),
         piede="Dipartimento di Fisica e Geologia · Università degli Studi di Perugia"):
    im = Image.new("RGB", (W, H), BLU)
    # alone di colore in alto a destra
    alone = Image.new("RGB", (W, H), (0, 0, 0))
    ImageDraw.Draw(alone).ellipse((520, -380, 1500, 600), fill=accento)
    alone = alone.filter(ImageFilter.GaussianBlur(160))
    im = Image.blend(im, alone, 0.35)
    d = ImageDraw.Draw(im)
    m = 90

    y = 150
    f_et = font("Arial Bold.ttf", 38)
    tw = d.textlength(etichetta, font=f_et)
    d.rounded_rectangle((m, y, m + tw + 56, y + 70), radius=35, fill=accento)
    d.text((m + 28, y + 14), etichetta, font=f_et, fill=BLU)
    y += 130

    f_tit = font("Arial Black.ttf", 76)
    for riga in titolo:
        d.text((m, y), riga, font=f_tit, fill=BIANCO)
        y += 92
    y += 20
    if sottotitolo:
        f_sub = font("Arial.ttf", 42)
        for riga in _a_capo(d, sottotitolo, f_sub, W - 2 * m):
            d.text((m, y), riga, font=f_sub, fill=GRIGIO)
            y += 54
    y += 50
    d.line((m, y, m + 140, y), fill=accento, width=8)
    y += 50

    f_k, f_v = font("Arial Bold.ttf", 34), font("Arial Bold.ttf", 46)
    for chiave, valore in righe:
        d.text((m, y), chiave.upper(), font=f_k, fill=accento)
        y += 46
        for riga in _a_capo(d, valore, f_v, W - 2 * m):
            d.text((m, y), riga, font=f_v, fill=BIANCO)
            y += 58
        y += 30

    f_p = font("Arial.ttf", 30)
    d.text((m, H - 110), piede, font=f_p, fill=GRIGIO)
    im.save(percorso, quality=95)
