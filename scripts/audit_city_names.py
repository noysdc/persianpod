#!/usr/bin/env python3
"""Audit every podcast city field against the canonical map-city names."""
import argparse
import json
import re
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PODCASTS = ROOT / "_podcasts"
CITIES = ROOT / "_data" / "cities.yml"

ALIASES = {
    "Tehran": "تهران", "Mashhad": "مشهد", "Isfahan": "اصفهان", "Esfahan": "اصفهان",
    "Shiraz": "شیراز", "Tabriz": "تبریز", "Ahvaz": "اهواز", "Karaj": "کرج",
    "Qom": "قم", "Rasht": "رشت", "Kerman": "کرمان", "Yazd": "یزد",
    "Kish": "کیش", "Dubai": "دبی", "Doha": "دوحه", "Istanbul": "استانبول",
    "London": "لندن", "Berlin": "برلین", "Cologne": "کلن", "Frankfurt": "فرانکفورت",
    "Hamburg": "هامبورگ", "Paris": "پاریس", "Amsterdam": "آمستردام",
    "Stockholm": "استکهلم", "Vienna": "وین", "Rome": "رم", "Madrid": "مادرید",
    "Moscow": "مسکو", "Toronto": "تورنتو", "Montreal": "مونترال",
    "Vancouver": "ونکوور", "New York": "نیویورک", "Washington": "واشنگتن",
    "Los Angeles": "لس‌آنجلس", "San Jose": "سن‌خوزه", "Sydney": "سیدنی",
    "Melbourne": "ملبورن", "Tokyo": "توکیو", "Kuala Lumpur": "کوالالامپور",
    "Iran": "ایران", "Canada": "کانادا", "United States": "آمریکا",
    "USA": "آمریکا", "Germany": "آلمان", "United Kingdom": "انگلستان",
    "UK": "انگلستان", "England": "انگلستان", "France": "فرانسه",
    "Sweden": "سوئد", "Turkey": "ترکیه", "Türkiye": "ترکیه",
    "UAE": "امارات", "United Arab Emirates": "امارات", "Australia": "استرالیا",
}

def key(value):
    s = unicodedata.normalize("NFKC", str(value)).strip()
    s = s.replace("ي", "ی").replace("ى", "ی").replace("ك", "ک")
    s = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", s)
    s = s.replace("\u200c", "").replace("\u200f", "").replace("\u200e", "")
    s = re.sub(r"[\s\-_‐‑‒–—]+", "", s)
    return s.casefold()

def read_frontmatter(path):
    raw = path.read_text(encoding="utf-8")
    match = re.match(r"\A---\s*\r?\n(.*?)\r?\n---(?:\s*\r?\n|\Z)", raw, re.S)
    if not match:
        raise ValueError("front matter not found")
    value = yaml.safe_load(match.group(1)) or {}
    if not isinstance(value, dict):
        raise ValueError("front matter is not a YAML object")
    return value

def values(value):
    if value is None or value == "":
        return []
    return value if isinstance(value, list) else [value]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default="city-audit-report.json")
    args = parser.parse_args()

    rows = yaml.safe_load(CITIES.read_text(encoding="utf-8")) or []
    canonical = {key(row["name"]): str(row["name"]) for row in rows if isinstance(row, dict) and row.get("name")}
    aliases = {key(alias): target for alias, target in ALIASES.items()}
    files = sorted(PODCASTS.glob("*.md"))
    issues, parse_errors, values_checked = [], [], 0
    seen_values = {}

    for path in files:
        try:
            meta = read_frontmatter(path)
        except Exception as exc:
            parse_errors.append({"path": str(path.relative_to(ROOT)), "error": str(exc)})
            continue

        for field in ("city", "cities"):
            entries = values(meta.get(field))
            normalized_seen = set()
            for item in entries:
                if isinstance(item, dict):
                    item = item.get("name", "")
                if item is None or not str(item).strip():
                    continue
                value = str(item).strip()
                values_checked += 1
                seen_values[value] = seen_values.get(value, 0) + 1
                k = key(value)
                if k in normalized_seen:
                    issues.append({
                        "path": str(path.relative_to(ROOT)), "field": field,
                        "value": value, "suggestion": "مقدار تکراری در فهرست شهرها",
                        "kind": "duplicate"
                    })
                    continue
                normalized_seen.add(k)

                target = canonical.get(k) or aliases.get(k)
                if target:
                    if value != target:
                        issues.append({
                            "path": str(path.relative_to(ROOT)), "field": field,
                            "value": value, "suggestion": target, "kind": "noncanonical"
                        })
                else:
                    issues.append({
                        "path": str(path.relative_to(ROOT)), "field": field,
                        "value": value, "suggestion": None, "kind": "unknown"
                    })

    report = {
        "files_checked": len(files),
        "values_checked": values_checked,
        "unique_values": len(seen_values),
        "issues": issues,
        "parse_errors": parse_errors,
        "value_frequency": dict(sorted(seen_values.items(), key=lambda x: (-x[1], x[0]))),
    }
    out = ROOT / args.report
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Podcast files checked: {len(files)}")
    print(f"City values checked: {values_checked}")
    print(f"Distinct city values: {len(seen_values)}")
    print(f"Needs review/correction: {len(issues)}")
    print(f"Frontmatter parse errors: {len(parse_errors)}")
    print("City values: " + ", ".join(f"{name} ({count})" for name, count in sorted(seen_values.items())))
    for item in issues:
        suggestion = item.get("suggestion") or "MANUAL REVIEW"
        print(f"{item['kind']} | {item['path']} | {item['field']} | {item['value']} -> {suggestion}")
    for item in parse_errors:
        print(f"PARSE ERROR | {item['path']} | {item['error']}")
    return 1 if issues or parse_errors else 0

if __name__ == "__main__":
    raise SystemExit(main())
