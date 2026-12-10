#!/usr/bin/env python3
"""
Bot vigilante de la venta de entradas de Rawayana en Caracas.

Cada ejecución revisa todas las fuentes de config.py, compara con lo que vio la vez
anterior (state.json) y avisa por Telegram si aparece algo nuevo.

Uso:
  python monitor.py              # una revisión (lo que hace GitHub Actions cada 10 min)
  python monitor.py --loop 300   # revisar cada 300 s sin parar (para correrlo en tu PC)
  python monitor.py --prueba     # manda un mensaje de prueba a Telegram
  python monitor.py --seco       # no manda nada, solo imprime (para probar)

Variables de entorno: TELEGRAM_TOKEN y TELEGRAM_CHAT_ID (puede ser varios separados por coma).
"""
import argparse
import hashlib
import html
import json
import os
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import feedparser
import requests

import config as C

STATE_FILE = Path(__file__).with_name("state.json")
VE = timezone(timedelta(hours=-4))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")

RE_ARTISTA = re.compile(C.ARTISTA, re.I)
RE_LUGAR = re.compile(C.LUGAR, re.I)
RE_VENTA = re.compile(C.VENTA, re.I)
RE_PRODUCTORAS = re.compile(C.OTRAS_PRODUCTORAS, re.I)
RE_ENLACE = re.compile(C.ENLACE_INTERESANTE, re.I)
RE_VENTA_ABIERTA = re.compile(C.VENTA_ABIERTA, re.I)
RE_DUDOSA = re.compile(C.PRENSA_DUDOSA, re.I)

SECO = False
session = requests.Session()
session.headers.update({"User-Agent": UA, "Accept-Language": "es-VE,es;q=0.9,en;q=0.5"})


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def ahora():
    return datetime.now(timezone.utc)


def esc(s):
    return html.escape(str(s or ""), quote=False)


def es_oficial(url):
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in C.DOMINIOS_OFICIALES)


class FuenteError(Exception):
    pass


def get(url, **kw):
    try:
        r = session.get(url, timeout=C.TIMEOUT, allow_redirects=True, **kw)
    except requests.RequestException as e:
        raise FuenteError(f"sin conexión ({type(e).__name__})")
    if r.status_code in (403, 503) and ("cf-ray" in r.headers or "Just a moment" in r.text[:3000]):
        raise FuenteError("bloqueado por Cloudflare")
    return r


def get_ok(url, **kw):
    r = get(url, **kw)
    if r.status_code != 200:
        raise FuenteError(f"HTTP {r.status_code}")
    return r


class Hallazgo:
    """Algo que coincide. clave = identificador único para no repetir avisos."""

    def __init__(self, nivel, fuente, titulo, url=None, clave=None, estado=None, detalle=None,
                 confiable=False):
        self.nivel = nivel          # "fuerte" | "media" | "prensa"
        self.fuente = fuente
        self.titulo = titulo
        self.url = url
        self.clave = clave or hashlib.sha1(f"{fuente}|{titulo}|{url}".encode()).hexdigest()[:16]
        self.estado = estado        # p. ej. "a la venta", "venta bloqueada", "agotado"
        self.detalle = detalle
        if self.nivel == "fuerte" and url and not confiable and not es_oficial(url):
            self.nivel = "media"    # filtro anti-estafa: enlace fuera de dominios oficiales


