"""Build one plain, search-engine-friendly page per state, a states index, and sitemap.xml.

Why: the main site is one interactive page, so search engines mostly see its name. These
static pages let a search such as "e-bike injuries Massachusetts" find the right numbers.
Each page repeats, in plain English, what the "Your state" card shows, with the same rules:
injury numbers are estimates from national NEISS data and the state's population by age; road
deaths (NHTSA FARS) and biking to work (Census ACS) are real state data. Every page links to
the interactive view, the state brief and the "Compare your state" workbook, and carries
structured data (schema.org Dataset) describing what it is.

Run: python scripts/build_state_pages.py   (also run by update_site.py and the monthly refresh)
Writes docs/states/<state-name>.html, docs/states/index.html, docs/sitemap.xml
"""
from __future__ import annotations

import csv
import datetime as dt
import html
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DATA = DOCS / "data"
MODEL = ROOT / "src" / "neissai" / "model"
SITE = "https://subash28kumar.github.io/neiss-ai/"
DOI = "https://doi.org/10.5281/zenodo.23306744"
DEVICES = ["E-bike", "E-scooter", "Bicycle"]
# Privacy-friendly visit counter used on every other page of the site (no cookies). The small script
# also counts clicks on PDF links (state briefs), the same way the main site counts brief downloads.
GC = ('<script data-goatcounter="https://neiss-ai.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>'
      '<script>document.addEventListener("click",function(e){var a=e.target.closest&&e.target.closest(\'a[href$=".pdf"]\');'
      'if(a){try{if(window.goatcounter&&goatcounter.count)goatcounter.count({path:"brief-pdf-"+a.getAttribute("href").split("/").pop(),'
      'title:"State page brief PDF",event:true});}catch(x){}}});</script>')


def r100(v: float) -> int:
    return int(round(v / 100.0)) * 100


def fmt(v: float) -> str:
    """Round like the website and the state briefs: half up (JavaScript Math.round), nearest 100
    from 1,000, nearest 10 from 100, whole numbers below. Python's round() rounds halves to even,
    which made a few pages differ from the briefs by 10 (e.g. 365 -> 360 vs 370)."""
    v = float(v)
    if v >= 1000:
        return f"{math.floor(v / 100 + 0.5) * 100:,}"
    if v >= 100:
        return f"{math.floor(v / 10 + 0.5) * 10:,}"
    return f"{math.floor(v + 0.5):,}"


def one_in(pop: float, n: float) -> str:
    if not n:
        return "n/a"
    x = pop / n
    m = 10 ** (len(str(int(x))) - 2) if x >= 100 else 1
    return f"{int(round(x / m) * m):,}"


def money(v: float) -> str:
    if v >= 1e9:
        return f"${v / 1e9:.1f} billion"
    if v >= 1e7:
        return f"${round(v / 1e6):,} million"
    if v >= 1e6:
        return f"${v / 1e6:.1f} million"
    return f"${int(round(v / 1e4) * 1e4):,}"


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def load(name: str):
    p = DATA / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


