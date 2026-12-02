#!/usr/bin/env python3
"""Sincroniza TODOS los precios del sitio desde precios.json.

Uso:
  python scripts/precios.py           -> aplica cambios
  python scripts/precios.py --check   -> solo valida (lo usa el pre-push); falla si algo esta desincronizado

Regla: MXN es el precio oficial (ES y EN). USD = MXN / tasa_proteccion, redondeado hacia arriba.
"""
import html, json, math, os, re, sys, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
CFG = json.load(open("precios.json", encoding="utf-8"))
TASA = float(CFG["tasa_proteccion_usd_mxn"])
T = CFG["tours"]

def usd(mxn): return math.ceil(mxn / TASA - 1e-9)
def m(n): return f"{n:,}"
def P(k): return T[k]["mxn"]
def U(k): return usd(P(k))

PAGES = {
    "airport-transfer": "aeropuerto", "chapala-tonala": "chapala", "foodie-tour": "foodie",
    "guachimontones": "guachimontones", "mazamitla": "mazamitla", "tequila": "tequila",
    "tequila-guachimontones": "tequila_guachi", "tlaquepaque": "tlaquepaque",
    "tonala-tlaquepaque": "tonala_tlaquepaque",
}

# --- Traslados aeropuerto GDL -> Los Altos de Jalisco (precio por vehiculo, solo MXN) ---
ALT = CFG.get("traslados_altos", {})
ALTOS_PAGES = [
    "traslado-aeropuerto-los-altos-jalisco.html", "guadalajara-airport-transfer-los-altos-jalisco.html",
    "traslado-aeropuerto-guadalajara-arandas.html", "guadalajara-airport-transfer-arandas.html",
]

def altos_val(k):
    # zonas: cercana / tepatitlan / arandas / lejana; extras: recargo_nocturno / anticipo
    return ALT["zonas"][k]["mxn"] if k in ALT["zonas"] else ALT[k + "_mxn"]

def altos_spans(s):
    # precios visibles: <span data-precio-altos="arandas">$3,500 MXN</span>  (paginas de Los Altos y tarjeta de las home)
    return re.subn(r'<span data-precio-altos="(\w+)">[^<]*</span>',
                   lambda mo: f'<span data-precio-altos="{mo.group(1)}">${m(altos_val(mo.group(1)))} MXN</span>', s)

def altos_page(s):
    # 1) precios visibles
    s, n = altos_spans(s)
    assert n > 0, "altos: la pagina no tiene spans data-precio-altos"
    # 2) JSON-LD Offer: "sku": "altos-<zona>", "priceCurrency": "MXN", "price": "3500"
    s = re.sub(r'("sku": "altos-(\w+)",\s*"priceCurrency": "MXN",\s*"price": )"\d+"',
               lambda mo: f'{mo.group(1)}"{altos_val(mo.group(2))}"', s)
    # 3) FAQPage JSON-LD = FAQ visible (mismas preguntas y respuestas, con los precios ya sincronizados)
    qs = re.findall(r"data-faq-q>(.*?)</button>", s, re.S)
    ans = re.findall(r"data-faq-a>(.*?)</div>", s, re.S)
    assert qs and len(qs) == len(ans), ("altos FAQ", len(qs), len(ans))
    txt = lambda h: html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h))).strip()
    faq = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": txt(q), "acceptedAnswer": {"@type": "Answer", "text": txt(a)}} for q, a in zip(qs, ans)]}
    nl = "\r\n" if "\r\n" in s else "\n"
    body = nl.join("      " + ln for ln in json.dumps(faq, ensure_ascii=False, indent=2).split("\n"))
    s, n = re.subn(r'(<script type="application/ld\+json" id="faq-jsonld">\r?\n).*?(\r?\n    </script>)',
                   lambda mo: mo.group(1) + body + mo.group(2), s, flags=re.S)
    assert n == 1, ("altos faq-jsonld", n)
    return s

