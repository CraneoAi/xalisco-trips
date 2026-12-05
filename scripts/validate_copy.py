#!/usr/bin/env python3
"""Valida que el copy publicado concuerde con politicas.json, sin modificar archivos."""
import argparse
import fnmatch
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__"}


class CopyTextParser(HTMLParser):
    """Extrae texto visible, metadatos de copy y JSON-LD con sus lineas."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self.skip_tag = None
        self.schema_script = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "style"}:
            self.schema_script = (
                tag == "script"
                and attrs.get("type", "").lower() == "application/ld+json"
            )
            if not self.schema_script:
                self.skip_tag = tag
        if not self.skip_tag:
            if tag == "meta" and attrs.get("content"):
                self.items.append((self.getpos()[0], attrs["content"]))
            for name in ("alt", "title", "aria-label"):
                if attrs.get(name):
                    self.items.append((self.getpos()[0], attrs[name]))

    def handle_endtag(self, tag):
        if self.skip_tag == tag:
            self.skip_tag = None
        if tag == "script":
            self.schema_script = False

    def handle_data(self, data):
        if not self.skip_tag or self.schema_script:
            self.items.append((self.getpos()[0], data))


def compact(text, limit=120):
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    if len(text) > limit:
        return text[: limit - 3].rstrip() + "..."
    return text


def add_finding(findings, level, path, line, rule, fragment):
    findings.append((path, line, level, rule, compact(fragment)))


def visible_content(source):
    parser = CopyTextParser()
    parser.feed(source)
    return parser.items


def cumbre_is_allowlisted(path, patterns):
    name = path.name.casefold()
    return any(fnmatch.fnmatchcase(name, pattern.casefold()) for pattern in patterns)


def parse_redirect_pairs(root):
    redirect_file = root / "_redirects"
    pairs = []
    if not redirect_file.is_file():
        return pairs

    for line_number, raw_line in enumerate(
        redirect_file.read_text(encoding="utf-8-sig").splitlines(), 1
    ):
        parts = raw_line.split()
        if (
            len(parts) < 3
            or parts[2] != "301"
            or not re.fullmatch(r"/.+\.html", parts[0], re.IGNORECASE)
            or not parts[1].startswith("/")
            or parts[1].endswith("/")
            or Path(parts[1]).suffix
        ):
            continue
        source = root / unquote(parts[0].lstrip("/"))
        target = root / unquote(parts[1].lstrip("/"))
        if not source.is_file():
            continue
        pairs.append((source, target, line_number, parts[0], parts[1]))
    return pairs


def extensionless_redirect_files(root):
    redirect_file = root / "_redirects"
    if not redirect_file.is_file():
        return

    for line_number, raw_line in enumerate(
        redirect_file.read_text(encoding="utf-8-sig").splitlines(), 1
    ):
        parts = raw_line.split()
        if (
            len(parts) < 3
            or parts[2] != "301"
            or not parts[0].startswith("/")
            or parts[0].endswith("/")
            or Path(parts[0]).suffix
        ):
            continue
        source = root / unquote(parts[0].lstrip("/"))
        if source.is_file() and not Path(str(source) + ".html").is_file():
            yield line_number, parts[0]


def collect_pending(value, prefix=""):
    if isinstance(value, dict):
        if value.get("pendiente") is True:
            yield prefix or "$"
        for key, child in value.items():
            if key != "pendiente":
                next_prefix = f"{prefix}.{key}" if prefix else key
                yield from collect_pending(child, next_prefix)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from collect_pending(child, f"{prefix}[{index}]")


def pending_line_numbers(text):
    return [
        line_number
        for line_number, line in enumerate(text.splitlines(), 1)
        if re.search(r'"pendiente"\s*:\s*true\b', line)
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="termina con exit code 1 si hay errores o avisos",
    )
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    policy_path = ROOT / "politicas.json"
    try:
        policy_text = policy_path.read_text(encoding="utf-8-sig")
        policies = json.loads(policy_text)
    except (OSError, json.JSONDecodeError) as error:
        print(f"ERROR: no se pudo leer politicas.json: {error}", file=sys.stderr)
        return 1

    html_files = sorted(
        path
        for path in ROOT.rglob("*.html")
        if not any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts)
    )
    errors = []
    warnings = []
    information = []
    print(f"Validando copy de {len(html_files)} archivos HTML (solo lectura).")

    guarantee_re = re.compile(
        r"\b(?:"
        r"guaranteed\s+response|response.{0,40}guaranteed|"
        r"guarantee.{0,40}(?:response|attention)|"
        r"(?:respuesta|atenci[oó]n).{0,40}garant(?:iz\w*|[ií]a)|"
        r"garant(?:iz\w*|[ií]a).{0,40}(?:respuesta|atenci[oó]n)"
        r")\b",
        re.IGNORECASE,
    )
    negated_guarantee_re = re.compile(
        r"\b(?:no|not|never|sin)\b.{0,25}\b(?:garantiz\w*|guarantee\w*|promet\w*|promise\w*)\b",
        re.IGNORECASE,
    )
    free_cancellation_re = re.compile(
        r"cancelaci[oó]n\s+gratuita|free\s+cancellation", re.IGNORECASE
    )
    limited_hours_re = re.compile(
        r"\b0?7\s*[:.]\s*00\s*(?:-|–|—|a\b|to\b)\s*22\s*[:.]\s*00\b|"
        r"\b0?7\s*[:.]\s*00\s*(?:a\.?\s*m\.?)\s*(?:-|–|—|a\b|to\b)\s*"
        r"10\s*[:.]\s*00\s*(?:p\.?\s*m\.?)",
        re.IGNORECASE,
    )
    guaranteed_time_re = re.compile(
        r"\b15\s*[-–— ]?\s*(?:min(?:ute)?s?|minutes?)\b", re.IGNORECASE
    )
    response_context_re = re.compile(
        r"response\s*time|time\s*to\s*respond|respond.{0,25}(?:minute|min)|"
        r"respuesta.{0,35}(?:minuto|min)|(?:minuto|min).{0,35}respuesta",
        re.IGNORECASE,
    )
    forty_eight_re = re.compile(
        r"\b48\s*(?:\+|hours?\b|hrs?\b|horas?\b)", re.IGNORECASE
    )
    night_re = re.compile(
        r"nocturn\w*|night|overnight|late[- ]night|madrugada|"
        r"early[- ]morning",
        re.IGNORECASE,
    )
    different_rate_re = re.compile(
        r"tarifa.{0,60}(?:distinta|diferente)|"
        r"(?:distinta|diferente).{0,60}tarifa|"
        r"(?:different|separate).{0,35}rate|rate.{0,35}(?:different|separate)",
        re.IGNORECASE,
    )
    no_night_charge_re = re.compile(
        r"sin\s+(?:cargo|recargo)\s+(?:adicional\s+)?nocturn\w*|"
        r"no\s+(?:extra\s+|additional\s+)?(?:night\s+)?(?:charge|surcharge)"
        r"(?:\s+(?:for|during|on)\s+(?:the\s+)?(?:night|late[- ]night|overnight))?|"
        r"no\s+night\s+(?:charge|surcharge)",
        re.IGNORECASE,
    )
    refund_absolute_re = re.compile(
        r"\bno\s+(?:se\s+)?(?:reembols\w*|devoluci\w*)|"
        r"\bno\s+refunds?\b|\bnon[- ]refundable\b|"
        r"\brefunds?\s+(?:are\s+)?not\s+(?:given|available|provided)\b",
        re.IGNORECASE,
    )
    xalisco_exception_re = re.compile(
        r"(?:si|if)\s+xalisco\s+trips\s+(?:cancela|cancels|cannot provide|"
        r"no puede prestar)",
        re.IGNORECASE,
    )
    clip_link_re = re.compile(
        r"https?://[^\s\"'<>]*clip\.mx[^\s\"'<>]*", re.IGNORECASE
    )

    confirmed = set(policies.get("clip", {}).get("links_vigentes", []))
    pending = set(policies.get("clip", {}).get("links_por_confirmar", []))
    retired = set(policies.get("clip", {}).get("links_retirados", []))
    cumbre_allowlist = policies.get("cumbre", {}).get("allowlist", [])

    for path in html_files:
        relpath = path.relative_to(ROOT).as_posix()
        try:
            source = path.read_text(encoding="utf-8-sig")
        except OSError as error:
            add_finding(errors, "ERROR", relpath, 1, "E_HTML_READ", str(error))
            continue

        visible_items = visible_content(source)
        visible_text = " ".join(text for _, text in visible_items)
        visible_lower = visible_text.casefold()

        for line_number, line in enumerate(source.splitlines(), 1):
            if guarantee_re.search(line) and not negated_guarantee_re.search(line):
                add_finding(
                    errors,
                    "ERROR",
                    relpath,
                    line_number,
                    "E_RESPONSE_GUARANTEE",
                    line,
                )
            if free_cancellation_re.search(line):
                add_finding(
                    errors,
                    "ERROR",
                    relpath,
                    line_number,
                    "E_FREE_CANCELLATION",
                    line,
                )
            if limited_hours_re.search(line):
                add_finding(
                    errors,
                    "ERROR",
                    relpath,
                    line_number,
                    "E_HOURS_24H",
                    line,
                )

            for match in guaranteed_time_re.finditer(line):
                if response_context_re.search(line):
                    add_finding(
                        warnings,
                        "WARNING",
                        relpath,
                        line_number,
                        "W_RESPONSE_15_MIN",
                        line,
                    )
                    break

            for match in forty_eight_re.finditer(line):
                start = max(0, match.start() - 60)
                end = min(len(line), match.end() + 60)
                add_finding(
                    warnings,
                    "WARNING",
                    relpath,
                    line_number,
                    "W_48_HOURS",
                    line[start:end],
                )

            for url in clip_link_re.findall(line):
                url = html.unescape(url).rstrip(".,;:!?)]}")
                if url in retired:
                    add_finding(
                        errors,
                        "ERROR",
                        relpath,
                        line_number,
                        "E_CLIP_RETIRED",
                        url,
                    )
                elif url not in confirmed and url not in pending:
                    add_finding(
                        errors,
                        "ERROR",
                        relpath,
                        line_number,
                        "E_CLIP_UNLISTED",
                        url,
                    )
                elif url in pending:
                    add_finding(
                        warnings,
                        "WARNING",
                        relpath,
                        line_number,
                        "W_CLIP_PENDING",
                        url,
                    )

        if not cumbre_is_allowlisted(path, cumbre_allowlist):
            for line_number, text in visible_items:
                if re.search(r"\bcumbre\b|iberoamericana", text, re.IGNORECASE):
                    add_finding(
                        errors,
                        "ERROR",
                        relpath,
                        line_number,
                        "E_CUMBRE_OUTSIDE_ALLOWLIST",
                        text,
                    )

        page_night_and_rate = (
            night_re.search(visible_lower) and different_rate_re.search(visible_lower)
        )
        no_night_lines = [
            (line_number, line)
            for line_number, line in enumerate(source.splitlines(), 1)
            if no_night_charge_re.search(line)
        ]
        if page_night_and_rate and no_night_lines:
            for line_number, line in no_night_lines:
                add_finding(
                    errors,
                    "ERROR",
                    relpath,
                    line_number,
                    "E_NIGHT_RATE_CONTRADICTION",
                    line,
                )

        is_altos = bool(re.search(r"los-altos|arandas", path.name, re.IGNORECASE))
        if is_altos:
            for line_number, line in no_night_lines:
                add_finding(
                    errors,
                    "ERROR",
                    relpath,
                    line_number,
                    "E_ALTOS_NO_NIGHT_CHARGE",
                    line,
                )

        if not xalisco_exception_re.search(visible_text):
            for match in refund_absolute_re.finditer(source):
                line_number = source.count("\n", 0, match.start()) + 1
                add_finding(
                    warnings,
                    "WARNING",
                    relpath,
                    line_number,
                    "W_ABSOLUTE_NO_REFUND",
                    source[max(0, match.start() - 55) : match.end() + 55],
                )

    for source, target, line_number, source_route, target_route in parse_redirect_pairs(ROOT):
        if not source.is_file() or not target.is_file():
            information.append(
                (
                    "_redirects",
                    line_number,
                    "INFO",
                    "I_PAIR_NO_EXTENSIONLESS_FILE",
                    f"{source_route} -> {target_route}; sin contraparte física, no falla",
                )
            )
            continue
        if source.read_bytes() != target.read_bytes():
            add_finding(
                errors,
                "ERROR",
                source.relative_to(ROOT).as_posix(),
                1,
                "E_PAIR_BYTE_MISMATCH",
                f"difiere byte a byte de {target.relative_to(ROOT).as_posix()}",
            )

    for line_number, route in extensionless_redirect_files(ROOT):
        information.append(
            (
                "_redirects",
                line_number,
                "INFO",
                "I_EXTENSIONLESS_NO_HTML",
                f"{route}; archivo sin extensión sin contraparte .html",
            )
        )

    pending_paths = list(collect_pending(policies))
    pending_lines = pending_line_numbers(policy_text)
    for index, field_path in enumerate(pending_paths):
        line_number = pending_lines[index] if index < len(pending_lines) else 1
        add_finding(
            warnings,
            "WARNING",
            "politicas.json",
            line_number,
            "W_PENDING_POLICY",
            field_path,
        )

    all_findings = errors + warnings + information
    all_findings.sort(key=lambda item: (item[0].casefold(), item[1], item[3], item[4]))
    if all_findings:
        print("\nHallazgos:")
        for file_path, line_number, level, rule, fragment in all_findings:
            print(f"{file_path}:{line_number} [{rule}] {fragment}")
    else:
        print("\nSin hallazgos.")

    print("\nCampos pendientes:")
    if pending_paths:
        for field_path in pending_paths:
            print(f"- {field_path}")
    else:
        print("- ninguno")

    failures = bool(errors or (args.strict and warnings))
    print(
        f"\nResumen: {len(html_files)} HTML; {len(errors)} error(es), "
        f"{len(warnings)} aviso(s), {len(information)} informativo(s)."
    )
    if args.strict and warnings and not errors:
        print("Modo --strict: los avisos hacen fallar la validación.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
