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
    context_before=False,
):
    return {
        "archivo": file_path,
        "texto_viejo": old,
        "texto_nuevo": new_path,
        "estado": state,
        "linea_referencia": line_hint,
        "contexto": context,
        "contexto_previo": context_before,
    }


def build_replacements(policy):
    cancellation_es = policy["cancelacion"]["texto_sitio"]["es"]
    cancellation_en = policy["cancelacion"]["texto_sitio"]["en"]
    cancellation_es_body = cancellation_es.partition(": ")[2]
    cancellation_en_body = cancellation_en.partition(": ")[2]
    night_faq = policy["recargo_nocturno"]["faq_aeropuerto_zmg"]
    if not cancellation_es_body or not cancellation_en_body:
        raise ValueError("texto_sitio debe incluir el prefijo y separador ': '")

    replacements = [
        replacement(
            "index.html",
            "Cancelaciones: si cancelas con al menos 24 horas de anticipación, tu apartado no se reembolsa,\r\n"
            "                      pero se convierte en crédito para un tour o traslado futuro. Si cancelas con menos de 24 horas,\r\n"
            "                      el apartado se pierde. El uso del crédito está sujeto a disponibilidad.",
            cancellation_es,
            "confirmed",
            2968,
        ),
        replacement(
            "traslado-aeropuerto-guadalajara-arandas.html",
            "si cancelas con al menos 24 horas de anticipación, tu apartado no se\n"
            "                reembolsa, pero se convierte en crédito para un tour o traslado futuro. Si cancelas con menos de 24\n"
            "                horas, el apartado se pierde.",
            cancellation_es_body,
            "confirmed",
            404,
            context_before=True,
        ),
        replacement(
            "traslado-aeropuerto-los-altos-jalisco.html",
            "si cancelas con al menos 24 horas de anticipación, tu apartado no se\n"
            "                reembolsa, pero se convierte en crédito para un tour o traslado futuro. Si cancelas con menos de 24\n"
            "                horas, el apartado se pierde.",
            cancellation_es_body,
            "confirmed",
            506,
            context_before=True,
        ),
        replacement(
            "index-en.html",
            "Cancellations: if you cancel at least 24 hours in advance, your deposit is not refunded, but it\r\n"
            "                      becomes a credit toward a future tour or transfer. If you cancel with less than 24 hours' notice,\r\n"
            "                      the deposit is forfeited. Use of the credit is subject to availability.",
            cancellation_en,
            "confirmed",
            2956,
        ),
        replacement(
            "guadalajara-airport-transfer-arandas.html",
            "if you cancel at least 24 hours in advance, your deposit is not\r\n"
            "                refunded, but it becomes a credit toward a future tour or transfer. If you cancel with less than 24\r\n"
            "                hours' notice, the deposit is forfeited.",
            cancellation_en_body,
            "confirmed",
            404,
            context_before=True,
        ),
        replacement(
            "guadalajara-airport-transfer-los-altos-jalisco.html",
            "if you cancel at least 24 hours in advance, your deposit is not\r\n"
            "                refunded, but it becomes a credit toward a future tour or transfer. If you cancel with less than 24\r\n"
            "                hours' notice, the deposit is forfeited.",
            cancellation_en_body,
            "confirmed",
            506,
            context_before=True,
        ),
        replacement(
            "airport-transfer.html",
            "Traslados de madrugada disponibles; la tarifa es distinta, consúltala por WhatsApp.",
            night_faq["es"],
            "confirmed",
            298,
            context=True,
        ),
        replacement(
            "airport-transfer-en.html",
            "Late-night and early-morning transfers are available at a different rate; ask via WhatsApp.",
            night_faq["en"],
            "confirmed",
            306,
            context=True,
        ),
    ]
    return replacements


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


