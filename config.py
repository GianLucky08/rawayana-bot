"""
Configuración del bot vigilante de entradas de Rawayana en Caracas.

Aquí están TODAS las fuentes. Puedes agregar o quitar sin tocar monitor.py.
Niveles:
  "fuerte" -> ✅ OFICIAL (página dentro de una ticketera, la banda o la productora)
  "media"  -> ⚠️ POR CONFIRMAR (otras productoras, canales de terceros)
  "prensa" -> ⚠️ POR CONFIRMAR (noticias)
"""

# ---------------------------------------------------------------------------
# Qué buscar
# ---------------------------------------------------------------------------
ARTISTA = r"rawayana"
# Para fuentes de la banda (que tiene fechas en todo el mundo) exigimos además Venezuela:
LUGAR = r"caracas|venezuela|monumental|rinconada"
# Palabras que indican venta (para prensa, Instagram y Telegram):
VENTA = (r"entradas|boletos|tickets?|preventa|pre-venta|venta|precios?|"
         r"localidades|taquillas?|zonas")

# Dominios oficiales: un enlace solo se marca ✅ si pertenece a uno de estos.
DOMINIOS_OFICIALES = [
    "ticketplate.com", "ticketmundo.com.ve", "ticketmundo.com", "ticketmundo.live",
    "mitickera.com", "passline.com", "liveri.com.ve", "liveritickets.com",
    "dondeeselafter.com", "rawayana.com", "seated.com", "cusica.com", "banesco.com",
]

# Fechas anunciadas (para el mensaje)
FECHAS = "2 y 3 de abril de 2027 · Estadio Monumental, Caracas"

# ---------------------------------------------------------------------------
# 1) APIs de ticketeras / banda / productora (lo más preciso)
# ---------------------------------------------------------------------------
TICKETPLATE_API = "https://get.ticketplate.com/website-api/events/list/?limit=100"
TICKETMUNDO_API = "https://api-landings-yummy.ticketmundo.live/api/Evento/distancia/4/0/0"
# Widget oficial de giras de la banda (el que muestra dondeeselafter.com/rawayana-tour)
SEATED_TOUR_API = ("https://cdn.seated.com/api/tour/"
                   "fae0a0dd-1167-44d2-95e9-3570e7446f52?include=tour-events")
# Cusica vende sus eventos en su propia tienda (Shopify)
SHOPIFY_TIENDAS = {
    "Cusica": "https://cusica.com",
}

# ---------------------------------------------------------------------------
# 2) Páginas que se vigilan por cambios (cuenta apariciones de una palabra)
#    id: (nombre, url, regex, nivel)
#    Una simple mención en una portada es "media" (⚠️): no significa que haya evento a la venta.
# ---------------------------------------------------------------------------
PAGINAS = {
    "ticketmundo_home": ("Ticketmundo (portada)", "https://www.ticketmundo.com.ve/", ARTISTA, "media"),
    "liveri_home": ("Liveri (portada)", "https://liveritickets.com/", ARTISTA, "media"),
    "mitickera_home": ("MiTickera (portada)", "https://www.mitickera.com/", ARTISTA, "media"),
    "passline_ve": ("Passline (portada)", "https://www.passline.com/", ARTISTA, "media"),
    "ticketplate_home": ("Ticketplate (portada)", "https://www.ticketplate.com/", ARTISTA, "media"),
    "cusica_home": ("Cusica (portada)", "https://cusica.com/", ARTISTA, "media"),
    "banesco_home": ("Banesco (portada)", "https://www.banesco.com/", ARTISTA, "media"),
    "rawayana_com": ("rawayana.com", "https://www.rawayana.com/", LUGAR, "fuerte"),
    "dondeeselafter": ("dondeeselafter.com", "https://www.dondeeselafter.com/", LUGAR, "fuerte"),
    "dondeeselafter_tour": ("dondeeselafter.com/tour", "https://www.dondeeselafter.com/rawayana-tour", LUGAR, "fuerte"),
}