CSS = """body{font:16px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;color:#1d1d1b;background:#fbfbfa}
main{max-width:860px;margin:0 auto;padding:28px 20px 60px}a{color:#1f5fbf}
.crumb{font-size:14px;color:#555}.lede{font-size:18px}
.k{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:18px 0}
.k div{background:#f0efec;border-radius:10px;padding:12px 14px}.k b{display:block;font-size:22px}
.k span{font-size:13.5px;color:#444}table{border-collapse:collapse;width:100%;margin:10px 0 4px;font-size:15px}
th,td{text-align:right;padding:6px 8px;border-bottom:1px solid #e3e1dc}th:first-child,td:first-child{text-align:left}
.btn{display:inline-block;background:#1f5fbf;color:#fff;text-decoration:none;padding:10px 16px;border-radius:8px;margin:6px 8px 6px 0}
.btn.alt{background:#fff;color:#1f5fbf;border:1px solid #1f5fbf}.note{font-size:14px;color:#555}
.fbox{border:2px solid #1f5fbf;background:#fff8d6;border-radius:10px;padding:14px 18px;margin:12px 0 18px}.flabel{font-weight:700;margin:0 0 6px;font-size:15px}.feq{font-size:21px;line-height:1.9;margin:4px 0;font-weight:700}.fn,.fs{padding:2px 8px;border-radius:6px;font-weight:800;white-space:nowrap}.fn{background:#dbe8ff;color:#123a7a}.fs{background:#d7f3df;color:#0f5a2b}.fkey{font-size:13.5px;color:#555;margin:6px 0 0}table.calc td{vertical-align:top}table.calc .cnum{font-weight:700}table.calc td:nth-child(2){text-align:left}.cstep{font-weight:700;color:#1f5fbf;width:28px}.cnum{white-space:nowrap}table.calc small{color:#666}.use{border-left:4px solid #1f5fbf;background:#eef3fb;border-radius:6px;padding:10px 14px;margin:14px 0;font-size:15px}.use ul{margin:6px 0 0}
h2{margin-top:30px;font-size:21px}ul{padding-left:20px}li{margin:6px 0}
@media (prefers-color-scheme:dark){body{background:#161616;color:#ececec}.k div{background:#232323}.k span,.note,.crumb{color:#b5b5b5}
th,td{border-color:#333}a{color:#7fb0ff}.use{background:#1c2633;border-left-color:#7fb0ff}.fbox{background:#2a2614;border-color:#7fb0ff}.fn{background:#1d3357;color:#cfe0ff}.fs{background:#183a24;color:#c9f0d5}.fkey,table.calc small{color:#b5b5b5}.btn{background:#3b7be0;color:#fff}.btn.alt{background:transparent;color:#7fb0ff;border-color:#7fb0ff}}"""


