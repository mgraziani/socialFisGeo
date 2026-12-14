#!/usr/bin/env python3
"""Programma i post del Dipartimento su Facebook e Instagram via Graph API.

Ogni post è una cartella in posts/ con un post.json e le sue immagini:

    {
      "titolo": "Convegno 14 ottobre",
      "quando": "2026-10-14 10:00",            # ora italiana
      "facebook":  {"testo": "...", "immagini": ["locandina.jpg"]},
      "instagram": {"tipo": "post", "testo": "...", "immagini": ["locandina_4x5.jpg"]}
    }

"tipo" di Instagram: "post" (1 immagine o carosello fino a 10) oppure "storia".
Si può omettere "facebook" o "instagram" per pubblicare su un solo canale.

Comandi:
    social.py anteprima <cartella>   controlla il post senza toccare nulla
    social.py programma <cartella>   programma il post (solo dopo l'approvazione)
    social.py annulla <cartella>     annulla un post programmato
    social.py stato                  elenca i post e il loro stato
    social.py esegui                 pubblica gli Instagram in scadenza (lo lancia launchd)
"""
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import warnings
from zoneinfo import ZoneInfo

warnings.filterwarnings("ignore", message=".*OpenSSL.*")
import requests  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent
POSTS = ROOT / "posts"
GRAPH = "https://graph.facebook.com/v25.0"
TZ = ZoneInfo("Europe/Rome")
FB_MAX_ANTICIPO = dt.timedelta(days=29)    # oltre, anche Facebook passa dalla coda locale
FB_MIN_ANTICIPO = dt.timedelta(minutes=15)
RITARDO_MASSIMO = dt.timedelta(hours=6)    # oltre, un post in coda non viene più pubblicato
IG_MAX_TESTO, IG_MAX_HASHTAG, IG_MAX_IMMAGINI = 2200, 30, 10


# ---------------------------------------------------------------- utilità

def env():
    out = {}
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    for k in ("META_PAGE_TOKEN", "META_PAGE_ID", "META_IG_USER_ID"):
        out.setdefault(k, os.environ.get(k, ""))  # nel cloud: variabili d'ambiente
    return out


ENV = env()
TOKEN = ENV["META_PAGE_TOKEN"]
PAGE_ID = ENV["META_PAGE_ID"]
IG_ID = ENV["META_IG_USER_ID"]


class ErroreMeta(Exception):
    pass


def api(method, path, **kw):
    kw.setdefault("data" if method == "POST" else "params", {})["access_token"] = TOKEN
    r = requests.request(method, f"{GRAPH}/{path}", timeout=120, **kw)
    body = r.json()
    if "error" in body:
        e = body["error"]
        raise ErroreMeta(e.get("error_user_msg") or e.get("message"))
    return body


def notifica(testo):
    if sys.platform != "darwin":
        print("NOTIFICA:", testo)
        return
    subprocess.run(["osascript", "-e",
                    f'display notification {json.dumps(testo)} with title "Social FisGeo"'],
                   check=False)


def log(cartella, testo):
    riga = f"{dt.datetime.now(TZ):%Y-%m-%d %H:%M} {testo}"
    with open(cartella / "log.txt", "a") as f:
        f.write(riga + "\n")
    print(riga)


def carica(cartella):
    cartella = pathlib.Path(cartella)
    if not cartella.is_absolute() and not cartella.exists():
        cartella = POSTS / cartella
    post = json.loads((cartella / "post.json").read_text())
    stato_file = cartella / "stato.json"
    stato = json.loads(stato_file.read_text()) if stato_file.exists() else {}
    return cartella, post, stato


def salva_stato(cartella, stato):
    (cartella / "stato.json").write_text(json.dumps(stato, indent=2, ensure_ascii=False))


def quando(post):
    return dt.datetime.strptime(post["quando"], "%Y-%m-%d %H:%M").replace(tzinfo=TZ)


# ---------------------------------------------------------------- controlli