# Bancos / patrocinadores con web en WordPress: se busca "rawayana" en sus promociones,
# notas de prensa, eventos, popups y páginas (API pública de WordPress).
# Banesco: la pancarta de la gira apareció en la Torre Banesco y se rumora una preventa exclusiva.
WORDPRESS_BUSQUEDAS = {
    "Banesco": ("https://www.banesco.com",
                ["promociones", "nota-de-prensa", "events", "popups", "pages", "posts"]),
}

# Enlaces nuevos en las webs de la banda que apunten a una ticketera venezolana o mencionen Venezuela
PAGINAS_ENLACES = {
    "rawayana_com_links": ("rawayana.com (enlaces de compra)", "https://www.rawayana.com/"),
    "dondeeselafter_links": ("dondeeselafter.com (enlaces)", "https://www.dondeeselafter.com/"),
}
ENLACE_INTERESANTE = r"ticketplate|ticketmundo|mitickera|passline|liveri|cusica|venezuela|caracas"

# ---------------------------------------------------------------------------
# 3) Sitemaps (a veces la página del evento aparece aquí antes que en la portada)
# ---------------------------------------------------------------------------
SITEMAPS = {
    "Ticketplate": "https://www.ticketplate.com/sitemap.xml",
    "Ticketmundo": "https://www.ticketmundo.com.ve/sitemap.xml",
    "Cusica": "https://cusica.com/sitemap.xml",
    "Liveri": "https://liveritickets.com/sitemap.xml",
    "MiTickera": "https://www.mitickera.com/sitemap.xml",
    "Passline": "https://www.passline.com/sitemap.xml",
}

# ---------------------------------------------------------------------------
# 4) Direcciones probables (si una empieza a existir y menciona Rawayana -> evento creado)
#    Ticketmundo crea subdominios para conciertos grandes (ej. lasso2027.ticketmundo.com.ve)
#    y Cusica usa /products/artista-ciudad.
# ---------------------------------------------------------------------------
DIRECCIONES_PROBABLES = [
    "https://rawayana.ticketmundo.com.ve/",
    "https://rawayana2027.ticketmundo.com.ve/",
    "https://rawayanaenvenezuela.ticketmundo.com.ve/",
    "https://rawayanaencaracas.ticketmundo.com.ve/",
    "https://rawayanacaracas.ticketmundo.com.ve/",
    "https://dondeeselafter.ticketmundo.com.ve/",
    "https://dondeeselafter2027.ticketmundo.com.ve/",
    "https://cusica.com/products/rawayana",
    "https://cusica.com/products/rawayana-caracas",
    "https://cusica.com/products/rawayana-caracas-2",
    "https://cusica.com/products/rawayana-2027",
    "https://cusica.com/products/donde-es-el-after",
    "https://www.passline.com/eventos/rawayana",
    "https://www.passline.com/view-event/rawayana",
    "https://www.passline.com/view-event/rawayana-caracas",
]

# ---------------------------------------------------------------------------
# 5) Prensa (RSS). Solo noticias publicadas DESPUÉS de encender el bot.
# ---------------------------------------------------------------------------
GOOGLE_NEWS = [
    "https://news.google.com/rss/search?q=Rawayana+entradas&hl=es-419&gl=VE&ceid=VE:es-419",
    "https://news.google.com/rss/search?q=Rawayana+Caracas+venta&hl=es-419&gl=VE&ceid=VE:es-419",
    "https://news.google.com/rss/search?q=Rawayana+preventa&hl=es-419&gl=VE&ceid=VE:es-419",
    "https://news.google.com/rss/search?q=Rawayana+Monumental&hl=es-419&gl=VE&ceid=VE:es-419",
]
MEDIOS_RSS = {
    "El Diario": "https://eldiario.com/feed/",
    "El Pitazo": "https://elpitazo.net/feed/",
    "La Patilla": "https://lapatilla.com/feed/",
    "Últimas Noticias": "https://ultimasnoticias.com.ve/feed/",
    "Meridiano": "https://meridiano.net/rss/farandula",
    "El Universal": "https://www.eluniversal.com/rss/entretenimiento.xml",
}