def page(ab: str, S: dict, deaths: dict | None, commute: dict | None, costs: dict | None, hosp: dict, year: int,
         names: dict, rank: dict, updated: str, how: dict | None = None) -> str:
    st = S["states"][ab]
    N = st["name"]
    pop = sum(st["pop"][str(year)])
    e = {d: st["e"][d][str(year)] for d in DEVICES}
    eb = e["E-bike"]
    first = 2020 if "2020" in st["e"]["E-bike"] else min(int(y) for y in st["e"]["E-bike"])
    eb_first = st["e"]["E-bike"][str(first)][0]
    fc = (st.get("fc") or {}).get("E-bike") or {}
    fc_next = fc.get(str(year + 1))
    ages = st["age"]["E-bike"][str(year)]
    groups = S["age_groups"]
    top_age = groups[max(range(len(ages)), key=lambda i: ages[i][0])]
    stay = sum(ages[i][0] * hosp[g] for i, g in enumerate(groups))
    lines = []
    if deaths and ab in deaths["states"]:
        r, u = deaths["states"][ab], deaths["us"]
        cmp = "higher than" if r["rate_per_100k"] > u["rate_per_100k"] * 1.15 else "lower than" if r["rate_per_100k"] < u["rate_per_100k"] * 0.85 else "close to"
        lines.append(f"<li><b>Road deaths (real count):</b> in {deaths['year']}, {r['deaths']:,} "
                     f"{'bicyclist was' if r['deaths'] == 1 else 'bicyclists, including e-bike riders, were'} killed in traffic "
                     f"crashes with motor vehicles in {N}: {r['share_of_traffic_deaths_pct']}% of all traffic deaths, "
                     f"{r['rate_per_100k']} per 100,000 people, {cmp} the US rate of {u['rate_per_100k']}. "
                     f"<a href=\"{html.escape(deaths['url'])}\">Source: NHTSA FARS</a>.</li>")
    if commute and ab in commute["states"]:
        r, u = commute["states"][ab], commute["us"]
        lines.append(f"<li><b>Biking to work (real survey):</b> about {fmt(r['bicycle'])} people in {N} usually bike to work "
                     f"({r['share_pct']:.2f}% of workers; US {u['share_pct']:.2f}%), Census ACS {commute['year']}. "
                     f"More riding usually means more bike injuries.</li>")
    if costs:
        c = costs["cost_2025_usd"]
        py = costs.get("price_year", 2025)
        lines.append(f"<li><b>Medical bills (estimate):</b> e-bike injuries in {N} in {year} likely cost about "
                     f"{money(eb[0] * c['other_bicycle_injury'])} to {money(eb[0] * c['road_crash_with_motor_vehicle'])} in "
                     f"medical care ({py} dollars). The low number is if every injury cost like a fall with no car; the high "
                     f"number is if every injury cost like a crash with a car. <a href=\"{html.escape(costs['url'])}\">Source: CDC study</a>.</li>")
    how_html = ""
    if how:
        k = how["k"]
        stp = st["pop"][str(year)][k]
        val = ages[k][0]
        rate = how["nat"] / how["us_pop"] * 100000
        how_html = f"""
<h2 id="how">Worked example: {html.escape(N)}, ages 25&ndash;44, {year}</h2>
<table class="calc">
<tr><td class="cstep">1</td><td>National e-bike ER visits, ages 25&ndash;44<br><small>NEISS sample of about 100 hospitals; each sampled visit counts for about {how['avg_w']:.0f} US visits (CPSC weights)</small></td>
<td class="cnum"><span class="fn">{fmt(how['nat'])}</span></td></tr>
<tr><td class="cstep">2</td><td>&divide; US population, ages 25&ndash;44<br><small>US Census Bureau</small></td>
<td class="cnum"><span class="fn">{how['us_pop']:,}</span></td></tr>
<tr><td class="cstep">=</td><td><b>National rate</b></td><td class="cnum"><b>{rate:.1f} per 100,000 people</b></td></tr>
<tr><td class="cstep">3</td><td>&times; {html.escape(N)} population, ages 25&ndash;44</td>
<td class="cnum"><span class="fs">{stp:,}</span></td></tr>
<tr><td class="cstep">=</td><td><b>{html.escape(N)} visits, ages 25&ndash;44</b></td><td class="cnum"><b>&asymp; {val:,}</b></td></tr>
<tr><td class="cstep">4</td><td>Do the same for all seven age groups (under 5, 5&ndash;13, 14&ndash;17, 18&ndash;24, 25&ndash;44, 45&ndash;64, 65+) and add them up</td>
<td class="cnum"><b>about {fmt(eb[0])}</b></td></tr>
</table>
<p class="note">The range ({fmt(eb[1])} to {fmt(eb[2])}) comes only from the uncertainty in the national estimate. The method assumes
people in every state are hurt at the same rate for their age, so it cannot show differences in how much people ride, local roads or rules.</p>
"""
    rows = "".join(
        f"<tr><td>{y}</td>" + "".join(f"<td>{fmt(st['e'][d][str(y)][0])}</td>" for d in DEVICES) + "</tr>"
        for y in sorted(int(k) for k in st["e"]["E-bike"]))
    title = f"E-bike injuries in {N}: emergency department visits, {first}-{year} | NEISS-AI"
    desc = (f"About {fmt(eb[0])} e-bike emergency department visits expected in {N} in {year} at the national rate (an estimate, "
            f"not a count; range {fmt(eb[1])} to {fmt(eb[2])}). E-scooter and bicycle injuries, trend since {first}, "
            f"forecast, road deaths and medical costs. Free from NEISS-AI.")
    url = f"{SITE}states/{slug(N)}.html"
    ld = {"@context": "https://schema.org", "@type": "Dataset", "name": f"E-bike, e-scooter and bicycle injuries in {N} (NEISS-AI estimates)",
          "description": desc, "url": url, "isAccessibleForFree": True, "license": "https://creativecommons.org/licenses/by/4.0/",
          "creator": {"@type": "Person", "name": "Subash Kumar", "identifier": "https://orcid.org/0009-0003-6661-3424"},
          "spatialCoverage": {"@type": "Place", "name": f"{N}, United States"},
          "temporalCoverage": f"{first}/{year}", "dateModified": updated, "citation": DOI, "isBasedOn": "US CPSC National Electronic Injury Surveillance System (NEISS)",
          "keywords": ["e-bike injuries", f"e-bike injuries {N}", "e-scooter injuries", "bicycle injuries", "emergency department", "NEISS"],
          "distribution": [{"@type": "DataDownload", "encodingFormat": "application/pdf", "contentUrl": f"{SITE}briefs/NEISS-AI_State_Brief_{ab}_{year}.pdf"},
                           {"@type": "DataDownload", "encodingFormat": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            "contentUrl": f"{SITE}benchmarks/NEISS-AI_Compare_Your_State_{ab}_{year}.xlsx"}]}
    nxt = (f"<div><b>about {fmt(fc_next[0])}</b><span>expected in {year + 1} (80% range {fmt(fc_next[1])} to {fmt(fc_next[2])})</span></div>"
           if fc_next else "")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{url}">