def key_from_name(name):
    n = name.lower()
    if "aeropuerto" in n or "airport" in n: return "aeropuerto"
    if "foodie" in n: return "foodie"
    if "tequila" in n and "guachimontones" in n: return "tequila_guachi"
    if "tonal" in n and "tlaquepaque" in n: return "tonala_tlaquepaque"
    if "chapala" in n: return "chapala"
    if "mazamitla" in n: return "mazamitla"
    if "tlaquepaque" in n: return "tlaquepaque"
    if "guachimontones" in n: return "guachimontones"
    if "tequila" in n: return "tequila"
    raise KeyError(name)

def deposit(total_usd):
    d = math.ceil(total_usd * 0.30); return d, total_usd - d

def common(s):
    # shippingRate en la misma moneda que la oferta
    s = re.sub(r'("value":\s*"0",\s*"currency":\s*)"USD"', r'\1"MXN"', s)
    # <span data-precio-mxn="mazamitla">$1,100 MXN</span> / data-precio-usd / clave "tequila:destileria"
    def span(mo):
        kind, k = mo.group(1), mo.group(2)
        base = T[k.split(":")[0]]
        mx = base["mxn_destileria"] if k.endswith(":destileria") else base["mxn"]
        val = f"${m(mx)} MXN" if kind == "mxn" else f"${usd(mx)} USD"
        return f'<span data-precio-{kind}="{k}">{val}</span>'
    return re.sub(r'<span data-precio-(mxn|usd)="([\w:]+)">[^<]*</span>', span, s)

