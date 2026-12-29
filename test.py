"""
Airbnb Listings - Full Data Cleaning Pipeline
=============================================
Source  : insideairbnb.com  (listings.csv.gz)
Input   : data/raw/listings.csv.gz
Output  : data/clean/listings_clean.csv
         data/clean/cleaning_report.txt

Requirements:
    pip install pandas numpy matplotlib seaborn
"""

import ast
import re
import json
import textwrap
from pathlib import Path
from datetime import datetime

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")          # non-interactive backend (no GUI needed)
import matplotlib.pyplot as plt
import seaborn as sns

# ── Paths ──────────────────────────────────────────────────────────────────
RAW   = Path("data/raw/listings.csv.gz")
CLEAN = Path("data/clean/listings_clean.csv")
REPORT= Path("data/clean/cleaning_report.txt")
PLOTS = Path("data/clean/plots")
PLOTS.mkdir(parents=True, exist_ok=True)
CLEAN.parent.mkdir(parents=True, exist_ok=True)

# ── Audit log (every decision recorded) ───────────────────────────────────
log = []

def note(msg):
    print(msg)
    log.append(msg)


# ══════════════════════════════════════════════════════════════════════════
# STEP 1 — LOAD
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 1: LOAD ──────────────────────────────────────────────")
df = pd.read_csv(RAW, compression="gzip", low_memory=False)
note(f"Raw shape : {df.shape[0]:,} rows × {df.shape[1]} columns")

raw_shape = df.shape   # save for final report


# ══════════════════════════════════════════════════════════════════════════
# STEP 2 — COLUMN SELECTION
# Keep only analysis-relevant columns; drop HTML blobs and redundant IDs
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 2: COLUMN SELECTION ──────────────────────────────────")

KEEP = [
    # Identifiers
    "id", "listing_url", "name",
    # Host
    "host_id", "host_name", "host_since", "host_response_time",
    "host_response_rate", "host_acceptance_rate", "host_is_superhost",
    "host_listings_count", "host_identity_verified",
    # Location
    "neighbourhood_cleansed", "neighbourhood_group_cleansed",
    "latitude", "longitude", "property_type", "room_type",
    # Capacity & physical
    "accommodates", "bathrooms_text", "bedrooms", "beds",
    "amenities",
    # Pricing
    "price", "minimum_nights", "maximum_nights",
    # Availability
    "availability_30", "availability_60", "availability_90", "availability_365",
    # Reviews
    "number_of_reviews", "first_review", "last_review",
    "review_scores_rating", "review_scores_accuracy", "review_scores_cleanliness",
    "review_scores_checkin", "review_scores_communication",
    "review_scores_location", "review_scores_value",
    "reviews_per_month",
    # License / instant book
    "instant_bookable",
]

# Keep only columns that actually exist in this city's export
KEEP = [c for c in KEEP if c in df.columns]
df = df[KEEP].copy()
note(f"Kept {len(KEEP)} columns (dropped {raw_shape[1] - len(KEEP)} HTML/redundant cols)")


# ══════════════════════════════════════════════════════════════════════════
# STEP 3 — DUPLICATES
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 3: DUPLICATES ────────────────────────────────────────")
dupes = df.duplicated(subset="id").sum()
note(f"Duplicate listing IDs found : {dupes}")
df.drop_duplicates(subset="id", inplace=True)
note(f"Rows after dedup : {len(df):,}")


# ══════════════════════════════════════════════════════════════════════════
# STEP 4 — PRICE  "$1,200.00" → float
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 4: PRICE ─────────────────────────────────────────────")
note(f"Sample raw price : {df['price'].dropna().head(5).tolist()}")

df["price"] = (
    df["price"]
    .astype(str)
    .str.replace(r"[\$,]", "", regex=True)
    .str.strip()
    .pipe(pd.to_numeric, errors="coerce")
)

zero_price = (df["price"] == 0).sum()
note(f"Zero-price listings : {zero_price}  → set to NaN (likely data error)")
df.loc[df["price"] == 0, "price"] = np.nan

note(f"Price range : ${df['price'].min():,.2f} – ${df['price'].max():,.2f}  "
     f"| median ${df['price'].median():,.2f}")