# ---------------------------------------------------------------------------
# Fuentes
# ---------------------------------------------------------------------------
def f_ticketplate(st):
    out, url = [], C.TICKETPLATE_API
    for _ in range(6):  # hasta 600 eventos
        j = get_ok(url).json()
        for ev in j.get("results", []):
            artistas = " ".join(a.get("name", "") for a in ev.get("artists") or [])
            texto = f"{ev.get('name')} {artistas} {ev.get('slug')}"
            if RE_ARTISTA.search(texto):
                dom = ev.get("web_domain") or "www.ticketplate.com"
                link = f"https://{dom}/{ev.get('slug')}"
                estado = ("agotado" if ev.get("sold_out") else
                          "venta aún cerrada" if ev.get("sales_blocked") else "a la venta")
                # El enlace sale de la propia API de Ticketplate, aunque use un dominio de marca
                # blanca de la productora (ej. tickets.cusica.com, tickets.alivevzl.com)
                out.append(Hallazgo("fuerte", "Ticketplate", ev.get("name"), link, confiable=True,
                                    clave=f"ticketplate:{ev.get('pk')}", estado=estado,
                                    detalle=f"{ev.get('city_name') or ''} · {ev.get('datetime') or ''}"))
        url = j.get("next")
        if not url:
            break
    return out


def f_ticketmundo_api(st):
    out = []
    j = get_ok(C.TICKETMUNDO_API).json()
    for ev in j.get("result") or []:
        texto = f"{ev.get('eventoNombre')} {ev.get('talento')} {ev.get('url')}"
        if RE_ARTISTA.search(texto):
            link = ev.get("url") or ""
            link = link if link.startswith("http") else "https://" + link
            estado = ("agotado" if ev.get("agotado") else
                      "lista de espera" if ev.get("listaEspera") else "publicado")
            out.append(Hallazgo("fuerte", "Ticketmundo", ev.get("eventoNombre"), link,
                                clave=f"ticketmundo:{ev.get('eventoId')}", estado=estado,
                                detalle=f"{ev.get('recintoNombre') or ''} · {ev.get('funcionfecha') or ''}"))
    return out


def f_seated(st):
    out = []
    j = get_ok(C.SEATED_TOUR_API).json()
    for ev in j.get("included") or []:
        a = ev.get("attributes") or {}
        texto = f"{a.get('venue-name')} {a.get('formatted-address')}"
        if RE_LUGAR.search(texto):
            estado = ("agotado" if a.get("is-sold-out") else
                      a.get("promoted-on-sale-date-name") or a.get("on-sale-date-name") or "publicado")
            out.append(Hallazgo("fuerte", "Gira oficial de Rawayana (dondeeselafter.com)",
                                f"{a.get('venue-name')} – {a.get('formatted-address')}",
                                f"https://link.seated.com/{ev.get('id')}",
                                clave=f"seated:{ev.get('id')}", estado=estado,
                                detalle=a.get("starts-at-short")))
    return out


def f_shopify(nombre, base):
    def run(st):
        out = []
        j = get_ok(f"{base}/products.json?limit=250").json()
        for p in j.get("products") or []:
            texto = f"{p.get('title')} {p.get('handle')} {' '.join(p.get('tags') or [])}"
            if RE_ARTISTA.search(texto):
                out.append(Hallazgo("fuerte", nombre, p.get("title"), f"{base}/products/{p.get('handle')}",
                                    clave=f"shopify:{base}:{p.get('id')}", estado="publicado"))
        return out
    return run


def f_pagina(fid, nombre, url, patron, nivel):
    rx = re.compile(patron, re.I)

    def run(st):
        txt = get_ok(url).text
        n = len(rx.findall(txt))
        mem = st.setdefault("conteos", {})
        cand = st.setdefault("conteos_candidatos", {})
        antes = mem.get(fid)
        if antes is None or n <= antes:
            mem[fid] = n                 # primera vez = línea base; o no aumentó
            cand.pop(fid, None)
            return []
        if cand.get(fid) != n:           # subió: esperar a confirmarlo en la siguiente revisión
            cand[fid] = n                # (así se ignoran cambios pasajeros de la página)
            return []
        cand.pop(fid, None)
        mem[fid] = n
        plano = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", txt)))
        mm = rx.search(plano)
        contexto = (f"Texto: «…{plano[max(0, mm.start() - 80):mm.end() + 80].strip()}…»" if mm
                    else "La mención está en el código de la página, no en el texto visible.")
        return [Hallazgo(nivel, nombre, f"Apareció «{patron.split('|')[0]}» en la página "
                                        f"({antes} → {n} menciones). Todavía no es un evento a la venta.", url,
                         clave=f"pagina:{fid}:{n}", detalle=contexto)]
    return run