def tour_page(s, k, en):
    mx, us = P(k), U(k)
    s, n = re.subn(r'"priceCurrency":\s*"(?:USD|MXN)",(\s*)"price":\s*"\d+"', rf'"priceCurrency": "MXN",\1"price": "{mx}"', s)
    if n == 0:
        assert not re.search(rf'<span data-precio-mxn="{re.escape(k)}">', s), ("visible price without offer", k, en)
    else:
        assert n == 1, ("offer", k, en, n)
    if T[k]["unidad"] == "vehiculo":
        d, b = deposit(us)
        if en:
            s = re.sub(r"Fixed \$\d+ USD", f"Fixed ${us} USD", s)
            s = re.sub(r"fixed \$\d+ USD per vehicle", f"fixed ${us} USD per vehicle", s)
            s = re.sub(r"From \$[\d,]+ (?:MXN \(≈ \$\d+ USD\)|USD) per vehicle", f"From ${m(mx)} MXN (≈ ${us} USD) per vehicle", s)
            s = re.sub(r"Example \(1 vehicle \$\d+\s+USD\):\s*\$\d+ USD deposit via Higlobe \+ \$\d+ USD cash",
                       f"Example (1 vehicle ${us} USD): ${d} USD deposit via Higlobe + ${b} USD cash", s)
        else:
            d_mxn, _ = deposit(mx)
            s = re.sub(r"Precio Fijo \$[\d,]+ MXN", f"Precio Fijo ${m(mx)} MXN", s)
            s = re.sub(r"\$[\d,]+ MXN por vehículo", f"${m(mx)} MXN por vehículo", s)
            s = re.sub(r"Ejemplo \(1 vehículo\):\s*\$[\d,]+ MXN total", f"Ejemplo (1 vehículo): ${m(mx)} MXN total", s)
            option2 = "<strong>Opción 2 — Banco Azteca + Efectivo (USD):</strong>"
            before, marker, after = s.partition(option2)
            assert marker, ("vehicle payment option", k)
            after = re.sub(r"Ejemplo \(1 vehículo\):[^\r\n<]*",
                           f"Ejemplo (1 vehículo): ${m(d_mxn)} MXN de anticipo vía Banco Azteca + "
                           f"${b} USD en efectivo el día.", after)
            s = before + marker + after
        return s
    # precios dentro de <meta ... content="..."> (description / og / twitter)
    def meta_fix(mt):
        tag = mt.group(0)
        if en:
            return re.sub(r"\b([Ff])rom \$[\d,]+ (?:USD|MXN)", lambda x: f"{x.group(1)}rom ${us} USD", tag)
        return re.sub(r"\b([Dd])esde \$[\d,]+ (?:USD|MXN)", lambda x: f"{x.group(1)}esde ${m(mx)} MXN", tag)
    s = re.sub(r"<meta[^>]+content=\"[^\"]*\"[^>]*>", meta_fix, s)
    # textos de FAQ (JSON-LD) con precio: "$1,100 MXN (about $65 USD)" / "desde $1,100 MXN por persona"
    s = re.sub(r"\$[\d,]+ MXN \(about \$\d+ USD\)", f"${m(mx)} MXN (about ${us} USD)", s)
    s = re.sub(r"desde \$[\d,]+ MXN por persona", f"desde ${m(mx)} MXN por persona", s)
    tm, tu = 4 * mx, 4 * us
    d, b = deposit(tu)
    if en:
        s = re.sub(r"example \(4 people at \$[\d,.]+ (?:USD|MXN)/person\):\s*\$[\d,.]+ MXN total",
                   f"example (4 people at ${m(mx)} MXN/person): ${m(tm)} MXN total", s)
        s = re.sub(r"Example \(4 people\):\s*\$[\d,.]+ USD deposit via\s+Higlobe \+ \$[\d,.]+ USD cash",
                   f"Example (4 people): ${d} USD deposit via Higlobe + ${b} USD cash", s)
    else:
        d_mxn, _ = deposit(tm)
        s = re.sub(r"Ejemplo \(4\s+personas a \$[\d,.]+ MXN/persona\):\s*\$[\d,.]+ MXN total vía Clip\.",
                   f"Ejemplo (4 personas a ${m(mx)} MXN/persona): ${m(tm)} MXN total vía Clip.", s)
        s = re.sub(r"Ejemplo \(4 personas\):[^\r\n<]*",
                   f"Ejemplo (4 personas): ${m(d_mxn)} MXN de anticipo vía Banco Azteca + "
                   f"${b} USD en efectivo el día.", s)
    if k == "tequila":
        md = T["tequila"]["mxn_destileria"]
        if en:
            s = re.sub(r"(Tequila Jalisco Tour from Guadalajara — From )\$\d+ USD", rf"\g<1>${us} USD", s)
            note = (f'<p class="small text-muted" data-precio="tequila">From ${m(mx)} MXN (≈ ${us} USD) per person: private transport + '
                    f'bilingual guide, admissions not included. With basic Destilería Tres Mujeres entry + tasting: '
                    f'${m(md)} MXN (≈ ${usd(md)} USD) per person.</p>')
            head = r"<h2 class=\"mb-4\">What's Included in the Tequila Tour</h2>"
        else:
            s = re.sub(r"(Tour Tequila Jalisco desde Guadalajara — Desde )\$[\d,]+ (?:USD|MXN)", rf"\g<1>${m(mx)} MXN", s)
            note = (f'<p class="small text-muted" data-precio="tequila">Desde ${m(mx)} MXN por persona: transporte privado + '
                    f'guía bilingüe, sin entradas. Con entrada básica a Destilería Tres Mujeres + degustación: '
                    f'${m(md)} MXN por persona.</p>')
            head = r"<h2 class=\"mb-\d\">(?:Qu[ée] [Ii]ncluye[^<]*|M[ée]todos de Pago)</h2>"
        if 'data-precio="tequila"' in s:
            s = re.sub(r'<p class="small text-muted" data-precio="tequila">.*?</p>', note, s, flags=re.S)
        else:
            mm = re.search(head, s)
            if mm: s = s[:mm.end()] + "\n            " + note + s[mm.end():]
            else: WARN.append(f"tequila {'EN' if en else 'ES'}: no encontre el encabezado de 'incluye' para la nota de precio")
    return s

