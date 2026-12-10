#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""무순위 단지 이력 · 건설사 · 시군구 · 월별 모집공고 페이지 — add_result_pages.run() 다음에 호출.

URL: /무순위/{단지}-{지역}.html  (같은 단지의 무순위·재공급 공고를 한 페이지에 모음)
     /무순위/ · /무순위/지역/{지역}.html
     /건설사/{이름}.html · /건설사/
     /시군구/{지역}-{시군구}.html · /시군구/
     /월별/{YYYY-MM}.html · /월별/
"""
import re
import shutil
from collections import Counter, defaultdict
from html import escape as E
from urllib.parse import quote

import generate_pages as g
import add_result_pages as rp

DOCS = g.DOCS_DIR
BASE = rp.BASE
DIRS = ("무순위", "건설사", "시군구", "월별")
MIN_BUILDER = 3
MIN_SG = 3
H2 = 'style="font-size:1.05rem; font-weight:700; margin:24px 0 8px;"'
NOTE = '<p style="font-size:.8rem;color:#6B7280;margin-top:20px;">출처: 청약홈(한국부동산원) 분양정보 공공데이터. 청약 전에는 반드시 청약홈의 모집공고문을 확인하세요.</p>'

BUILDER_ALIAS = {"지에스건설": "GS건설", "디엘이앤씨": "DL이앤씨", "에이치디씨현대산업개발": "HDC현대산업개발",
                 "에이치디씨 현대산업개발": "HDC현대산업개발", "에스케이에코플랜트": "SK에코플랜트", "디엘건설": "DL건설",
                 "케이씨씨건설": "KCC건설", "에이치제이중공업": "HJ중공업", "에이치엘디앤아이한라": "HL디앤아이한라"}


def norm_name(name):
    """무순위 회차 표기를 뺀 단지 식별용 이름"""
    s = re.sub(r"[\(\[][^\)\]]*(차|무순위|임의|사후|취소|재공급|재당첨|거주|잔여|불법)[^\)\]]*[\)\]]", "", name or "")
    return re.sub(r"\s+", "", s.replace("　", " "))


def display_name(name):
    s = re.sub(r"[\(\[][^\)\]]*(차|무순위|임의|사후|취소|재공급|재당첨|거주|잔여|불법)[^\)\]]*[\)\]]", "", name or "")
    return re.sub(r"\s+", " ", s.replace("　", " ")).strip()


def builders_of(item):
    out = []
    for part in re.split(r"[,/·]|\s및\s", item.get("CNSTRCT_ENTRPS_NM") or ""):
        s = re.sub(r"\(주\)|\(유\)|㈜|주식회사|유한회사|\([^)]*\)|[\(\)]", "", part)
        s = re.sub(r"\s+", "", s)
        if 2 <= len(s) <= 20:
            s = BUILDER_ALIAS.get(s, s)
            if s not in out:
                out.append(s)
    return out


def sigungu_of(item):
    toks = (item.get("HSSPLY_ADRES") or "").split()
    region = rp.region_of(item)
    if region in ("기타", "세종") or not toks:
        return None
    cand = toks[1:3]
    if re.fullmatch(r"[가-힣]{1,4}(시|군)", toks[0]) and not toks[0].endswith(("광역시", "특별시", "자치시")):
        cand = toks[:1]
    for t in cand:
        t = t.strip(",")
        if re.fullmatch(r"[가-힣]{1,4}(시|군|구)", t) and not t.endswith("광역시"):
            return region, t
        break
    return None


def safe(s):
    return g.slugify(s)


def d(item, key):
    v = item.get(key)
    return g.fmt_date(v) if v else "-"


def total_of(lst):
    return sum(rp.num(i.get("TOT_SUPLY_HSHLDCO")) for i in lst)


def newest(lst):
    return sorted(lst, key=lambda x: (x.get("RCRIT_PBLANC_DE") or "", x.get("HOUSE_NM") or ""), reverse=True)


def write(rel, html):
    p = DOCS / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(html, encoding="utf-8")


def page(rel, title, desc, main, urls):
    url = "/" + (rel[:-len("index.html")] if rel.endswith("index.html") else rel)
    write(rel, rp.page_shell(title, desc, url, rp.layout(main + NOTE)))
    urls.append(url)


class Ctx:
    """공고 → 내부 페이지 링크"""

    def __init__(self):
        self.result = {}    # 관리번호 → 결과 페이지
        self.active = {}    # 관리번호 → 청약중 상세 페이지
        self.rem = {}       # 관리번호(무순위) → 무순위 단지 페이지
        self.sg = set()
        self.builder = set()

    def link(self, it):
        hid = it.get("HOUSE_MANAGE_NO")
        return self.rem.get(hid) or self.result.get(hid) or self.active.get(hid)

    def name_cell(self, it):
        u = self.link(it)
        n = E(it.get("HOUSE_NM") or "-")
        return f'<a href="{E(u)}">{n}</a>' if u else n


def notice_table(items, ctx, limit=300):
    rows = ['<table class="info-table"><thead><tr><th>단지</th><th>지역</th><th>구분</th><th>공고일</th><th>세대수</th></tr></thead><tbody>']
    for it in items[:limit]:
        kind = it.get("HOUSE_SECD_NM") or "아파트"
        rows.append(f'<tr><td>{ctx.name_cell(it)}</td><td>{E(rp.region_of(it))}</td><td>{E(kind)}</td>'
                    f'<td>{E((it.get("RCRIT_PBLANC_DE") or "")[:10])}</td><td>{rp.num(it.get("TOT_SUPLY_HSHLDCO")):,}</td></tr>')
    rows.append("</tbody></table>")
    return "".join(rows)


def year_summary(items):
    c = Counter(rp.year_of(i) for i in items)
    return ", ".join(f"{y}년 {n}건" for y, n in sorted(c.items(), reverse=True))


# ── 무순위 ────────────────────────────────────────

def rem_page(slug, notices, originals, types, comp, ctx, urls):
    latest = notices[0]
    name = display_name(latest["HOUSE_NM"])
    region = rp.region_of(latest)
    addr = latest.get("HSSPLY_ADRES") or ""
    kinds = Counter(i.get("HOUSE_SECD_NM") or "무순위" for i in notices)
    intro = (f"{name}{rp.eun(name)} {region}({addr})의 단지로, 청약홈에 무순위·재공급 공고가 {len(notices)}번 올라왔습니다"
             f"({', '.join(f'{k} {v}회' for k, v in kinds.items())}). 가장 최근 공고일은 {latest.get('RCRIT_PBLANC_DE') or '-'}이고, "
             f"그때 공급 세대수는 {rp.num(latest.get('TOT_SUPLY_HSHLDCO')):,}세대입니다.")
    if len(notices) > 1:
        intro += f" 공고별 공급 세대수를 모두 더하면 {total_of(notices):,}세대입니다."

    hist = ['<table class="info-table"><thead><tr><th>공고일</th><th>구분</th><th>세대수</th><th>접수</th><th>당첨자 발표</th><th>계약</th><th>공고문</th></tr></thead><tbody>']
    for it in notices:
        recv = d(it, "SUBSCRPT_RCEPT_BGNDE") if it.get("SUBSCRPT_RCEPT_BGNDE") else d(it, "GNRL_RCEPT_BGNDE")
        link = it.get("PBLANC_URL")
        hist.append(f'<tr><td>{E((it.get("RCRIT_PBLANC_DE") or "")[:10])}</td><td>{E(it.get("HOUSE_SECD_NM") or "-")}</td>'
                    f'<td>{rp.num(it.get("TOT_SUPLY_HSHLDCO")):,}</td><td>{E(recv)}</td><td>{E(d(it, "PRZWNER_PRESNATN_DE"))}</td>'
                    f'<td>{E(d(it, "CNTRCT_CNCLS_BGNDE"))}</td><td>' +
                    (f'<a href="{E(link)}" target="_blank" rel="noopener nofollow">청약홈</a>' if link else "-") + "</td></tr>")
    hist.append("</tbody></table>")

    orig_html = ""
    if originals:
        o = originals[0]
        hid = o.get("HOUSE_MANAGE_NO")
        info = rp.analyse(o, types.get(hid, []), comp.get(hid, []), [])
        prices = [r["price"] for r in info["rows"] if r["price"]]
        parts = [f"최초 모집공고일은 {o.get('RCRIT_PBLANC_DE') or '-'}, 총 공급 {rp.num(o.get('TOT_SUPLY_HSHLDCO')):,}세대였습니다."]
        if prices:
            parts.append(f"타입별 최고 분양가는 {g.fmt_price(min(prices))} ~ {g.fmt_price(max(prices))}입니다.")
        if info["best"]:
            parts.append(f"1순위 최고 경쟁률은 {info['best']:,.1f}:1({info['best_ty']})이었습니다.")
        elif info["judged"]:
            parts.append("1순위 해당지역 청약은 모든 타입이 미달이었습니다.")
        tbl = ""
        if info["rows"]:
            tbl = ('<table class="info-table"><thead><tr><th>타입</th><th>일반 공급</th><th>최고 분양가</th><th>1순위 해당지역</th></tr></thead><tbody>' +
                   "".join(f"<tr><td>{E(r['disp'])}</td><td>{r['supply']:,}세대</td>"
                           f"<td>{E(g.fmt_price(r['price']) if r['price'] else '-')}</td>"
                           f"<td>{E(rp.rate_text(r['r1'].get('CMPET_RATE'), r['r1'].get('REQ_CNT'))) if r['r1'] else '-'}</td></tr>"
                           for r in info["rows"]) + "</tbody></table>")
        u = ctx.link(o)
        more = f'<p><a href="{E(u)}">{E(o["HOUSE_NM"])} 본 청약 상세 →</a></p>' if u else ""
        orig_html = f'<h2 {H2}>최초 분양 때의 분양가·경쟁률</h2><p {rp.TEXT}>{E(" ".join(parts))}</p>{tbl}{more}'

    mvn = g.fmt_ym(latest.get("MVN_PREARNGE_YM"))
    info_rows = [("위치", addr), ("사업주체", latest.get("BSNS_MBY_NM") or "-"), ("입주 예정", mvn),
                 ("문의 전화", latest.get("MDHS_TELNO") or "-")]
    info_tbl = '<table class="info-table"><tbody>' + "".join(f"<tr><td>{k}</td><td>{E(str(v))}</td></tr>" for k, v in info_rows) + "</tbody></table>"
    home = latest.get("HMPG_ADRES") or ""
    if home.startswith("http"):
        info_tbl += f'<p><a href="{E(home)}" target="_blank" rel="noopener nofollow">분양 홈페이지 →</a></p>'

    guide = (f'<h2 {H2}>무순위·재공급 청약 전에 확인할 것</h2><p {rp.TEXT}>무순위(잔여세대)와 불법행위 재공급은 일반 1·2순위 청약과 '
             '자격 조건이 다릅니다. 거주 지역 제한, 무주택 요건, 재당첨 제한 여부가 공고마다 다르므로 모집공고문을 먼저 읽고, '
             '계약일까지 계약금을 마련할 수 있는지 확인하세요. 당첨 후 계약하지 않으면 불이익이 생길 수 있습니다.</p>')
    sg = sigungu_of(latest)
    links = [f'<a href="/무순위/지역/{E(region)}.html">{E(region)} 무순위 단지 →</a>', '<a href="/residual.html">접수 중인 무순위 →</a>']
    if sg and sg in ctx.sg:
        links.append(f'<a href="/시군구/{E(sg[0])}-{E(sg[1])}.html">{E(sg[1])} 분양 단지 →</a>')
    main = (rp.crumbs(("무순위", "/무순위/"), (region, f"/무순위/지역/{region}.html"), (name, None)) +
            f'<h1 {rp.H1}>{E(name)} 무순위 청약 이력</h1><p {rp.TEXT}>{E(intro)}</p>'
            f'<h2 {H2}>공고 이력</h2>' + "".join(hist) + orig_html +
            f'<h2 {H2}>단지 정보</h2>' + info_tbl + guide +
            '<div style="display:flex;flex-wrap:wrap;gap:14px;line-height:2;">' + "".join(links) + "</div>")
    page(f"무순위/{slug}.html", f"{name} 무순위·줍줍 청약 일정과 분양가 | aptpass", intro, main, urls)


# ── 실행 ──────────────────────────────────────────

def run(apt, residual, apt_type, competition):
    for name in DIRS:
        shutil.rmtree(DOCS / name, ignore_errors=True)
    types, comp = defaultdict(list), defaultdict(list)
    for t in apt_type:
        types[t.get("HOUSE_MANAGE_NO")].append(t)
    for c in competition:
        comp[c.get("HOUSE_MANAGE_NO")].append(c)
    apt = [x for x in apt if x.get("HOUSE_NM")]
    residual = [x for x in residual if x.get("HOUSE_NM")]

    ctx = Ctx()
    active_ids = {x.get("HOUSE_MANAGE_NO") for x in g.filter_active([dict(x) for x in apt])}
    for it in apt:
        hid = it.get("HOUSE_MANAGE_NO")
        if (DOCS / "결과" / f"{rp.slug_of(it)}.html").exists():
            ctx.result[hid] = rp.url_of(it)
        elif hid in active_ids and (DOCS / "apt" / f"{g.slugify(it['HOUSE_NM'])}.html").exists():
            ctx.active[hid] = f"/apt/{g.slugify(it['HOUSE_NM'])}.html"

    groups = defaultdict(list)
    for it in residual:
        groups[(norm_name(it["HOUSE_NM"]), rp.region_of(it))].append(it)
    originals = defaultdict(list)
    for it in apt:
        originals[(norm_name(it["HOUSE_NM"]), rp.region_of(it))].append(it)
    rem_slugs = {}
    used = set()
    for key in sorted(groups):
        groups[key] = newest(groups[key])
        slug = f"{safe(display_name(groups[key][0]['HOUSE_NM']))}-{key[1]}"
        n = 2
        while slug.lower() in used:
            slug = f"{safe(display_name(groups[key][0]['HOUSE_NM']))}-{key[1]}-{n}"
            n += 1
        used.add(slug.lower())
        rem_slugs[key] = slug
        for it in groups[key]:
            ctx.rem[it.get("HOUSE_MANAGE_NO")] = f"/무순위/{slug}.html"

    allitems = apt + residual
    by_sg, by_builder, by_month = defaultdict(list), defaultdict(list), defaultdict(list)
    for it in allitems:
        sg = sigungu_of(it)
        if sg:
            by_sg[sg].append(it)
        ym = (it.get("RCRIT_PBLANC_DE") or "")[:7]
        if len(ym) == 7:
            by_month[ym].append(it)
    for it in apt:
        for b in builders_of(it):
            by_builder[b].append(it)
    by_sg = {k: newest(v) for k, v in by_sg.items() if len(v) >= MIN_SG}
    by_builder = {k: newest(v) for k, v in by_builder.items() if len(v) >= MIN_BUILDER}
    ctx.sg = set(by_sg)
    ctx.builder = set(by_builder)
    urls = []

    # 무순위
    for key, notices in groups.items():
        rem_page(rem_slugs[key], notices, newest(originals.get(key, [])), types, comp, ctx, urls)
    rem_by_region = defaultdict(list)
    for key, notices in groups.items():
        rem_by_region[key[1]].append(notices[0])
    for region, lst in rem_by_region.items():
        lst = newest(lst)
        cnt = sum(len(v) for k, v in groups.items() if k[1] == region)
        lead = f"{region}에서 2020년 이후 무순위·재공급 공고를 낸 단지 {len(lst):,}곳(공고 {cnt:,}건)입니다. 최근 공고가 있는 단지부터 보여줍니다."
        main = (rp.crumbs(("무순위", "/무순위/"), (region, None)) + f'<h1 {rp.H1}>{E(region)} 무순위 청약 단지</h1><p {rp.TEXT}>{lead}</p>' +
                notice_table(lst, ctx, 1000))
        page(f"무순위/지역/{region}.html", f"{region} 무순위 청약(줍줍) 단지 {len(lst):,}곳 | aptpass", lead, main, urls)
    heads = newest([v[0] for v in groups.values()])
    lead = f"2020년 이후 무순위·재공급 공고를 낸 단지 {len(groups):,}곳의 공고 이력과 최초 분양가를 모았습니다."
    main = (rp.crumbs(("무순위", None)) + f'<h1 {rp.H1}>무순위 청약 단지별 이력</h1><p {rp.TEXT}>{lead}</p>' +
            rp.chips([(f"{r} ({len(v):,})", f"/무순위/지역/{r}.html") for r, v in sorted(rem_by_region.items(), key=lambda x: -len(x[1]))]) +
            f'<h2 {H2}>최근 공고 단지</h2>' + notice_table(heads, ctx, 60))
    page("무순위/index.html", "무순위 청약(줍줍) 단지별 공고 이력 | aptpass", lead, main, urls)

    # 건설사
    for name, lst in by_builder.items():
        regions = Counter(rp.region_of(i) for i in lst)
        best = []
        for it in lst:
            hid = it.get("HOUSE_MANAGE_NO")
            if comp.get(hid):
                info = rp.analyse(it, types.get(hid, []), comp[hid], [])
                if info["best"]:
                    best.append((info["best"], it))
        lead = (f"{name}{rp.eun(name)} 2020년 이후 청약홈 모집공고 {len(lst):,}건에 시공사로 이름을 올렸고, 공고상 공급 세대수 합계는 "
                f"{total_of(lst):,}세대입니다. 지역별로는 {', '.join(f'{r} {n}건' for r, n in regions.most_common(3))} 순으로 많습니다. "
                f"연도별로는 {year_summary(lst)}입니다.")
        top_html = ""
        if best:
            best.sort(key=lambda b: -b[0])
            top_html = (f'<h2 {H2}>1순위 경쟁률이 높았던 단지</h2><table class="info-table"><thead><tr><th>단지</th><th>지역</th><th>최고 경쟁률</th></tr></thead><tbody>' +
                        "".join(f"<tr><td>{ctx.name_cell(i)}</td><td>{E(rp.region_of(i))}</td><td>{mx:,.1f}:1</td></tr>" for mx, i in best[:5]) +
                        "</tbody></table>")
        main = (rp.crumbs(("건설사", "/건설사/"), (name, None)) + f'<h1 {rp.H1}>{E(name)} 분양 단지·청약 경쟁률</h1><p {rp.TEXT}>{E(lead)}</p>' +
                top_html + f'<h2 {H2}>모집공고 목록</h2>' + notice_table(lst, ctx))
        page(f"건설사/{safe(name)}.html", f"{name} 분양 단지·청약 경쟁률 {len(lst)}건 | aptpass", lead, main, urls)
    lead = f"2020년 이후 청약 공고에 {MIN_BUILDER}건 이상 이름을 올린 시공사 {len(by_builder):,}곳입니다."
    main = (rp.crumbs(("건설사", None)) + f'<h1 {rp.H1}>건설사별 분양 단지</h1><p {rp.TEXT}>{lead}</p>' +
            rp.chips([(f"{n} ({len(v)})", f"/건설사/{safe(n)}.html") for n, v in sorted(by_builder.items(), key=lambda x: (-len(x[1]), x[0]))]))
    page("건설사/index.html", "건설사별 아파트 분양 단지 | aptpass", lead, main, urls)

    # 시군구
    sg_by_region = defaultdict(list)
    for (region, sg), lst in by_sg.items():
        sg_by_region[region].append((sg, len(lst)))
    for (region, sg), lst in by_sg.items():
        kinds = Counter("무순위·재공급" if i.get("HOUSE_MANAGE_NO") in ctx.rem else "일반 분양" for i in lst)
        bc = Counter(b for i in lst for b in builders_of(i))
        lead = (f"{region} {sg}의 2020년 이후 청약 공고는 {len(lst):,}건({', '.join(f'{k} {v}건' for k, v in kinds.items())})이고, "
                f"공고상 공급 세대수 합계는 {total_of(lst):,}세대입니다. 가장 최근 공고는 {lst[0]['HOUSE_NM']}({lst[0].get('RCRIT_PBLANC_DE') or '-'})입니다. "
                f"연도별로는 {year_summary(lst)}입니다.")
        extra = ""
        names = [b for b, _ in bc.most_common(8) if b in ctx.builder]
        if names:
            extra = f'<h2 {H2}>이 지역을 시공한 건설사</h2>' + rp.chips([(f"{b} ({bc[b]})", f"/건설사/{safe(b)}.html") for b in names])
        near = [(f"{s} ({n})", f"/시군구/{region}-{s}.html") for s, n in sorted(sg_by_region[region], key=lambda x: -x[1]) if s != sg]
        if near:
            extra += f'<h2 {H2}>{E(region)} 다른 지역</h2>' + rp.chips(near)
        main = (rp.crumbs(("시군구", "/시군구/"), (f"{region} {sg}", None)) +
                f'<h1 {rp.H1}>{E(region)} {E(sg)} 아파트 청약·분양 단지</h1><p {rp.TEXT}>{E(lead)}</p>' + notice_table(lst, ctx) + extra)
        page(f"시군구/{region}-{sg}.html", f"{region} {sg} 아파트 청약·분양 단지 {len(lst)}건 | aptpass", lead, main, urls)
    lead = f"청약 공고가 {MIN_SG}건 이상 있었던 시·군·구 {len(by_sg):,}곳입니다."
    main = rp.crumbs(("시군구", None)) + f'<h1 {rp.H1}>시군구별 아파트 청약 단지</h1><p {rp.TEXT}>{lead}</p>'
    for region in sorted(sg_by_region, key=lambda r: -sum(n for _, n in sg_by_region[r])):
        main += f'<h2 {H2}>{E(region)}</h2>' + rp.chips([(f"{s} ({n})", f"/시군구/{region}-{s}.html") for s, n in sorted(sg_by_region[region], key=lambda x: -x[1])])
    page("시군구/index.html", "시군구별 아파트 청약·분양 단지 | aptpass", lead, main, urls)

    # 월별
    months = sorted(by_month)
    for idx, ym in enumerate(months):
        lst = newest(by_month[ym])
        y, m = ym.split("-")
        label = f"{y}년 {int(m)}월"
        regions = Counter(rp.region_of(i) for i in lst)
        nrem = sum(1 for i in lst if i.get("HOUSE_MANAGE_NO") in ctx.rem)
        lead = (f"{label}에 올라온 청약 모집공고는 일반 분양 {len(lst) - nrem:,}건, 무순위·재공급 {nrem:,}건이며 공급 세대수 합계는 "
                f"{total_of(lst):,}세대입니다. 지역별로는 {', '.join(f'{r} {n}건' for r, n in regions.most_common(3))} 순입니다.")
        nav = []
        if idx > 0:
            nav.append(("← 이전 달", f"/월별/{months[idx - 1]}.html"))
        if idx < len(months) - 1:
            nav.append(("다음 달 →", f"/월별/{months[idx + 1]}.html"))
        main = (rp.crumbs(("월별 공고", "/월별/"), (label, None)) + f'<h1 {rp.H1}>{label} 아파트 청약 모집공고</h1><p {rp.TEXT}>{lead}</p>' +
                rp.chips(nav) + notice_table(lst, ctx, 500))
        page(f"월별/{ym}.html", f"{label} 아파트 청약 모집공고 {len(lst)}건 | aptpass", lead, main, urls)
    lead = "월별로 아파트 청약 모집공고(일반 분양·무순위·재공급)를 모았습니다."
    main = (rp.crumbs(("월별 공고", None)) + f'<h1 {rp.H1}>월별 청약 모집공고</h1><p {rp.TEXT}>{lead}</p>' +
            rp.chips([(f"{m} ({len(by_month[m])})", f"/월별/{m}.html") for m in reversed(months)]))
    page("월별/index.html", "월별 아파트 청약 모집공고 | aptpass", lead, main, urls)

    # 기존 결과 페이지 → 건설사·시군구·무순위 연결
    for it in apt:
        hid = it.get("HOUSE_MANAGE_NO")
        if hid not in ctx.result:
            continue
        p = DOCS / "결과" / f"{rp.slug_of(it)}.html"
        links = [(f"{b} 분양 단지", f"/건설사/{safe(b)}.html") for b in builders_of(it) if b in ctx.builder]
        sg = sigungu_of(it)
        if sg and sg in ctx.sg:
            links.append((f"{sg[1]} 청약 단지", f"/시군구/{sg[0]}-{sg[1]}.html"))
        key = (norm_name(it["HOUSE_NM"]), rp.region_of(it))
        if key in rem_slugs:
            links.append(("이 단지 무순위 이력", f"/무순위/{rem_slugs[key]}.html"))
        ym = (it.get("RCRIT_PBLANC_DE") or "")[:7]
        if len(ym) == 7:
            links.append((f"{ym} 모집공고", f"/월별/{ym}.html"))
        t = p.read_text(encoding="utf-8")
        t = t.replace('<div class="detail-card"><div class="detail-card-title">🔗 함께 보기</div>',
                      rp.chips(links) + '<div class="detail-card"><div class="detail-card-title">🔗 함께 보기</div>', 1)
        p.write_text(t, encoding="utf-8")

    sp = DOCS / "sitemap.xml"
    s = sp.read_text(encoding="utf-8")
    today = g.TODAY.isoformat()
    add = "".join(f'  <url><loc>{BASE}{quote(u, safe="/")}</loc><lastmod>{today}</lastmod><changefreq>monthly</changefreq><priority>0.6</priority></url>\n'
                  for u in urls)
    sp.write_text(s.replace("</urlset>", add + "</urlset>"), encoding="utf-8")
    print(f"\n[8] 무순위 {len(groups):,} · 건설사 {len(by_builder):,} · 시군구 {len(by_sg):,} · 월별 {len(months):,} → {len(urls):,}페이지")
    return len(urls)
