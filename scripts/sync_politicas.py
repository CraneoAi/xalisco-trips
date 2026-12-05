#!/usr/bin/env python3
"""Propone o aplica reemplazos literales de copy usando politicas.json."""
import argparse
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def replacement(
    file_path,
    old,
    new_path,
    state,
    line_hint,
    context=False,
    avoid_double_period=False,
):
    return {
        "archivo": file_path,
        "texto_viejo": old,
        "texto_nuevo": new_path,
        "estado": state,
        "linea_referencia": line_hint,
        "contexto": context,
        "evitar_punto_doble": avoid_double_period,
    }


def build_replacements(policy):
    footer_es = policy["atencion"]["footer_horario"]["es"]
    footer_en = policy["atencion"]["footer_horario"]["en"]
    cta_es = policy["atencion"]["cta_whatsapp"]["es"]
    tagline_en = policy["atencion"]["tagline_respuesta"]["en"]
    cancellation_es = policy["cancelacion"]["texto_sitio"]["es"]
    cancellation_en = policy["cancelacion"]["texto_sitio"]["en"]
    night_faq = policy["recargo_nocturno"]["faq_aeropuerto_zmg"]

    replacements = [
        replacement(
            "index.html",
            "🕒 Lun-Dom 7:00-22:00",
            footer_es,
            "confirmed",
            3365,
        ),
        replacement(
            "index-en.html",
            "🕒 Mon-Sun 7:00 AM–10:00 PM",
            footer_en,
            "confirmed",
            3365,
        ),
        replacement(
            "blog/index.html",
            "🕒 Lun-Dom 7:00-22:00",
            footer_es,
            "confirmed",
            597,
        ),
        replacement(
            "en/blog/index.html",
            "🕒 Mon-Sun 7:00-22:00",
            footer_en,
            "confirmed",
            595,
        ),
        replacement(
            "index.html",
            "Respuesta garantizada en\r\n              Atención por WhatsApp las 24 horas",
            cta_es,
            "confirmed",
            3123,
            avoid_double_period=True,
        ),
        replacement(
            "index-en.html",
            "15-min response time",
            tagline_en,
            "confirmed",
            3067,
        ),
        replacement(
            "index.html",
            "Cancelaciones: si cancelas con al menos 24 horas de anticipación, tu apartado no se reembolsa,\r\n"
            "                      pero se convierte en crédito para un tour o traslado futuro. Si cancelas con menos de 24 horas,\r\n"
            "                      el apartado se pierde. El uso del crédito está sujeto a disponibilidad.",
            cancellation_es,
            "review",
            2968,
        ),
        replacement(
            "traslado-aeropuerto-guadalajara-arandas.html",
            "si cancelas con al menos 24 horas de anticipación, tu apartado no se\n"
            "                reembolsa, pero se convierte en crédito para un tour o traslado futuro. Si cancelas con menos de 24\n"
            "                horas, el apartado se pierde.",
            cancellation_es,
            "review",
            404,
        ),
        replacement(
            "traslado-aeropuerto-los-altos-jalisco.html",
            "si cancelas con al menos 24 horas de anticipación, tu apartado no se\n"
            "                reembolsa, pero se convierte en crédito para un tour o traslado futuro. Si cancelas con menos de 24\n"
            "                horas, el apartado se pierde.",
            cancellation_es,
            "review",
            506,
        ),
        replacement(
            "index-en.html",
            "Cancellations: if you cancel at least 24 hours in advance, your deposit is not refunded, but it\r\n"
            "                      becomes a credit toward a future tour or transfer. If you cancel with less than 24 hours' notice,\r\n"
            "                      the deposit is forfeited. Use of the credit is subject to availability.",
            cancellation_en,
            "review",
            2956,
        ),
        replacement(
            "guadalajara-airport-transfer-arandas.html",
            "if you cancel at least 24 hours in advance, your deposit is not\r\n"
            "                refunded, but it becomes a credit toward a future tour or transfer. If you cancel with less than 24\r\n"
            "                hours' notice, the deposit is forfeited.",
            cancellation_en,
            "review",
            404,
        ),
        replacement(
            "guadalajara-airport-transfer-los-altos-jalisco.html",
            "if you cancel at least 24 hours in advance, your deposit is not\r\n"
            "                refunded, but it becomes a credit toward a future tour or transfer. If you cancel with less than 24\r\n"
            "                hours' notice, the deposit is forfeited.",
            cancellation_en,
            "review",
            506,
        ),
        replacement(
            "airport-transfer.html",
            "Traslados de madrugada disponibles; la tarifa es distinta, consúltala por WhatsApp.",
            night_faq["es"],
            "review",
            298,
            context=True,
        ),
        replacement(
            "airport-transfer-en.html",
            "Late-night and early-morning transfers are available at a different rate; ask via WhatsApp.",
            night_faq["en"],
            "review",
            306,
            context=True,
        ),
    ]
    return replacements


