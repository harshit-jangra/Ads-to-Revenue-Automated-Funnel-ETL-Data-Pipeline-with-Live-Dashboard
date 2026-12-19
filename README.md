# 📊  Ads-to-Revenue Automated Funnel ETL Data Pipeline with Live Dashboard [Looker Studio link](https://datastudio.google.com/reporting/ef91f468-54a8-41f3-b7e3-89dc9967b2a8)

**Manager:** PPC team spends too much time on updating reports in Google Sheets, building client-requested custom reports and regularly checking performance of ads. Can you automate this workflow to reduce time spent on these activities?

|  |  |
|---|---|
| 🏷️ **Project type** | Workflow automation (operational efficiency) |
| 🛠️ **Tools** | Python (pandas, requests) · Google BigQuery · GitHub Actions · Looker Studio · Slack |
| 🗂️ **Data** | Made-up (synthetic) data that works like the real thing, 1 Nov 2026 – 31 Jan 2027 |
| 🔌 **How data comes in** | Two small mock APIs I built (Meta Ads + CRM). They only return what has already happened up to the current time in India |
| 📏 **Size** | ~486K hourly ad rows · ~82K leads · 26 campaigns · 14 doctors · 22 problems planted on purpose |

> ⚠️ None of this is real company data. The numbers show how the system works, not real business results.

---

## 📑 Index

