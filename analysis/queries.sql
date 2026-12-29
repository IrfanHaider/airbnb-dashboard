-- ══════════════════════════════════════════════════════════════
-- AIRBNB LISTINGS — ANALYSIS QUERIES
-- Table: listings_clean
-- Run these in psql or any PostgreSQL client (DBeaver, pgAdmin)
-- ══════════════════════════════════════════════════════════════


-- ─────────────────────────────────────────
-- 1. OVERVIEW KPIs
-- ─────────────────────────────────────────
SELECT
    COUNT(*)                                            AS total_listings,
    ROUND(AVG(price)::NUMERIC, 2)                       AS avg_price,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY price)  AS median_price,
    ROUND(AVG(review_scores_rating)::NUMERIC, 2)        AS avg_rating,
    ROUND(100.0 * SUM(CASE WHEN host_is_superhost THEN 1 ELSE 0 END) / COUNT(*), 1)
                                                        AS superhost_pct,
    ROUND(AVG(amenities_count)::NUMERIC, 1)             AS avg_amenities,
    ROUND(AVG(availability_365)::NUMERIC, 1)            AS avg_availability_days
FROM listings_clean;


-- ─────────────────────────────────────────
-- 2. PRICE BY ROOM TYPE
-- ─────────────────────────────────────────
SELECT
    room_type,
    COUNT(*)                                            AS total_listings,
    ROUND(AVG(price)::NUMERIC, 2)                       AS avg_price,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY price)  AS median_price,
    MIN(price)                                          AS min_price,
    MAX(price)                                          AS max_price
FROM listings_clean
WHERE price IS NOT NULL
GROUP BY room_type
ORDER BY avg_price DESC;


-- ─────────────────────────────────────────
-- 3. TOP 15 NEIGHBOURHOODS BY LISTING COUNT
-- ─────────────────────────────────────────
SELECT
    neighbourhood_cleansed                              AS neighbourhood,
    COUNT(*)                                            AS total_listings,
    ROUND(AVG(price)::NUMERIC, 2)                       AS avg_price,
    ROUND(AVG(review_scores_rating)::NUMERIC, 2)        AS avg_rating,
    ROUND(100.0 * SUM(CASE WHEN host_is_superhost THEN 1 ELSE 0 END) / COUNT(*), 1)
                                                        AS superhost_pct
FROM listings_clean
GROUP BY neighbourhood_cleansed
ORDER BY total_listings DESC
LIMIT 15;


-- ─────────────────────────────────────────
-- 4. TOP 15 MOST EXPENSIVE NEIGHBOURHOODS
-- ─────────────────────────────────────────
SELECT
    neighbourhood_cleansed                              AS neighbourhood,
    COUNT(*)                                            AS total_listings,
    ROUND(AVG(price)::NUMERIC, 2)                       AS avg_price,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY price)  AS median_price
FROM listings_clean
WHERE price IS NOT NULL
GROUP BY neighbourhood_cleansed
HAVING COUNT(*) >= 10          -- at least 10 listings for reliability
ORDER BY avg_price DESC
LIMIT 15;


-- ─────────────────────────────────────────
-- 5. REVIEW SCORE BREAKDOWN
-- ─────────────────────────────────────────
SELECT
    ROUND(AVG(review_scores_rating)::NUMERIC, 2)        AS avg_overall,
    ROUND(AVG(review_scores_cleanliness)::NUMERIC, 2)   AS avg_cleanliness,
    ROUND(AVG(review_scores_communication)::NUMERIC, 2) AS avg_communication,
    ROUND(AVG(review_scores_location)::NUMERIC, 2)      AS avg_location,
    ROUND(AVG(review_scores_checkin)::NUMERIC, 2)       AS avg_checkin,
    ROUND(AVG(review_scores_value)::NUMERIC, 2)         AS avg_value,
    ROUND(AVG(review_scores_accuracy)::NUMERIC, 2)      AS avg_accuracy
FROM listings_clean;


-- ─────────────────────────────────────────
-- 6. SUPERHOST VS REGULAR HOST COMPARISON
-- ─────────────────────────────────────────
SELECT
    host_is_superhost,
    COUNT(*)                                            AS total_listings,
    ROUND(AVG(price)::NUMERIC, 2)                       AS avg_price,
    ROUND(AVG(review_scores_rating)::NUMERIC, 2)        AS avg_rating,
    ROUND(AVG(reviews_per_month)::NUMERIC, 2)           AS avg_reviews_per_month,
    ROUND(AVG(availability_365)::NUMERIC, 1)            AS avg_availability_days