def short(text, limit=160):
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        return text[: limit - 3].rstrip() + "..."
    return text


def line_for_offset(text, offset):
    return text.count("\n", 0, offset) + 1


def jsonld_blocks(text):
    pattern = re.compile(
        r"<script\b(?=[^>]*\btype\s*=\s*['\"]application/ld\+json['\"])[^>]*>"
        r"(.*?)</script\s*>",
        re.IGNORECASE | re.DOTALL,
    )
    return list(pattern.finditer(text))


def validate_jsonld(file_path, text):
    for index, match in enumerate(jsonld_blocks(text), 1):
        try:
            json.loads(match.group(1))
        except json.JSONDecodeError as error:
            line = line_for_offset(text, match.start())
            raise ValueError(
                f"{file_path}:{line} JSON-LD bloque {index}: {error}"
            ) from error


def cumbre_search(replacements, original_texts):
    findings = []
    for item in replacements:
        text = original_texts[item["archivo"]]
        for block in jsonld_blocks(text):
            start = 0
            while True:
                offset = text.find(item["texto_viejo"], block.start(), block.end())
                if offset < 0:
                    break
                findings.append(
                    (
                        item["archivo"],
                        line_for_offset(text, offset),
                        item["texto_viejo"],
                        item["texto_nuevo"],
                        item["estado"],
                    )
                )
                start = offset + len(item["texto_viejo"])
                if start >= block.end():
                    break
    return findings


def redirect_pairs(root):
    redirect_file = root / "_redirects"
    if not redirect_file.is_file():
        return {}
    pairs = {}
    for line in redirect_file.read_text(encoding="utf-8-sig").splitlines():
        parts = line.split()
        if (
            len(parts) >= 3
            and parts[2] == "301"
            and parts[0].startswith("/")
            and parts[0].lower().endswith(".html")
            and parts[1].startswith("/")
            and not parts[1].endswith("/")
            and not Path(parts[1]).suffix
        ):
            source = (root / parts[0].lstrip("/")).resolve()
            target = (root / parts[1].lstrip("/")).resolve()
            pairs[source] = target
    return pairs


