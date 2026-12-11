"""Local mock of the Meta Insights, Meta campaign budgets and HubSpot CRM APIs. Run: python server.py"""
import json
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, urlencode
import pandas as pd
import api

HOST, PORT = "127.0.0.1", 8000
META_TOKEN, HUBSPOT_TOKEN = "meta-test-token", "hubspot-test-token"   # fake, local only

def now_ist():
    return pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None).floor("min")

@lru_cache(maxsize=4)
def meta_table(since, until, now):
    d = api.get_meta(now=now)
    day = pd.to_datetime(d["Day"], format="%d-%m-%Y")
    if since: d = d[day >= since]; day = day[d.index]
    if until: d = d[day <= until]
    iso = pd.to_datetime(d["Day"], format="%d-%m-%Y").dt.strftime("%Y-%m-%d")
    return pd.DataFrame({
        "date_start": iso, "date_stop": iso,
        "hourly_stats_aggregated_by_advertiser_time_zone": d["Hour"].map(lambda h: f"{h:02d}:00:00 - {h:02d}:59:59"),
        "campaign_name": d["Campaign name"], "adset_name": d["Ad Set Name"], "ad_name": d["Ad name"],
        "url": d["url"], "impressions": d["Impressions"].astype(str),
        "inline_link_clicks": d["Link clicks"].astype(str), "spend": d["Amount Spent"].map("{:.2f}".format),
        "result_type": d["Result type"], "results": d["Results"].astype("string")})

@lru_cache(maxsize=2)
def crm_table(since, now):
    d = api.get_crm(now=now)
    d.columns = [c.lower().replace(" ", "_") for c in d.columns]
    d["_updated"] = pd.to_datetime(d["last_updated"], format="%d-%m-%Y %H:%M")
    if since: d = d[d["_updated"] > pd.Timestamp(since)]
    return d.drop(columns="_updated")

@lru_cache(maxsize=4)
def budget_table(since, until, now):
    d = api.get_budgets(since=since, now=now)
    if until: d = d[d["date"] <= pd.Timestamp(until)]
    return pd.DataFrame({"date": d["date"].dt.strftime("%Y-%m-%d"), "campaign_name": d["campaign_name"],
                         "daily_budget": d["daily_budget"].map("{:.2f}".format)})

def records(d):
    return json.loads(d.to_json(orient="records"))   # blanks become null

class Handler(BaseHTTPRequestHandler):
    def send(self, code, body):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        base = f"http://{HOST}:{PORT}{url.path}"
        try:
            if url.path == "/meta/insights":
                if q.get("access_token") != META_TOKEN:
                    return self.send(401, {"error": {"message": "Invalid access token"}})
                limit = min(int(q.get("limit", 500)), 5000); start = int(q.get("after", 0))
                now = q.get("as_of") or str(now_ist())     # frozen so pages don't shift
                d = meta_table(q.get("since"), q.get("until"), now)
                paging = {}
                if start + limit < len(d):
                    paging["next"] = base + "?" + urlencode({**q, "after": start + limit, "as_of": now})
                return self.send(200, {"data": records(d.iloc[start:start + limit]), "paging": paging})

            if url.path == "/meta/campaign_budgets":
                if q.get("access_token") != META_TOKEN:
                    return self.send(401, {"error": {"message": "Invalid access token"}})
                limit = min(int(q.get("limit", 500)), 5000); start = int(q.get("after", 0))
                now = q.get("as_of") or str(now_ist())
                d = budget_table(q.get("since"), q.get("until"), now)
                paging = {}
                if start + limit < len(d):
                    paging["next"] = base + "?" + urlencode({**q, "after": start + limit, "as_of": now})
                return self.send(200, {"data": records(d.iloc[start:start + limit]), "paging": paging})

            if url.path == "/crm/v3/objects/contacts":
                if self.headers.get("Authorization") != f"Bearer {HUBSPOT_TOKEN}":
                    return self.send(401, {"status": "error", "message": "Invalid token"})
                limit = min(int(q.get("limit", 10)), 100)
                # cursor looks like "offset|frozen time"
                off, _, now = q.get("after", "0|").partition("|")
                off = int(off); now = now or str(now_ist())
                d = crm_table(q.get("updated_after"), now)
                res = [{"id": r["lead_id"], "properties": r, "updatedAt": r["last_updated"]}
                       for r in records(d.iloc[off:off + limit])]
                body = {"results": res}
                if off + limit < len(d):
                    after = f"{off + limit}|{now}"
                    body["paging"] = {"next": {"after": after, "link": base + "?" + urlencode({**q, "after": after})}}
                return self.send(200, body)

            self.send(404, {"error": "Unknown endpoint"})
        except ValueError as e:
            self.send(400, {"error": str(e)})

if __name__ == "__main__":
    print(f"Mock API running on http://{HOST}:{PORT}  (Ctrl+C to stop)")
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