# ══════════════════════════════════════════════════════════════════════════
# STEP 5 — RATE COLUMNS  "97%" → 0.97
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 5: RATE COLUMNS ──────────────────────────────────────")
for col in ["host_response_rate", "host_acceptance_rate"]:
    if col in df.columns:
        note(f"  {col} sample : {df[col].dropna().head(3).tolist()}")
        df[col] = (
            df[col]
            .astype(str)
            .str.replace("%", "", regex=False)
            .str.strip()
            .pipe(pd.to_numeric, errors="coerce")
            .div(100)
        )
        note(f"  {col} → float, range {df[col].min():.2f}–{df[col].max():.2f}")


# ══════════════════════════════════════════════════════════════════════════
# STEP 6 — BATHROOMS  "1.5 baths" / "Half-bath" / "Shared half-bath" → float
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 6: BATHROOMS ─────────────────────────────────────────")
if "bathrooms_text" in df.columns:
    note(f"Unique formats : {df['bathrooms_text'].dropna().unique()[:10].tolist()}")

    def parse_bathrooms(val):
        if pd.isna(val):
            return np.nan
        v = str(val).lower().strip()
        if "half" in v:
            return 0.5
        m = re.search(r"(\d+\.?\d*)", v)
        return float(m.group(1)) if m else np.nan

    df["bathrooms"] = df["bathrooms_text"].apply(parse_bathrooms)
    df.drop(columns="bathrooms_text", inplace=True)
    note(f"bathrooms range : {df['bathrooms'].min()} – {df['bathrooms'].max()}")


# ══════════════════════════════════════════════════════════════════════════
# STEP 7 — AMENITIES  '["Wifi","Kitchen"]' → Python list → count + flags
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 7: AMENITIES ─────────────────────────────────────────")
if "amenities" in df.columns:
    def parse_amenities(val):
        if pd.isna(val) or val == "":
            return []
        try:
            return json.loads(val)
        except (json.JSONDecodeError, TypeError):
            try:
                return ast.literal_eval(val)
            except Exception:
                return []

    df["amenities_list"]  = df["amenities"].apply(parse_amenities)
    df["amenities_count"] = df["amenities_list"].apply(len)

    # Useful binary flags for analysis
    key_amenities = {
        "has_wifi":    ["Wifi", "wifi"],
        "has_kitchen": ["Kitchen", "Full kitchen"],
        "has_parking": ["Free parking", "Paid parking", "Free street parking"],
        "has_ac":      ["Air conditioning"],
        "has_tv":      ["TV", "Cable TV", "HDTV"],
        "has_washer":  ["Washer"],
        "has_gym":     ["Gym", "Exercise equipment"],
        "has_pool":    ["Pool", "Private pool", "Shared pool"],
    }
    for flag, keywords in key_amenities.items():
        df[flag] = df["amenities_list"].apply(
            lambda lst: any(k in lst for k in keywords)
        )

    df.drop(columns=["amenities", "amenities_list"], inplace=True)
    note(f"amenities_count range : {df['amenities_count'].min()} – {df['amenities_count'].max()}")
    note(f"WiFi availability : {df['has_wifi'].mean()*100:.1f}%")


# ══════════════════════════════════════════════════════════════════════════
# STEP 8 — BOOLEAN COLUMNS  "t"/"f" → True/False
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 8: BOOLEAN COLUMNS ───────────────────────────────────")
bool_cols = ["host_is_superhost", "host_identity_verified", "instant_bookable"]
bool_cols = [c for c in bool_cols if c in df.columns]

for col in bool_cols:
    note(f"  {col} raw values : {df[col].value_counts(dropna=False).to_dict()}")
    df[col] = df[col].map({"t": True, "f": False, "1": True, "0": False})

note(f"Superhost rate : {df['host_is_superhost'].mean()*100:.1f}%" if "host_is_superhost" in df.columns else "")


# ══════════════════════════════════════════════════════════════════════════
# STEP 9 — DATES  → datetime64
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 9: DATES ─────────────────────────────────────────────")
date_cols = ["host_since", "first_review", "last_review"]
date_cols = [c for c in date_cols if c in df.columns]

for col in date_cols:
    df[col] = pd.to_datetime(df[col], errors="coerce")
    nulls = df[col].isna().sum()
    note(f"  {col} → datetime | {nulls} unparseable → NaN")