def print_context_before(file_path, text, offset, count=2):
    line = line_for_offset(text, offset)
    lines = text.splitlines()
    start = max(1, line - count)
    print(f"  Contexto previo ({count} líneas) y prefijo del ancla:")
    for number in range(start, line):
        print(f"    {file_path}:{number}: {lines[number - 1]}")
    line_start = text.rfind("\n", 0, offset) + 1
    prefix = text[line_start:offset]
    print(f"    {file_path}:{line} [prefijo previo al ancla]: {prefix!r}")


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

    try:
        replacements = build_replacements(policy)
    except (KeyError, ValueError) as error:
        print(f"ERROR: politicas.json no contiene los textos requeridos: {error}", file=sys.stderr)
        return 1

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
        try:
            original_texts[file_path] = data.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            print(f"ERROR: {file_path} no es UTF-8 válido: {error}", file=sys.stderr)
            return 1
        original_bytes[file_path] = data

    print("Modo: " + ("--apply" if applying else "--dry-run"))
    print(f"Entradas explícitas: {len(replacements)}")

    anchor_errors = []
    located = []
    for item in replacements:
        raw = original_bytes[item["archivo"]]
        old_bytes = item["texto_viejo"].encode("utf-8")
        count = raw.count(old_bytes)
        offset = raw.find(old_bytes) if count else -1
        line = raw[:offset].count(b"\n") + 1 if offset >= 0 else item["linea_referencia"]
        located.append((item, line, count, offset))
        if count != 1:
            anchor_errors.append((item["archivo"], line, count))

    if anchor_errors:
        print("ERROR: anclas que no aparecen exactamente una vez; no se escribió nada.")
        for file_path, line, count in anchor_errors:
            print(f"{file_path}:{line} [ANCHOR_COUNT] coincidencias={count}; esperado=1")
        return 1

    for item, line, _, offset in located:
        print(f'{item["archivo"]}:{line} [{item["estado"]}]')
        print(f'  texto_viejo={item["texto_viejo"]!r}')
        print(f'  texto_nuevo={item["texto_nuevo"]!r}')
        if item["contexto_previo"]:
            text_offset = len(
                original_bytes[item["archivo"]][:offset].decode("utf-8-sig")
            )
            print_context_before(
                item["archivo"], original_texts[item["archivo"]], text_offset
            )
        if item["contexto"]:
            print_context(
                item["archivo"], original_texts[item["archivo"]], line
            )

    staged = {}
    post_errors = []
    replacements_by_file = {}
    for item, _, _, _ in located:
        replacements_by_file.setdefault(item["archivo"], []).append(item)

    for file_path, file_replacements in replacements_by_file.items():
        original = original_bytes[file_path]
        result = original
        confirmed = [
            item for item in file_replacements if item["estado"] == "confirmed"
        ]
        for item in confirmed:
            result = result.replace(
                item["texto_viejo"].encode("utf-8"),
                item["texto_nuevo"].encode("utf-8"),
                1,
            )
        staged[file_path] = result

        lowered = result.lower()
        for prohibited in (
            b"cancelaciones: cancelaciones:",
            b"cancellations: cancellations:",
            b"..",
        ):
            if prohibited in lowered:
                post_errors.append(
                    (file_path, "POST_REPLACEMENT_TEXT", prohibited.decode("ascii"))
                )

        for item in confirmed:
            new_bytes = item["texto_nuevo"].encode("utf-8")
            new_count = result.count(new_bytes)
            if new_count != 1:
                post_errors.append(
                    (file_path, "NEW_TEXT_COUNT", f"{new_count}; esperado=1")
                )

        had_bom = original.startswith(b"\xef\xbb\xbf")
        has_bom = result.startswith(b"\xef\xbb\xbf")
        if had_bom != has_bom:
            post_errors.append((file_path, "BOM_CHANGED", f"{had_bom} -> {has_bom}"))

        try:
            validate_jsonld(file_path, result.decode("utf-8-sig"))
        except (UnicodeDecodeError, ValueError) as error:
            post_errors.append((file_path, "JSONLD_INVALID", str(error)))

    if post_errors:
        print("ERROR: falló una validación posterior; no se escribió ningún archivo.")
        for file_path, rule, detail in post_errors:
            print(f"{file_path} [{rule}] {detail}")
        return 1

    if not applying:
        print("Validaciones previas: anclas únicas, texto nuevo único, texto sin contradicciones, JSON-LD válido, BOM y bytes de línea preservables.")
        print("Dry-run: no se escribió ningún archivo.")
        return 0

    writes = {}
    pairs = redirect_pairs(ROOT)
    updated_files = [
        file_path
        for file_path, file_replacements in replacements_by_file.items()
        if any(item["estado"] == "confirmed" for item in file_replacements)
    ]
    for file_path in updated_files:
        result = staged[file_path]
        source_path = (ROOT / file_path).resolve()
        writes[source_path] = result

        counterpart = pairs.get(source_path)
        if counterpart is not None and counterpart.is_file():
            writes[counterpart] = result

    for path, data in writes.items():
        path.write_bytes(data)
    print(f"Aplicados {len(updated_files)} archivo(s) HTML confirmado(s).")
    print(f"Archivos escritos, incluidas copias existentes: {len(writes)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