# ---------------------------------------------------------------------------
# 6) Productoras (Instagram). Instagram bloquea bots, así que esto es OPCIONAL:
#    crea un feed gratis en https://rss.app (o similar) a partir del perfil y pega la URL.
#    nombre: (url_del_feed, nivel)
# ---------------------------------------------------------------------------
INSTAGRAM_FEEDS = {
    # "Concerts Music VE (@concertsmusicve)": ("https://rss.app/feeds/XXXX.xml", "fuerte"),
    # "Rawayana (@rawayana)": ("https://rss.app/feeds/YYYY.xml", "fuerte"),
    # "Cusica (@cusica)": ("https://rss.app/feeds/ZZZZ.xml", "fuerte"),
    # "Fénix Entertainment": ("https://rss.app/feeds/....xml", "media"),
    # "Livevip Music": ("https://rss.app/feeds/....xml", "media"),
    # "More Experience": ("https://rss.app/feeds/....xml", "media"),
    # "Agte Live": ("https://rss.app/feeds/....xml", "media"),
    # "Alive / Grupo Fórum": ("https://rss.app/feeds/....xml", "media"),
    # "Banesco (@banesco)": ("https://rss.app/feeds/....xml", "fuerte"),
}

# Canales PÚBLICOS de Telegram (se leen por t.me/s/<canal>). nombre_canal: nivel
TELEGRAM_CANALES = {
    # "nombredelcanal": "media",
}

# Otras productoras grandes: si su nombre aparece junto a "Rawayana" en una noticia,
# el aviso de prensa lo destaca.
OTRAS_PRODUCTORAS = r"concerts music|cusica|f[eé]nix|livevip|more experience|agte|alive|grupo f[oó]rum"

# ---------------------------------------------------------------------------
# Filtro de prensa: solo avisar al instante si la noticia dice que la VENTA ABRIÓ
# (o que abre en una fecha concreta). Lo demás (precios filtrados, rumores, bancos,
# pancartas…) va al resumen de las 8 pm, sin notificación.
# ---------------------------------------------------------------------------
VENTA_ABIERTA = (
    r"(a la venta|ya est[aá]n? disponibles?|ya (puedes|pueden|se pueden) (comprar|adquirir)"
    r"|(puedes|podr[aá]s) comprar|d[oó]nde comprar|c[oó]mo comprar"
    r"|(habilit\w*|inici\w*|comenz\w*|comienz\w*|arranc\w*|abr\w*|empez\w*|empiez\w*) (la |su )?(pre-?)?venta"
    r"|(pre-?)?venta\b[^.?!:]{0,40}?\b(inici\w*|comienz\w*|comenz\w*|arranc\w*|abri\w*|abre|empiez\w*|empez\w*)"
    r"|agotad[oa]s|sold ?out)"
)
# Si el TÍTULO tiene alguna de estas palabras, es especulación: no se avisa al instante.
PRENSA_DUDOSA = (r"tendr[ií]a|podr[ií]a|ser[ií]a|supuest|rumor|filtr|habr[ií]a|posible"
                 r"|pr[oó]ximamente|pronto|a[uú]n no|todav[ií]a no|por anunciar|revelar[aá]")

# ---------------------------------------------------------------------------
# Ajustes
# ---------------------------------------------------------------------------
HORAS_SIN_CONFIRMAR = 2        # tras un ⚠️, avisar si en este tiempo nada lo confirma
FALLOS_PARA_AVISAR = 6         # avisar si una fuente falla N veces seguidas (~1 h)
HORA_RESUMEN_DIARIO = 20       # hora local (Venezuela) del "sigo vigilando"; None = desactivar
TIMEOUT = 25
