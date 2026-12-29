"""
Airbnb Listings — Streamlit Dashboard
======================================
Connects to PostgreSQL table: listings_clean

Run:
    streamlit run dashboard/app.py
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from sqlalchemy import create_engine, text

# ── Page config ────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Airbnb Listings Dashboard",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── DB connection ───────────────────────────────────────────────────────────
@st.cache_resource
def get_engine():
    USER     = st.secrets["db_user"]
    PASSWORD = st.secrets["db_password"]
    HOST     = st.secrets["db_host"]
    PORT     = st.secrets["db_port"]
    DATABASE = st.secrets["db_name"]
    # Use SSL for Neon (cloud), skip SSL for localhost
    sslmode = "disable" if HOST in ("localhost", "127.0.0.1") else "require"
    url = f"postgresql+psycopg2://{USER}:{PASSWORD}@{HOST}:{PORT}/{DATABASE}?sslmode={sslmode}"
    return create_engine(url, connect_args={"connect_timeout": 10})

@st.cache_data(ttl=300)
def run_query(sql, params=None):
    with get_engine().connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)

# ── Sidebar — Filters ───────────────────────────────────────────────────────
st.sidebar.title("🔎 Filters")

neighbourhoods = run_query(
    "SELECT DISTINCT neighbourhood_cleansed FROM listings_clean ORDER BY 1"
)["neighbourhood_cleansed"].tolist()

room_types = run_query(
    "SELECT DISTINCT room_type FROM listings_clean ORDER BY 1"
)["room_type"].tolist()

selected_neighbourhoods = st.sidebar.multiselect(
    "Neighbourhood", neighbourhoods, default=[]
)
selected_room_types = st.sidebar.multiselect(
    "Room Type", room_types, default=[]
)
price_range = st.sidebar.slider(
    "Price Range ($/night)", 0, 2000, (0, 500), step=10
)
superhost_only = st.sidebar.checkbox("Superhosts only")

# Build WHERE clause dynamically
where_clauses = [
    "price BETWEEN :min_price AND :max_price",
]
params = {"min_price": price_range[0], "max_price": price_range[1]}

if selected_neighbourhoods:
    placeholders = ", ".join([f":n{i}" for i in range(len(selected_neighbourhoods))])
    where_clauses.append(f"neighbourhood_cleansed IN ({placeholders})")
    for i, n in enumerate(selected_neighbourhoods):
        params[f"n{i}"] = n

if selected_room_types:
    placeholders = ", ".join([f":r{i}" for i in range(len(selected_room_types))])
    where_clauses.append(f"room_type IN ({placeholders})")
    for i, r in enumerate(selected_room_types):
        params[f"r{i}"] = r

if superhost_only:
    where_clauses.append("host_is_superhost = TRUE")

WHERE = "WHERE " + " AND ".join(where_clauses)


# ── Load filtered data ──────────────────────────────────────────────────────
kpi_sql = f"""
SELECT
    COUNT(*)                                             AS total_listings,
    ROUND(AVG(price)::NUMERIC, 2)                        AS avg_price,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY price)   AS median_price,
    ROUND(AVG(review_scores_rating)::NUMERIC, 2)         AS avg_rating,
    ROUND(100.0 * SUM(CASE WHEN host_is_superhost THEN 1 ELSE 0 END) / COUNT(*), 1)
                                                         AS superhost_pct,
    ROUND(AVG(amenities_count)::NUMERIC, 1)              AS avg_amenities
