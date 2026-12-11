import pandas as pd
import requests
import json
from google.cloud import bigquery
from google.oauth2 import service_account
import os
from dotenv import load_dotenv

load_dotenv()

CRM_DT = "%d-%m-%Y %H:%M"

def clean_meta(df):
    """Clean the raw Meta ads DataFrame (grain: one row per ad per hour).

    What it does:
    - Renames hourly_stats_aggregated_by_advertiser_time_zone -> hour_range
      and inline_link_clicks -> link_clicks
    - Converts date_start from str to datetime64 -> `date`
    - Extracts `hour` (int64, 0-23) from the first two characters of hour_range
    - Creates `hour_start` (datetime64) = date + hour
    - Converts impressions, link_clicks, spend and results from str to numeric
      (invalid values coerced to NaN); spend is float64, the other three int64
    - Fills NaN in results, impressions and link_clicks with 0
      (a true zero and a tracking gap become indistinguishable)
    - Strips whitespace from campaign_name, adset_name, ad_name and result_type
    - Drops duplicate rows on (date, hour, ad_name), keeping the last occurrence;
      the entire row is removed, not just the duplicated columns
    - Drops date_start, date_stop and hour_range, then resets the index"""
    
    df = df.copy()

    df = df.rename(columns={
        "hourly_stats_aggregated_by_advertiser_time_zone": "hour_range",
        "inline_link_clicks": "link_clicks",
    })

    df["date"] = pd.to_datetime(df["date_start"])
    df["hour"] = df["hour_range"].str[:2].astype(int)
    df["hour_start"] = df["date"] + pd.to_timedelta(df["hour"], unit="h")

    for col in ["impressions", "link_clicks", "spend", "results"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["results"] = df["results"].fillna(0).astype(int)
    df["impressions"] = df["impressions"].fillna(0).astype(int)
    df["link_clicks"] = df["link_clicks"].fillna(0).astype(int)

    for col in ["campaign_name", "adset_name", "ad_name", "result_type"]:
        df[col] = df[col].str.strip()

    df = df.drop_duplicates(subset=["date", "hour", "ad_name"], keep="last")

    df = df.drop(columns=["date_start", "date_stop", "hour_range"])
    return df.reset_index(drop=True)





#---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------



def clean_crm(df):
    """Clean the raw CRM DataFrame (grain: one row per lead).

    What it does:
    - Converts lead_datetime, first_call_datetime and last_updated from str to
      datetime64 using the format %d-%m-%Y %H:%M (unparseable values -> NaT)
    - Converts order_amount from str to float64 (invalid values -> NaN)
    - Drops duplicate rows on lead_id, keeping the row with the latest
      last_updated; the entire row is removed
    - Strips whitespace, lowercases and converts empty strings to NA in
      utm_campaign, utm_content and utm_term
    - Creates `utm_missing` (bool): True where all three UTM columns are null
    - Casts mobile_no to string dtype and strips whitespace
    - Creates `bad_mobile` (bool): True where mobile_no does not match
      ^[6-9]\\d{9}$ or equals "9999999999"
    - Drops duplicate leads: for rows with a valid mobile_no, sorts by
      lead_datetime and removes any row that follows another lead with the same
      mobile_no within 30 minutes, keeping the first; the entire row is removed
    - Fills null city, state and query with "Unknown" and strips whitespace
    - Creates bool stage flags: called (first_call_datetime notnull),
      connected (any of attempt_1..attempt_6 == "Connected"),
      booked (final_status == "Booked"),
      consult_done (consultation_status == "Completed"),
      ordered (order_status notnull),
      delivered (order_final_status == "Delivered")
    - Returns rows ordered by lead_datetime with the index reset

    Not handled: truncated UTM values (not matched to ad_name here)."""
    
    df = df.copy()

    for col in ["lead_datetime", "first_call_datetime", "last_updated"]:
        df[col] = pd.to_datetime(df[col], format=CRM_DT, errors="coerce")
    df["order_amount"] = pd.to_numeric(df["order_amount"], errors="coerce")

    df = df.sort_values("last_updated").drop_duplicates(subset="lead_id", keep="last")

    for col in ["utm_campaign", "utm_content", "utm_term"]:
        df[col] = df[col].str.strip().str.lower().replace("", pd.NA)
    df["utm_missing"] = df[["utm_campaign", "utm_content", "utm_term"]].isna().all(axis=1)

    df["mobile_no"] = df["mobile_no"].astype("string").str.strip()
    good = df["mobile_no"].str.fullmatch(r"[6-9]\d{9}").fillna(False) & (df["mobile_no"] != "9999999999")
    df["bad_mobile"] = ~good

    df = df.sort_values("lead_datetime")
    gap = df[~df["bad_mobile"]].groupby("mobile_no")["lead_datetime"].diff()
    df = df.drop(index=gap[gap <= pd.Timedelta(minutes=30)].index)

    for col in ["city", "state", "query"]:
        df[col] = df[col].fillna("Unknown").str.strip()

    attempts = [f"attempt_{i}" for i in range(1, 7)]
    df["called"] = df["first_call_datetime"].notna()
    df["connected"] = df[attempts].eq("Connected").any(axis=1)
    df["booked"] = df["final_status"].eq("Booked")
    df["consult_done"] = df["consultation_status"].eq("Completed")
    df["ordered"] = df["order_status"].notna()
    df["delivered"] = df["order_final_status"].eq("Delivered")

    return df.reset_index(drop=True)




#---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------


def safe_divide(top, bottom):
    """Divide top by bottom. Where bottom is 0 the answer is blank (NaN), not an error."""
    return top / bottom.replace(0, float("nan"))


def build_funnel(meta_df, crm_df):
    """
    Build the ad x day funnel table from the cleaned Meta and CRM DataFrames.

    What it does:
    - Aggregates Meta from ad x hour to ad x day: sum of spend, impressions,
      link_clicks and results (renamed fb_leads)
    - Maps CRM utm_content to Meta ad_name; a UTM that is a truncated prefix of
      exactly one ad_name is matched to that ad; unmatched or null UTMs are
      labelled "(unattributed)_<destination>" using Source Type
    - Creates bool flags per CRM lead (not_connected, consult_booked, consult_done,
      order_started, delivered, cancelled, refused_on_delivery, refunded,
      new_lead, returning_lead) and sums them to ad x lead-date
    - Outer-joins Meta and CRM on (date, ad_name); missing numbers -> 0
    - Parses ad_name on "_" into campaign_id, location, destination, disease,
      age_group, audience, creative_format
    - Adds day_label, week_start (Monday), week_label, month_label
    - Ratios are NaN where the denominator is 0 and are valid at ad x day level
      only; at any other level recompute them from the summed base columns
    - Revenue and orders count toward the LEAD date, so recent dates are immature
    - fb_minus_crm_leads is distorted at ad level (unattributed CRM leads sit on
      their own rows); judge it at campaign / destination / total level
    - Returns 54 columns in display order, one row per (date, ad_name),
      sorted by date and ad_name
    """
    meta = meta_df.copy()
    crm = crm_df.copy()

    # ------------------------------------------------------------------
    # STEP 1. Meta: hourly rows -> one row per ad per day
    # ------------------------------------------------------------------
    meta_day = meta.groupby(["date", "ad_name"], as_index=False).agg(
        spend=("spend", "sum"),
        impressions=("impressions", "sum"),
        link_clicks=("link_clicks", "sum"),
        fb_leads=("results", "sum"),
    )

    # a small lookup table: ad_name -> its campaign_name and adset_name
    names = meta.drop_duplicates("ad_name").set_index("ad_name")[["campaign_name", "adset_name"]]

    # ------------------------------------------------------------------
    # STEP 2. CRM: work out which Meta ad each lead came from (utm_content)
    # ------------------------------------------------------------------
    valid_ads = set(meta["ad_name"].unique())
    ad_for_utm = {}                                   # utm_content -> real ad_name
    for utm in crm["utm_content"].dropna().unique():
        if utm in valid_ads:
            ad_for_utm[utm] = utm                     # exact match
        else:
            # maybe the UTM was cut short: find ads whose name starts with it
            matches = [ad for ad in valid_ads if ad.startswith(utm)]
            if len(matches) == 1:                     # only use it if exactly one ad fits
                ad_for_utm[utm] = matches[0]
    crm["ad_name"] = crm["utm_content"].map(ad_for_utm)   # no match -> blank

    # leads with no usable UTM get a label based on where they came from
    destination_of_lead = crm["source_type"].map({
        "Instant Form": "instantform",
        "WhatsApp": "whatsapp",
        "Landing Page": "landingpage",
    }).fillna("unknown")
    crm["ad_name"] = crm["ad_name"].fillna("(unattributed)_" + destination_of_lead)

    crm["date"] = crm["lead_datetime"].dt.normalize()     # lead date, time removed

    # ------------------------------------------------------------------
    # STEP 3. CRM: True/False flag per lead (True counts as 1 when summed)
    # ------------------------------------------------------------------
    order_result = crm["order_final_status"].fillna("")

    # (crm["connected"] already exists, made by clean_crm)
    crm["not_connected"] = crm["final_status"].isin(["Not reachable", "Wrong number", "Not interested"])
    crm["consult_booked"] = crm["final_status"] == "Booked"
    crm["consult_done"] = crm["consultation_status"] == "Completed"
    crm["order_started"] = crm["order_status"] == "Order Started"
    crm["delivered"] = order_result == "Delivered"
    crm["cancelled"] = order_result.isin(["Cancelled before delivery", "Cancelled after delivery"])
    crm["refused_on_delivery"] = order_result == "Refused on delivery"
    crm["refunded"] = order_result == "Refunded"
    crm["new_lead"] = crm["customer_type"] == "New"
    crm["returning_lead"] = crm["customer_type"] == "Returning buyer"

    # money: amount of each order, kept only where the condition is true
    amount = crm["order_amount"].fillna(0)
    crm["order_started_value"] = amount.where(crm["order_started"], 0)
    crm["delivered_revenue"] = amount.where(crm["delivered"], 0)

    # ------------------------------------------------------------------
    # STEP 4. CRM: leads -> one row per ad per lead date
    # ------------------------------------------------------------------
    crm_day = crm.groupby(["date", "ad_name"], as_index=False).agg(
        crm_leads=("lead_id", "count"),
        new_leads=("new_lead", "sum"),
        returning_leads=("returning_lead", "sum"),
        connected=("connected", "sum"),
        not_connected=("not_connected", "sum"),
        consult_booked=("consult_booked", "sum"),
        consult_done=("consult_done", "sum"),
        order_started=("order_started", "sum"),
        delivered=("delivered", "sum"),
        cancelled=("cancelled", "sum"),
        refused_on_delivery=("refused_on_delivery", "sum"),
        refunded=("refunded", "sum"),
        order_started_value=("order_started_value", "sum"),
        delivered_revenue=("delivered_revenue", "sum"),
    )

    # ------------------------------------------------------------------
    # STEP 5. Join Meta and CRM on date + ad_name
    # ------------------------------------------------------------------
    f = meta_day.merge(crm_day, on=["date", "ad_name"], how="outer")

    count_columns = ["impressions", "link_clicks", "fb_leads", "crm_leads", "new_leads",
                     "returning_leads", "connected", "not_connected", "consult_booked",
                     "consult_done", "order_started", "delivered", "cancelled",
                     "refused_on_delivery", "refunded"]
    money_columns = ["spend", "order_started_value", "delivered_revenue"]

    f[count_columns + money_columns] = f[count_columns + money_columns].fillna(0)   # no data = 0
    f[count_columns] = f[count_columns].astype(int)                                 # whole numbers

    # ------------------------------------------------------------------
    # STEP 6. Names and dimensions
    # ------------------------------------------------------------------
    f["campaign_name"] = f["ad_name"].map(names["campaign_name"])
    f["adset_name"] = f["ad_name"].map(names["adset_name"])
    f["campaign_name"] = f["campaign_name"].fillna(f["ad_name"])   # unattributed rows use their label
    f["adset_name"] = f["adset_name"].fillna(f["ad_name"])

    # split the ad name at every "_" and pick the parts we need:
    # meta _ c01 _ lead _ all-india _ instantform _ diabetes _ 35-54 _ broad _ image _ report-in-hand _ 20261101
    #  [0]  [1]   [2]    [3]         [4]           [5]        [6]     [7]     [8]     [9]              [10]
    parts = f["ad_name"].str.split("_", expand=True).reindex(columns=range(11))
    f["campaign_id"] = parts[1]
    f["location"] = parts[3]
    f["destination"] = parts[4]
    f["disease"] = parts[5]
    f["age_group"] = parts[6]
    f["audience"] = parts[7]
    f["creative_format"] = parts[8]

    # unattributed rows ("(unattributed)_whatsapp") only know their destination
    is_unattributed = f["ad_name"].str.startswith("(unattributed)")
    f.loc[is_unattributed, ["campaign_id", "location", "disease", "age_group",
                            "audience", "creative_format"]] = "unknown"
    f.loc[is_unattributed, "destination"] = parts.loc[is_unattributed, 1]

    # ------------------------------------------------------------------
    # STEP 7. Date helper columns
    # ------------------------------------------------------------------
    f["date"] = pd.to_datetime(f["date"].dt.strftime("%D"))
    f["day_label"] = f["date"].dt.strftime("%Y-%m-%d")
    f["week_start"] = f["date"] - pd.to_timedelta(f["date"].dt.weekday, unit="D")   # Monday
    week_end = f["week_start"] + pd.Timedelta(days=6)
    f["week_label"] = f["week_start"].dt.strftime("%Y-%m-%d") + " to " + week_end.dt.strftime("%Y-%m-%d")
    f["month_label"] = f["date"].dt.strftime("%Y-%m")

    # ------------------------------------------------------------------
    # STEP 8. Ratios (ad x day level only)
    # ------------------------------------------------------------------
    # TOFU
    f["cpm"] = safe_divide(f["spend"], f["impressions"]) * 1000
    f["cpc"] = safe_divide(f["spend"], f["link_clicks"])
    f["ctr"] = safe_divide(f["link_clicks"], f["impressions"])
    f["fb_cpl"] = safe_divide(f["spend"], f["fb_leads"])
    f["ad_cvr"] = safe_divide(f["fb_leads"], f["link_clicks"])
    # bridge
    f["overall_cpl"] = safe_divide(f["spend"], f["crm_leads"])
    f["fb_minus_crm_leads"] = f["fb_leads"] - f["crm_leads"]
    # MOFU
    f["connected_pct"] = safe_divide(f["connected"], f["crm_leads"])
    f["cost_per_connected"] = safe_divide(f["spend"], f["connected"])
    f["not_connected_pct"] = safe_divide(f["not_connected"], f["crm_leads"])
    f["consult_booked_pct"] = safe_divide(f["consult_booked"], f["connected"])
    f["cost_per_consult_booked"] = safe_divide(f["spend"], f["consult_booked"])
    f["consult_done_pct"] = safe_divide(f["consult_done"], f["consult_booked"])
    f["cost_per_consult_done"] = safe_divide(f["spend"], f["consult_done"])
    # BOFU
    f["order_started_pct"] = safe_divide(f["order_started"], f["consult_done"])
    f["cost_per_order_started"] = safe_divide(f["spend"], f["order_started"])
    f["delivered_pct"] = safe_divide(f["delivered"], f["order_started"])
    f["cost_per_delivered"] = safe_divide(f["spend"], f["delivered"])
    f["cancelled_pct"] = safe_divide(f["cancelled"], f["order_started"])
    f["aov"] = safe_divide(f["delivered_revenue"], f["delivered"])
    f["roas"] = safe_divide(f["delivered_revenue"], f["spend"])

    # ------------------------------------------------------------------
    # STEP 9. Put the columns in display order
    # ------------------------------------------------------------------
    # The table now has all the columns, but in the order we created them.
    # This list is the order we WANT, from left to right. Picking f[list]
    # returns the same table with columns arranged exactly like this list.
    column_order = [
        # A. dimensions
        "date", "day_label", "week_start", "week_label", "month_label", "campaign_id",
        "campaign_name", "adset_name", "ad_name", "destination", "location", "disease",
        "age_group", "audience", "creative_format",
        # B. TOFU
        "spend", "impressions", "link_clicks", "cpm", "cpc", "ctr", "fb_leads", "fb_cpl", "ad_cvr",
        # C. bridge
        "crm_leads", "overall_cpl", "fb_minus_crm_leads", "new_leads", "returning_leads",
        # D. MOFU
        "connected", "connected_pct", "cost_per_connected", "not_connected", "not_connected_pct",
        "consult_booked", "consult_booked_pct", "cost_per_consult_booked",
        "consult_done", "consult_done_pct", "cost_per_consult_done",
        # E. BOFU
        "order_started", "order_started_pct", "cost_per_order_started",
        "delivered", "delivered_pct", "cost_per_delivered",
        "cancelled", "cancelled_pct", "refused_on_delivery", "refunded",
        "order_started_value", "delivered_revenue", "aov", "roas",
    ]
    f = f[column_order]
    return f.sort_values(["date", "ad_name"]).reset_index(drop=True)

#---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

def upload_to_bigquery(funnel):
    """Replace the BigQuery funnel table with the funnel DataFrame. Returns the number of rows sent."""
    if "BQ_KEY_JSON" in os.environ:
        key_info = json.loads(os.environ["BQ_KEY_JSON"])
        credentials = service_account.Credentials.from_service_account_info(key_info)
    else:
        key_path = os.environ["BQ_KEY_PATH"]
        credentials = service_account.Credentials.from_service_account_file(key_path)
    PROJECT_ID = "live-campaign-analysis"
    table_id = "live-campaign-analysis.complete_ads_to_orders_funnel.funnel"

    credentials = service_account.Credentials.from_service_account_file(key_path)
    client = bigquery.Client(credentials=credentials, project=PROJECT_ID)

    job_config = bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE")
    load_job = client.load_table_from_dataframe(funnel, table_id, job_config=job_config)
    load_job.result()                                        # wait until BigQuery finishes; raises an error if it failed
    return len(funnel)

#---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------


def build_hourly(meta_df, crm_df):
    """
    Build the ad x hour table used for fast alerts (zero leads, CPL spike within the day).

    What it does:
    - Meta is already ad x hour: keeps spend, impressions, link_clicks and results
      (renamed fb_leads)
    - Matches each CRM lead to a Meta ad from utm_content with the same rule as
      build_funnel (exact name, or a truncated UTM that is the prefix of exactly one
      ad); unmatched leads are labelled "(unattributed)_<destination>"
    - Counts CRM leads per ad per lead-hour (crm_leads)
    - Outer-joins Meta and CRM on (hour_start, ad_name); missing numbers -> 0
    - Only lead counts are hourly. Calls, consults and orders happen hours or days
      after the lead, so down-funnel numbers per hour would be tiny and misleading
    - Unattributed rows have spend 0, so fb_cpl is NaN there
    - Returns one row per (hour_start, ad_name), sorted by hour_start and ad_name
    """
    meta = meta_df.copy()
    crm = crm_df.copy()

    # Meta side (already ad x hour)
    meta_h = meta.groupby(["hour_start", "ad_name"], as_index=False).agg(
        spend=("spend", "sum"),
        impressions=("impressions", "sum"),
        link_clicks=("link_clicks", "sum"),
        fb_leads=("results", "sum"),
    )
    names = meta.drop_duplicates("ad_name").set_index("ad_name")[["campaign_name", "adset_name"]]

    # CRM side: which ad did each lead come from?
    valid_ads = set(meta["ad_name"].unique())
    ad_for_utm = {}
    for utm in crm["utm_content"].dropna().unique():
        if utm in valid_ads:
            ad_for_utm[utm] = utm
        else:
            matches = [ad for ad in valid_ads if ad.startswith(utm)]
            if len(matches) == 1:
                ad_for_utm[utm] = matches[0]
    crm["ad_name"] = crm["utm_content"].map(ad_for_utm)
    destination_of_lead = crm["source_type"].map({
        "Instant Form": "instantform", "WhatsApp": "whatsapp", "Landing Page": "landingpage",
    }).fillna("unknown")
    crm["ad_name"] = crm["ad_name"].fillna("(unattributed)_" + destination_of_lead)
    crm["hour_start"] = crm["lead_datetime"].dt.floor("h")

    crm_h = crm.groupby(["hour_start", "ad_name"], as_index=False).agg(crm_leads=("lead_id", "count"))

    # join
    h = meta_h.merge(crm_h, on=["hour_start", "ad_name"], how="outer")
    num_cols = ["spend", "impressions", "link_clicks", "fb_leads", "crm_leads"]
    h[num_cols] = h[num_cols].fillna(0)
    h[["impressions", "link_clicks", "fb_leads", "crm_leads"]] = \
        h[["impressions", "link_clicks", "fb_leads", "crm_leads"]].astype(int)

    h["campaign_name"] = h["ad_name"].map(names["campaign_name"]).fillna(h["ad_name"])
    h["adset_name"] = h["ad_name"].map(names["adset_name"]).fillna(h["ad_name"])
    h["date"] = h["hour_start"].dt.normalize()
    h["hour"] = h["hour_start"].dt.hour

    h["fb_cpl"] = safe_divide(h["spend"], h["fb_leads"])
    h["ctr"] = safe_divide(h["link_clicks"], h["impressions"]) * 100

    column_order = [
        "hour_start", "date", "hour", "campaign_name", "adset_name", "ad_name",
        "spend", "impressions", "link_clicks", "ctr", "fb_leads", "fb_cpl", "crm_leads",
    ]
    return h[column_order].sort_values(["hour_start", "ad_name"]).reset_index(drop=True)


#---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

def send_slack(message):
    """
    Send a message to a Slack channel using an incoming webhook.

    Parameters:
    - message (str): The message text to send.

    Returns:
    - response (requests.Response): The response object from the POST request.
    """
    
    payload = {"text": message}
    webhook_url = os.environ["SLACK_WEBHOOK_URL"]
    try:
        response = requests.post(webhook_url, json=payload)
        response.raise_for_status()  # Raise an error for bad responses
        print(f"Message sent to Slack with status code: {response.status_code}")
        return response
    except requests.exceptions.RequestException as e:
        print(f"Failed to send message to Slack: {e}")
        return None

#---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

def hourly_alerts(hourly_df):
    """Check the hourly table and send a Slack message for every problem found.

    Alerts:
    1. No spend       - no ad spent anything in the last 3 hours (ads off, billing or API problem)
    2. Channel dark   - a destination spent money in the last 3 hours but no lead reached the CRM
    3. CPL spike      - a campaign's CPL today is more than 2.5x its CPL of the last 3 days
    """
    h = hourly_df.copy()

    # destination (instantform / whatsapp / landingpage) is the 5th piece of the ad name;
    # for "(unattributed)_whatsapp" rows it is the 2nd piece
    parts = h["ad_name"].str.split("_")
    h["destination"] = parts.str[4].fillna(parts.str[1])

    # "now" = start of the current hour in India time; the last 3 finished hours come before it
    now = pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None).floor("h")
    last_3h = h[(h["hour_start"] >= now - pd.Timedelta(hours=3)) & (h["hour_start"] < now)]

    # ---- 1. no spend anywhere for 3 hours
    if last_3h["spend"].sum() == 0:
        send_slack(":rotating_light: *No spend* in any ad for the last 3 hours. Check if ads are paused, billing failed or the Meta API pull broke.")

    # ---- 2. a destination spent money but got no leads
    for dest, row in last_3h.groupby("destination")[["spend", "crm_leads"]].sum().iterrows():
        if row["spend"] >= 2000 and row["crm_leads"] == 0:
            send_slack(f":rotating_light: *Channel gone dark: {dest}*\n₹{row['spend']:,.0f} spent in the last 3 hours but 0 leads reached the CRM.")

    # ---- 3. CPL spike: today vs the 3 days before
    today = (now - pd.Timedelta(hours=1)).normalize()
    today_totals = h[h["date"] == today].groupby("campaign_name")[["spend", "fb_leads"]].sum()
    before_totals = h[(h["date"] >= today - pd.Timedelta(days=3)) & (h["date"] < today)] \
        .groupby("campaign_name")[["spend", "fb_leads"]].sum()

    for campaign, t in today_totals.iterrows():
        if campaign not in before_totals.index:
            continue
        b = before_totals.loc[campaign]
        if t["spend"] < 3000 or t["fb_leads"] < 10 or b["fb_leads"] == 0:
            continue                                   # too little data to judge
        cpl_today = t["spend"] / t["fb_leads"]
        cpl_usual = b["spend"] / b["fb_leads"]
        if cpl_today > 2.5 * cpl_usual:
            send_slack(f":rotating_light: *CPL spike: {campaign}*\nCPL today ₹{cpl_today:,.0f} vs usual ₹{cpl_usual:,.0f} (last 3 days).")






    