# Derived: days since last review (listing activity signal)
if "last_review" in df.columns:
    today = pd.Timestamp.today().normalize()
    df["days_since_last_review"] = (today - df["last_review"]).dt.days
    note(f"days_since_last_review : median {df['days_since_last_review'].median():.0f} days")


# ══════════════════════════════════════════════════════════════════════════
# STEP 10 — NEIGHBOURHOOD CASING
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 10: NEIGHBOURHOOD ────────────────────────────────────")
if "neighbourhood_cleansed" in df.columns:
    before = df["neighbourhood_cleansed"].nunique()
    df["neighbourhood_cleansed"] = df["neighbourhood_cleansed"].str.strip().str.title()
    after = df["neighbourhood_cleansed"].nunique()
    note(f"Unique neighbourhoods : {before} → {after} (after title casing)")


# ══════════════════════════════════════════════════════════════════════════
# STEP 11 — NUMERIC VALIDATION & OUTLIERS
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 11: NUMERIC VALIDATION ───────────────────────────────")

# accommodates
if "accommodates" in df.columns:
    bad = (df["accommodates"] < 1) | (df["accommodates"] > 50)
    note(f"accommodates out of [1,50] : {bad.sum()} rows → NaN")
    df.loc[bad, "accommodates"] = np.nan

# minimum_nights
if "minimum_nights" in df.columns:
    bad = df["minimum_nights"] > 365
    note(f"minimum_nights > 365 : {bad.sum()} rows → NaN  (not a short-term rental)")
    df.loc[bad, "minimum_nights"] = np.nan

# review scores must be 0–5
score_cols = [c for c in df.columns if c.startswith("review_scores_")]
for col in score_cols:
    bad = (df[col] < 0) | (df[col] > 5)
    if bad.any():
        note(f"  {col}: {bad.sum()} out-of-range → NaN")
        df.loc[bad, col] = np.nan

# Price outliers (IQR method — flag, not remove)
if "price" in df.columns:
    Q1 = df["price"].quantile(0.25)
    Q3 = df["price"].quantile(0.75)
    IQR = Q3 - Q1
    lower, upper = Q1 - 1.5 * IQR, Q3 + 1.5 * IQR
    df["price_outlier"] = (df["price"] < lower) | (df["price"] > upper)
    note(f"Price outliers (IQR flag) : {df['price_outlier'].sum()} rows  "
         f"(kept — flagged for analyst)")


# ══════════════════════════════════════════════════════════════════════════
# STEP 12 — MISSING VALUE STRATEGY
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 12: MISSING VALUE STRATEGY ──────────────────────────")
null_pct = (df.isnull().sum() / len(df) * 100).sort_values(ascending=False)
note("Null % per column (top 15):")
note(null_pct[null_pct > 0].head(15).to_string())

# Drop columns where > 50 % is missing (not useful for analysis)
high_null_cols = null_pct[null_pct > 50].index.tolist()
if high_null_cols:
    note(f"\nDropping {len(high_null_cols)} columns with >50% nulls: {high_null_cols}")
    df.drop(columns=high_null_cols, inplace=True)

# Impute numeric review scores with median
score_cols = [c for c in df.columns if c.startswith("review_scores_")]
for col in score_cols:
    median = df[col].median()
    filled = df[col].isna().sum()
    df[col].fillna(median, inplace=True)
    note(f"  {col}: filled {filled} NaN → median {median:.2f}")

# Impute bedrooms / beds with median
for col in ["bedrooms", "beds", "bathrooms"]:
    if col in df.columns:
        median = df[col].median()
        filled = df[col].isna().sum()
        df[col].fillna(median, inplace=True)
        note(f"  {col}: filled {filled} NaN → median {median}")

# reviews_per_month: 0 if no reviews yet
if "reviews_per_month" in df.columns:
    filled = df["reviews_per_month"].isna().sum()
    df["reviews_per_month"].fillna(0, inplace=True)
    note(f"  reviews_per_month: filled {filled} NaN → 0 (no reviews yet)")

# price: drop rows with no price (can't be analysed)
before = len(df)
df.dropna(subset=["price"], inplace=True)
note(f"  price: dropped {before - len(df)} rows with no price")


