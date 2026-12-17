

import requests
import pandas as pd
from functions import clean_crm, clean_meta, build_funnel, upload_to_bigquery, build_hourly ,send_slack, hourly_alerts
import subprocess
import sys
import time

server = subprocess.Popen([sys.executable, "server.py"])
time.sleep(5)

url = "http://127.0.0.1:8000/meta/insights"
params = {"access_token": "meta-test-token", "limit": 5000}

all_rows = []
while url:
    meta_response = requests.get(url, params=params, timeout=60)
    meta_response.raise_for_status()
    body = meta_response.json()
    all_rows += body["data"]
    url = body["paging"].get("next")
    params = None

meta_api_data = pd.DataFrame(all_rows)


crm_url = "http://127.0.0.1:8000/crm/v3/objects/contacts"
crm_headers = {"Authorization": "Bearer hubspot-test-token"}
crm_params = {"limit": 100}

crm_rows = []
while True:
    crm_response = requests.get(crm_url, headers=crm_headers, params=crm_params, timeout=60)
    crm_response.raise_for_status()
    crm_body = crm_response.json()

    crm_rows += [x["properties"] for x in crm_body["results"]]

    if "paging" not in crm_body:
        break
    crm_params["after"] = crm_body["paging"]["next"]["after"]

crm_api_data = pd.DataFrame(crm_rows)


clean_crm_df = clean_crm(crm_api_data)
clean_meta_df = clean_meta(meta_api_data)
funnel = build_funnel(clean_meta_df, clean_crm_df)
print(sys.version, pd.__version__)
print(meta_api_data["ad_name"].head(3).tolist())
print(funnel[["ad_name", "disease", "destination"]].head(5))
print(funnel["disease"].value_counts(dropna=False).head())
send_funnel_to_bigquery = upload_to_bigquery(funnel, "funnel")
send_crm_leads_to_bigquery = upload_to_bigquery(clean_crm_df, "crm_leads")
hourly_funnel = build_hourly(clean_meta_df, clean_crm_df)
run_hourly_alerts = hourly_alerts(hourly_funnel)


server.terminate()
