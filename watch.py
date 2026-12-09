#!/usr/bin/env python3
"""歴史言語学の新着論文を集めて、Discord のチャンネルごとに投稿する。

使い方:
  python watch.py              # 通常実行（投稿して state/seen.json を更新）
  python watch.py --dry-run    # 投稿せず、見つかった論文を表示するだけ
  python watch.py --only ie    # 特定のチャンネルだけ実行
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import string
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parent
STATE_DIR = ROOT / "state"
SEEN_PATH = STATE_DIR / "seen.json"
JOURNAL_CACHE_PATH = STATE_DIR / "journals.json"
KEEP_SEEN_DAYS = 400
FIRST_RUN_SAMPLE = 5
TODAY = dt.date.today()

session = requests.Session()
session.headers["User-Agent"] = "Stammbaum/1.0 (+https://github.com/anti-tail/Stammbaum)"


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def save_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def get(url, params, retries=3):
    for i in range(retries):
        r = session.get(url, params=params, timeout=60)
        if r.status_code in (429, 500, 502, 503, 504) and i < retries - 1:
            time.sleep(5 * (i + 1))
            continue
        r.raise_for_status()
        return r


# ---------- 論文の同一判定 ----------

def norm_title(t: str) -> str:
    t = unicodedata.normalize("NFKC", t or "").casefold()
    return re.sub(r"[\W_]+", "", t)


def clean_doi(d):
    if not d:
        return None
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d.strip(), flags=re.I)
    return d.lower() or None


def item_keys(it) -> set[str]:
    ks = {"t:" + norm_title(it["title"])[:200]}
    if it.get("doi"):
        ks.add("doi:" + it["doi"])
    return ks


# ---------- OpenAlex ----------

OA = "https://api.openalex.org"


def oa_params(extra, settings):
    p = dict(extra)
    if os.environ.get("OPENALEX_API_KEY"):
        p["api_key"] = os.environ["OPENALEX_API_KEY"]
    if settings.get("mailto"):
        p["mailto"] = settings["mailto"]
    return p


ISSN_RE = re.compile(r"^\d{4}-\d{3}[\dXx]$")


def resolve_journal(name, settings, cache):
    name = str(name)
    if name in cache:
        return cache[name]
    if ISSN_RE.match(name):
        s = get(OA + f"/sources/issn:{name}", oa_params({}, settings)).json()
        sid = s["id"].rsplit("/", 1)[-1]
        cache[name] = sid
        return sid
    data = get(OA + "/sources", oa_params({"search": name, "per_page": 10}, settings)).json()
    results = data.get("results", [])
    exact = [s for s in results if (s.get("display_name") or "").casefold() == name.casefold()]
    pick = (exact or results or [None])[0]
    if not pick:
        log(f"  雑誌が見つかりません: {name}")
        return None
    sid = pick["id"].rsplit("/", 1)[-1]
    if not exact:
        log(f"  注意: 「{name}」と完全一致する雑誌がなく、{pick.get('display_name')} を使います")
    cache[name] = sid
    return sid


def oa_abstract(inv):
    if not inv:
        return ""
    pos = {}
    for word, idxs in inv.items():
        for i in idxs:
            pos[i] = word
    return " ".join(pos[i] for i in sorted(pos))


def expand(text, settings):
    """検索式や絞り込みの中の ${名前} を settings.terms の中身に置き換える。"""
    if not text:
        return text
    return string.Template(text).substitute(settings.get("terms") or {})


def fetch_openalex(src, since, settings, cache):
    filters = [f"from_publication_date:{since.isoformat()}"]
    params = {"sort": "publication_date:desc", "per_page": src.get("per_page", 100)}
    q = expand(src.get("search"), settings)
    if q:
        if src.get("fulltext"):
            params["search"] = q
        else:
            if "," in q:
                raise ValueError("OpenAlex の検索式にカンマは使えません")
            field = "title" if src.get("in") == "title" else "title_and_abstract"
            filters.append(f"{field}.search:{q}")
    t = expand(src.get("title"), settings)
    if t:
        filters.append(f"title.search:{t}")
    if src.get("journals"):
        ids = [i for i in (resolve_journal(n, settings, cache) for n in src["journals"]) if i]
        if not ids:
            return []
        filters.append("primary_location.source.id:" + "|".join(ids))
    if src.get("filter"):
        filters.append(expand(src["filter"], settings))
    params["filter"] = ",".join(filters)
    data = get(OA + "/works", oa_params(params, settings)).json()

    items = []
    for w in data.get("results", []):
        title = w.get("display_name") or w.get("title")
        if not title:
            continue
        loc = w.get("primary_location") or {}
        venue = (loc.get("source") or {}).get("display_name")
        doi = clean_doi(w.get("doi"))
        url = f"https://doi.org/{doi}" if doi else (loc.get("landing_page_url") or w.get("id"))
        items.append({
            "title": title,
            "authors": [(a.get("author") or {}).get("display_name") for a in w.get("authorships", [])],
            "venue": venue,
            "date": w.get("publication_date"),
            "url": url,
            "doi": doi,
            "abstract": oa_abstract(w.get("abstract_inverted_index")),
            "origin": "OpenAlex",
        })
    return items


# ---------- arXiv ----------

ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"


def fetch_arxiv(src, since, settings, cache):
    params = {
        "search_query": src["query"],
        "sortBy": "submittedDate",
        "sortOrder": "descending",
        "max_results": src.get("max_results", 50),
    }
    root = ET.fromstring(get("https://export.arxiv.org/api/query", params).content)
    items = []
    for e in root.findall(ATOM + "entry"):
        pub = (e.findtext(ATOM + "published") or "")[:10]
        if pub and pub < since.isoformat():
            continue
        items.append({
            "title": " ".join((e.findtext(ATOM + "title") or "").split()),
            "authors": [a.findtext(ATOM + "name") for a in e.findall(ATOM + "author")],
            "venue": "arXiv",
            "date": pub,
            "url": e.findtext(ATOM + "id"),
            "doi": clean_doi(e.findtext(ARXIV + "doi")),
            "abstract": " ".join((e.findtext(ATOM + "summary") or "").split()),
            "origin": "arXiv",
        })
    return items


# ---------- J-STAGE ----------

def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _child(el, name):
    if el is None:
        return None
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _text_pref(el, langs=("ja", "en")):
    if el is None:
        return ""
    for lang in langs:
        c = _child(el, lang)
        if c is not None and (c.text or "").strip():
            return c.text.strip()
    return (el.text or "").strip()


def _jstage_authors(e):
    a = _child(e, "author")
    for lang in ("ja", "en"):
        block = _child(a, lang)
        if block is not None:
            names = [(n.text or "").strip() for n in block if _local(n.tag) == "name"]
            if any(names):
                return names
    return []


def fetch_jstage(src, since, settings, cache):
    # queries: [{cdjournal: hlj}, {text: 日琉祖語}, {cdjournal: gengo, text: 祖語}, ...]
    # 古い書き方（keywords と field）もそのまま使える。
    field = src.get("field", "text")  # text=全文 / article=題名 / abst=抄録 / keyword=キーワード
    queries = list(src.get("queries") or []) + [{field: kw} for kw in src.get("keywords") or []]
    items = []
    for q in queries:
        params = {"service": 3, "pubyearfrom": since.year, "count": src.get("count", 100), **q}
        root = ET.fromstring(get("https://api.jstage.jst.go.jp/searchapi/do", params).content)
        for e in root:
            if _local(e.tag) != "entry":
                continue
            title = _text_pref(_child(e, "article_title"))
            if not title:
                continue
            venue = _text_pref(_child(e, "material_title"))
            if src.get("only_venues") and venue not in src["only_venues"]:
                continue
            doi_el = _child(e, "doi")
            year_el = _child(e, "pubyear")
            items.append({
                "title": title,
                "authors": _jstage_authors(e),
                "venue": venue,
                "date": (year_el.text or "").strip() if year_el is not None else "",
                "url": _text_pref(_child(e, "article_link")),
                "doi": clean_doi(doi_el.text if doi_el is not None else None),
                "abstract": "",
                "origin": "J-STAGE",
            })
        time.sleep(1)
    return items


FETCHERS = {"openalex": fetch_openalex, "arxiv": fetch_arxiv, "jstage": fetch_jstage}


# ---------- Discord ----------

def make_embed(it, color):
    authors = [a for a in it.get("authors") or [] if a]
    who = ", ".join(authors[:4]) + (" ほか" if len(authors) > 4 else "")
    desc = " / ".join(x for x in (who, it.get("venue"), it.get("date")) if x)
    ab = it.get("abstract") or ""
    if ab:
        desc += "\n\n" + (ab[:300] + "…" if len(ab) > 300 else ab)
    embed = {"title": it["title"][:250], "description": desc[:1000], "color": color,
             "footer": {"text": it["origin"]}}
    if it.get("url", "").startswith("http"):
        embed["url"] = it["url"]
    return embed


def post(webhook, payload):
    for _ in range(5):
        r = session.post(webhook, json=payload, params={"wait": "true"}, timeout=30)
        if r.status_code == 429:
            time.sleep(float(r.json().get("retry_after", 2)) + 0.5)
            continue
        r.raise_for_status()
        time.sleep(1.2)
        return
    raise RuntimeError("Discord の送信制限が解けませんでした")


# ---------- 本体 ----------

JUNK_TITLE = re.compile(
    r"^\s*(issue information|front matter|back matter|frontmatter|backmatter|table of contents|contents|"
    r"editorial board|masthead|title page|copyright page|index|indexes|epilogue|prologue|preface|foreword|"
    r"introduction|conclusion|notes on contributors|list of contributors|books received|"
    r"目次|ごあいさつ|まえがき|あとがき|はしがき|編集後記|奥付|表紙)\s*$", re.I)


def is_junk(it) -> bool:
    title = (it.get("title") or "").strip()
    venue = (it.get("venue") or "").strip()
    return bool(JUNK_TITLE.match(title)) or (venue and title.casefold() == venue.casefold())


def load_webhooks(raw: str) -> dict:
    """DISCORD_WEBHOOKS を読む。末尾のカンマは許す。URL はログに出さない。"""
    cleaned = re.sub(r",\s*([}\]])", r"\1", raw.strip())
    try:
        hooks = json.loads(cleaned)
    except json.JSONDecodeError as ex:
        sys.exit(f"DISCORD_WEBHOOKS の書き方が正しくありません（{ex.lineno} 行目 {ex.colno} 文字目付近）。"
                 '{"チャンネルの id": "Webhook の URL"} の形で書いてください。')
    if not isinstance(hooks, dict):
        sys.exit('DISCORD_WEBHOOKS は {"チャンネルの id": "Webhook の URL"} の形で書いてください。')
    return hooks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--show", type=int, default=40, help="--dry-run で表示する件数の上限")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    settings = cfg.get("settings") or {}
    since = TODAY - dt.timedelta(days=int(settings.get("lookback_days", 30)))
    limit = int(settings.get("max_posts_per_run", 15))
    username = settings.get("bot_name", "Stammbaum")
    hooks = load_webhooks(os.environ.get("DISCORD_WEBHOOKS") or "{}")
    seen = load_json(SEEN_PATH, {})
    cache = load_json(JOURNAL_CACHE_PATH, {})
    failures = 0
    attempts = 0

    for ch in cfg["channels"]:
        cid = ch["id"]
        if args.only and cid not in args.only:
            continue
        hook = hooks.get(cid)
        if not hook and not args.dry_run:
            log(f"[{cid}] Webhook が登録されていないので飛ばします")
            continue
        log(f"[{cid}] 取得中…")

        items = []
        for src in ch.get("sources", []):
            attempts += 1
            try:
                got = FETCHERS[src["type"]](src, since, settings, cache)
                for it in got:
                    it["via"] = src.get("name") or src["type"]
                if args.dry_run:
                    log(f"  {src.get('name') or src['type']}: {len(got)} 件")
                items += got
            except Exception as ex:  # 1つの取得元が落ちても他は続ける
                failures += 1
                log(f"  {src.get('type')} の取得に失敗: {ex}")

        first_run = cid not in seen
        ch_seen = seen.setdefault(cid, {})
        excl = [re.compile(p, re.I) for p in list(settings.get("exclude") or []) + list(ch.get("exclude") or [])]
        new, batch = [], set()
        for it in items:
            ks = item_keys(it)
            if ks & ch_seen.keys() or ks & batch:
                continue
            batch |= ks
            text = it["title"] + " " + (it.get("abstract") or "")
            if is_junk(it) or any(p.search(text) for p in excl):
                for k in ks:
                    ch_seen[k] = TODAY.isoformat()
                continue
            new.append((it, ks))
        new.sort(key=lambda x: x[0].get("date") or "", reverse=True)

        to_post = new[:FIRST_RUN_SAMPLE] if first_run else new[:limit]
        to_mark = new if first_run else to_post
        log(f"  新着 {len(new)} 件、投稿 {len(to_post)} 件")
        color = int(str(ch.get("color", "5865F2")).lstrip("#"), 16)

        if args.dry_run:
            print(f"\n## {cid}（{ch.get('name', cid)}）新着 {len(new)} 件")
            for it, _ in new[:args.show]:
                print(f"- {it.get('date')} | {it['title'][:120]} | {(it.get('venue') or '')[:45]} | {it['via']}")
            continue

        try:
            if first_run:
                msg = f"このチャンネルでは「{ch.get('name', cid)}」の新着論文をお知らせします。"
                if len(new) > len(to_post):
                    msg += f"最近の {len(new)} 件のうち、新しい {len(to_post)} 件だけ載せます。"
                msg += "次回からは新しく出た論文だけを流します。"
                post(hook, {"username": username, "content": msg})
            elif not to_post:
                continue
            embeds = [make_embed(it, color) for it, _ in to_post]
            for i in range(0, len(embeds), 4):
                post(hook, {"username": username, "embeds": embeds[i:i + 4]})
            for _, ks in to_mark:
                for k in ks:
                    ch_seen[k] = TODAY.isoformat()
        except Exception as ex:
            failures += 1
            log(f"  Discord への投稿に失敗: {ex}")

    if not args.dry_run:
        cutoff = (TODAY - dt.timedelta(days=KEEP_SEEN_DAYS)).isoformat()
        for cid in seen:
            seen[cid] = {k: d for k, d in seen[cid].items() if d >= cutoff}
        save_json(SEEN_PATH, seen)
    save_json(JOURNAL_CACHE_PATH, cache)

    if failures:
        log(f"失敗 {failures} 件（試行 {attempts} 件中）")
        sys.exit(1)


if __name__ == "__main__":
    main()
