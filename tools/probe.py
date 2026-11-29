#!/usr/bin/env python3
"""Разовый замер: сколько дат с ценами (на 180 дней вперёд) отдают разные
эндпоинты Travelpayouts Data API для одних и тех же направлений."""
import json, os, sys, time, urllib.parse, urllib.request, urllib.error
from datetime import date, timedelta

TOKEN = os.environ["TRAVELPAYOUTS_TOKEN"]
LEGS = [("HEL", "KBV"), ("KBV", "HEL"), ("HEL", "BCN"), ("BCN", "HEL"), ("MUC", "HEL")]
today = date.today(); end = today + timedelta(days=180)
months = []
d = date(today.year, today.month, 1)
while d <= end:
    months.append(d); d = date(d.year + (d.month // 12), d.month % 12 + 1, 1)

def get(url, params):
    q = urllib.parse.urlencode({**params, "token": TOKEN})
    req = urllib.request.Request(f"{url}?{q}", headers={"Accept-Encoding": "identity", "User-Agent": "flight-tracker-probe"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return {"_err": f"HTTP {e.code} {e.read()[:150]!r}"}
    except Exception as e:
        return {"_err": repr(e)}

def dates_in(items, key):
    out = set()
    for it in items:
        v = (it.get(key) or "")[:10]
        if v and today.isoformat() <= v <= end.isoformat():
            out.add(v)
    return out

def as_list(data):
    if isinstance(data, list): return data
    if isinstance(data, dict): return [v if isinstance(v, dict) else {} for v in data.values()]
    return []

results = {}
for o, dst in LEGS:
    res = {}
    def acc(name, items, key):
        res.setdefault(name, set()).update(dates_in(items, key))
    errs = {}
    for m in months:
        ym = m.strftime("%Y-%m")
        # 1) текущий источник
        for direct in ("false", "true"):
            j = get("https://api.travelpayouts.com/aviasales/v3/prices_for_dates",
                    dict(origin=o, destination=dst, departure_at=ym, one_way="true", direct=direct, currency="eur",
                         sorting="price", unique="false", limit=1000))
            if "_err" in j: errs["v3_prices_for_dates"] = j["_err"]
            acc("v3_prices_for_dates", as_list(j.get("data")), "departure_at")
        # 2) grouped_prices по дням
        j = get("https://api.travelpayouts.com/aviasales/v3/grouped_prices",
                dict(origin=o, destination=dst, departure_at=ym, group_by="departure_at", currency="eur"))
        if "_err" in j: errs["v3_grouped_prices"] = j["_err"]
        acc("v3_grouped_prices", as_list(j.get("data")), "departure_at")
        # 3) month-matrix, все пользователи
        for aff in ("true", "false"):
            j = get("https://api.travelpayouts.com/v2/prices/month-matrix",
                    dict(origin=o, destination=dst, month=m.isoformat(), one_way="true", currency="eur", show_to_affiliates=aff))
            if "_err" in j: errs[f"v2_month_matrix_aff_{aff}"] = j["_err"]
            acc(f"v2_month_matrix_aff_{aff}", as_list(j.get("data")), "depart_date")
        # 4) latest, все пользователи
        for aff in ("true", "false"):
            j = get("https://api.travelpayouts.com/v2/prices/latest",
                    dict(origin=o, destination=dst, period_type="month", beginning_of_period=m.isoformat(), one_way="true",
                         currency="eur", show_to_affiliates=aff, limit=1000, sorting="price"))
            if "_err" in j: errs[f"v2_latest_aff_{aff}"] = j["_err"]
            acc(f"v2_latest_aff_{aff}", as_list(j.get("data")), "depart_date")
        # 5) calendar
        j = get("https://api.travelpayouts.com/v1/prices/calendar",
                dict(origin=o, destination=dst, depart_date=ym, calendar_type="departure_date", currency="eur"))
        if "_err" in j: errs["v1_calendar"] = j["_err"]
        acc("v1_calendar", as_list(j.get("data")), "departure_at")
        time.sleep(0.3)
    union = set().union(*res.values()) if res else set()
    results[f"{o}-{dst}"] = {k: len(v) for k, v in sorted(res.items())} | {"ALL_UNION": len(union)}
    print(f"{o}-{dst}", json.dumps(results[f'{o}-{dst}']), "errors:", json.dumps(errs, ensure_ascii=False)[:600], flush=True)

# пример полей для month-matrix и latest (чтобы понять, что в них есть)
j = get("https://api.travelpayouts.com/v2/prices/latest", dict(origin="HEL", destination="BCN", period_type="year", one_way="true", currency="eur", show_to_affiliates="false", limit=2))
print("sample latest:", json.dumps(j, ensure_ascii=False)[:700])
j = get("https://api.travelpayouts.com/v2/prices/month-matrix", dict(origin="HEL", destination="BCN", month=months[1].isoformat(), one_way="true", currency="eur", show_to_affiliates="false"))
print("sample month-matrix:", json.dumps(j, ensure_ascii=False)[:700])
