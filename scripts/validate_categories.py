#!/usr/bin/env python3
"""اعتبارسنجی دسته و زیردسته‌ی پادکست‌ها با _data/categories.yml

  python3 scripts/validate_categories.py
  python3 scripts/validate_categories.py --stats
  python3 scripts/validate_categories.py --folder _drafts --include-unpublished
"""
import argparse, os, sys
from collections import Counter, defaultdict
from catlib import *

MAX_SUBS = 3
MIN_SUB_VISIBLE = 3

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", default="_podcasts")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--include-unpublished", action="store_true",
                    help="اعتبارسنجی پیش‌نویس‌های published:false هم انجام شود")
    a = ap.parse_args()

    cats = load_categories()
    cat_norm = {norm(c): c for c in cats}
    formats = []
    try:
        formats = load_yaml("_data/formats.yml") or []
    except FileNotFoundError:
        pass
    fmt_set = set(formats)

    errors, cc, sc, total, drafts = [], Counter(), Counter(), 0, 0
    category_files = defaultdict(list)
    for path in podcast_files(a.folder):
        total += 1
        name = os.path.relpath(path, ROOT)
        _, m, fm = read_front(path)
        if fm is None:
            errors.append(f"{name}: فرانت‌متر ندارد")
            continue
        # صفحه‌های مستقل داخل _podcasts (مثل /compass/) پادکست نیستند.
        if fm.get("permalink") and not fm.get("slug"):
            continue
        if fm.get("published") is False:
            drafts += 1
            if not a.include_unpublished:
                continue

        cat = fm.get("category")
        subs = fm.get("subcategories") or []
        if isinstance(subs, str):
            subs = [subs]
        elif not isinstance(subs, list):
            errors.append(f"{name}: subcategories باید فهرست باشد")
            subs = []

        if not cat or cat not in cats:
            hint = f" (منظورت «{cat_norm[norm(cat)]}» بود؟ فرق فقط در نگارش/نیم‌فاصله است)" if norm(cat) in cat_norm else ""
            errors.append(f"{name}: دسته‌ی «{cat or 'خالی'}» در categories.yml نیست{hint}")
            continue
        cc[cat] += 1
        category_files[cat].append((name, fm.get("title") or os.path.basename(path)))
        if len(subs) > MAX_SUBS:
            errors.append(f"{name}: بیش از {MAX_SUBS} زیردسته ({len(subs)})")
        if len(set(subs)) != len(subs):
            errors.append(f"{name}: زیردسته‌ی تکراری")
        allowed = cats[cat]
        allowed_norm = {norm(s): s for s in allowed}
        for s in subs:
            if s in allowed:
                sc[(cat, s)] += 1
            else:
                hint = f" (منظورت «{allowed_norm[norm(s)]}» بود؟)" if norm(s) in allowed_norm else ""
                other = [c for c, l in cats.items() if s in l]
                if other and not hint:
                    hint = f" (این زیردسته زیر «{other[0]}» تعریف شده، نه «{cat}»)"
                errors.append(f"{name}: زیردسته‌ی «{s}» زیر «{cat}» نیست{hint}")
        fmt = fm.get("format")
        if fmt and fmt_set and fmt not in fmt_set:
            errors.append(f"{name}: قالب «{fmt}» در formats.yml نیست")

    for e in errors:
        print("خطا:", e)
    print(f"\n{total} فایل بررسی شد ({drafts} پیش‌نویس شناسایی شد)، {len(errors)} خطا.")

    if a.stats:
        print("\n— شمارش دسته‌ها —")
        for c in cats:
            ncat = cc[c]
            print(f"{ncat:4d}  {c}")
            if ncat == 1:
                name, title = category_files[c][0]
                print(f"        تک‌عضوی: {title} — {name}")
            for s in cats[c]:
                n = sc[(c, s)]
                flag = "  ← خالی" if n == 0 else ("  ← کم‌جمعیت" if n < MIN_SUB_VISIBLE else "")
                print(f"        {n:3d}  {s}{flag}")
    sys.exit(1 if errors else 0)

if __name__ == "__main__":
    main()