<meta property="og:title" content="{html.escape(title)}"><meta property="og:description" content="{html.escape(desc)}">
<meta property="og:url" content="{url}"><meta property="og:image" content="{SITE}social.png"><meta property="og:type" content="article">
<script type="application/ld+json">{json.dumps(ld)}</script>
{GC}
<style>{CSS}</style></head>
<body><main>
<p class="crumb"><a href="../">NEISS-AI</a> › <a href="./">States</a> › {html.escape(N)}</p>
<h1>E-bike injuries in {html.escape(N)}</h1>
<p class="lede">NEISS-AI estimates that <b>about {fmt(eb[0])} people in {html.escape(N)}</b> went to an emergency room after an
e-bike injury in {year}, based on national injury rates. That is about {round(eb[0] / 365):,} a day, or 1 in {one_in(pop, eb[0])} residents, and about
{eb[0] / eb_first:.0f} times as many as in {first}.</p>
<p class="note"><b>These are expected numbers, not counts.</b> US hospital injury data does not say which state a patient lives in,
so no one can count {html.escape(N)}'s visits directly. Instead, NEISS-AI takes the national injury rate for each age group and applies it
to {html.escape(N)}'s population. The real number could be higher or lower, for example if more or fewer people ride in {html.escape(N)}.
The likely range ({fmt(eb[1])} to {fmt(eb[2])}) shows only the uncertainty in the national number, not how {html.escape(N)} differs from other states.</p>
<div class="fbox">
<p class="flabel">How the number is worked out</p>
<p class="feq"><span class="fs">{html.escape(N)} visits</span> = add up, for each age group:
<span class="fn">national visits</span> &divide; <span class="fn">US population</span> &times; <span class="fs">{html.escape(N)} population</span></p>
<p class="fkey"><span class="fn">blue</span> = whole US (NEISS and Census) &nbsp; <span class="fs">green</span> = {html.escape(N)} &nbsp;&middot;&nbsp; <a href="#how">See the worked example</a></p>
</div>
<div class="use"><b>What this number is for</b>
<ul><li><b>Good for:</b> a rough local figure for grant applications, reports and safety plans, and a benchmark to check
your own hospital counts against.</li>
<li><b>Not for:</b> ranking states or judging how safe {html.escape(N)} is. Every state gets the same national rate for each
age group, so differences between states come only from population size and age mix, not from local riding or road safety.</li></ul></div>
<div class="k">
<div><b>about {fmt(eb[0])}</b><span>expected e-bike emergency department visits, {year}</span></div>
<div><b>1 in {one_in(pop, eb[0])}</b><span>residents, at the national rate</span></div>
{nxt}
</div>
<p><a class="btn" href="../#state?s={ab}">Open the interactive {html.escape(N)} view</a>
<a class="btn alt" href="../briefs/NEISS-AI_State_Brief_{ab}_{year}.pdf">One-page brief (PDF)</a>
<a class="btn alt" href="../benchmarks/NEISS-AI_Compare_Your_State_{ab}_{year}.xlsx">Compare with your own counts (Excel)</a></p>

<h2>E-bikes, e-scooters and bicycles, {first}-{year}</h2>
<table><tr><th>Year</th>{''.join(f'<th>{d}</th>' for d in DEVICES)}</tr>{rows}</table>
<p class="note">Expected emergency department visits in {html.escape(N)} at the national rate (estimates, not counts). In {year}: e-scooter about {fmt(e['E-scooter'][0])},
bicycle about {fmt(e['Bicycle'][0])}; about {e['E-bike'][0] / e['Bicycle'][0] * 10:.1f} e-bike injuries for every 10 bicycle injuries.
E-scooter numbers: NEISS-AI's national e-scooter totals differ from CPSC's published e-scooter figures
(<a href="../#accuracy">details</a>), so treat them with care; CPSC's report is the official count.</p>

<h2>Public health and transportation</h2>
<ul>
<li><b>Hospital stays:</b> about {fmt(stay)} of the {year} e-bike visits likely ended in a hospital stay (national hospital-stay
shares by age applied to {html.escape(N)}).</li>
<li><b>Who:</b> the most visits were among people aged {top_age}.</li>
{''.join(lines)}
</ul>

