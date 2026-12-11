"""Synthetic API: returns only what has happened up to 'now' (IST)."""
# & "$env:USERPROFILE\anaconda3\python.exe" server.py
import pandas as pd
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"
STATUS = ["First Call DateTime"] + [f"Attempt {i}" for i in range(1, 7)] + [
    "Agent Name", "Final Status", "Doctor Name", "Consultation Status",
    "Order Status", "Order Final Status", "Payment Mode", "Order Amount"]

def _now(now):
    if now is None:
        return pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None)
    return pd.Timestamp(now)

@lru_cache
def _meta():
    d = pd.read_csv(DATA / "meta_hourly.csv.gz", parse_dates=["Day"], dtype={"Results": "Int64"})
    d["_ready"] = d["Day"] + pd.to_timedelta(d["Hour"] + 1, unit="h")  # visible when the hour ends
    return d

@lru_cache
def _crm():
    leads = pd.read_csv(DATA / "crm_leads.csv.gz", parse_dates=["Lead DateTime"], dtype={"Mobile No": str})
    ev = pd.read_csv(DATA / "crm_events.csv.gz", parse_dates=["event_time"], dtype={"value": str})
    return leads, ev

def get_meta(since=None, now=None):
    d = _meta()
    m = d["_ready"] <= _now(now)
    if since is not None:
        m &= d["_ready"] > pd.Timestamp(since)
    out = d[m].drop(columns="_ready").copy()
    for c in ["Reporting starts", "Reporting ends", "Day"]:
        out[c] = pd.to_datetime(out[c]).dt.strftime("%d-%m-%Y")
    return out.reset_index(drop=True)

def get_crm(since=None, now=None):
    """Leads created or changed after 'since', as they looked at 'now'."""
    now = _now(now)
    leads, ev = _crm()
    leads = leads[leads["Lead DateTime"] <= now].set_index("Lead ID")
    ev = ev[ev["event_time"] <= now]
    wide = ev.drop_duplicates(["Lead ID", "field"], keep="last").pivot(index="Lead ID", columns="field", values="value")
    out = leads.join(wide.reindex(columns=STATUS))
    last = ev.groupby("Lead ID")["event_time"].max().reindex(out.index)
    out["Last Updated"] = last.fillna(out["Lead DateTime"])
    if since is not None:
        out = out[out["Last Updated"] > pd.Timestamp(since)]
    for c in ["Lead DateTime", "First Call DateTime", "Last Updated"]:
        out[c] = pd.to_datetime(out[c]).dt.strftime("%d-%m-%Y %H:%M")
    out["Order Amount"] = pd.to_numeric(out["Order Amount"])
    return out.reset_index()
