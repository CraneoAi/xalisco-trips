# Xalisco Trips

Sitio bilingüe de tours privados y traslados en Guadalajara y Jalisco.

**Dominio:** `https://xaliscotrips.lat`
**Hosting:** Cloudflare Pages
**Última revisión interna:** 30-nov-2026

## Hosting y estructura

El sitio es HTML estático publicado desde la raíz del repositorio (`pages_build_output_dir = "."` en [`wrangler.toml`](wrangler.toml)). Cloudflare Pages usa [`_redirects`](_redirects), [`_headers`](_headers) y las funciones de [`functions/`](functions/). La configuración enlaza la base D1 `QR_DB` para registrar escaneos de códigos QR.

Las URLs limpias se reescriben internamente a los archivos `.html`; las peticiones explícitas a páginas `.html` se redirigen a su URL limpia. Los artículos del blog conservan la barra final. El mapa detallado y los destinos canónicos están en [`docs/url-map.md`](docs/url-map.md).

### Páginas publicadas

- **Inicio:** `/` (ES), `/index-en` (EN).
- **Tours y traslados:** `/airport-transfer`, `/airport-transfer-en`, `/chapala-tonala`, `/chapala-tonala-en`, `/foodie-tour`, `/foodie-tour-en`, `/guachimontones`, `/guachimontones-en`, `/mazamitla`, `/mazamitla-en`, `/tequila`, `/tequila-en`, `/tequila-guachimontones`, `/tequila-guachimontones-en`, `/tlaquepaque`, `/tlaquepaque-en`, `/tonala-tlaquepaque`, `/tonala-tlaquepaque-en`.
- **Eventos corporativos:** `/eventos-corporativos` (ES), `/corporate-event-transportation` (EN).
- **Traslados a Los Altos y Arandas:** `/traslado-aeropuerto-los-altos-jalisco`, `/guadalajara-airport-transfer-los-altos-jalisco`, `/traslado-aeropuerto-guadalajara-arandas`, `/guadalajara-airport-transfer-arandas`.
- **Blog:** `/blog/`, `/blog/excursiones-desde-guadalajara/`, `/en/blog/`, `/en/blog/best-day-trips-from-guadalajara/`.
- **Utilidades:** `/404`, `/gracias`, `/links` y `/panel-qr`.
- **Ruta histórica:** `/cumbre-seguros` y `/cumbre-seguros.html` redirigen con 301 a `/eventos-corporativos`.

Las rutas heredadas `/world-cup-2026-guadalajara-tours` y `/world-cup-2026-guadalajara-tours-es` responden con redirección 301 a `/chapala-tonala-en` y `/chapala-tonala`, respectivamente. Sus archivos heredados sin extensión permanecen en el repositorio, pero las reglas de Cloudflare interceptan esas URLs y no sirven esos archivos.

### Pares de archivos

Los archivos de página sin extensión y sus equivalentes `.html` son copias idénticas byte a byte. Las reglas de `_redirects` dependen de los `.html` como destinos de reescritura. No borrar ni cambiar esos pares sin revisar y actualizar primero las reglas de enrutamiento.

## Conversión, pagos y correo

