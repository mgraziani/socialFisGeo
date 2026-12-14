#!/usr/bin/env python3
"""Converte il token utente temporaneo in un token di Pagina che non scade.

Legge META_APP_SECRET e META_SHORT_USER_TOKEN da .env, scrive in .env
META_PAGE_ID, META_PAGE_TOKEN e META_IG_USER_ID. Non stampa mai i token.
"""
import json
import pathlib
import sys
import urllib.parse
import urllib.request

GRAPH = "https://graph.facebook.com/v25.0"
PAGE_NAME = "Dipartimento di Fisica e Geologia"
ENV = pathlib.Path(__file__).with_name(".env")


def read_env():
    env = {}
    for line in ENV.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def write_env(updates):
    lines = []
    for line in ENV.read_text().splitlines():
        key = line.split("=", 1)[0].strip()
        if "=" in line and key in updates:
            line = f"{key}={updates[key]}"
        lines.append(line)
    ENV.write_text("\n".join(lines) + "\n")
    ENV.chmod(0o600)


def get(path, **params):
    url = f"{GRAPH}/{path}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        err = json.load(e).get("error", {})
        sys.exit(f"Errore Meta ({path}): {err.get('message')}")


def main():
    env = read_env()
    for k in ("META_APP_ID", "META_APP_SECRET", "META_SHORT_USER_TOKEN"):
        if not env.get(k):
            sys.exit(f"Manca {k} nel file .env")

    long_user = get(
        "oauth/access_token",
        grant_type="fb_exchange_token",
        client_id=env["META_APP_ID"],
        client_secret=env["META_APP_SECRET"],
        fb_exchange_token=env["META_SHORT_USER_TOKEN"],
    )["access_token"]

    pages = get("me/accounts", access_token=long_user,
                fields="id,name,access_token,instagram_business_account{id,username}")["data"]
    page = next((p for p in pages if p["name"] == PAGE_NAME), None)
    if not page:
        sys.exit(f"Pagina '{PAGE_NAME}' non trovata. Pagine visibili: {[p['name'] for p in pages]}")

    ig = page.get("instagram_business_account") or {}
    write_env({
        "META_PAGE_ID": page["id"],
        "META_PAGE_TOKEN": page["access_token"],
        "META_IG_USER_ID": ig.get("id", ""),
        "META_SHORT_USER_TOKEN": "",  # non serve più
    })

    info = get("debug_token", input_token=page["access_token"],
               access_token=f"{env['META_APP_ID']}|{env['META_APP_SECRET']}")["data"]
    expires = info.get("expires_at", 0)
    print(f"Pagina: {page['name']} ({page['id']})")
    print(f"Instagram: @{ig.get('username', '— non collegato')}")
    print(f"Scadenza token di Pagina: {'mai' if not expires else expires}")
    print(f"Permessi: {', '.join(info.get('scopes', []))}")


if __name__ == "__main__":
    main()
