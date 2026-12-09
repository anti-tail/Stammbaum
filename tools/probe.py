#!/usr/bin/env python3
"""検索式と雑誌の候補を、本物の API で下見する調査用スクリプト。

  python tools/probe.py tools/probe.yaml

OpenAlex は、検索式ごとに件数・掲載誌の上位・主題分類の上位・最近の題名を表示する。
雑誌は、誌名か ISSN から OpenAlex 上の雑誌を引き、正式名・ISSN・最近の掲載数を表示する。
J-STAGE と arXiv は件数と最近の題名を表示する。
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests
import yaml

OA = "https://api.openalex.org"
S = requests.Session()
S.headers["User-Agent"] = "Stammbaum-probe/1.0 (+https://github.com/anti-tail/Stammbaum)"
TODAY = dt.date.today()
ISSN_RE = __import__("re").compile(r"^\d{4}-\d{3}[\dXx]$")


def oa(path, **params):
    if os.environ.get("OPENALEX_API_KEY"):
        params["api_key"] = os.environ["OPENALEX_API_KEY"]
    for i in range(3):
        r = S.get(OA + path, params=params, timeout=60)
        if r.status_code in (429, 500, 502, 503) and i < 2:
            time.sleep(5)
            continue
        r.raise_for_status()
        return r.json()


def short(s, n=110):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def probe_openalex(name, q, extra_filter, years):
    since = dt.date(TODAY.year - years, 1, 1).isoformat()
    recent = (TODAY - dt.timedelta(days=30)).isoformat()
    base = [f"title_and_abstract.search:{q}"]
    if extra_filter:
        base.append(extra_filter)
    f_all = ",".join(base + [f"from_publication_date:{since}"])
    f_recent = ",".join(base + [f"from_publication_date:{recent}", f"to_publication_date:{TODAY.isoformat()}"])
    total = oa("/works", filter=f_all, per_page=1)["meta"]["count"]
    month = oa("/works", filter=f_recent, per_page=1)["meta"]["count"]
    print(f"\n### {name}\n検索式: {q}")
    if extra_filter:
        print(f"追加の絞り込み: {extra_filter}")
    print(f"{since} 以降 {total} 件／直近30日 {month} 件")
    venues = oa("/works", filter=f_all, group_by="primary_location.source.id")["group_by"][:15]
    print("掲載誌の上位: " + "; ".join(f"{v['key_display_name']} ({v['count']})" for v in venues if v["key"]))
    subs = oa("/works", filter=f_all, group_by="primary_topic.subfield.id")["group_by"][:4]
    print("分野の上位: " + "; ".join(f"{t['key_display_name']} [{t['key'].rsplit('/', 1)[-1]}] ({t['count']})" for t in subs))
    topics = oa("/works", filter=f_all, group_by="primary_topic.id")["group_by"][:6]
    print("主題分類の上位: " + "; ".join(f"{t['key_display_name']} [{t['key'].rsplit('/', 1)[-1]}] ({t['count']})" for t in topics))
    sample = oa("/works", filter=f_recent, sort="publication_date:desc", per_page=10)["results"]
    for w in sample:
        src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or "-"
        print(f"  - {w.get('publication_date')} | {short(w.get('display_name'))} | {short(src, 40)}")


def probe_journal(entry):
    try:
        if ISSN_RE.match(entry):
            s = oa(f"/sources/issn:{entry}")
            how = "ISSN"
        else:
            res = oa("/sources", search=entry, per_page=5)["results"]
            exact = [x for x in res if (x.get("display_name") or "").casefold() == entry.casefold()]
            s = (exact or res or [None])[0]
            how = "完全一致" if exact else ("近い候補" if s else "")
        if not s:
            print(f"  ✗ {entry}: 見つからない")
            return
        years = {c["year"]: c["works_count"] for c in s.get("counts_by_year", [])}
        recent = ", ".join(f"{y}:{years.get(y, 0)}" for y in range(TODAY.year - 3, TODAY.year + 1))
        print(f"  {'✓' if how in ('ISSN', '完全一致') else '?'} {entry} → {s.get('display_name')} "
              f"[{s['id'].rsplit('/', 1)[-1]}] ISSN={','.join(s.get('issn') or [])} "
              f"発行={s.get('host_organization_name')} 掲載数 {recent} ({how})")
    except Exception as ex:
        print(f"  ✗ {entry}: {ex}")


def _local(t):
    return t.rsplit("}", 1)[-1]


def probe_jstage(field, kw, years):
    params = {"service": 3, "pubyearfrom": TODAY.year - years, "count": 10}
    for f, v in zip(field.split("+"), kw.split("+")):
        params[f] = v
    r = S.get("https://api.jstage.jst.go.jp/searchapi/do", params=params, timeout=60)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    total = next((e.text for e in root.iter() if _local(e.tag) == "totalResults"), "?")
    status = next((e.text for e in root.iter() if _local(e.tag) == "status"), "")
    print(f"\n### J-STAGE {field}={kw}（{TODAY.year - years} 年以降）: {total} 件 {status or ''}")
    for e in root:
        if _local(e.tag) != "entry":
            continue
        vals = {}
        for c in e:
            name = _local(c.tag)
            if name in ("article_title", "material_title"):
                ja = next((x.text for x in c if _local(x.tag) == "ja" and x.text), None)
                en = next((x.text for x in c if _local(x.tag) == "en" and x.text), None)
                vals[name] = ja or en or ""
            elif name in ("pubyear", "doi"):
                vals[name] = c.text
            elif name == "article_link":
                vals["link"] = next((x.text for x in c if x.text), "")
        code = (vals.get("link") or "").split("/article/")[-1].split("/")[0]
        print(f"  - {vals.get('pubyear')} | {short(vals.get('article_title'))} | {vals.get('material_title')} [{code}]")
    time.sleep(1)


def probe_arxiv(q):
    ATOM = "{http://www.w3.org/2005/Atom}"
    r = S.get("https://export.arxiv.org/api/query",
              params={"search_query": q, "sortBy": "submittedDate", "sortOrder": "descending", "max_results": 10},
              timeout=60)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    total = next((e.text for e in root.iter() if _local(e.tag) == "totalResults"), "?")
    print(f"\n### arXiv {q}: 全 {total} 件")
    for e in root.findall(ATOM + "entry"):
        print(f"  - {(e.findtext(ATOM + 'published') or '')[:10]} | {short(e.findtext(ATOM + 'title'))}")


def main():
    plan = yaml.safe_load(Path(sys.argv[1] if len(sys.argv) > 1 else "tools/probe.yaml").read_text(encoding="utf-8"))
    years = int(plan.get("years", 2))
    fails = 0
    if plan.get("journals"):
        print("## 雑誌の照合")
        for group, entries in plan["journals"].items():
            print(f"\n[{group}]")
            for e in entries:
                probe_journal(str(e))
    for f in plan.get("raw_counts") or []:
        try:
            print(f"件数 {oa('/works', filter=f, per_page=1)['meta']['count']:>9} | {f}")
        except Exception as ex:
            print(f"失敗 | {f} | {ex}")
    for q in plan.get("search_counts") or []:
        try:
            print(f"件数 {oa('/works', search=q, per_page=1)['meta']['count']:>9} | search={q}")
        except Exception as ex:
            print(f"失敗 | search={q} | {ex}")
    for name, spec in (plan.get("openalex") or {}).items():
        if isinstance(spec, str):
            spec = {"search": spec}
        try:
            probe_openalex(name, spec["search"], spec.get("filter", plan.get("default_filter")), years)
        except Exception as ex:
            fails += 1
            print(f"\n### {name}: 失敗 {ex}")
    for item in plan.get("jstage") or []:
        try:
            probe_jstage(item.get("field", "text"), item["keyword"], years)
        except Exception as ex:
            fails += 1
            print(f"\n### J-STAGE {item}: 失敗 {ex}")
    for q in plan.get("arxiv") or []:
        try:
            probe_arxiv(q)
        except Exception as ex:
            fails += 1
            print(f"\n### arXiv {q}: 失敗 {ex}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