def f_enlaces(fid, nombre, url):
    def run(st):
        txt = get_ok(url).text
        links = set(re.findall(r'href=["\'](https?://[^"\'#\s]+)', txt, re.I))
        interesantes = sorted(l for l in links if RE_ENLACE.search(l))
        mem = st.setdefault("enlaces", {})
        antes = mem.get(fid)
        mem[fid] = interesantes
        if antes is None:
            return []
        return [Hallazgo("fuerte", nombre, "Nuevo enlace en la web de la banda", l,
                         clave=f"enlace:{fid}:{l}") for l in interesantes if l not in antes]
    return run


def f_wordpress(nombre, base, tipos):
    """Busca "rawayana" en la API pública de WordPress de un sitio (ej. Banesco)."""
    def run(st):
        mem = st.setdefault("wordpress", {})
        out, algun_ok = [], False
        for t in tipos:
            clave_mem = f"{nombre}:{t}"
            try:
                r = get_ok(f"{base}/wp-json/wp/v2/{t}?search=rawayana&per_page=20"
                           "&_fields=id,date,link,title")
                items = r.json()
            except (FuenteError, ValueError):
                continue
            if not isinstance(items, list):
                continue
            algun_ok = True
            ids = {str(i.get("id")) for i in items}
            antes = mem.get(clave_mem)
            mem[clave_mem] = sorted(ids | set(antes or []))
            if antes is None:
                continue                      # primera vez = línea base
            for i in items:
                if str(i.get("id")) in antes:
                    continue
                titulo = html.unescape(re.sub(r"<[^>]+>", "", (i.get("title") or {}).get("rendered", "")))
                out.append(Hallazgo("fuerte", f"{nombre} ({t})", f"Publicó algo sobre Rawayana: {titulo}",
                                    i.get("link"), clave=f"wp:{nombre}:{t}:{i.get('id')}",
                                    detalle=f"Fecha: {i.get('date', '')[:10]}"))
        if not algun_ok:
            raise FuenteError("no responde la API de WordPress")
        return out
    return run


def _locs(xml):
    return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml, re.I)


def f_sitemap(nombre, url):
    def run(st):
        xml = get_ok(url).text
        urls = _locs(xml)
        if "<sitemapindex" in xml[:2000].lower():
            hijos = sorted(urls, key=lambda u: 0 if re.search(r"event|evento|product|page", u, re.I) else 1)
            urls = []
            for h in hijos[:15]:
                try:
                    urls += _locs(get_ok(h).text)
                except FuenteError:
                    pass
        return [Hallazgo("fuerte", f"{nombre} (sitemap)", "Página nueva con «rawayana» en la dirección", u,
                         clave=f"sitemap:{u}") for u in urls if RE_ARTISTA.search(u)]
    return run


def f_probables(st):
    out = []
    mem = st.setdefault("probables", {})
    for url in C.DIRECCIONES_PROBABLES:
        existe = False
        try:
            r = get(url)
            existe = (r.status_code == 200 and RE_ARTISTA.search(r.url or "")
                      and RE_ARTISTA.search(r.text or ""))
        except FuenteError:
            existe = False
        existe = bool(existe)
        if existe and not mem.get(url):
            out.append(Hallazgo("fuerte", "Dirección probable", "Esta página acaba de empezar a existir", url,
                                clave=f"probable:{url}"))
        mem[url] = existe
    return out


def _fecha_item(e):
    t = e.get("published_parsed") or e.get("updated_parsed")
    return datetime(*t[:6], tzinfo=timezone.utc) if t else None