# ══════════════════════════════════════════════════════════════════════════
# STEP 13 — FINAL DTYPES OPTIMISATION
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 13: DTYPES OPTIMISATION ──────────────────────────────")

# Downcast floats
float_cols = df.select_dtypes(include="float64").columns
df[float_cols] = df[float_cols].apply(pd.to_numeric, downcast="float")

# Category dtype for low-cardinality strings
cat_cols = ["room_type", "property_type", "host_response_time",
            "neighbourhood_cleansed", "neighbourhood_group_cleansed"]
cat_cols = [c for c in cat_cols if c in df.columns]
for col in cat_cols:
    df[col] = df[col].astype("category")

mem_mb = df.memory_usage(deep=True).sum() / 1_048_576
note(f"Memory after optimisation : {mem_mb:.1f} MB")


# ══════════════════════════════════════════════════════════════════════════
# STEP 14 — VISUALISE  (before / after null heatmap + price distribution)
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 14: PLOTS ────────────────────────────────────────────")

# 1. Null heatmap (after cleaning)
null_data = df.isnull().mean().sort_values() * 100
fig, ax = plt.subplots(figsize=(8, max(4, len(null_data) * 0.3)))
null_data[null_data > 0].sort_values().plot(kind="barh", ax=ax, color="#e06c75")
ax.set_xlabel("% Missing")
ax.set_title("Remaining Missing Values After Cleaning")
plt.tight_layout()
fig.savefig(PLOTS / "null_heatmap.png", dpi=120)
plt.close()
note(f"  Saved: {PLOTS / 'null_heatmap.png'}")

# 2. Price distribution (cleaned, non-outlier)
clean_price = df.loc[~df["price_outlier"], "price"] if "price_outlier" in df.columns else df["price"]
fig, ax = plt.subplots(figsize=(9, 4))
ax.hist(clean_price.dropna(), bins=60, color="#61afef", edgecolor="white", linewidth=0.4)
ax.set_xlabel("Price per night ($)")
ax.set_ylabel("Count")
ax.set_title("Price Distribution (outliers excluded)")
plt.tight_layout()
fig.savefig(PLOTS / "price_distribution.png", dpi=120)
plt.close()
note(f"  Saved: {PLOTS / 'price_distribution.png'}")

# 3. Room type counts
if "room_type" in df.columns:
    fig, ax = plt.subplots(figsize=(7, 4))
    df["room_type"].value_counts().plot(kind="bar", ax=ax, color="#98c379")
    ax.set_xlabel("Room Type")
    ax.set_ylabel("Count")
    ax.set_title("Listings by Room Type")
    plt.xticks(rotation=30, ha="right")
    plt.tight_layout()
    fig.savefig(PLOTS / "room_type.png", dpi=120)
    plt.close()
    note(f"  Saved: {PLOTS / 'room_type.png'}")


# ══════════════════════════════════════════════════════════════════════════
# STEP 15 — EXPORT & REPORT
# ══════════════════════════════════════════════════════════════════════════
note("\n── STEP 15: EXPORT ───────────────────────────────────────────")
df.to_csv(CLEAN, index=False)
note(f"Clean file saved → {CLEAN}")
note(f"Final shape : {df.shape[0]:,} rows × {df.shape[1]} columns")
note(f"(Started with {raw_shape[0]:,} rows × {raw_shape[1]} columns)")

# ── Cleaning report ────────────────────────────────────────────────────
report_lines = [
    "=" * 60,
    "AIRBNB DATA CLEANING REPORT",
    f"Generated : {datetime.now().strftime('%Y-%m-%d %H:%M')}",
    "=" * 60,
    f"Raw shape        : {raw_shape[0]:,} rows × {raw_shape[1]} columns",
    f"Clean shape      : {df.shape[0]:,} rows × {df.shape[1]} columns",
    f"Rows removed     : {raw_shape[0] - df.shape[0]:,}",
    f"Columns removed  : {raw_shape[1] - df.shape[1]}",
    "",
    "── KEY TRANSFORMATIONS ──",
    *log,
]
REPORT.write_text("\n".join(report_lines), encoding="utf-8")
note(f"Report saved  → {REPORT}")
note("\n✅  Pipeline complete.")