Los CTA de conversión conducen a WhatsApp: enlace directo [`wa.me/5213351083318`](https://wa.me/5213351083318) y alias [`wa.me/message/XKMPMDIT6NRNE1`](https://wa.me/message/XKMPMDIT6NRNE1). La atención por WhatsApp está disponible las 24 horas; no se promete un tiempo de respuesta. Los traslados de madrugada tienen una tarifa distinta, que se consulta por WhatsApp. AgaveBot no forma parte del flujo actual de conversión.

### Pagos

- **Stripe:** DESCONTINUADO; no es un medio de pago activo documentado.
- **Clip, apartado estándar:** `https://pago.clip.mx/v3/327e607b-7361-4440-982e-baca28b718ee`. Está enlazado desde varias páginas.
- **Clip, enlace que incluye Chapala ES:** `https://pago.clip.mx/v3/42cffb8a-6a88-4f19-9074-ecf2b7f27f52`. También se encuentra en otras páginas; su asignación no es exclusiva de Chapala.
- **Clip, referencia genérica ES:** `https://pago.clip.mx/v3/fdd8690a-6cee-4387-b3b7-21e5395b6e60` — **PENDIENTE DE CONFIRMAR**: no se encontró enlazada en las páginas activas.
- El enlace `https://cobros.clip.mx/327e607b` también aparece en una página; su vigencia y propósito están **PENDIENTES DE CONFIRMAR**.

Verificar cualquier otro enlace de pago antes de presentarlo como vigente. La fuente de precios del sitio es [`precios.json`](precios.json); validar cambios con `python scripts/precios.py --check`.

### Correo transaccional

Las funciones de [`functions/api/`](functions/api/) envían correo mediante Resend usando `RESEND_API_KEY`:

- `confirmar-reserva.js`: envía la confirmación a la dirección de correo recibida y copia a `octavio@xaliscotrips.lat`.
- `cotizacion-corporativa.js`: envía la solicitud a `octavio@xaliscotrips.lat`, con copia oculta a `xaliscotrips@gmail.com`, y un acuse al correo proporcionado por el cliente.
- El remitente configurado es `reservas@xaliscotrips.lat`.

La función [`functions/r/[slug].js`](functions/r/%5Bslug%5D.js) registra escaneos en D1 y redirige algunos QR a WhatsApp o a páginas del sitio.

## Políticas de negocio

Para tours y traslados estándar: si cancelas con al menos 24 horas de anticipación, tu apartado no se reembolsa, pero se convierte en crédito para un tour o traslado futuro. Si cancelas con menos de 24 horas, se retiene la cantidad mayor entre $500 MXN y el 30% del valor del servicio, sin exceder lo que hayas pagado, y el resto se te devuelve. El uso del crédito está sujeto a disponibilidad.

Si Xalisco Trips cancela o no puede prestar el servicio, te reembolsamos el 100% de tu apartado o reprogramamos sin costo. **PENDIENTE DE CONFIRMAR POR OCTAVIO: vigencia del crédito.**

Para asegurar tu fecha, deposita el 30% (Opción 2); el pago 100% en efectivo está sujeto a disponibilidad. En traslados de aeropuerto, las reservas hechas con menos de 72 horas deben pagar el depósito al reservar.

En eventos y grupos se aplican estas condiciones:

- Lista cerrada de pasajeros e itinerario 72 horas antes del servicio. Cualquier cambio posterior tiene un cargo de $200 MXN + IVA por solicitud.
- Un solo contacto autorizado por evento para solicitar cambios, y solo por escrito.
- Los servicios extra se cobran por adelantado, antes de realizar el traslado.
- Los puntos y horarios en que se reúne o recoge a los pasajeros los define el cliente desde el inicio, no sobre la marcha.
- El anticipo se define en la cotización y cubre, como mínimo, los costos fijos del servicio (renta de unidades y choferes).
- No se mezclan pasajeros de distintas reservas en un mismo viaje sin indicación del contacto autorizado.
- Las cotizaciones se presentan antes de IVA; el IVA (16%) se suma aparte.

En eventos corporativos, las condiciones de cancelación se definen en la cotización y se aceptan por escrito.

## Validaciones

Desde la raíz del repositorio:

```powershell
python scripts/precios.py --check
python scripts/validate_jsonld.py
python scripts/validate_worldcup_jsonld.py
python scripts/validate_seo_urls.py
.\scripts\validate-assets.ps1
```

## Cambios recientes

Últimos commits consultados con `git log` antes de esta actualización:

- `e8f2993` — `docs: actualiza política y rutas de campaña`
- `d9bc511` — `fix: retira afirmaciones de campaña corporativa`
- `50ab97a` — `fix: actualiza la atención por WhatsApp`
- `a417957` — `fix: unifica la política de cancelación`
- `ad0545d` — `docs: marca UTM del Mundial como histórico`