def f_rss(nombre, url, nivel, exige_venta=True):
    def run(st):
        r = get_ok(url)
        feed = feedparser.parse(r.content)
        if feed.bozo and not feed.entries:
            raise FuenteError("feed inválido")
        desde = datetime.fromisoformat(st["inicio"])
        out = []
        for e in feed.entries:
            titulo = re.sub(r"<[^>]+>", " ", e.get("title", ""))
            texto = titulo + " " + re.sub(r"<[^>]+>", " ", e.get("summary", ""))
            fecha = _fecha_item(e)
            if fecha and fecha < desde:
                continue
            if not RE_ARTISTA.search(texto):
                continue
            if exige_venta and not RE_VENTA.search(texto):
                continue
            fuente = nombre
            if nivel == "prensa" and "news.google" in url and e.get("source", {}).get("title"):
                fuente = e["source"]["title"]
            det = None
            m = RE_PRODUCTORAS.search(texto)
            if m:
                det = f"Menciona a la productora: {m.group(0)}"
            norm = re.sub(r"\W+", " ", titulo.lower()).strip()[:90]
            nivel_item = nivel
            if nivel == "prensa" and (not RE_VENTA_ABIERTA.search(texto) or RE_DUDOSA.search(titulo)):
                nivel_item = "resumen"   # noticia sin venta abierta: solo al resumen de las 8 pm
            out.append(Hallazgo(nivel_item, fuente, titulo.strip()[:200], e.get("link"),
                                clave=f"rss:{norm}", detalle=det))
        return out
    return run


def f_telegram_canal(canal, nivel):
    def run(st):
        txt = get_ok(f"https://t.me/s/{canal}").text
        out = []
        for pid, cuerpo in re.findall(
                r'data-post="([^"]+)".*?<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', txt, re.S):
            plano = html.unescape(re.sub(r"<[^>]+>", " ", cuerpo))
            if RE_ARTISTA.search(plano) and RE_VENTA.search(plano):
                out.append(Hallazgo(nivel, f"Telegram @{canal}", plano.strip()[:200],
                                    f"https://t.me/{pid}", clave=f"tg:{pid}"))
        return out
    return run


def construir_fuentes():
    """Lista de (id, nombre, funcion, critica). 'critica' = avisar si falla."""
    F = [
        ("ticketplate_api", "Ticketplate (eventos)", f_ticketplate, True),
        ("ticketmundo_api", "Ticketmundo (eventos)", f_ticketmundo_api, True),
        ("seated", "Gira oficial de la banda", f_seated, True),
        ("probables", "Direcciones probables", f_probables, False),
    ]
    for nombre, base in C.SHOPIFY_TIENDAS.items():
        F.append((f"shopify_{nombre}", f"{nombre} (tienda)", f_shopify(nombre, base), True))
    for fid, (nombre, url, patron, nivel) in C.PAGINAS.items():
        F.append((fid, nombre, f_pagina(fid, nombre, url, patron, nivel), True))
    for nombre, (base, tipos) in C.WORDPRESS_BUSQUEDAS.items():
        F.append((f"wp_{nombre}", f"{nombre} (promociones y prensa)", f_wordpress(nombre, base, tipos), True))
    for fid, (nombre, url) in C.PAGINAS_ENLACES.items():
        F.append((fid, nombre, f_enlaces(fid, nombre, url), False))
    for nombre, url in C.SITEMAPS.items():
        F.append((f"sitemap_{nombre}", f"{nombre} (sitemap)", f_sitemap(nombre, url), False))
    for i, url in enumerate(C.GOOGLE_NEWS):
        F.append((f"gnews_{i}", f"Google News #{i + 1}", f_rss("Google News", url, "prensa"), False))
    for nombre, url in C.MEDIOS_RSS.items():
        F.append((f"rss_{nombre}", nombre, f_rss(nombre, url, "prensa"), False))
    for nombre, (url, nivel) in C.INSTAGRAM_FEEDS.items():
        F.append((f"ig_{nombre}", nombre, f_rss(nombre, url, nivel, exige_venta=False), True))
    for canal, nivel in C.TELEGRAM_CANALES.items():
        F.append((f"tg_{canal}", f"Telegram @{canal}", f_telegram_canal(canal, nivel), False))
    return F


