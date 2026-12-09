#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""과거 청약 단지 결과 페이지 (경쟁률·당첨가점·분양가) — generate_pages.main() 끝에서 호출.

기존 생성기는 계약 종료일이 지나지 않은 단지(약 150곳)만 상세 페이지를 만든다.
apt.json 에는 2020년 이후 약 2,900개 단지의 공고가 있고 competition/score/apt_type 도 이미 수집되어 있으므로
계약이 끝난 단지를 "청약 결과" 페이지로 만든다.

URL: /결과/{단지명}-{관리번호}.html · /결과/ · /결과/연도/{연도}.html · /결과/지역/{지역}.html
     /결과/지역/{지역}/{연도}.html · /결과/순위/{연도|전체}.html
"""
import shutil
import re
from collections import defaultdict
from html import escape as E

import generate_pages as g

DOCS = g.DOCS_DIR
OUT = DOCS / "결과"
BASE = "https://wooaaptpass.wooahouse.com"
AD_TOP = ('<div class="ad-banner ad-top"><ins class="adsbygoogle" style="display:block" data-ad-client="ca-pub-6464921081676309" '
          'data-ad-slot="7080296704" data-ad-format="auto" data-full-width-responsive="true"></ins>'
          '<script>(adsbygoogle = window.adsbygoogle || []).push({});</script></div>')
AD_SIDE = ('<div class="ad-banner ad-side"><ins class="adsbygoogle" style="display:block" data-ad-client="ca-pub-6464921081676309" '
           'data-ad-slot="1419180025" data-ad-format="auto" data-full-width-responsive="true"></ins>'
           '<script>(adsbygoogle = window.adsbygoogle || []).push({});</script></div>')
H1 = 'style="font-size:1.4rem; font-weight:700; margin-bottom:8px;"'
TEXT = 'style="color:#374151; line-height:1.8; font-size:.9375rem; margin-bottom:16px;"'

SHORT_RE = re.compile(r"\s+")


def num(v):
    try:
        return int(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return 0


def parse_rate(raw):
    """('rate', 12.3) / ('short', 33) / (None, 0)"""
    s = str(raw or "").strip()
    if not s or s == "-":
        return None, 0
    if s.startswith("("):
        d = re.sub(r"[^0-9]", "", s)
        return "short", int(d or 0)
    try:
        return "rate", float(s.replace(",", ""))
    except ValueError:
        return None, 0


def rate_text(raw, req=None):
    kind, v = parse_rate(raw)
    if kind == "rate":
        t = f"{v:,.2f}".rstrip("0").rstrip(".") + ":1"
    elif kind == "short":
        t = f"미달 {v}세대"
    else:
        return "-"
    if req not in (None, "", "0", 0):
        t += f" (접수 {num(req):,}건)"
    return t


def score_text(v):
    s = str(v or "").strip()
    return s if s and s != "-" else "-"


def eun(word):
    """받침 유무로 은/는"""
    for ch in reversed(str(word)):
        if "가" <= ch <= "힣":
            return "은" if (ord(ch) - 0xAC00) % 28 else "는"
    return "은"


def slug_of(item):
    return f"{g.slugify(item['HOUSE_NM'])}-{item['HOUSE_MANAGE_NO']}"


def url_of(item):
    return f"/결과/{slug_of(item)}.html"


def date_ok(s):
    return str(s or "")[:10]


def year_of(item):
    return (item.get("RCRIT_PBLANC_DE") or "")[:4] or "기타"


def region_of(item):
    r = g.region_of(item)
    return r if r in g.REGIONS else "기타"


def page_shell(title, desc, canonical, content, jsonld=""):
    return g.env.get_template("generic.html").render(
        title=title, description=desc[:155], canonical=f"{BASE}{canonical}", content=content, jsonld=jsonld)


def write(rel, html):
    p = OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(html, encoding="utf-8")


def crumbs(*parts):
    s = '<div class="breadcrumb" style="margin-bottom:16px;"><a href="/">홈</a>'
    for text, url in parts:
        s += "<span>›</span>" + (f'<a href="{E(url)}">{E(text)}</a>' if url else f"<span>{E(text)}</span>")
    return s + "</div>"


def layout(main_html):
    return (f'<div class="container">{AD_TOP}</div><div class="container" style="padding-top:24px;">'
            f'<div class="layout-with-sidebar"><div class="layout-main">{main_html}</div>'
            f'<div class="layout-side">{AD_SIDE}</div></div></div>')


def analyse(item, types, comp, score):
    """단지 하나의 결과 요약"""
    rows = []
    keys = []
    for t in types:
        k = (t.get("MODEL_NO"), t.get("HOUSE_TY"))
        if k not in keys:
            keys.append(k)
    for c in comp:
        k = (c.get("MODEL_NO"), c.get("HOUSE_TY"))
        if k not in keys:
            keys.append(k)
    tmap = {(t.get("MODEL_NO"), t.get("HOUSE_TY")): t for t in types}
    cmap = defaultdict(dict)
    for c in comp:
        cmap[(c.get("MODEL_NO"), c.get("HOUSE_TY"))][(num(c.get("SUBSCRPT_RANK_CODE")), c.get("RESIDE_SECD"))] = c
    smap = defaultdict(dict)
    for s in score:
        smap[(s.get("MODEL_NO"), s.get("HOUSE_TY"))][s.get("RESIDE_SECD")] = s

    best, best_ty = 0.0, ""
    short_types = 0
    judged = 0
    total_req = 0
    for k in keys:
        cm = cmap.get(k, {})
        r1 = cm.get((1, "01"))
        r1o = cm.get((1, "02")) or cm.get((1, "03"))
        r2 = cm.get((2, "01"))
        kind, val = parse_rate(r1.get("CMPET_RATE")) if r1 else (None, 0)
        if kind:
            judged += 1
            if kind == "short":
                short_types += 1
        for rr in (r1, r1o):
            if rr:
                kd, vv = parse_rate(rr.get("CMPET_RATE"))
                if kd == "rate" and vv > best:
                    best, best_ty = vv, g.parse_ht(k[1])["display"]
        for (rk, _rs), c in cm.items():
            if rk == 1:
                total_req += num(c.get("REQ_CNT"))
        t = tmap.get(k, {})
        rows.append({
            "key": k, "disp": g.parse_ht(k[1])["display"], "supply": num(t.get("SUPLY_HSHLDCO")) or num((r1 or {}).get("SUPLY_HSHLDCO")),
            "price": num(t.get("LTTOT_TOP_AMOUNT")), "sp": num(t.get("SPSPLY_HSHLDCO")),
            "r1": r1, "r1o": r1o, "r2": r2, "sc": smap.get(k, {}),
        })
    rows.sort(key=lambda r: (g.parse_ht(r["key"][1])["area_int"], r["key"][1]))
    return {"rows": rows, "best": best, "best_ty": best_ty, "short_types": short_types, "judged": judged,
            "total_req": total_req}


def detail_page(item, info, region, yr):
    name = item["HOUSE_NM"]
    addr = item.get("HSSPLY_ADRES") or ""
    total = num(item.get("TOT_SUPLY_HSHLDCO"))
    rows = info["rows"]
    prices = [r["price"] for r in rows if r["price"]]
    price_rng = f"{g.fmt_price(min(prices))} ~ {g.fmt_price(max(prices))}" if prices else "-"
    mx = info["best"]
    if info["judged"]:
        if mx and mx >= 1.5:
            res = f"1순위 최고 경쟁률은 {mx:,.1f}:1({E(info['best_ty'])})"
        elif mx:
            res = f"1순위 최고 경쟁률은 {mx:,.1f}:1({E(info['best_ty'])})에 그침"
        else:
            res = "1순위 청약에서 모든 타입이 미달"
        if info["short_types"]:
            res += f", {info['judged']}개 타입 중 {info['short_types']}개 타입은 1순위 해당지역에서 미달"
    else:
        res = "경쟁률 집계 정보는 제공되지 않았습니다"
    intro = (f"{E(name)}{eun(name)} {E(region)}({E(addr)})에서 {E(item.get('RCRIT_PBLANC_DE') or '')}에 모집공고를 낸 "
             f"{E(g.house_type_name(item))} 단지로 총 {total:,}세대 규모입니다. {res}.")
    if info["total_req"]:
        intro += f" 1순위 접수 건수는 모두 합쳐 {info['total_req']:,}건이었습니다."

    # 타입별 표
    tbl = ['<table class="info-table"><thead><tr><th>타입</th><th>일반 공급</th><th>최고 분양가</th>'
           '<th>1순위 해당지역</th><th>1순위 기타지역</th><th>2순위 해당지역</th></tr></thead><tbody>']
    for r in rows:
        def cell(c):
            return E(rate_text(c.get("CMPET_RATE"), c.get("REQ_CNT"))) if c else "-"
        price = g.fmt_price(r["price"]) if r["price"] else "-"
        tbl.append(f"<tr><td>{E(r['disp'])}</td><td>{r['supply']:,}세대</td><td>{E(price)}</td>"
                   f"<td>{cell(r['r1'])}</td><td>{cell(r['r1o'])}</td><td>{cell(r['r2'])}</td></tr>")
    tbl.append("</tbody></table>")
    table_html = "".join(tbl) if rows else "<p>타입별 정보가 제공되지 않았습니다.</p>"

    # 가점 표
    sc_rows = []
    for r in rows:
        s1 = r["sc"].get("01")
        if s1 and any(score_text(s1.get(k)) != "-" for k in ("LWET_SCORE", "TOP_SCORE", "AVRG_SCORE")):
            s2 = r["sc"].get("02") or r["sc"].get("03") or {}
            sc_rows.append(
                f"<tr><td>{E(r['disp'])}</td><td>{E(score_text(s1.get('LWET_SCORE')))}</td>"
                f"<td>{E(score_text(s1.get('AVRG_SCORE')))}</td><td>{E(score_text(s1.get('TOP_SCORE')))}</td>"
                f"<td>{E(score_text(s2.get('LWET_SCORE')))}</td></tr>")
    score_html = ""
    if sc_rows:
        score_html = ('<div class="detail-card"><div class="detail-card-title">🎯 당첨 가점</div>'
                      '<table class="info-table"><thead><tr><th>타입</th><th>해당지역 최저</th><th>해당지역 평균</th>'
                      '<th>해당지역 최고</th><th>기타지역 최저</th></tr></thead><tbody>' + "".join(sc_rows) +
                      '</tbody></table><p style="font-size:.8rem;color:#6B7280;margin-top:8px;">청약 가점제로 당첨된 사람의 점수입니다. 추첨제 물량은 점수가 집계되지 않습니다.</p></div>')

    # 일정
    def d(k):
        v = item.get(k)
        return g.fmt_date(v) if v else "-"
    sched = ('<table class="info-table"><thead><tr><th>구분</th><th>일정</th></tr></thead><tbody>'
             f'<tr><td>모집공고</td><td>{E(d("RCRIT_PBLANC_DE"))}</td></tr>'
             f'<tr><td>특별공급 접수</td><td>{E(d("SPSPLY_RCEPT_BGNDE"))}</td></tr>'
             f'<tr><td>1순위 해당지역</td><td>{E(d("GNRL_RNK1_CRSPAREA_RCPTDE"))}</td></tr>'
             f'<tr><td>2순위 해당지역</td><td>{E(d("GNRL_RNK2_CRSPAREA_RCPTDE"))}</td></tr>'
             f'<tr><td>당첨자 발표</td><td>{E(d("PRZWNER_PRESNATN_DE"))}</td></tr>'
             f'<tr><td>계약</td><td>{E(d("CNTRCT_CNCLS_BGNDE"))} ~ {E(d("CNTRCT_CNCLS_ENDDE"))}</td></tr>'
             f'<tr><td>입주 예정</td><td>{E(g.fmt_ym(item.get("MVN_PREARNGE_YM")))}</td></tr></tbody></table>')
    builder = item.get("CNSTRCT_ENTRPS_NM") or item.get("BSNS_MBY_NM") or ""

    ql = g.aptq_links(addr, region)
    links = [f'<a href="/결과/지역/{E(region)}.html">{E(region)} 청약 결과 모아보기 →</a>',
             f'<a href="/결과/연도/{E(yr)}.html">{E(yr)}년 청약 결과 →</a>',
             f'<a href="/결과/순위/{E(yr)}.html">{E(yr)}년 경쟁률 순위 →</a>']
    if ql.get("url"):
        links.append(f'<a href="{E(ql["url"])}" target="_blank" rel="noopener">{E(ql["label"])} 아파트 실거래가 →</a>')
    elif ql.get("sg_url"):
        links.append(f'<a href="{E(ql["sg_url"])}" target="_blank" rel="noopener">{E(ql["label"])} 아파트 실거래가 →</a>')

    faq = ('<div style="margin-top:28px;background:#F9FAFB;border-radius:14px;padding:22px 26px;">'
           f'<h2 style="font-size:1.05rem;font-weight:700;margin-bottom:12px;">{E(name)} 청약 결과 FAQ</h2>'
           f'<details style="margin-bottom:10px;"><summary style="cursor:pointer;font-weight:600;">{E(name)} 청약 경쟁률은 얼마였나요?</summary>'
           f'<p style="padding:6px 0;color:#374151;line-height:1.7;">{res}. 타입별 세부 경쟁률은 위 표에서 확인하세요.</p></details>'
           f'<details style="margin-bottom:10px;"><summary style="cursor:pointer;font-weight:600;">분양가는 얼마였나요?</summary>'
           f'<p style="padding:6px 0;color:#374151;line-height:1.7;">공고된 타입별 최고 분양가 기준 {E(price_rng)}입니다.</p></details>'
           f'<details><summary style="cursor:pointer;font-weight:600;">당첨자 발표와 입주는 언제인가요?</summary>'
           f'<p style="padding:6px 0;color:#374151;line-height:1.7;">당첨자 발표는 {E(d("PRZWNER_PRESNATN_DE"))}, 입주 예정은 {E(g.fmt_ym(item.get("MVN_PREARNGE_YM")))}입니다.</p></details></div>')

    main = (crumbs(("청약결과", "/결과/"), (region, f"/결과/지역/{region}.html"), (name, None)) +
            f'<h1 {H1}>{E(name)} 청약 결과</h1>'
            f'<p style="color:#6B7280;font-size:.88rem;margin-bottom:14px;">📍 {E(addr)} · {E(region)} · {total:,}세대'
            f'{" · 시공 " + E(builder) if builder else ""}</p>'
            f'<p {TEXT}>{intro}</p>'
            '<div class="detail-card"><div class="detail-card-title">📊 타입별 청약 경쟁률</div>' + table_html +
            '<p style="font-size:.8rem;color:#6B7280;margin-top:8px;">경쟁률은 접수 건수를 공급 세대수로 나눈 값입니다. 청약홈에서 (△숫자)로 표기되는 “미달”은 접수가 공급 세대보다 적어 남은 세대 수이고, 특별공급에서 남은 물량은 일반공급으로 넘어올 수 있어 일반 공급 세대수와 차이가 날 수 있습니다.</p></div>' +
            score_html +
            '<div class="detail-card"><div class="detail-card-title">📅 청약 일정</div>' + sched + '</div>' +
            '<div class="detail-card"><div class="detail-card-title">🔗 함께 보기</div><div style="display:flex;flex-wrap:wrap;gap:14px;line-height:2;">' +
            "".join(links) + '</div></div>' + faq +
            '<p style="font-size:.8rem;color:#6B7280;margin-top:20px;">출처: 청약홈(한국부동산원) 분양정보 공공데이터. 계약이 끝난 단지의 기록이며 현재 청약 가능 여부와 무관합니다.</p>')
    title = f"{name} 청약 경쟁률·당첨가점 결과 | aptpass"
    desc = f"{name}({region}) 청약 결과: {total:,}세대 공급, {res}. 타입별 경쟁률·분양가·당첨가점."
    ld = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"Residence",'
          f'"name":"{E(name)}","address":{{"@type":"PostalAddress","streetAddress":"{E(addr)}","addressCountry":"KR"}},'
          f'"numberOfRooms":"{total}"}}</script>')
    return page_shell(title, desc, url_of(item), layout(main), ld)


def table_list(items, infos):
    rows = ['<table class="info-table"><thead><tr><th>단지</th><th>지역</th><th>공고일</th><th>세대수</th>'
            '<th>1순위 최고 경쟁률</th></tr></thead><tbody>']
    for it in items:
        info = infos[it["HOUSE_MANAGE_NO"]]
        mx = info["best"]
        res = f"{mx:,.1f}:1" if mx else ("미달" if info["judged"] else "-")
        rows.append(f'<tr><td><a href="{E(url_of(it))}">{E(it["HOUSE_NM"])}</a></td><td>{E(region_of(it))}</td>'
                    f'<td>{E(date_ok(it.get("RCRIT_PBLANC_DE")))}</td><td>{num(it.get("TOT_SUPLY_HSHLDCO")):,}</td><td>{res}</td></tr>')
    rows.append("</tbody></table>")
    return "".join(rows)


def hub(rel, title, h1, lead, items, infos, trail, extra_links="", note=""):
    main = (crumbs(*trail) + f'<h1 {H1}>{E(h1)}</h1><p {TEXT}>{lead}</p>' + extra_links + table_list(items, infos) + note)
    desc = re.sub(r"<[^>]+>", "", lead)
    url = "/결과/" + rel.replace("index.html", "")
    write(rel, page_shell(title, desc, url, layout(main)))


def chips(pairs):
    return ('<div style="display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 22px;">' + "".join(
        f'<a href="{E(u)}" class="badge-type" style="padding:6px 12px;">{E(t)}</a>' for t, u in pairs) + "</div>")


def run(apt, apt_type, competition, score):
    active_ids = {x.get("HOUSE_MANAGE_NO") for x in g.filter_active([dict(x) for x in apt])}
    types = defaultdict(list)
    for t in apt_type:
        types[t.get("HOUSE_MANAGE_NO")].append(t)
    comp = defaultdict(list)
    for c in competition:
        comp[c.get("HOUSE_MANAGE_NO")].append(c)
    scores = defaultdict(list)
    for s in score:
        scores[s.get("HOUSE_MANAGE_NO")].append(s)

    items = []
    for it in apt:
        hid = it.get("HOUSE_MANAGE_NO")
        if not it.get("HOUSE_NM") or hid in active_ids:
            continue
        # 경쟁률 집계가 없는 단지(공고만 있는 경우)는 내용이 얇아 제외
        if not comp.get(hid):
            continue
        items.append(it)
    items.sort(key=lambda x: (x.get("RCRIT_PBLANC_DE") or "", x["HOUSE_NM"]), reverse=True)

    if OUT.exists():
        shutil.rmtree(OUT)
    infos = {}
    urls = []
    for it in items:
        hid = it["HOUSE_MANAGE_NO"]
        infos[hid] = analyse(it, types.get(hid, []), comp.get(hid, []), scores.get(hid, []))
        write(f"{slug_of(it)}.html", detail_page(it, infos[hid], region_of(it), year_of(it)))
        urls.append(url_of(it))

    years = sorted({year_of(i) for i in items}, reverse=True)
    regions = [r for r in g.REGIONS + ["기타"] if any(region_of(i) == r for i in items)]
    by_year = defaultdict(list)
    by_region = defaultdict(list)
    by_ry = defaultdict(list)
    for i in items:
        by_year[year_of(i)].append(i)
        by_region[region_of(i)].append(i)
        by_ry[(region_of(i), year_of(i))].append(i)

    def stats(lst):
        best = [(infos[i["HOUSE_MANAGE_NO"]]["best"], i) for i in lst if infos[i["HOUSE_MANAGE_NO"]]["best"]]
        short = sum(1 for i in lst if infos[i["HOUSE_MANAGE_NO"]]["judged"] and not infos[i["HOUSE_MANAGE_NO"]]["best"])
        return best, short

    for y in years:
        lst = by_year[y]
        best, short = stats(lst)
        top = max(best, key=lambda b: b[0]) if best else None
        lead = (f"{y}년에 모집공고를 낸 청약 단지 {len(lst):,}곳의 결과입니다.")
        if top:
            lead += f" 1순위 최고 경쟁률은 {top[1]['HOUSE_NM']}의 {top[0]:,.1f}:1입니다."
        links = chips([(r, f"/결과/지역/{r}/{y}.html") for r in regions if (r, y) in by_ry] +
                      [(f"{y}년 경쟁률 순위", f"/결과/순위/{y}.html")])
        hub(f"연도/{y}.html", f"{y}년 청약 결과 {len(lst):,}곳 — 경쟁률·분양가 | aptpass", f"{y}년 청약 결과", lead, lst, infos,
            [("청약결과", "/결과/"), (f"{y}년", None)], links)
        urls.append(f"/결과/연도/{y}.html")
    for r in regions:
        lst = by_region[r]
        best, _ = stats(lst)
        top = max(best, key=lambda b: b[0]) if best else None
        lead = f"{r}에서 2020년 이후 모집공고를 낸 청약 단지 {len(lst):,}곳의 결과입니다."
        if top:
            lead += f" 가장 경쟁이 높았던 곳은 {top[1]['HOUSE_NM']}({top[0]:,.1f}:1)입니다."
        links = chips([(f"{r} {y}년", f"/결과/지역/{r}/{y}.html") for y in years if (r, y) in by_ry])
        hub(f"지역/{r}.html", f"{r} 청약 결과 {len(lst):,}곳 — 경쟁률·분양가 | aptpass", f"{r} 청약 결과", lead, lst, infos,
            [("청약결과", "/결과/"), (r, None)], links)
        urls.append(f"/결과/지역/{r}.html")
        for y in years:
            sub = by_ry.get((r, y))
            if not sub:
                continue
            best, _ = stats(sub)
            top = max(best, key=lambda b: b[0]) if best else None
            lead = f"{y}년 {r}에서 모집공고를 낸 청약 단지 {len(sub):,}곳의 결과입니다."
            if top:
                lead += f" 1순위 최고 경쟁률은 {top[1]['HOUSE_NM']}의 {top[0]:,.1f}:1입니다."
            hub(f"지역/{r}/{y}.html", f"{y}년 {r} 청약 결과 {len(sub):,}곳 | aptpass", f"{y}년 {r} 청약 결과", lead, sub, infos,
                [("청약결과", "/결과/"), (r, f"/결과/지역/{r}.html"), (f"{y}년", None)])
            urls.append(f"/결과/지역/{r}/{y}.html")

    def rank_page(label, lst, rel):
        ranked = sorted(((infos[i["HOUSE_MANAGE_NO"]]["best"], i) for i in lst if infos[i["HOUSE_MANAGE_NO"]]["best"]),
                        key=lambda b: -b[0])[:100]
        if len(ranked) < 5:
            return
        rows = ['<table class="info-table"><thead><tr><th>순위</th><th>단지</th><th>지역</th><th>타입</th><th>1순위 최고 경쟁률</th>'
                '<th>세대수</th></tr></thead><tbody>']
        for n, (mx, i) in enumerate(ranked, 1):
            rows.append(f'<tr><td>{n}</td><td><a href="{E(url_of(i))}">{E(i["HOUSE_NM"])}</a></td><td>{E(region_of(i))}</td>'
                        f'<td>{E(infos[i["HOUSE_MANAGE_NO"]]["best_ty"])}</td><td>{mx:,.1f}:1</td>'
                        f'<td>{num(i.get("TOT_SUPLY_HSHLDCO")):,}</td></tr>')
        rows.append("</tbody></table>")
        lead = f"{label} 청약 1순위 경쟁률이 높았던 단지 상위 {len(ranked)}곳입니다. 타입별 최고 경쟁률 기준입니다."
        main = (crumbs(("청약결과", "/결과/"), (f"{label} 경쟁률 순위", None)) + f'<h1 {H1}>{E(label)} 청약 경쟁률 순위</h1>' +
                f"<p {TEXT}>{lead}</p>" + "".join(rows))
        write(rel, page_shell(f"{label} 청약 경쟁률 순위 TOP{len(ranked)} | aptpass", lead, f"/결과/{rel}", layout(main)))
        urls.append(f"/결과/{rel}")

    rank_page("역대", items, "순위/전체.html")
    for y in years:
        rank_page(f"{y}년", by_year[y], f"순위/{y}.html")

    best_all, _ = stats(items)
    lead = (f"2020년 이후 청약 단지 {len(items):,}곳의 경쟁률·분양가·당첨가점을 모았습니다. "
            "연도별·지역별로 골라 보거나 경쟁률 순위를 확인하세요.")
    index_main = (crumbs(("청약결과", None)) + f'<h1 {H1}>청약 결과 모아보기</h1><p {TEXT}>{lead}</p>' +
                  "<h2 style=\"font-size:1.05rem;margin:18px 0 6px;\">연도별</h2>" +
                  chips([(f"{y}년 ({len(by_year[y]):,})", f"/결과/연도/{y}.html") for y in years] + [("역대 경쟁률 순위", "/결과/순위/전체.html")]) +
                  "<h2 style=\"font-size:1.05rem;margin:18px 0 6px;\">지역별</h2>" +
                  chips([(f"{r} ({len(by_region[r]):,})", f"/결과/지역/{r}.html") for r in regions]) +
                  "<h2 style=\"font-size:1.05rem;margin:18px 0 6px;\">최근 공고 단지</h2>" + table_list(items[:30], infos))
    write("index.html", page_shell("청약 결과 모아보기 — 경쟁률·분양가·당첨가점 | aptpass", lead, "/결과/", layout(index_main)))
    urls.append("/결과/")

    sp = DOCS / "sitemap.xml"
    if sp.exists():
        from urllib.parse import quote
        s = sp.read_text(encoding="utf-8")
        today = g.TODAY.isoformat()
        add = "".join(
            f'  <url><loc>{BASE}{quote(u, safe="/")}</loc><lastmod>{today}</lastmod><changefreq>monthly</changefreq><priority>0.6</priority></url>\n'
            for u in urls)
        s = s.replace("</urlset>", add + "</urlset>")
        sp.write_text(s, encoding="utf-8")
    print(f"\n[7] 청약 결과 페이지 {len(urls):,}개 (단지 {len(items):,}곳)")
    return len(urls)
