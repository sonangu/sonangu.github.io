#!/usr/bin/env python3
"""data/publications.json + data/curations.json -> supabase/seed.sql (2026-12-18)

    2026-11-21 초안은 publications·books·courses로 나눠 담았으나, 실제 홈페이지 데이터는
    data/publications.json 한 목록(저서는 kind='book')이므로 ys_publications 한 표에 그대로 담는다.
    연구노트·추천 글은 data/curations.json -> ys_curations.

    이미 들어 있는 행은 덮어쓰지 않는다(on conflict do nothing) — 교수님이 Supabase에서
    고친 내용을 다시 심을 때 지우지 않기 위해서다.
"""
import json, pathlib

base = pathlib.Path(__file__).resolve().parent.parent          # sites/leeyongseung
here = pathlib.Path(__file__).resolve().parent                  # sites/leeyongseung/supabase
pubs = json.loads((base / "data" / "publications.json").read_text(encoding="utf-8"))["items"]
cur = json.loads((base / "data" / "curations.json").read_text(encoding="utf-8"))
curs = cur.get("items") or []

ADMIN_EMAIL = "yiyongseung@gmail.com"


def q(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def j(v):
    """jsonb 값"""
    return q(json.dumps(v, ensure_ascii=False)) + "::jsonb"


def arr(v):
    if not v:
        return "'{}'::text[]"
    return "array[" + ",".join(q(x) for x in v) + "]::text[]"


# ---- ys_publications ----
MAP = {
    "tz": "t_zh", "absEn": "abs_en", "absZh": "abs_zh", "pdf": "pdf_url",
    "pdfEn": "pdf_en_url", "pdfZh": "pdf_zh_url", "slidesPdf": "slides_pdf",
    "slidesUrl": "slides_url", "pinBottom": "pin_bottom", "noZh": "no_zh",
    "pdfKoTrans": "pdf_ko_trans", "pdfEnOriginal": "pdf_en_original",
    "pdfEnTrans": "pdf_en_trans", "pdfZhTrans": "pdf_zh_trans",
}
PUB_COLS = ["id", "kind", "year", "month", "grade", "t", "te", "t_zh", "a", "v", "ve", "vol",
            "pages", "doi", "kci", "dbpia", "isbn", "riss", "abs", "abs_en", "abs_zh", "langs",
            "pdf_url", "pdf_en_url", "pdf_zh_url", "cover", "slides_pdf", "slides_url",
            "pin_bottom", "no_zh", "pdf_ko_trans", "pdf_en_original", "pdf_en_trans",
            "pdf_zh_trans", "extra", "hidden", "sort"]
PUB_ARRAY = {"a", "langs"}
PUB_BOOL = {"pin_bottom", "no_zh", "pdf_ko_trans", "pdf_en_original", "pdf_en_trans",
            "pdf_zh_trans", "hidden"}
PUB_JSON = {"extra"}
KNOWN = set(MAP.values()) | {"id", "kind", "year", "month", "grade", "t", "te", "a", "v", "ve",
                             "vol", "pages", "doi", "kci", "dbpia", "isbn", "riss", "abs", "langs",
                             "cover"}


def pub_row(i, p):
    row = {}
    extra = {}
    for k, v in p.items():
        if k in MAP:
            row[MAP[k]] = v
        elif k in KNOWN:
            row[k] = v
        else:
            extra[k] = v
    row["extra"] = extra
    row["hidden"] = False
    row["sort"] = i
    row.setdefault("kind", "article")
    row.setdefault("year", 0)
    row.setdefault("t", "")
    out = []
    for c in PUB_COLS:
        v = row.get(c)
        if c in PUB_ARRAY:
            out.append(arr(v if isinstance(v, list) else ([v] if v else [])))
        elif c in PUB_BOOL:
            out.append("true" if v else "false")
        elif c in PUB_JSON:
            out.append(j(v or {}))
        else:
            out.append(q(v))
    return "(" + ", ".join(out) + ")"


# ---- ys_curations ----
CUR_COLS = ["id", "date", "lang", "source", "title", "url", "url_en", "cta", "quote", "note",
            "tags", "author", "extra", "hidden", "sort"]
CUR_JSON = {"source", "title", "cta", "quote", "note", "tags", "author", "extra"}
CUR_TXT = {"id", "date", "lang", "url", "url_en"}
CUR_KNOWN = CUR_TXT | CUR_JSON


def cur_row(i, c):
    row = {k: v for k, v in c.items() if k in CUR_KNOWN}
    row["url_en"] = c.get("urlEn")
    extra = {k: v for k, v in c.items() if k not in CUR_KNOWN and k != "urlEn"}
    row["extra"] = extra
    row["hidden"] = False
    row["sort"] = i
    out = []
    for col in CUR_COLS:
        v = row.get(col)
        if col in CUR_JSON:
            if col in ("source", "title", "cta", "quote", "note", "author"):
                out.append(j(v if v is not None else {}))
            else:
                out.append(j(v if v is not None else []))
        elif col == "hidden":
            out.append("true" if v else "false")
        elif col == "sort":
            out.append(str(i))
        else:
            out.append(q(v))
    return "(" + ", ".join(out) + ")"


lines = ["-- 자동 생성: data/publications.json + data/curations.json (2026-12-18, make_seed.py)", "begin;", ""]
lines.append("insert into public.ys_publications (" + ", ".join(PUB_COLS) + ") values")
lines.append(",\n".join(pub_row(i, p) for i, p in enumerate(pubs)))
lines.append("on conflict (id) do nothing;")
lines.append("")
lines.append("insert into public.ys_curations (" + ", ".join(CUR_COLS) + ") values")
lines.append(",\n".join(cur_row(i, c) for i, c in enumerate(curs)))
lines.append("on conflict (id) do nothing;")
lines.append("")
lines.append("insert into public.ys_admins (email, name) values (%s, %s) on conflict (email) do nothing;"
             % (q(ADMIN_EMAIL), q("이용승")))
lines.append("")
lines.append("commit;")

out = here / "seed.sql"
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("wrote %s — %d publications, %d curations, %d bytes" % (out, len(pubs), len(curs), out.stat().st_size))