# ---------------------------------------------------------------------------
# Telegram
# ---------------------------------------------------------------------------
def chat_ids():
    return [c.strip() for c in os.environ.get("TELEGRAM_CHAT_ID", "").split(",") if c.strip()]


def enviar(texto):
    if SECO or not (os.environ.get("TELEGRAM_TOKEN") or os.environ.get("WHATSAPP_DESTINOS")):
        print("\n----- MENSAJE -----\n" + re.sub(r"<[^>]+>", "", texto) + "\n-------------------")
        return
    token = os.environ.get("TELEGRAM_TOKEN")
    for cid in (chat_ids() if token else []):
        for intento in range(3):
            try:
                r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=20, json={
                    "chat_id": cid, "text": texto[:4000], "parse_mode": "HTML",
                    "disable_web_page_preview": False})
                if r.ok:
                    break
                print("Telegram respondió", r.status_code, r.text[:200])
            except requests.RequestException as e:
                print("Error enviando a Telegram:", e)
            time.sleep(2)
    for tel, key in destinos_whatsapp():
        enviar_whatsapp(tel, key, texto)


# ---------------------------------------------------------------------------
# WhatsApp (CallMeBot). Secreto WHATSAPP_DESTINOS = "+58412XXXXXXX:APIKEY,+58414YYYYYYY:APIKEY"
# ---------------------------------------------------------------------------
def destinos_whatsapp():
    out = []
    for par in os.environ.get("WHATSAPP_DESTINOS", "").split(","):
        par = par.strip()
        if ":" in par:
            tel, key = par.rsplit(":", 1)
            out.append((tel.strip().replace(" ", ""), key.strip()))
    return out


def a_whatsapp(texto):
    t = re.sub(r"</?b>", "*", texto)          # negritas de WhatsApp
    return html.unescape(re.sub(r"<[^>]+>", "", t))


def enviar_whatsapp(tel, key, texto):
    for intento in range(2):
        try:
            r = requests.get("https://api.callmebot.com/whatsapp.php", timeout=40,
                             params={"phone": tel, "text": a_whatsapp(texto)[:3000], "apikey": key})
            if r.status_code == 200:
                return
            print("WhatsApp respondió", r.status_code)
        except requests.RequestException as e:
            print("Error enviando a WhatsApp:", type(e).__name__)
        time.sleep(5)


def saludar_whatsapp_nuevos(st):
    """Bienvenida a cada número de WhatsApp nuevo. En state.json solo se guarda un hash (el repo es público)."""
    saludados = st.setdefault("wa_saludados", [])
    for tel, key in destinos_whatsapp():
        h = hashlib.sha1(tel.encode()).hexdigest()[:12]
        if h in saludados:
            continue
        enviar_whatsapp(tel, key, f"🤖 <b>Alertas de Rawayana activadas</b>\n🎸 {C.FECHAS}\n\n"
                                  "Te escribiré por aquí con ✅ si la venta aparece en una fuente oficial "
                                  "(ticketera, banda o productora) y ⚠️ si solo lo dice la prensa. "
                                  "También te llegará un resumen diario a las 8 pm.")
        saludados.append(h)