{how_html}
<h2>How to cite</h2>
<p>NEISS-AI (Kumar, 2026), state estimates from US CPSC NEISS emergency department data. <a href="{DOI}">{DOI}</a>.
Numbers updated {updated}.</p>
<p class="note">Other states: <a href="./">all 50 states and DC</a>. Free and open source: <a href="https://github.com/subash28kumar/neiss-ai">code</a>.</p>
</main></body></html>
"""


def example_numbers(S: dict, year: int, group: str = "25-44") -> dict:
    """National e-bike visits and US population for one age group, for the step-by-step example.
    Uses the same records and weights as the state estimates (docs/data/records.json)."""
    import sys
    sys.path.insert(0, str(ROOT / "src"))
    from neissai.state import AGE_GROUPS, StateEstimator
    records = json.loads((DATA / "records.json").read_text(encoding="utf-8"))
    k = [g[2] for g in AGE_GROUPS].index(group)
    est = StateEstimator(records, "E-bike", year)
    nat = est.estimate([1.0 if i == k else 0.0 for i in range(len(AGE_GROUPS))])["est"]
    tot = est.estimate([1.0] * len(AGE_GROUPS))
    return {"k": k, "nat": nat, "us_pop": S["us"][str(year)]["pop"][k], "avg_w": tot["est"] / tot["records"]}


def main() -> None:
    S = load("state_estimates.json")
    D = json.loads((DOCS / "data.json").read_text(encoding="utf-8"))
    deaths, commute, costs = load("state_cyclist_deaths.json"), load("state_bike_commute.json"), load("injury_medical_costs.json")
    year = max(int(y) for y in S["states"]["CA"]["e"]["E-bike"])
    share = {r["age_group"]: r["share"] for r in D["hospitalized"] if r["device"] == "E-bike"}
    hosp = {}
    for g in S["age_groups"]:
        hosp[g] = share["0-17"] if g in ("Under 5", "5-13", "14-17") else share["65+"] if g == "65+" else share["18-64"]
    order = sorted(S["states"], key=lambda a: -S["states"][a]["e"]["E-bike"][str(year)][0])
    rank = {a: i + 1 for i, a in enumerate(order)}
    names = {a: S["states"][a]["name"] for a in S["states"]}
    updated = str(D.get("updated") or dt.date.today().isoformat())[:10]
    how = example_numbers(S, year)
    out = DOCS / "states"
    out.mkdir(exist_ok=True)
    for f in out.glob("*.html"):
        f.unlink()
    for ab in sorted(S["states"], key=lambda a: names[a]):
        (out / f"{slug(names[ab])}.html").write_text(page(ab, S, deaths, commute, costs, hosp, year, names, rank, updated, how), encoding="utf-8")
    items = "".join(f"<li><a href=\"{slug(names[a])}.html\">{html.escape(names[a])}</a>: about {fmt(S['states'][a]['e']['E-bike'][str(year)][0])} expected e-bike emergency department visits in {year} (at the national rate)</li>"
                     for a in sorted(S["states"], key=lambda a: names[a]))
    idx_desc = f"E-bike, e-scooter and bicycle injury estimates for all 50 states and DC, {year}: emergency department visits, trends, forecasts, road deaths and medical costs. Free from NEISS-AI."
    (out / "index.html").write_text(f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>E-bike injuries by state, {year} | NEISS-AI</title><meta name="description" content="{html.escape(idx_desc)}">
<link rel="canonical" href="{SITE}states/">{GC}<style>{CSS}</style></head><body><main>
<p class="crumb"><a href="../">NEISS-AI</a> › States</p><h1>E-bike injuries by state, {year}</h1>
<p class="lede">Pick a state for its e-bike, e-scooter and bicycle injury numbers, trend, forecast, road deaths and medical costs.
Injury numbers are estimates from national NEISS emergency department data and each state's population by age.</p>
<ul>{items}</ul><p><a class="btn" href="../#state">Open the interactive map</a></p></main></body></html>
""", encoding="utf-8")
    urls = [SITE, f"{SITE}states/", f"{SITE}press.html", f"{SITE}api.html"] + [f"{SITE}states/{slug(names[a])}.html" for a in sorted(S["states"], key=lambda a: names[a])]
    sm = "".join(f"<url><loc>{u}</loc><lastmod>{updated}</lastmod></url>\n" for u in urls)
    (DOCS / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{sm}</urlset>\n', encoding="utf-8")
    print(f"wrote {len(S['states'])} state pages, states/index.html and sitemap.xml ({len(urls)} URLs)")


if __name__ == "__main__":
    main()