| # | Section | What's inside |
|---|---|---|
| 1 | [🎯 Business Problem](#-1-business-problem) | The manual work and what was asked |
| 2 | [🏢 Company Workflow](#-2-company-workflow) | How a lead goes from ad to delivered order in the business |
| 3 | [📈 Dashboard](#-3-dashboard) | The 3 dashboard pages |
| 4 | [🔧 Approach](#-4-approach) | How the automation works, functions, alerts |
| 5 | [📖 Key Definitions](#-5-key-definitions) | Every metric: what it means and where it comes from |
| 6 | [📁 Repository Structure](#-6-repository-structure) | Which file is where |
| 7 | [👤 About me](#-7-about-me) | Who I am |

---

## 🎯 1. Business Problem

### 😩 Problem

The PPC team loses time on 3 manual jobs:

| Manual job | What I automated |
|---|---|
| 📝 Updating reports in Google Sheets | A script pulls Meta and CRM data, joins them, loads BigQuery on a schedule. Looker Studio reads it |
| 🧾 Building client-requested custom reports | One dashboard with filters and dropdowns (what each row is, day / week / month). Any cut is a click |
| 👀 Regularly checking ad performance | Slack send performance alerts if certain pre defined conditions are met |

### ❓ What was asked

- Automate the PPC team's reporting workflow
- Cut the time spent on: Sheets updates, custom client reports, manual ad checks
- Not an analysis project. The goal is **saving team hours**, not finding insights

---

## 🏢 2. Company Workflow

How a patient moves through the business, from ad to delivered order. This is the process the automation tracks.

```
Ad runs on Meta
      |
      v
Person clicks --> Instant Form / WhatsApp / Landing Page
      |
      v
Lead enters CRM --> assigned to a call agent
      |
      v
Agent calls (up to 6 attempts) --> Doctor consult booked
      |
      v
Consult done --> Order started (COD / Prepaid)
      |
      v
Delivered  (or Cancelled / Refused on delivery / Refunded)
```

1. 📢 PPC team runs Meta ads
2. 🖱️ Ads take people to an Instant Form, WhatsApp or a Landing Page
3. 📥 Leads come into the CRM
4. 🎧 Leads are assigned to call agents
5. 📞 Call agents call them (up to 6 attempts)
6. 🩺 Interested patients book a doctor consultation
7. 📦 After the consultation, the patient starts medicine orders recommended by doctor (COD or prepaid)
8. 🚚 Order is delivered (or cancelled, refused on delivery, refunded)
9. 💰 Delivered orders = revenue

The pipeline joins the Meta data (step 1) with the CRM data (steps 3 to 8) into one table.

---

## 📈 3. Dashboard

🔗 **Live dashboard:** [Looker Studio link](https://datastudio.google.com/reporting/ef91f468-54a8-41f3-b7e3-89dc9967b2a8)

It refreshes by itself. Every page has filters on top.

### 📄 Page 1: Performance Dashboard (ads to revenue)

![Page 1](images/page%201.png)

### 📞 Page 2: Call Agents Performance

![Page 2](images/page%202.png)

### 🩺 Page 3: Doctor Performance

![Page 3](images/page%203.png)

---

## 🔧 4. Approach

<img width="1641" height="632" alt="image" src="https://github.com/user-attachments/assets/6c5b526c-428a-4df0-92de-18dee75ab1fc" />


### 🔄 4.1 How it works

One Python script does everything. GitHub starts it on a schedule.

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

### 🪜 4.2 Workflow

| Step | Tool | What I did | File |
|---|---|---|---|
| 1 | Python | Built 2 mock APIs (Meta Ads + HubSpot-style CRM): token needed, data in pages, only returns data up to now | [api.py](api.py) · [server.py](server.py) |
| 2 | Python (requests) | Pulled every page of Meta and CRM data | [pipeline.py](pipeline.py) |
| 3 | Python (pandas) | Cleaned both: fixed text/numbers, removed repeats, marked bad phone numbers, tagged each lead's funnel steps | [functions.py](functions.py) |
| 4 | Python (pandas) | Joined ads + leads into one table: one row per ad per day, 54 columns | [functions.py](functions.py) |
| 5 | Python (pandas) | Built an hour-by-hour table for alert checks | [functions.py](functions.py) |
| 6 | Slack | Sent a message when a check fails | [functions.py](functions.py) |
| 7 | BigQuery | Replaced the funnel and leads tables on every run | [functions.py](functions.py) |
| 8 | GitHub Actions | Scheduled the script, passwords in GitHub Secrets | [hourly.yml](.github/workflows/hourly.yml) |
| 9 | Looker Studio | Built 3 pages with filters, dropdowns, colour-coded tables, line charts | [Dashboard](YOUR-LOOKER-STUDIO-LINK) |

### 🧩 4.3 What each function does

All in [functions.py](functions.py).

| Function | What it does |
|---|---|
| `clean_meta` | Fixes column names, text → numbers, blanks → 0, removes repeated rows |
| `clean_crm` | Keeps the latest copy of a repeated lead, cleans UTM tags, marks bad phone numbers, removes same-phone repeats within 30 min, adds yes/no columns (called, connected, booked, consult done, ordered, delivered) |
| `build_funnel` | **Main one.** Sums Meta to one row per ad per day → matches each lead to its ad → sums lead steps → joins both → splits ad name into columns (campaign, destination, disease, age group, audience, creative type) → adds cost and rate columns |
| `build_hourly` | Same idea, but per ad per hour. Only spend, clicks, lead counts. Used for alerts |
| `hourly_alerts` | Reads the hourly table, sends a Slack message per problem |
| `send_slack` | Posts a message to Slack |
| `upload_to_bigquery` | Replaces the table in BigQuery. Google key comes from a secret, never the code |

**How a lead is matched to an ad:**

- Every lead has a tracking tag with the ad name
- Tag matches an ad → done
- Tag is cut short → matched only if it fits exactly **one** ad
- Still no match (~14.5% of leads) → goes to `(unattributed)_<source>`, like `(unattributed)_whatsapp`. These rows have no spend

### 🚨 4.4 Slack alerts

Checked on every run, using the hourly table.

| Alert | Fires when |
|---|---|
| 🔴 No spend | No ad spent anything in the last 3 hours |
| 🌑 Channel gone dark | A destination (Instant Form / WhatsApp / Landing Page) spent ₹2,000+ in 3 hours but **0 leads** reached the CRM |
| 📈 CPL spike | A campaign's CPL today is **2.5×** its last-3-day CPL (needs ₹3,000+ spent and 10+ leads today) |

**🧪 How I tested it**

- The data has 22 planted problems, but few fall on today's date
- For 18–19 Dec 2026 I edited the data on purpose:
  - One campaign spends 4× for the same leads
  - Instant Form leads stop reaching the CRM for several hours
- Ran the alert code → the right alerts fired

### ⏱️ 4.5 How often it runs

| Point | Detail |
|---|---|
| Goal | Run every hour |
| Problem | GitHub treats scheduled jobs as "best effort" and skipped runs, so it ran only 2–4 times a day |
| Fix | Set **10 start times per hour**, so GitHub gets 10 chances |
| Still not a promise | It can still skip. I can also press run by hand |
| Why it's safe | Every run rebuilds the whole table from scratch, so a skipped or repeated run breaks nothing. Data is just a bit older |

### 🔐 4.6 Keeping passwords safe

- Google key and Slack link are **never in the code or on GitHub**
- Laptop: stored in a `.env` file, listed in `.gitignore`
- GitHub: stored in GitHub Secrets
- Patient name and mobile number are **removed** before the leads table goes to BigQuery

---

## 📖 5. Key Definitions

Every metric used in the Looker dashboard.

> 📌 **Data source key**
> - **Meta data** = Meta Ads API rows (`meta_hourly`, one row per ad per hour)
> - **CRM data** = CRM API rows (`crm_leads`, one row per lead)
> - **Direct** = taken straight from a column
> - **Formula** = calculated from other columns (the columns used are named)

### 🏷️ Funnel table: labels (used as filters and table rows)

| Term | Definition | Data source |
|---|---|---|
| `date` | Day of the row. Ad numbers use the ad's date, lead numbers use the date the lead came in | Direct: `date` (Meta data) and `lead_datetime` (CRM data) |
| `day_label` | Date as text, YYYY-MM-DD | Formula: from `date` |
| `week_label` | Week as text: Monday to Sunday range | Formula: from `date` |
| `month_label` | Month as text, YYYY-MM | Formula: from `date` |
| `campaign_name` | Meta campaign the ad belongs to | Direct: `campaign_name` (Meta data) |
| `adset_name` | Meta ad set the ad belongs to | Direct: `adset_name` (Meta data) |
| `ad_name` | The individual ad. Leads with no matching ad sit under `(unattributed)_<destination>` | Direct: `ad_name` (Meta data). Leads matched to it using `utm_content` (CRM data) |
| `destination` | Where the ad sends people: Instant Form, WhatsApp or Landing Page | Formula: split `ad_name` on `_`, part 4. Unattributed rows use `source_type` (CRM data) |
| `disease` | Disease the ad targets | Formula: split `ad_name` on `_`, part 5 |
| `age_group` | Age group the ad targets, e.g. 35-54 | Formula: split `ad_name` on `_`, part 6 |
| `audience` | Audience type: broad, interest or lookalike | Formula: split `ad_name` on `_`, part 7 |
| `creative_format` | Ad creative type: image, video or carousel | Formula: split `ad_name` on `_`, part 8 |

### 📢 Funnel table: top of funnel (Meta side)

| Term | Definition | Data source |
|---|---|---|
| `spend` | Money spent on ads (INR) | Direct: `spend` (Meta data), summed per ad per day |
| `impressions` | Times the ad was shown | Direct: `impressions` (Meta data) |
| `link_clicks` | Clicks on the ad link | Direct: `inline_link_clicks` (Meta data) |
| `fb_leads` | Leads Meta says the ad got. Blank = 0 | Direct: `results` (Meta data) |
| `cpm` | Cost per 1,000 impressions | Formula: `spend` ÷ `impressions` × 1000 |
| `cpc` | Cost per click | Formula: `spend` ÷ `link_clicks` |
| `ctr` | Share of impressions that got a click | Formula: `link_clicks` ÷ `impressions` |
| `fb_cpl` | Cost per lead, as Meta counts leads | Formula: `spend` ÷ `fb_leads` |
| `ad_cvr` | Share of clicks that became a Meta lead | Formula: `fb_leads` ÷ `link_clicks` |

### 🌉 Funnel table: bridge (Meta to CRM)

| Term | Definition | Data source |
|---|---|---|
| `crm_leads` | **Lead:** one enquiry that reached the CRM, after removing repeats (same valid phone within 30 min) | Direct: count of leads (`lead_id`, CRM data), matched to the ad by `utm_content`, per ad per lead date |
| `overall_cpl` | Cost per lead, using real CRM leads | Formula: `spend` ÷ `crm_leads` |
| `fb_minus_crm_leads` | Gap between Meta's lead count and the CRM's. A gap is normal. Read it at campaign, destination or total level only | Formula: `fb_leads` − `crm_leads` |
| `new_leads` | Leads from first-time customers | Direct: count of leads where `customer_type` = New (CRM data) |
| `returning_leads` | Leads from existing customers (Returning buyer + Repeat enquiry) | Direct: count of leads where `customer_type` = Returning buyer or Repeat enquiry (CRM data) |
| Unattributed lead | A lead whose tracking tag matches no ad (~14.5%). No ad details and no spend, so cost numbers by campaign or disease leave it out | Formula: `utm_content` (CRM data) not matching any `ad_name` (Meta data) |

### 📞 Funnel table: middle of funnel (calls and consults)

| Term | Definition | Data source |
|---|---|---|
| `connected` | Leads where at least 1 of up to 6 call attempts was picked up. "Picked up and said not interested" still counts | Direct: count of leads where any of `attempt_1` to `attempt_6` = Connected (CRM data) |
| `connected_pct` | Share of leads that connected | Formula: `connected` ÷ `crm_leads` |
| `cost_per_connected` | Ad spend per connected lead | Formula: `spend` ÷ `connected` |
| `not_connected` | Leads that never picked up the call | Formula: `crm_leads` − `connected` |
| `not_connected_pct` | Share of leads not connected | Formula: `not_connected` ÷ `crm_leads` |
| `consult_booked` | Call ended with a booked doctor consult. Includes consults that later happened or were missed | Direct: count of leads where `final_status` = Booked (CRM data) |
| `consult_booked_pct` | Share of connected leads that booked | Formula: `consult_booked` ÷ `connected` |
| `cost_per_consult_booked` | Ad spend per booked consult | Formula: `spend` ÷ `consult_booked` |
| `consult_done` | Consult was completed | Direct: count of leads where `consultation_status` = Completed (CRM data) |
| `consult_done_pct` | Share of booked consults that were completed | Formula: `consult_done` ÷ `consult_booked` |
| `cost_per_consult_done` | Ad spend per completed consult. Spend covers all leads, even those that never reached a consult | Formula: `spend` ÷ `consult_done` |

### 📦 Funnel table: bottom of funnel (orders and money)

| Term | Definition | Data source |
|---|---|---|
| `order_started` | Patient started an order after the consult | Direct: count of leads where `order_status` = Order Started (CRM data) |
| `order_started_pct` | Share of completed consults that became orders | Formula: `order_started` ÷ `consult_done` |
| `cost_per_order_started` | Ad spend per started order | Formula: `spend` ÷ `order_started` |
| `delivered` | Order reached the patient. Orders still on the way are not counted | Direct: count of leads where `order_final_status` = Delivered (CRM data) |
| `delivered_pct` | Share of started orders that were delivered | Formula: `delivered` ÷ `order_started` |
| `cost_per_delivered` | Ad spend per delivered order | Formula: `spend` ÷ `delivered` |
| `cancelled` | Order cancelled before or after delivery | Direct: count of leads where `order_final_status` = Cancelled before delivery or Cancelled after delivery (CRM data) |
| `cancelled_pct` | Share of started orders that were cancelled (Looker card: Order Cancel %) | Formula: `cancelled` ÷ `order_started` |
| `refused_on_delivery` | **RTO:** patient refused the parcel at the door (mostly COD) | Direct: count of leads where `order_final_status` = Refused on delivery (CRM data) |
| RTO % | Share of started orders that were refused on delivery (Looker card) | Formula: `refused_on_delivery` ÷ `order_started` |
| `refunded` | Order was refunded | Direct: count of leads where `order_final_status` = Refunded (CRM data) |
| `order_started_value` | Order amount of every order started. Always ≥ delivered revenue | Direct: sum of `order_amount` for started orders (CRM data) |
| `delivered_revenue` | Order amount of delivered orders only. Excludes cancelled, refused and refunded | Direct: sum of `order_amount` where `order_final_status` = Delivered (CRM data) |
| `aov` | Average value of a delivered order | Formula: `delivered_revenue` ÷ `delivered` |
| `roas` | Delivered revenue per ₹1 of ad spend. ROAS 3.14 = ₹3.14 per ₹1 | Formula: `delivered_revenue` ÷ `spend` |

### 🎧 Leads table (Pages 2 and 3: agents and doctors)

| Term | Definition | Data source |
|---|---|---|
| Total Leads | Number of leads | Direct: count of rows in the leads table (one row per lead) |
| Avg. Minutes to 1st Call | Average minutes from lead coming in to first call | Formula: `first_call_datetime` − `lead_datetime`, averaged |
| Called within 30 min % | Share of leads called within 30 minutes. Used instead of the average because night leads wait much longer | Formula: leads with minutes to first call ≤ 30 ÷ Total Leads |
| Avg. Attempts to Connect | Average call attempts used until a call connected | Direct: from `attempt_1` to `attempt_6` (CRM data) |
| Follow-up % | Share of leads parked as follow-up | Formula: leads with `final_status` = Follow up ÷ Total Leads |
| No-show % | Share of booked consults where the patient didn't turn up | Formula: leads with `consultation_status` = No-show ÷ leads with `final_status` = Booked |
| Consults Completed | Doctor consults that were completed | Direct: count of leads where `consultation_status` = Completed (CRM data) |
| Orders Started | Orders started after a consult | Direct: count of leads where `ordered` = TRUE |
| Consult → Order % | Doctor's conversion. An order starts only after a consult | Formula: Orders Started ÷ Consults Completed |
| Value of Orders Started | Order amount of every order started | Direct: sum of `order_amount` where `ordered` = TRUE |
| Avg. Order Value (Page 3) | Average value of a started order. Differs from `aov` above, which uses delivered orders | Formula: Value of Orders Started ÷ Orders Started |
| Revenue per Consult | Order value one completed consult brings | Formula: Value of Orders Started ÷ Consults Completed |
| Delivered Revenue (Page 3) | Order amount of delivered orders | Direct: sum of `order_amount` where `order_final_status` = Delivered (CRM data) |

### 📝 Notes

- Step rates (booked %, done %, order %, delivered %) divide by the **step before**, not by all leads
- Orders and revenue count on the **lead's date**, so the last ~10 days look low. They haven't finished their journey yet

---

## 📁 6. Repository Structure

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
│   └── crm_events.csv.gz
└── Images/
    ├── Page 1 - Performance Dashboard.png
    ├── Page 2 - Call Agents Performance.png
    └── Page 3 - Doctor Performance.png
```

> 🔒 `.env` (passwords) is not in the repo on purpose. It stays on my laptop.

### 🐍 Code files

| File | What it is |
|---|---|
| [pipeline.py](pipeline.py) | The one script that runs everything, in order |
| [functions.py](functions.py) | Cleaning, funnel table, hourly table, alerts, Slack, BigQuery upload |
| [api.py](api.py) | Gives out data, only what has happened up to now |
| [server.py](server.py) | The mock Meta Ads + CRM APIs (token check, pages) |
| [requirements.txt](requirements.txt) | Python libraries and versions |
| [.gitignore](.gitignore) | Tells Git to ignore passwords and big/private files |
| [hourly.yml](.github/workflows/hourly.yml) | Tells GitHub when and how to run the script |

### 🗃️ Data files

| File | What it is |
|---|---|
| [meta_hourly.csv.gz](data/meta_hourly.csv.gz) | Meta ad data, one row per ad per hour |
| [crm_leads.csv.gz](data/crm_leads.csv.gz) | One row per lead: who, where from, city, state |
| [crm_events.csv.gz](data/crm_events.csv.gz) | What happened to each lead and when: calls, consult, order |

---

## 👤 7. About me

**Harshit Jangra** · [GitHub](https://github.com/harshit-jangra) · [LinkedIn](https://www.linkedin.com/in/your-profile) · [Email](mailto:your@email.com)

- 💼 1.5 years in digital marketing (agency: Meta Ads, Google Ads, social media, Instamart Ads)
- 🎯 Picked this problem because ad numbers and sales numbers have to be read together, and I come from the ads side
- 🔧 Did the full job here: fetched data → cleaned it → built tables → loaded BigQuery → built the dashboard → automated it
- 🚀 Moving from the marketing side to the analyst (tech) side. What I enjoyed most in 1.5 years: researching competitors, working out their strategy, and discussing strategy with clients, VPs and founders