def controlla(cartella, post):
    """Restituisce (errori, avvisi)."""
    errori, avvisi = [], []
    try:
        t = quando(post)
        if t < dt.datetime.now(TZ) + dt.timedelta(minutes=5):
            errori.append(f"L'orario {post['quando']} è già passato o troppo vicino")
    except (KeyError, ValueError):
        errori.append('Manca "quando" nel formato "AAAA-MM-GG HH:MM"')
    if not post.get("facebook") and not post.get("instagram"):
        errori.append("Nessun canale: serve almeno facebook o instagram")

    for canale in ("facebook", "instagram"):
        c = post.get(canale)
        if not c:
            continue
        for nome in c.get("immagini", []):
            if not (cartella / nome).exists():
                errori.append(f"{canale}: immagine mancante {nome}")

    fb = post.get("facebook")
    if fb and not (fb.get("testo") or fb.get("immagini")):
        errori.append("facebook: serve un testo o almeno un'immagine")

    ig = post.get("instagram")
    if ig:
        tipo = ig.get("tipo", "post")
        imgs = ig.get("immagini", [])
        if not imgs:
            errori.append("instagram: serve almeno un'immagine")
        if tipo == "storia" and len(imgs) != 1:
            errori.append("instagram: una storia vuole esattamente 1 immagine")
        if len(imgs) > IG_MAX_IMMAGINI:
            errori.append(f"instagram: massimo {IG_MAX_IMMAGINI} immagini")
        testo = ig.get("testo", "")
        if len(testo) > IG_MAX_TESTO:
            errori.append(f"instagram: testo troppo lungo ({len(testo)}/{IG_MAX_TESTO})")
        if testo.count("#") > IG_MAX_HASHTAG:
            errori.append(f"instagram: troppi hashtag ({testo.count('#')}/{IG_MAX_HASHTAG})")
        for nome in imgs:
            p = cartella / nome
            if not p.exists():
                continue
            w, h = Image.open(p).size
            r = w / h
            if tipo == "storia" and abs(r - 9 / 16) > 0.02:
                avvisi.append(f"instagram: {nome} non è 9:16 ({w}×{h}), verrà ritagliata")
            if tipo == "post" and not (0.8 - 0.01 <= r <= 1.91):
                avvisi.append(f"instagram: {nome} ({w}×{h}) è fuori dai formati 4:5–1.91:1")
            if w < 1080:
                avvisi.append(f"instagram: {nome} è piccola ({w}px di larghezza), potrebbe sgranare")
    return errori, avvisi


def anteprima(cartella):
    cartella, post, stato = carica(cartella)
    errori, avvisi = controlla(cartella, post)
    print(f"── {post.get('titolo', cartella.name)}")
    print(f"   Quando: {post.get('quando')} (ora italiana)")
    for canale in ("facebook", "instagram"):
        c = post.get(canale)
        if not c:
            print(f"   {canale.capitalize()}: —")
            continue
        tipo = f" [{c.get('tipo', 'post')}]" if canale == "instagram" else ""
        print(f"   {canale.capitalize()}{tipo}: {len(c.get('testo', ''))} caratteri, "
              f"immagini: {', '.join(c.get('immagini', [])) or 'nessuna'}")
    if stato:
        print(f"   Stato: {stato}")
    for e in errori:
        print(f"   ❌ {e}")
    for a in avvisi:
        print(f"   ⚠️  {a}")
    if not errori:
        print("   ✅ Pronto per essere programmato")
    return not errori


# ---------------------------------------------------------------- Facebook

def fb_carica_foto(percorso, temporanea):
    with open(percorso, "rb") as f:
        return api("POST", f"{PAGE_ID}/photos",
                   data={"published": "false", "temporary": str(temporanea).lower()},
                   files={"source": f})["id"]


def fb_programma(cartella, post, t, adesso=False):
    fb = post["facebook"]
    data = {"message": fb.get("testo", "")}
    for i, nome in enumerate(fb.get("immagini", [])):
        foto = fb_carica_foto(cartella / nome, temporanea=not adesso)
        data[f"attached_media[{i}]"] = json.dumps({"media_fbid": foto})
    if not adesso:
        data["published"] = "false"
        data["scheduled_publish_time"] = str(int(t.timestamp()))
    return api("POST", f"{PAGE_ID}/feed", data=data)["id"]


# ---------------------------------------------------------------- Instagram

def url_pubblico(percorso):
    """Instagram vuole un URL pubblico JPEG: carichiamo la foto su Facebook
    come non pubblicata e usiamo l'indirizzo del CDN di Meta."""
    with Image.open(percorso) as im:
        tmp = pathlib.Path(tempfile.mkdtemp()) / "ig.jpg"
        im.convert("RGB").save(tmp, "JPEG", quality=95)
    foto = fb_carica_foto(tmp, temporanea=True)
    src = api("GET", foto, params={"fields": "images"})["images"][0]["source"]
    return foto, src


def ig_attendi(container):
    for _ in range(60):
        s = api("GET", container, params={"fields": "status_code"})["status_code"]
        if s == "FINISHED":
            return
        if s in ("ERROR", "EXPIRED"):
            raise ErroreMeta(f"Instagram ha rifiutato il contenuto ({s})")
        time.sleep(5)
    raise ErroreMeta("Instagram non ha finito di elaborare il contenuto in 5 minuti")


def ig_prepara(cartella, ig):
    """Crea il contenitore Instagram senza pubblicarlo. Restituisce (id, foto_fb_temporanee)."""
    tipo, imgs, testo = ig.get("tipo", "post"), ig["immagini"], ig.get("testo", "")
    foto_tmp, urls = [], []
    for nome in imgs:
        fid, url = url_pubblico(cartella / nome)
        foto_tmp.append(fid)
        urls.append(url)
    if tipo == "storia":
        c = api("POST", f"{IG_ID}/media", data={"image_url": urls[0], "media_type": "STORIES"})["id"]
    elif len(urls) == 1:
        c = api("POST", f"{IG_ID}/media", data={"image_url": urls[0], "caption": testo})["id"]
    else:
        figli = []
        for u in urls:
            f = api("POST", f"{IG_ID}/media", data={"image_url": u, "is_carousel_item": "true"})["id"]
            ig_attendi(f)
            figli.append(f)
        c = api("POST", f"{IG_ID}/media",
                data={"media_type": "CAROUSEL", "children": ",".join(figli), "caption": testo})["id"]
    ig_attendi(c)
    return c, foto_tmp