def leer_comandos(st, espera=0):
    """Responde /estado, /fuentes y /prueba. 'espera' = segundos de long polling."""
    token = os.environ.get("TELEGRAM_TOKEN")
    if SECO or not token:
        return
    try:
        r = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=espera + 15,
                         params={"offset": st.get("tg_offset", 0), "timeout": espera}).json()
    except Exception as e:
        print("No pude leer comandos:", type(e).__name__)
        time.sleep(5)
        return
    if not r.get("ok"):
        print("getUpdates respondió:", str(r)[:200])
        time.sleep(5)
        return
    permitidos = set(chat_ids())
    for u in r.get("result", []):
        st["tg_offset"] = u["update_id"] + 1
        msg = u.get("message") or {}
        if str((msg.get("chat") or {}).get("id")) not in permitidos:
            continue
        cmd = (msg.get("text") or "").strip().split()[0].split("@")[0].lower() if msg.get("text") else ""
        print("Comando recibido:", cmd)
        if cmd in ("/estado", "/start"):
            enviar(texto_estado(st))
        elif cmd == "/fuentes":
            enviar(texto_fuentes(st))
        elif cmd == "/prueba":
            enviar("🧪 Prueba: el bot está vivo y te puede escribir.")


def escuchar(st, segundos):
    """Se queda atento a los comandos de Telegram durante 'segundos' (respuesta casi inmediata)."""
    fin = time.time() + segundos
    if SECO or not os.environ.get("TELEGRAM_TOKEN"):
        time.sleep(segundos)
        return
    while time.time() < fin - 5:
        leer_comandos(st, espera=int(min(50, fin - time.time())))


def texto_estado(st):
    fuentes_ok, total = st.get("ultimo_ok", "?"), st.get("ultimo_total", "?")
    hora = datetime.now(VE).strftime("%d/%m %I:%M %p")
    avisos = len(st.get("vistos", {}))
    pend = "Sí, hay un ⚠️ esperando confirmación" if st.get("pendiente") else "No"
    return (f"🟢 <b>Sigo vigilando</b> ({hora})\n"
            f"Fuentes funcionando: <b>{fuentes_ok}/{total}</b>\n"
            f"Coincidencias registradas: {avisos}\n"
            f"Pendiente de confirmar: {pend}\n"
            f"🎸 {C.FECHAS}\n\nEscribe /fuentes para ver el detalle.")


def texto_noticias(st):
    notas = st.get("noticias_resumen") or []
    if not notas:
        return ""
    lineas = ["\n\n📰 <b>Noticias de hoy sin venta confirmada</b> (no requieren acción):"]
    for n in notas[-6:]:
        lineas.append(f"• {esc(n['fuente'])}: {esc(n['titulo'])}")
    return "\n".join(lineas)


def texto_fuentes(st):
    lineas = ["<b>Estado de las fuentes</b>"]
    for fid, info in sorted(st.get("salud", {}).items(), key=lambda x: x[1].get("nombre", "")):
        ok = info.get("fallos", 0) == 0
        lineas.append(f"{'✅' if ok else '❌'} {esc(info.get('nombre'))}"
                      + ("" if ok else f" — {esc(info.get('error'))}"))
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Lógica de avisos
# ---------------------------------------------------------------------------
def formato(h):
    s = f"• <b>{esc(h.fuente)}</b>: {esc(h.titulo)}"
    if h.detalle:
        s += f"\n  {esc(h.detalle)}"
    if h.estado:
        s += f"\n  Estado: <b>{esc(h.estado)}</b>"
    if h.url:
        s += f"\n  {esc(h.url)}"
    return s