def home(s, en):
    def offer(mo):
        starts = [
            s.rfind(f'"@type": "{schema_type}"', 0, mo.start())
            for schema_type in ("Product", "TouristTrip", "TaxiService")
        ]
        seg = s[max(starts):mo.start()]
        k = key_from_name(re.search(r'"name":\s*"([^"]+)"', seg).group(1))
        return f'"price": "{P(k)}",{mo.group(1)}"priceCurrency": "MXN"'
    s2, n = re.subn(r'"price":\s*"\d+",(\s*)"priceCurrency":\s*"(?:USD|MXN)"', offer, s); assert n == 8, ("home offers", n); s = s2
    out, last, n = [], 0, 0
    for mo in re.finditer(r'(<div class="price-badge mb-2">)(.*?)(</div>)', s):
        if "$" not in mo.group(2): continue  # p.ej. "Tour a tu Medida" (cotizacion)
        hs = re.findall(r"<h[2-5][^>]*>(.*?)</h[2-5]>", s[max(0, mo.start()-1500):mo.start()], re.S)
        k = key_from_name(re.sub(r"<[^>]+>", " ", hs[-1]))
        mx, us = P(k), U(k); veh = T[k]["unidad"] == "vehiculo"
        txt = (f"From ${m(mx)} MXN (≈ ${us} USD) per {'vehicle' if veh else 'Person'}" if en
               else f"Desde ${m(mx)} MXN {'por vehículo' if veh else 'x Persona'}")
        out += [s[last:mo.start()], mo.group(1), txt, mo.group(3)]; last = mo.end(); n += 1
    out.append(s[last:]); s = "".join(out); assert n == 9, ("cards", n)
    if not en:
        s = re.sub(r"Transporte desde \$[\d,]+ (?:USD|MXN)", f"Transporte desde ${m(P('aeropuerto'))} MXN", s)
    return s

WARN = []
def main(check):
    changed = []
    # la tarjeta "Aeropuerto -> Los Altos" de las home usa <div class="price-badge mb-2" data-precio-zona="altos">,
    # que home() no cuenta entre sus 9 tarjetas; su <span data-precio-altos> lo sincroniza altos_spans()
    jobs = [("index.html", lambda s: altos_spans(home(s, False))[0]),
            ("index-en.html", lambda s: altos_spans(home(s, True))[0])]
    for slug, k in PAGES.items():
        jobs.append((slug + ".html", lambda s, k=k: tour_page(s, k, False)))
        jobs.append((slug + "-en.html", lambda s, k=k: tour_page(s, k, True)))
    for f in ALTOS_PAGES:
        jobs.append((f, altos_page))
    for f, fn in jobs:
        raw = open(f, "rb").read(); s = raw.decode("utf-8")
        new = common(fn(s))
        if re.search(r'<html\b[^>]*\blang=["\']es(?:-[^"\']+)?["\']', new, re.I):
            assert "Higlobe" not in new, f"{f} ES must not mention Higlobe"
        for blk in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', new, re.S):
            json.loads(blk)
        if new != s:
            changed.append(f)
            if not check: open(f, "wb").write(new.encode("utf-8"))
    # copias sin extension: siempre identicas a su .html
    for f in sorted(os.listdir(".")):
        if os.path.isfile(f) and "." not in f and not f.startswith("_") and os.path.exists(f + ".html") and f != "index-en":
            if open(f, "rb").read() != open(f + ".html", "rb").read():
                changed.append(f + " (copia)")
                if not check: shutil.copyfile(f + ".html", f)
    print(f"Tasa de proteccion: {TASA:.2f} MXN/USD")
    for k, v in T.items():
        print(f"  {k:<20} ${m(v['mxn']):>6} MXN  ->  ${usd(v['mxn'])} USD ({usd(v['mxn'])*TASA:,.0f} MXN a {TASA:.2f})")
    if ALT:
        print("Los Altos (por vehiculo, MXN):")
        for k, v in ALT["zonas"].items():
            print(f"  altos:{k:<14} ${m(v['mxn']):>6} MXN")
        print(f"  recargo nocturno     ${m(ALT['recargo_nocturno_mxn']):>6} MXN   anticipo ${m(ALT['anticipo_mxn'])} MXN")
    for w in WARN: print("AVISO:", w)
    if check:
        if changed:
            print("\nPRECIOS DESINCRONIZADOS en:", ", ".join(changed)); print("Corre: python scripts/precios.py"); sys.exit(1)
        print("\nOK: precios sincronizados con precios.json")
    else:
        print("\nActualizados:", ", ".join(changed) if changed else "nada (ya estaba sincronizado)")

if __name__ == "__main__":
    main("--check" in sys.argv)
