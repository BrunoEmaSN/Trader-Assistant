from __future__ import annotations

import re

LABELS = {
    "earnings": "resultados",
    "regulacion": "regulación/exportaciones",
    "evento_corporativo": "evento corporativo",
    "reporte_periodico": "reporte periódico",
    "macro": "macro",
    "analistas": "analistas",
    "competencia": "competencia",
    "producto": "producto/negocio",
    "insiders": "insiders",
    "otros": "otros",
}


def _compile(terms: tuple[str, ...]) -> re.Pattern:
    return re.compile(r"\b(?:" + "|".join(re.escape(t) for t in terms) + r")\b", re.I)


# El orden importa: gana la primera categoría que coincide.
_RULES: list[tuple[str, re.Pattern]] = [
    ("earnings", _compile(("earnings", "revenue", "guidance", "outlook", "quarterly results", "eps", "fiscal"))),
    ("regulacion", _compile(("export", "export controls", "restriction", "restrictions", "license", "antitrust",
                             "investigation", "subpoena", "ban", "tariff", "tariffs", "sanction", "sanctions",
                             "regulator", "ftc", "doj", "commerce department"))),
    ("analistas", _compile(("upgrade", "downgrade", "price target", "analyst", "initiates", "reiterates",
                            "rating", "overweight", "underweight"))),
    ("macro", _compile(("fed", "fomc", "inflation", "cpi", "interest rate", "rate cut", "rate hike",
                        "treasury", "jobs report", "payrolls"))),
    ("competencia", _compile(("amd", "intel", "broadcom", "tpu", "huawei", "competitor", "rival", "asic"))),
    ("producto", _compile(("blackwell", "rubin", "h100", "h200", "gb200", "launch", "unveils", "announces",
                           "data center", "gpu", "cuda", "partnership", "deal"))),
]


def classify_text(*parts: str) -> str:
    text = " ".join(p for p in parts if p)
    for category, pattern in _RULES:
        if pattern.search(text):
            return category
    return "otros"


def classify_filing(form: str, items: str = "") -> str:
    f = (form or "").upper().strip()
    if f in ("10-Q", "10-K"):
        return "reporte_periodico"
    if f == "4":
        return "insiders"
    if f.startswith("8-K"):
        return "earnings" if "2.02" in (items or "") else "evento_corporativo"
    return "otros"