def procesar(st, hallazgos):
    vistos = st.setdefault("vistos", {})
    nuevos, cambios = [], []
    for h in hallazgos:
        prev = vistos.get(h.clave)
        if prev is None:
            nuevos.append(h)
        elif h.estado and prev.get("estado") != h.estado:
            cambios.append((h, prev.get("estado")))
        if prev is None or prev.get("estado") != h.estado:
            vistos[h.clave] = {"estado": h.estado, "nivel": h.nivel, "t": ahora().isoformat(),
                               "titulo": h.titulo, "url": h.url}

    resumen = st.setdefault("noticias_resumen", [])
    for h in nuevos:
        if h.nivel == "resumen":
            resumen.append({"fuente": h.fuente, "titulo": h.titulo, "url": h.url})
    del resumen[:-10]   # guarda solo las últimas 10
    fuertes = [h for h in nuevos if h.nivel == "fuerte"]
    debiles = [h for h in nuevos if h.nivel not in ("fuerte", "resumen")]

    if fuertes:
        if any(h.estado == "a la venta" for h in fuertes):
            cab = "🚨🎟️ <b>¡ENTRADAS DE RAWAYANA A LA VENTA!</b>"
        else:
            cab = ("✅✅ <b>CONFIRMADO en una fuente oficial</b>" if st.get("pendiente")
                   else "✅ <b>OFICIAL: Rawayana apareció en una fuente oficial</b>")
            cab += "\n(Revisa el estado: si la venta aún no abre, te aviso con 🚨 cuando abra.)"
        enviar(cab + f"\n🎸 {C.FECHAS}\n\n" + "\n\n".join(formato(h) for h in fuertes)
               + "\n\nℹ️ Compra solo desde estos enlaces (dominios oficiales).")
        st["pendiente"] = None

    if debiles:
        enviar("⚠️ <b>POR CONFIRMAR: posible noticia de venta de Rawayana</b>\n"
               "Lo dice la prensa o una fuente secundaria. Ya estoy revisando las ticketeras.\n\n"
               + "\n\n".join(formato(h) for h in debiles[:6])
               + (f"\n\n(+{len(debiles) - 6} más)" if len(debiles) > 6 else ""))
        if not st.get("pendiente"):
            st["pendiente"] = {"t": ahora().isoformat(), "avisado_timeout": False}

    for h, antes in cambios:
        emoji = "🚨" if h.estado == "a la venta" else "🔄"
        enviar(f"{emoji} <b>Cambio de estado</b> ({esc(antes)} → <b>{esc(h.estado)}</b>)\n\n" + formato(h))

    p = st.get("pendiente")
    if p and not p.get("avisado_timeout"):
        if ahora() - datetime.fromisoformat(p["t"]) > timedelta(hours=C.HORAS_SIN_CONFIRMAR):
            enviar(f"⏳ Pasaron {C.HORAS_SIN_CONFIRMAR} h y ninguna fuente oficial ha confirmado el aviso ⚠️. "
                   "Sigo vigilando; puede ser un rumor o una venta solo en taquilla/Instagram.")
            p["avisado_timeout"] = True


def revisar(st):
    primera = "inicio" not in st
    if primera:
        st["inicio"] = ahora().isoformat()
    fuentes = construir_fuentes()
    salud = st.setdefault("salud", {})
    hallazgos, ok = [], 0
    for fid, nombre, fn, critica in fuentes:
        info = salud.setdefault(fid, {"nombre": nombre, "fallos": 0})
        info["nombre"] = nombre
        try:
            hallazgos += fn(st)
            if (info.get("fallos", 0) >= C.FALLOS_PARA_AVISAR and critica and not primera
                    and not info.get("caida_inicial")):
                enviar(f"✔️ Volví a poder leer <b>{esc(nombre)}</b>.")
            info["fallos"], info["error"] = 0, None
            info.pop("caida_inicial", None)
            ok += 1
        except Exception as e:  # una fuente rota no debe tumbar el bot
            msg = str(e) if isinstance(e, FuenteError) else f"error ({type(e).__name__})"
            # tope para no reescribir state.json en cada ejecución
            info["fallos"] = min(info.get("fallos", 0) + 1, C.FALLOS_PARA_AVISAR + 1)
            info["error"] = msg
            print(f"[x] {nombre}: {msg}")
            if primera:
                info["caida_inicial"] = True   # ya se informa en el mensaje de bienvenida
            if (critica and info["fallos"] == C.FALLOS_PARA_AVISAR and not primera
                    and not info.get("caida_inicial")):
                enviar(f"⚠️ No puedo leer <b>{esc(nombre)}</b> ({esc(msg)}). "
                       "Las demás fuentes siguen vigilando.")
    for f in list(salud):
        if f not in {x[0] for x in fuentes}:
            del salud[f]

    if primera:
        lineas = [f"🤖 <b>Bot de Rawayana activado</b>\n🎸 {C.FECHAS}\n",
                  f"Vigilando <b>{ok}/{len(fuentes)}</b> fuentes cada pocos minutos.",
                  "Te escribiré con ✅ si aparece en una fuente oficial y ⚠️ si solo lo dice la prensa.\n"]
        caidas = [i["nombre"] + f" ({i['error']})" for i in salud.values() if i.get("fallos")]
        if caidas:
            lineas.append("No puedo leer (las cubren la prensa y tus notificaciones de Instagram):\n• "
                          + "\n• ".join(esc(c) for c in caidas))
        lineas.append("\nComandos: /estado · /fuentes · /prueba")
        enviar("\n".join(lineas))

    procesar(st, hallazgos)
    saludar_whatsapp_nuevos(st)

    st["ultimo_ok"], st["ultimo_total"] = ok, len(fuentes)
    hoy = datetime.now(VE)
    if (C.HORA_RESUMEN_DIARIO is not None and hoy.hour >= C.HORA_RESUMEN_DIARIO
            and st.get("ultimo_resumen") != hoy.date().isoformat() and not primera):
        st["ultimo_resumen"] = hoy.date().isoformat()
        enviar(texto_estado(st) + texto_noticias(st))
        st["noticias_resumen"] = []

    leer_comandos(st)
    print(f"{datetime.now(VE):%Y-%m-%d %H:%M} · fuentes OK {ok}/{len(fuentes)} · coincidencias {len(hallazgos)}")


