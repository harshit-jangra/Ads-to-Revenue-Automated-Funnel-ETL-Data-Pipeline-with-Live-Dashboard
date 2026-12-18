# Live Healthcare Lead-Gen Dashboard | From Meta Ad to Delivered Order

**Brief:** We spend money on Meta ads to get patient leads. Those leads get a call, then a doctor consult, then an order, then a delivery. Can we see the whole journey, from ad spend to delivered revenue, in one live dashboard that updates by itself, and get a message when something breaks?

**Tools:** Python (pandas, requests) · Google BigQuery · GitHub Actions · Looker Studio · Slack

**Data:** Made-up (synthetic) data that works like the real thing, 1 Nov 2026 – 31 Jan 2027. The Meta Ads and CRM data come from two small APIs I built that run on my laptop and on GitHub. They only give out what has already happened up to the current time in India.

**Size:** about 486K hourly ad rows · about 82K leads · 26 campaigns · 14 doctors · 22 problems planted in the data on purpose so there is something to find

> **Please note:** none of this is real company data. The numbers show how the system works, not real business results.

## Index

| # | Section | What's inside |
|---|---------|---------------|
| 1 | [Business Problem](#1-business-problem) | What the problem is and what was asked |
| 2 | [Dashboard](#2-dashboard) | The 3 dashboard pages |
| 3 | [Approach](#3-approach) | How it works, every function, alerts, problems I hit |
| 4 | [Key Definitions](#4-key-definitions) | Every term the way I used it |
| 5 | [Repository Structure](#5-repository-structure) | Which file is where |
| 6 | [About me](#6-about-me) | Who I am and what I do |

---

## 1. Business Problem

### Problem statement

When you run ads for a healthcare business, the story of one patient lives in two places.

- **Meta Ads** knows how much you spent and how many people clicked.
- **The CRM** knows who the lead is, whether an agent reached them, whether they met a doctor, and whether they ordered.

Nobody connects the two. Someone has to download both, paste them into Excel, and build a report by hand. By the time it is ready, it is already old. And if something goes wrong, like cost per lead suddenly doubling or a form silently stopping to send leads, you find out days later, after the money is gone.

### What was asked

- Show the full journey in one place: ad spend, clicks, leads, calls, consults, orders, delivered revenue
- Show how the call agents and the doctors are doing
- Update by itself, so nobody builds the report by hand
- Send a message on Slack when something breaks

---

## 2. Dashboard

**Open the live dashboard:** [Looker Studio link](YOUR-LOOKER-STUDIO-LINK)

It refreshes by itself. Every page has filters on top, and the big table on each page can be changed with dropdowns (what each row is, and whether to split by day, week or month).

**Page 1: Performance Dashboard** (ads to revenue)

[Screenshot of Page 1](Images/Page%201%20-%20Performance%20Dashboard.png)

- Filters: campaign, ad set, ad, destination, disease, audience, creative type, age group, date range
- 18 cards in three blocks: top of the funnel (spend, CTR, CPC, CPL, leads), middle (calls, consults) and bottom (orders, revenue, ROAS, cancels, returns)
- One big table with every funnel number, colour-coded, that you can slice by campaign, ad set, ad, audience, disease, creative type or age group

**Page 2: Call Agents Performance** (how well agents work the leads)

[Screenshot of Page 2](Images/Page%202%20-%20Call%20Agents%20Performance.png)

- 6 cards: total leads, average minutes to first call, average attempts to connect, no-shows, follow-ups, % called within 30 minutes
- A line chart with one line per agent. You pick the metric and whether to see it by day, week or month
- One big table you can group by agent, lead source, disease, state or customer type

**Page 3: Doctor Performance** (how well doctors turn consults into orders)

[Screenshot of Page 3](Images/Page%203%20-%20Doctor%20Performance.png)

- 6 cards: consults completed, orders started, consult-to-order %, value of orders started, average order value, revenue per consult
- A line chart with one line per doctor, same day/week/month and metric pickers
- One big table by doctor

---

## 3. Approach

### 3.1 How it works

One Python script does all the work. GitHub starts it on a schedule.

```
GitHub Actions (schedule, or I press run)
        |
        v
  pipeline.py
   1. starts the two mock APIs
   2. pulls Meta data and CRM data (page by page)
   3. cleans both
   4. joins them into one funnel table
   5. replaces the tables in BigQuery
   6. checks for problems and sends Slack alerts
        |
        +--> BigQuery (funnel table, leads table) --> Looker Studio (3 pages)
        +--> Slack (alerts)
```

### 3.2 Workflow

| Step | Tool | What I did | File |
|------|------|------------|------|
| 1 | Python | Built two mock APIs that copy how the Meta Ads API and a HubSpot-style CRM API work: they need a token, they send data in pages, and they only return what has happened up to now | [api.py](api.py) · [server.py](server.py) |
| 2 | Python (requests) | Pulled every page of Meta data and CRM data | [pipeline.py](pipeline.py) |
| 3 | Python (pandas) | Cleaned both: fixed text and numbers, removed repeats, marked bad phone numbers, tagged each lead's funnel steps | [functions.py](functions.py) (`clean_meta`, `clean_crm`) |
| 4 | Python (pandas) | Joined ad data and lead data into one table with one row per ad per day, 54 columns | [functions.py](functions.py) (`build_funnel`) |
| 5 | Python (pandas) | Built a small hour-by-hour table and used it to check for problems | [functions.py](functions.py) (`build_hourly`, `hourly_alerts`) |
| 6 | Slack | Sent a message to a Slack channel when a check fails | [functions.py](functions.py) (`send_slack`) |
| 7 | BigQuery | Replaced the funnel table and the lead table on every run | [functions.py](functions.py) (`upload_to_bigquery`) |
| 8 | GitHub Actions | Set the script to run on a schedule, with passwords kept in GitHub Secrets | [hourly.yml](.github/workflows/hourly.yml) |
| 9 | Looker Studio | Built 3 pages with filters, dropdowns, colour-coded tables and line charts | [Dashboard link](YOUR-LOOKER-STUDIO-LINK) |

### 3.3 What each function does

All of these are in [functions.py](functions.py).

| Function | What it does, in plain words |
|----------|------------------------------|
| `clean_meta` | Takes the raw Meta data (one row per ad per hour). Fixes column names, turns text into numbers, makes blanks into 0, removes repeated rows |
| `clean_crm` | Takes the raw lead data (one row per lead). If a lead was pulled twice, keeps the latest copy. Cleans the tracking tags (UTMs). Marks bad phone numbers. Removes a lead if the same valid phone number came again within 30 minutes. Adds yes/no columns for each step: called, connected, booked, consult done, ordered, delivered |
| `build_funnel` | The main one. Adds up Meta data to one row per ad per day, matches every lead to the ad it came from, adds up the lead steps per ad per day, joins the two, cuts the ad name into columns (campaign, destination, disease, age group, audience, creative type), and adds all the cost and rate columns |
| `build_hourly` | Same idea, but one row per ad per **hour**, with only spend, clicks and lead counts. Used only for alerts |
| `hourly_alerts` | Reads the hourly table and sends a Slack message for each problem it finds (see 3.4) |
| `send_slack` | Posts a message to Slack |
| `upload_to_bigquery` | Sends a table to BigQuery and replaces the old one. Reads the Google key from a secret, never from the code |

**How a lead is matched to an ad:** every lead carries a tracking tag with the ad name. If the tag matches an ad, done. If the tag is cut short, I match it only when it fits exactly one ad. If it still doesn't match (about 14.5% of leads), the lead goes to a row called `(unattributed)_` plus where it came from, like `(unattributed)_whatsapp`. Those rows have no spend.

### 3.4 Slack alerts

The script checks the hourly table every time it runs.

| Alert | It fires when | Why it matters |
|-------|---------------|----------------|
| No spend | No ad spent anything in the last 3 hours | Ads may be paused, payment may have failed, or the data pull broke |
| Channel gone dark | A destination (Instant Form, WhatsApp or Landing Page) spent ₹2,000 or more in the last 3 hours but not a single lead reached the CRM | A form or tracking is broken, and money is going to waste |
| CPL spike | A campaign's cost per lead today is more than 2.5 times its cost over the last 3 days (needs at least ₹3,000 spent and 10 leads today) | A campaign suddenly stopped working |

**Testing the alerts:** the data has 22 problems planted on different dates, but only a few of them fall on today's date. So for 18 and 19 Dec 2026 I changed the data on purpose: one campaign spends 4 times as much for the same leads each day, and Instant Form leads stop reaching the CRM for several hours. I ran the alert code on that data and the right alerts fired.

### 3.5 How often it runs

I set it to run every hour. GitHub, though, treats scheduled jobs as "best effort", so on a busy day it skips some runs and it was running only about 2 to 4 times a day. To fix that, I set ten start times in every hour so GitHub gets ten chances to run it. It can still skip, so it is not a hard promise of every hour. I can also press run by hand any time. Every run rebuilds the whole table from scratch, so a skipped or repeated run never breaks anything. The data is just a bit older.

### 3.6 Keeping passwords safe

- The Google key and the Slack link are never in the code and never on GitHub
- On my laptop they sit in a `.env` file, which is listed in `.gitignore` so Git ignores it
- On GitHub they sit in **GitHub Secrets**
- Patient name and mobile number are removed before the lead table goes to BigQuery

### 3.7 Main data tables

**Funnel table** (BigQuery table `funnel`): one row per ad per day, **54 columns**.

| Column group | Columns |
|--------------|---------|
| Date and labels (5) | date, day_label, week_start, week_label, month_label |
| What the ad is (10) | campaign_id, campaign_name, adset_name, ad_name, destination, location, disease, age_group, audience, creative_format |
| Ads, top of the funnel (9) | spend, impressions, link_clicks, cpm, cpc, ctr, fb_leads, fb_cpl, ad_cvr |
| Bridge from ads to CRM (5) | crm_leads, overall_cpl, fb_minus_crm_leads, new_leads, returning_leads |
| Calls and consults, middle (11) | connected, connected_pct, cost_per_connected, not_connected, not_connected_pct, consult_booked, consult_booked_pct, cost_per_consult_booked, consult_done, consult_done_pct, cost_per_consult_done |
| Orders and money, bottom (14) | order_started, order_started_pct, cost_per_order_started, delivered, delivered_pct, cost_per_delivered, cancelled, cancelled_pct, refused_on_delivery, refunded, order_started_value, delivered_revenue, aov, roas |

**Lead table** (BigQuery table `leads`): one row per lead. It has the agent, doctor, city, state, source, call attempts and the funnel steps. Pages 2 and 3 use it, because agent and doctor can't sit in the funnel table without repeating the ad spend.

**A rule I follow in Looker:** the ratio columns in the funnel table are right only for one ad on one day. Whenever I group by anything else (campaign, week, total), I recalculate the ratio from the added-up columns, for example `SUM(spend) / SUM(link_clicks)` for cost per click. Never add up or average the ratio columns. When I did that by mistake, Connected % showed 23,398%.

### 3.8 Problems I hit and how I fixed them

| Problem | Why it happened | Fix |
|---------|-----------------|-----|
| Connected % showed 23,398% | Looker was adding up ready-made ratio columns | Built every ratio again in Looker from added-up columns |
| Cost per click on the dashboard was wrong (₹742) | The formula was upside down and not summed | `SUM(spend) / SUM(link_clicks)` |
| Disease, destination and other columns were blank in BigQuery when GitHub ran it, but fine on my laptop | The GitHub copy of the code had typos in the column names | Pushed the right file. Now I compare the GitHub file with my local one when results differ |
| New leads + returning leads didn't match total leads | There is a third type of customer, "Repeat enquiry", that I hadn't counted | Counted it together with returning leads |
| Connected + not connected was more than total leads | "Not interested" leads were counted as not connected, but they did pick up the call | Not connected = total leads minus connected |
| Function crashed with a `KeyError` | I passed the two tables in the wrong order | Meta table first, CRM table second |
| It ran only 2 to 4 times a day | GitHub skips scheduled runs when it is busy | Ten start times every hour |
| My Slack link showed up in a screenshot | I shared an image of my `.env` file | Made a new Slack link and never share secrets again |

---

## 4. Key Definitions

Some of these are simple, but I have written down exactly how I used them so there is no confusion.

| Term | How it is defined here | Watch out |
|------|------------------------|-----------|
| Lead (CRM lead) | One enquiry that reached the CRM, after removing repeats (same valid phone number again within 30 minutes) | A phone number that is not 10 digits starting with 6 to 9, or is 9999999999, is marked as bad but the lead is kept |
| Fb lead | What Meta says the ad got (its "results") | Different from CRM leads. The gap is normal and comes from tracking and unattributed leads |
| Unattributed lead | A lead whose tracking tag doesn't match any ad. About 14.5% of leads | They have no ad details and no spend, so cost numbers by campaign or disease leave them out |
| Customer type | New, Returning buyer or Repeat enquiry | Returning leads include repeat enquiries, so new + returning = all leads |
| Destination | Where the ad sends the person: Instant Form, WhatsApp or Landing Page | |
| Connected | At least one of up to 6 call attempts was picked up | A patient who picked up and said "not interested" still counts as connected |
| Called within 30 min | First call happened within 30 minutes of the lead coming in | Leads that come at night wait much longer, so I use this instead of the average minutes |
| Consult booked | The call ended with the patient booking a doctor consult | Includes consults that later happened or were missed |
| Consult done | The consult was completed | |
| No-show | A booked consult where the patient didn't turn up | Shown as a share of consults booked |
| Order started | After the consult, the patient started an order | An order starts only after a consult |
| Delivered | The order reached the patient | Orders still on the way are not counted yet |
| Cancelled | Cancelled before or after delivery | |
| RTO (refused on delivery) | The patient refused the parcel at the door (mostly cash on delivery) | Shown as a share of orders started |
| Cost per lead (CPL) | **Fb CPL** = spend ÷ Fb leads. **Overall CPL** = spend ÷ CRM leads | Use Overall CPL when you want the CPL that matches your real leads |
| Cost per consult done | Total ad spend ÷ consults done | Spend is for all leads, including those that never reached a consult |
| Delivered revenue | Order amount of delivered orders only | Does not include cancelled, refused or refunded orders |
| Value of orders started | Order amount of every order started | Always more than or equal to delivered revenue |
| ROAS | Delivered revenue ÷ ad spend | ROAS of 3.14 means every ₹1 spent brought ₹3.14 of delivered revenue |
| Average order value | On Page 3: value of orders started ÷ orders started. In the funnel table: delivered revenue ÷ delivered orders | The two use different bases, so they can differ |
| Consult → order % | Orders started ÷ consults completed | The doctor's conversion, because an order only starts after the consult |
| Revenue per consult | Value of orders started ÷ consults completed | How much order value one consult brings |
| Step rates | Booked % = booked ÷ connected. Done % = done ÷ booked. Order % = started ÷ done. Delivered % = delivered ÷ started | Each step divides by the step before it, not by all leads |
| Date used | Ad numbers use the ad's date. Lead numbers use the date the lead came in | An order for a lead from 5 days ago is shown on that lead's date |
| Recent days look low | Revenue and orders are counted on the lead's date, so leads from the last ~10 days have not finished their journey | Don't judge the last 10 days on revenue |

---

## 5. Repository Structure

```
healthcare-full-funnel-dashboard/
├── README.md
├── pipeline.py
├── functions.py
├── api.py
├── server.py
├── requirements.txt
├── .gitignore
├── .github/
│   └── workflows/
│       └── hourly.yml
├── data/
│   ├── meta_hourly.csv.gz
│   ├── crm_leads.csv.gz
│   ├── crm_events.csv.gz
│   └── campaign_budgets.csv.gz
└── Images/
    ├── Page 1 - Performance Dashboard.png
    ├── Page 2 - Call Agents Performance.png
    └── Page 3 - Doctor Performance.png
```

`.env` (passwords) is not in the repo on purpose. It stays on my laptop.

### What is in each file

| File | What it is |
|------|------------|
| [pipeline.py](pipeline.py) | The one script that runs everything, in order |
| [functions.py](functions.py) | All the functions: cleaning, funnel table, hourly table, alerts, Slack, BigQuery upload |
| [api.py](api.py) | Gives out the data, but only what has happened up to the current time |
| [server.py](server.py) | The mock Meta Ads and CRM APIs (token check, pages) |
| [requirements.txt](requirements.txt) | The Python libraries and versions it needs |
| [.gitignore](.gitignore) | Tells Git to ignore passwords and big or private files |
| [hourly.yml](.github/workflows/hourly.yml) | Tells GitHub when and how to run the script |

### Data files

| File | What it is |
|------|------------|
| [meta_hourly.csv.gz](data/meta_hourly.csv.gz) | Meta ad data, one row per ad per hour |
| [crm_leads.csv.gz](data/crm_leads.csv.gz) | One row per lead: who, where from, city, state |
| [crm_events.csv.gz](data/crm_events.csv.gz) | What happened to each lead and when: calls, consult, order |
| [campaign_budgets.csv.gz](data/campaign_budgets.csv.gz) | Daily budget of each campaign |

---

## 6. About me

Harshit Jangra · [GitHub](https://github.com/harshit-jangra) · [LinkedIn](https://www.linkedin.com/in/your-profile) · [Email](mailto:your@email.com)

1.5 years in digital marketing (agency, Meta Ads, social media, Google Ads, Instamart Ads).

I come from the ads side, so I picked a problem where ad numbers and sales numbers have to be read together. Here I did the full job: fetching the data, cleaning it, building the tables, putting them in BigQuery, making the dashboard, and setting it all to run on its own.

I want to move from the management and marketing side to the analyst (tech) side. In my 1.5 years of corporate work, the part I enjoyed most was researching competitors, working out what they were doing, and building and discussing strategies with the leaders (clients, VPs and founders).