def print_context(file_path, text, line, radius=3):
    lines = text.splitlines()
    start = max(1, line - radius)
    end = min(len(lines), line + radius)
    print(f"  Contexto ±{radius} líneas:")
    for number in range(start, end + 1):
        print(f"    {file_path}:{number}: {lines[number - 1]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="muestra cambios sin escribir")
    mode.add_argument("--apply", action="store_true", help="aplica solo entradas confirmed")
    args = parser.parse_args()
    applying = args.apply

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    policy_path = ROOT / "politicas.json"
    try:
        policy = json.loads(policy_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as error:
        print(f"ERROR: no se pudo leer politicas.json: {error}", file=sys.stderr)
        return 1

    replacements = build_replacements(policy)
    original_texts = {}
    original_bytes = {}
    for item in replacements:
        file_path = item["archivo"]
        if file_path in original_texts:
            continue
        path = ROOT / file_path
        try:
            data = path.read_bytes()
        except OSError as error:
            print(f"ERROR: no se pudo leer {file_path}: {error}", file=sys.stderr)
            return 1
        original_bytes[file_path] = data
        original_texts[file_path] = data.decode("utf-8-sig")

    print("Modo: " + ("--apply" if applying else "--dry-run"))
    print(f"Entradas explícitas: {len(replacements)}")

    anchor_errors = []
    located = []
    for item in replacements:
        text = original_texts[item["archivo"]]
        count = text.count(item["texto_viejo"])
        offset = text.find(item["texto_viejo"]) if count else -1
        line = line_for_offset(text, offset) if offset >= 0 else item["linea_referencia"]
        located.append((item, line, count))
        if count != 1:
            anchor_errors.append((item["archivo"], line, count))
        elif item["evitar_punto_doble"]:
            after_anchor = text[offset + len(item["texto_viejo"]) :]
            next_character = after_anchor[:1]
            if next_character == "." and item["texto_nuevo"].endswith("."):
                item["texto_nuevo"] = item["texto_nuevo"][:-1]
            item["caracter_despues_ancla"] = repr(next_character)

    if anchor_errors:
        print("ERROR: anclas que no aparecen exactamente una vez; no se escribió nada.")
        for file_path, line, count in anchor_errors:
            print(f"{file_path}:{line} [ANCHOR_COUNT] coincidencias={count}; esperado=1")
        return 1

    for item, line, _ in located:
        if item["evitar_punto_doble"]:
            print(
                f'{item["archivo"]}:{line} [PUNCTUATION_GUARD] '
                f'carácter siguiente al ancla={item["caracter_despues_ancla"]}'
            )
        if item["estado"] == "review":
            print(
                f'{item["archivo"]}:{line} [review]\n'
                f'  texto_viejo={item["texto_viejo"]!r}\n'
                f'  texto_nuevo={item["texto_nuevo"]!r}'
            )
        else:
            print(
                f'{item["archivo"]}:{line} [confirmed] '
                f'{short(item["texto_viejo"])} -> {short(item["texto_nuevo"])}'
            )
        if item["contexto"]:
            print_context(
                item["archivo"], original_texts[item["archivo"]], line
            )

    jsonld_duplicates = cumbre_search(replacements, original_texts)
    if jsonld_duplicates:
        print("Coincidencias adicionales dentro de JSON-LD:")
        for file_path, line, old, new, state in jsonld_duplicates:
            if state == "review":
                print(
                    f"{file_path}:{line} [review]\n"
                    f"  texto_viejo={old!r}\n"
                    f"  texto_nuevo={new!r}"
                )
            else:
                print(f"{file_path}:{line} [{state}] {short(old)} -> {short(new)}")
    else:
        print("Coincidencias adicionales dentro de JSON-LD: ninguna")

    if not applying:
        print("Dry-run: no se escribió ningún archivo.")
        return 0

    updated = {}
    for item, _, _ in located:
        if item["estado"] != "confirmed":
            continue
        file_path = item["archivo"]
        text = updated.get(file_path, original_texts[file_path])
        updated[file_path] = text.replace(
            item["texto_viejo"], item["texto_nuevo"], 1
        )

    writes = {}
    pairs = redirect_pairs(ROOT)
    for file_path, text in updated.items():
        validate_jsonld(file_path, text)
        source_path = (ROOT / file_path).resolve()
        had_bom = original_bytes[file_path].startswith(b"\xef\xbb\xbf")
        encoded = text.encode("utf-8")
        if had_bom:
            encoded = b"\xef\xbb\xbf" + encoded
        writes[source_path] = encoded

        counterpart = pairs.get(source_path)
        if counterpart is not None and counterpart.is_file():
            writes[counterpart] = encoded

    for path, data in writes.items():
        path.write_bytes(data)
    print(f"Aplicados {len(updated)} archivo(s) HTML confirmado(s).")
    print(f"Archivos escritos, incluidas copias existentes: {len(writes)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