def cargar():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def guardar(st):
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    if os.environ.get("GITHUB_ACTIONS"):
        subir_memoria()


def subir_memoria():
    """En GitHub Actions: guarda state.json en el repo después de cada vuelta (si cambió)."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=STATE_FILE.parent, capture_output=True, text=True)
    git("config", "user.name", "rawayana-bot")
    git("config", "user.email", "rawayana-bot@users.noreply.github.com")
    git("add", "state.json")
    if git("diff", "--cached", "--quiet").returncode == 0:
        return
    git("commit", "-m", "estado del bot")
    for _ in range(3):
        git("pull", "--rebase", "-X", "theirs")
        if git("push").returncode == 0:
            return
        time.sleep(5)
    print("No pude subir state.json (se reintenta en la próxima vuelta)")


def main():
    global SECO
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", type=int, help="segundos entre revisiones (para correr en tu PC)")
    ap.add_argument("--prueba", action="store_true", help="enviar mensaje de prueba")
    ap.add_argument("--seco", action="store_true", help="no enviar a Telegram, solo imprimir")
    a = ap.parse_args()
    SECO = a.seco
    if os.environ.get("GITHUB_ACTIONS") and not (os.environ.get("TELEGRAM_TOKEN") and chat_ids()):
        print("Faltan los secretos TELEGRAM_TOKEN / TELEGRAM_CHAT_ID en GitHub. No hago nada todavía.")
        return
    if a.prueba:
        enviar("🧪 Mensaje de prueba del bot de Rawayana. ¡Funciona!")
        return
    if not SECO and not (os.environ.get("TELEGRAM_TOKEN") and chat_ids()):
        print("Falta TELEGRAM_TOKEN o TELEGRAM_CHAT_ID; imprimo los avisos en pantalla.")
    duracion = int(os.environ.get("DURACION_MAX_MIN", "0")) * 60
    inicio = time.time()
    while True:
        st = cargar()
        revisar(st)
        guardar(st)
        espera = a.loop or int(os.environ.get("ESCUCHAR_SEGUNDOS", "0"))
        if espera > 0:
            escuchar(st, max(60, espera))   # contesta comandos al instante mientras espera
            guardar(st)
        if a.loop:
            continue
        # En GitHub: una sola ejecución da varias vueltas durante DURACION_MAX_MIN minutos
        if not duracion or time.time() - inicio + espera + 120 > duracion:
            break


if __name__ == "__main__":
    main()