def ig_pubblica(cartella, ig):
    container, foto_tmp = ig_prepara(cartella, ig)
    media = api("POST", f"{IG_ID}/media_publish", data={"creation_id": container})["id"]
    for fid in foto_tmp:
        try:
            api("DELETE", fid)
        except ErroreMeta:
            pass
    try:
        link = api("GET", media, params={"fields": "permalink"}).get("permalink")
    except ErroreMeta:
        link = None
    return media, link


# ---------------------------------------------------------------- comandi

def programma(cartella):
    cartella, post, stato = carica(cartella)
    if not anteprima(cartella):
        sys.exit("Correggi gli errori prima di programmare.")
    t = quando(post)
    anticipo = t - dt.datetime.now(TZ)

    if post.get("facebook") and stato.get("facebook") in (None, "errore"):
        if FB_MIN_ANTICIPO <= anticipo <= FB_MAX_ANTICIPO:
            stato["facebook_id"] = fb_programma(cartella, post, t)
            stato["facebook"] = "programmato su Meta"
            log(cartella, f"Facebook programmato per {post['quando']} (id {stato['facebook_id']})")
        else:
            stato["facebook"] = "in coda"
            log(cartella, f"Facebook in coda locale per {post['quando']}")
    if post.get("instagram") and stato.get("instagram") in (None, "errore"):
        stato["instagram"] = "in coda"
        log(cartella, f"Instagram in coda locale per {post['quando']} (serve il Mac acceso)")
    salva_stato(cartella, stato)


def annulla(cartella):
    cartella, post, stato = carica(cartella)
    if stato.get("facebook") == "programmato su Meta":
        api("DELETE", stato["facebook_id"])
        log(cartella, "Facebook: post programmato eliminato da Meta")
    for canale in ("facebook", "instagram"):
        if stato.get(canale) in ("programmato su Meta", "in coda"):
            stato[canale] = "annullato"
    salva_stato(cartella, stato)
    log(cartella, "Post annullato")


def esegui():
    adesso = dt.datetime.now(TZ)
    for f in sorted(POSTS.glob("*/post.json")):
        cartella, post, stato = carica(f.parent)
        try:
            t = quando(post)
        except (KeyError, ValueError):
            continue
        if t > adesso:
            continue
        for canale in ("facebook", "instagram"):
            if stato.get(canale) != "in coda":
                continue
            if adesso - t > RITARDO_MASSIMO:
                stato[canale] = "saltato (Mac spento all'orario previsto)"
                log(cartella, f"{canale}: saltato, orario superato di oltre 6 ore")
                notifica(f"{post.get('titolo', cartella.name)}: {canale} NON pubblicato (in ritardo)")
                continue
            try:
                if canale == "facebook":
                    stato["facebook_id"] = fb_programma(cartella, post, t, adesso=True)
                    stato["facebook"] = "pubblicato"
                else:
                    stato["instagram_id"], stato["instagram_link"] = ig_pubblica(cartella, post["instagram"])
                    stato["instagram"] = "pubblicato"
                log(cartella, f"{canale}: pubblicato")
                notifica(f"{post.get('titolo', cartella.name)}: pubblicato su {canale}")
            except (ErroreMeta, requests.RequestException) as e:
                stato[canale] = "errore"
                stato[f"{canale}_errore"] = str(e)
                log(cartella, f"{canale}: ERRORE {e}")
                notifica(f"{post.get('titolo', cartella.name)}: errore su {canale}")
            salva_stato(cartella, stato)


def mostra_stato():
    for f in sorted(POSTS.glob("*/post.json")):
        cartella, post, stato = carica(f.parent)
        print(f"{post.get('quando', '?'):16}  {cartella.name:40}  "
              f"FB: {stato.get('facebook', '—' if not post.get('facebook') else 'bozza')}  "
              f"IG: {stato.get('instagram', '—' if not post.get('instagram') else 'bozza')}")
    prog = api("GET", f"{PAGE_ID}/scheduled_posts",
               params={"fields": "message,scheduled_publish_time"}).get("data", [])
    print(f"\nPost programmati sulla Pagina Facebook (anche da altri): {len(prog)}")
    for p in prog:
        t = dt.datetime.fromtimestamp(int(p["scheduled_publish_time"]), TZ)
        print(f"  {t:%Y-%m-%d %H:%M}  {(p.get('message') or '')[:70].replace(chr(10), ' ')}")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "anteprima" and args:
        sys.exit(0 if anteprima(args[0]) else 1)
    elif cmd == "programma" and args:
        programma(args[0])
    elif cmd == "annulla" and args:
        annulla(args[0])
    elif cmd == "stato":
        mostra_stato()
    elif cmd == "esegui":
        esegui()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main()
    except ErroreMeta as e:
        sys.exit(f"Errore Meta: {e}")