FROM listings_clean
GROUP BY host_is_superhost
ORDER BY host_is_superhost DESC;


-- ─────────────────────────────────────────
-- 7. PRICE BUCKETS (distribution)
-- ─────────────────────────────────────────
SELECT
    CASE
        WHEN price < 50   THEN '< $50'
        WHEN price < 100  THEN '$50–$100'
        WHEN price < 150  THEN '$100–$150'
        WHEN price < 200  THEN '$150–$200'
        WHEN price < 300  THEN '$200–$300'
        WHEN price < 500  THEN '$300–$500'
        ELSE '> $500'
    END                                                 AS price_range,
    COUNT(*)                                            AS total_listings,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER(), 1)  AS pct
FROM listings_clean
WHERE price IS NOT NULL
GROUP BY 1
ORDER BY MIN(price);


-- ─────────────────────────────────────────
-- 8. AMENITY IMPACT ON PRICE
-- ─────────────────────────────────────────
SELECT
    'WiFi'    AS amenity, ROUND(AVG(CASE WHEN has_wifi    THEN price END)::NUMERIC,2) AS with_amenity,
                          ROUND(AVG(CASE WHEN NOT has_wifi    THEN price END)::NUMERIC,2) AS without_amenity
FROM listings_clean
UNION ALL
SELECT 'Kitchen', ROUND(AVG(CASE WHEN has_kitchen THEN price END)::NUMERIC,2),
                  ROUND(AVG(CASE WHEN NOT has_kitchen THEN price END)::NUMERIC,2)
FROM listings_clean
UNION ALL
SELECT 'Pool',    ROUND(AVG(CASE WHEN has_pool    THEN price END)::NUMERIC,2),
                  ROUND(AVG(CASE WHEN NOT has_pool    THEN price END)::NUMERIC,2)
FROM listings_clean
UNION ALL
SELECT 'AC',      ROUND(AVG(CASE WHEN has_ac      THEN price END)::NUMERIC,2),
                  ROUND(AVG(CASE WHEN NOT has_ac      THEN price END)::NUMERIC,2)
FROM listings_clean
UNION ALL
SELECT 'Parking', ROUND(AVG(CASE WHEN has_parking THEN price END)::NUMERIC,2),
                  ROUND(AVG(CASE WHEN NOT has_parking THEN price END)::NUMERIC,2)
FROM listings_clean;


-- ─────────────────────────────────────────
-- 9. AVAILABILITY SEGMENTS
-- ─────────────────────────────────────────
SELECT
    CASE
        WHEN availability_365 = 0           THEN 'Fully Booked'
        WHEN availability_365 BETWEEN 1 AND 90  THEN 'Rarely Available (1–90 days)'
        WHEN availability_365 BETWEEN 91 AND 180 THEN 'Moderately Available (91–180)'
        WHEN availability_365 BETWEEN 181 AND 270 THEN 'Mostly Available (181–270)'
        ELSE 'Highly Available (271–365)'
    END                                                 AS availability_segment,
    COUNT(*)                                            AS listings,
    ROUND(AVG(price)::NUMERIC, 2)                       AS avg_price,
    ROUND(AVG(review_scores_rating)::NUMERIC, 2)        AS avg_rating
FROM listings_clean
GROUP BY 1
ORDER BY MIN(availability_365);


-- ─────────────────────────────────────────
-- 10. HOST LISTING COUNT SEGMENTS (pro vs casual hosts)
-- ─────────────────────────────────────────
SELECT
    CASE
        WHEN host_listings_count = 1    THEN '1 listing (Casual)'
        WHEN host_listings_count <= 5   THEN '2–5 listings'
        WHEN host_listings_count <= 20  THEN '6–20 listings'
        ELSE '20+ listings (Professional)'
    END                                                 AS host_type,
    COUNT(*)                                            AS total_listings,
    ROUND(AVG(price)::NUMERIC, 2)                       AS avg_price,
    ROUND(AVG(review_scores_rating)::NUMERIC, 2)        AS avg_rating
FROM listings_clean
GROUP BY 1
ORDER BY MIN(host_listings_count);