FROM listings_clean {WHERE}
"""
kpi = run_query(kpi_sql, params).iloc[0]


# ══════════════════════════════════════════════════════════════════════════
# HEADER
# ══════════════════════════════════════════════════════════════════════════
st.title("🏠 Airbnb Listings Dashboard")
st.caption("Source: Inside Airbnb  |  Table: listings_clean")
st.markdown("---")

# ── KPI Row ─────────────────────────────────────────────────────────────────
c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Total Listings",   f"{int(kpi['total_listings']):,}")
c2.metric("Avg Price / Night",f"${kpi['avg_price']:,.0f}")
c3.metric("Median Price",     f"${kpi['median_price']:,.0f}")
c4.metric("Avg Rating",       f"{kpi['avg_rating']:.2f} ⭐")
c5.metric("Superhost %",      f"{kpi['superhost_pct']}%")
c6.metric("Avg Amenities",    f"{kpi['avg_amenities']}")

st.markdown("---")


# ══════════════════════════════════════════════════════════════════════════
# ROW 1: Price by Room Type  |  Price Distribution
# ══════════════════════════════════════════════════════════════════════════
col1, col2 = st.columns(2)

with col1:
    st.subheader("💰 Avg Price by Room Type")
    df_room = run_query(f"""
        SELECT room_type,
               COUNT(*)                                           AS listings,
               ROUND(AVG(price)::NUMERIC, 2)                     AS avg_price,
               PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY price) AS median_price
        FROM listings_clean {WHERE}
        GROUP BY room_type ORDER BY avg_price DESC
    """, params)
    fig = px.bar(
        df_room, x="room_type", y="avg_price",
        color="room_type", text="avg_price",
        labels={"avg_price": "Avg Price ($)", "room_type": "Room Type"},
        color_discrete_sequence=px.colors.qualitative.Pastel,
    )
    fig.update_traces(texttemplate="$%{text:.0f}", textposition="outside")
    fig.update_layout(showlegend=False, margin=dict(t=20, b=10))
    st.plotly_chart(fig, use_container_width=True)

with col2:
    st.subheader("📊 Price Distribution")
    df_price = run_query(f"""
        SELECT price FROM listings_clean {WHERE}
        AND price <= 800 AND price_outlier = FALSE
    """, params)
    fig = px.histogram(
        df_price, x="price", nbins=60,
        labels={"price": "Price per Night ($)"},
        color_discrete_sequence=["#636EFA"],
    )
    fig.update_layout(margin=dict(t=20, b=10))
    st.plotly_chart(fig, use_container_width=True)


# ══════════════════════════════════════════════════════════════════════════
# ROW 2: Top Neighbourhoods  |  Review Scores Radar
# ══════════════════════════════════════════════════════════════════════════
col3, col4 = st.columns(2)

with col3:
    st.subheader("📍 Top 15 Neighbourhoods by Listings")
    df_nb = run_query(f"""
        SELECT neighbourhood_cleansed  AS neighbourhood,
               COUNT(*)                AS listings,
               ROUND(AVG(price)::NUMERIC, 2) AS avg_price
        FROM listings_clean {WHERE}
        GROUP BY neighbourhood_cleansed
        HAVING COUNT(*) >= 5
        ORDER BY listings DESC LIMIT 15
    """, params)
    fig = px.bar(
        df_nb, x="listings", y="neighbourhood",
        orientation="h", color="avg_price",
        color_continuous_scale="Blues",
        labels={"listings": "# Listings", "neighbourhood": "", "avg_price": "Avg Price"},
    )
    fig.update_layout(margin=dict(t=20, b=10), yaxis=dict(autorange="reversed"))
    st.plotly_chart(fig, use_container_width=True)

with col4:
    st.subheader("⭐ Review Score Breakdown")
    df_scores = run_query(f"""
        SELECT
            ROUND(AVG(review_scores_cleanliness)::NUMERIC,2)   AS Cleanliness,
            ROUND(AVG(review_scores_communication)::NUMERIC,2) AS Communication,
            ROUND(AVG(review_scores_location)::NUMERIC,2)      AS Location,
            ROUND(AVG(review_scores_checkin)::NUMERIC,2)       AS "Check-in",
            ROUND(AVG(review_scores_value)::NUMERIC,2)         AS Value,
            ROUND(AVG(review_scores_accuracy)::NUMERIC,2)      AS Accuracy
        FROM listings_clean {WHERE}
    """, params)
    categories = df_scores.columns.tolist()
    values     = df_scores.iloc[0].tolist()
    fig = go.Figure(go.Scatterpolar(
        r=values + [values[0]],
        theta=categories + [categories[0]],
        fill="toself",
        line_color="#636EFA",
        fillcolor="rgba(99,110,250,0.2)",
    ))
    fig.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[4, 5])),
        margin=dict(t=40, b=20),
    )
    st.plotly_chart(fig, use_container_width=True)


# ══════════════════════════════════════════════════════════════════════════
# ROW 3: Superhost Comparison  |  Amenity Impact on Price
# ══════════════════════════════════════════════════════════════════════════
col5, col6 = st.columns(2)

with col5:
    st.subheader("🏅 Superhost vs Regular Host")
    df_sh = run_query(f"""
        SELECT
            CASE WHEN host_is_superhost THEN 'Superhost' ELSE 'Regular' END AS host_type,
            COUNT(*)                                     AS listings,
            ROUND(AVG(price)::NUMERIC, 2)                AS avg_price,
            ROUND(AVG(review_scores_rating)::NUMERIC, 2) AS avg_rating,
            ROUND(AVG(reviews_per_month)::NUMERIC, 2)    AS reviews_per_month
        FROM listings_clean {WHERE}
        GROUP BY host_is_superhost
    """, params)
    fig = px.bar(
        df_sh.melt(id_vars="host_type", value_vars=["avg_price","avg_rating","reviews_per_month"]),
        x="variable", y="value", color="host_type", barmode="group",
        labels={"variable": "Metric", "value": "Value", "host_type": "Host Type"},
        color_discrete_sequence=["#EF553B", "#636EFA"],
    )
    fig.update_layout(margin=dict(t=20, b=10))
    st.plotly_chart(fig, use_container_width=True)

with col6:
    st.subheader("🛎️ Amenity Impact on Price")
    df_am = run_query(f"""
        SELECT 'WiFi'    AS amenity,
               ROUND(AVG(CASE WHEN has_wifi    THEN price END)::NUMERIC,2) AS with_it,
               ROUND(AVG(CASE WHEN NOT has_wifi    THEN price END)::NUMERIC,2) AS without_it
        FROM listings_clean {WHERE}
        UNION ALL SELECT 'Kitchen',
               ROUND(AVG(CASE WHEN has_kitchen THEN price END)::NUMERIC,2),
               ROUND(AVG(CASE WHEN NOT has_kitchen THEN price END)::NUMERIC,2)
        FROM listings_clean {WHERE}
        UNION ALL SELECT 'Pool',
               ROUND(AVG(CASE WHEN has_pool    THEN price END)::NUMERIC,2),
               ROUND(AVG(CASE WHEN NOT has_pool    THEN price END)::NUMERIC,2)
        FROM listings_clean {WHERE}
        UNION ALL SELECT 'AC',
               ROUND(AVG(CASE WHEN has_ac      THEN price END)::NUMERIC,2),
               ROUND(AVG(CASE WHEN NOT has_ac      THEN price END)::NUMERIC,2)
        FROM listings_clean {WHERE}
        UNION ALL SELECT 'Parking',
               ROUND(AVG(CASE WHEN has_parking THEN price END)::NUMERIC,2),
               ROUND(AVG(CASE WHEN NOT has_parking THEN price END)::NUMERIC,2)
        FROM listings_clean {WHERE}
    """, params)
    df_am_melted = df_am.melt(id_vars="amenity", value_vars=["with_it", "without_it"])
    df_am_melted["variable"] = df_am_melted["variable"].map(
        {"with_it": "With", "without_it": "Without"}
    )
    fig = px.bar(
        df_am_melted,
        x="amenity", y="value", color="variable", barmode="group",
        labels={"amenity": "Amenity", "value": "Avg Price ($)", "variable": ""},
        color_discrete_sequence=["#00CC96", "#EF553B"],
    )
    fig.update_layout(margin=dict(t=20, b=10))
    st.plotly_chart(fig, use_container_width=True)


# ══════════════════════════════════════════════════════════════════════════
# ROW 4: Price Bucket Distribution  |  Availability Segments
# ══════════════════════════════════════════════════════════════════════════
col7, col8 = st.columns(2)

with col7:
    st.subheader("💲 Price Range Breakdown")
    df_buckets = run_query(f"""
        SELECT
            CASE
                WHEN price < 50   THEN '< $50'
                WHEN price < 100  THEN '$50–$100'
                WHEN price < 150  THEN '$100–$150'
                WHEN price < 200  THEN '$150–$200'
                WHEN price < 300  THEN '$200–$300'
                WHEN price < 500  THEN '$300–$500'
                ELSE '> $500'
            END AS price_range,
            COUNT(*) AS listings
        FROM listings_clean {WHERE}
        GROUP BY 1 ORDER BY MIN(price)
    """, params)
    fig = px.pie(
        df_buckets, names="price_range", values="listings",
        color_discrete_sequence=px.colors.sequential.Blues_r,
        hole=0.4,
    )
    fig.update_layout(margin=dict(t=20, b=10))
    st.plotly_chart(fig, use_container_width=True)

with col8:
    st.subheader("📅 Availability Segments")
    df_avail = run_query(f"""
        SELECT
            CASE
                WHEN availability_365 = 0            THEN 'Fully Booked'
                WHEN availability_365 <= 90          THEN 'Rarely Available'
                WHEN availability_365 <= 180         THEN 'Moderately Available'
                WHEN availability_365 <= 270         THEN 'Mostly Available'
                ELSE 'Highly Available'
            END AS segment,
            COUNT(*) AS listings,
            ROUND(AVG(price)::NUMERIC, 2) AS avg_price
        FROM listings_clean {WHERE}
        GROUP BY 1
    """, params)
    fig = px.bar(
        df_avail, x="segment", y="listings", color="avg_price",
        color_continuous_scale="Teal",
        labels={"segment": "Availability", "listings": "Listings", "avg_price": "Avg Price"},
    )
    fig.update_layout(margin=dict(t=20, b=10))
    st.plotly_chart(fig, use_container_width=True)


# ══════════════════════════════════════════════════════════════════════════
# ROW 5: Most Expensive Neighbourhoods (table)
# ══════════════════════════════════════════════════════════════════════════
st.subheader("🏆 Most Expensive Neighbourhoods (min 10 listings)")
df_exp = run_query(f"""
    SELECT
        neighbourhood_cleansed  AS Neighbourhood,
        COUNT(*)                AS Listings,
        ROUND(AVG(price)::NUMERIC, 2)                               AS "Avg Price ($)",
        ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY price)::NUMERIC, 2)
                                AS "Median Price ($)",
        ROUND(AVG(review_scores_rating)::NUMERIC, 2)                AS "Avg Rating"
    FROM listings_clean {WHERE}
    GROUP BY neighbourhood_cleansed
    HAVING COUNT(*) >= 10
    ORDER BY "Avg Price ($)" DESC
    LIMIT 15
""", params)
st.dataframe(df_exp, use_container_width=True, hide_index=True)

st.markdown("---")
st.caption("Built with Streamlit + PostgreSQL | Portfolio Project — Airbnb Data Cleaning & Analysis")
