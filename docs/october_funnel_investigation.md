# October 2019: Investigating E-commerce Conversion Fluctuations

## 1. Objective

Investigate substantial fluctuations in e-commerce conversion during October 2019.

The objective was to understand where the changes occurred in the user journey, test whether they could be explained by differences in customer or product composition, and identify what additional evidence would be needed before recommending product interventions.

## 2. Initial Observation

The session-level funnel showed significant variation in view-to-cart conversion across October.

| Period | View Sessions | Cart Sessions | Purchase Sessions | View-to-Cart | View-to-Purchase |
|---|---:|---:|---:|---:|---:|
| Oct 1–3 | 768,709 | 32,275 | 17,017 | 4.20% | 2.21% |
| Oct 4–6 | 846,530 | 67,091 | 31,307 | 7.93% | 3.70% |
| Oct 7–13 | 2,128,429 | 85,479 | 44,993 | 4.02% | 2.11% |
| Oct 14–27 | 4,390,964 | 346,148 | 163,205 | 7.88% | 3.72% |
| Oct 28–31 | 1,108,397 | 43,164 | 23,345 | 3.89% | 2.11% |

The pattern was notable: conversion repeatedly moved between lower and higher levels rather than showing a gradual trend.

## 3. Hypotheses Investigated

### 3.1 Duplicate cart events

**Question:** Were higher cart counts caused by repeated cart events for the same product within a session?

Compared raw cart events with distinct `(user_id, user_session, product_id)` combinations.

| Date | Cart Events | Distinct Carted Session-Products | Cart Sessions | Events per Session-Product |
|---|---:|---:|---:|---:|
| Oct 2 | 17,268 | 11,359 | 10,562 | 1.52 |
| Oct 4 | 43,829 | 29,580 | 26,670 | 1.48 |
| Oct 14 | 44,858 | 31,258 | 28,172 | 1.44 |
| Oct 28 | 17,838 | 11,935 | 11,092 | 1.49 |

**Finding:** Cart activity increased across distinct session-product combinations and distinct sessions. The average number of cart events per session-product remained relatively stable.

Simple duplicate-event inflation is therefore unlikely to explain the observed increase.

### 3.2 Category mix

**Question:** Did users browse different categories during higher-conversion periods?

Analysed category-level funnel performance using `category_id`, since `category_code` was frequently missing.

The dominant category accounted for approximately 23–26% of category-session view observations across the five periods. Its view-to-cart rate nevertheless changed substantially.

Similar shifts were observed in other categories.

**Finding:** Category mix alone does not adequately explain the conversion pattern.

*Note: Category-level observations are session-category combinations, not unique sessions.*

### 3.3 Product mix

**Question:** Were higher conversion rates driven by users viewing a different set of products?

Examined product-session funnel performance within the largest category and compared conversion for frequently viewed products across periods.

The same products often showed higher conversion in the higher-conversion periods.

**Finding:** The pattern was not explained solely by changes in the mix of the most-viewed products.

### 3.4 Session behaviour

**Question:** Did users browse more products or spend more time before adding something to the cart?

Compared:
- Average and median distinct products viewed per session.
- Average view events.
- Repeat-view session percentage.
- Time from first view to first valid cart event.

Browsing depth and repeat-view behaviour were relatively stable.

Time to cart did not consistently correspond with conversion. For example, October 28–31 had a relatively short average time to cart among converting sessions but low overall conversion.

**Finding:** The measured session behaviour metrics do not explain the large conversion fluctuations.

### 3.5 Weekday and time-of-day effects

**Question:** Were the differences caused by users visiting on different days or at different hours?

Compared conversion across weekdays and hours.

The higher-conversion periods continued to outperform lower-conversion periods when comparing the same weekdays and hours.

**Finding:** Weekday and hourly traffic composition alone do not explain the observed pattern.

### 3.6 First-observed versus previously observed users

**Question:** Did higher conversion result from a larger share of returning users?

Separated users into:
- First-observed session: the user's earliest observed session in October.
- Previously observed user: a user with an earlier observed session in October.

Previously observed users consistently had higher conversion. However, conversion also changed substantially within both groups.

**Finding:** The proportion of previously observed users does not fully explain the pattern.

These labels do not establish whether a user was genuinely new or returning before October, because earlier history is unavailable.

## 4. Same-Product Funnel Investigation

The final investigation checked whether the pattern remained when the view, cart and purchase events belonged to the same product and session.

The analytical unit was:

`(user_id, user_session, product_id)`

A product-session combination progressed through the funnel only when:
1. A product view was recorded.
2. The same product was added to the cart after the view.
3. The same product was purchased after the cart event.

### Results

| Period | Viewed Product-Sessions | Carted After View | Purchased After Cart | View-to-Cart | Cart-to-Purchase | View-to-Purchase |
|---|---:|---:|---:|---:|---:|---:|
| Oct 1–3 | 2,367,711 | 34,661 | 18,183 | 1.46% | 52.46% | 0.77% |
| Oct 4–6 | 2,615,689 | 73,808 | 33,528 | 2.82% | 45.43% | 1.28% |
| Oct 7–13 | 6,515,405 | 91,199 | 47,788 | 1.40% | 52.40% | 0.73% |
| Oct 14–27 | 13,036,974 | 379,671 | 174,992 | 2.91% | 46.09% | 1.34% |
| Oct 28–31 | 3,248,209 | 46,060 | 24,744 | 1.42% | 53.72% | 0.76% |

### Key observations

**1. View-to-cart conversion nearly doubles in higher-conversion periods.**

It increases from approximately 1.40–1.46% in lower-conversion periods to 2.82–2.91% in higher-conversion periods.

**2. Cart-to-purchase conversion moves in the opposite direction.**

It falls from approximately 52–54% to 45–46% in higher-conversion periods.

**3. Overall view-to-purchase conversion still improves substantially.**

It increases from approximately 0.73–0.77% to 1.28–1.34%.

The largest change therefore occurs in progression from product view to cart, while the subsequent cart-to-purchase rate is lower during the higher-conversion periods.

## 5. Overall Conclusion

The October conversion fluctuations are real within the available event data and persist under a stricter same-product funnel definition.

The investigation found that the pattern cannot be adequately explained by:
- Simple duplicate cart-event inflation.
- Category mix alone.
- The mix of frequently viewed products alone.
- Measured browsing depth and time-to-cart behaviour.
- Weekday or hourly traffic composition.
- The share of first-observed versus previously observed users.

The strongest observed difference is in product view-to-cart progression.

However, the underlying cause remains unknown.

Possible explanations include changes in traffic source, promotions, product availability, pricing, customer intent, user experience or event instrumentation. The dataset does not provide sufficient information to establish which explanation is correct.

## 6. Product Implications and Further Investigation

Before recommending a product change, the following information would be useful:

1. Traffic source and campaign information to understand changes in visitor intent.
2. Promotion and discount history to identify possible campaign-driven changes.
3. Product availability and stock information.
4. Device and platform information to compare user experiences.
5. Event instrumentation documentation to validate tracking consistency.
6. More detailed checkout events and order identifiers to understand post-cart abandonment.

Potential product opportunities to investigate include improving product-page clarity, reducing friction in adding products to the cart, and understanding why a larger share of carted products does not proceed to purchase during higher view-to-cart periods.

These are hypotheses for further investigation, not proven product solutions.

## 7. Data and Methodological Limitations

- The dataset covers October 2019 to April 2020.
- It contains product views, cart additions and purchase events, but no reliable order identifier.
- Purchase events must not be interpreted as unique orders.
- The dataset does not provide reliable campaign, traffic-source, promotion, inventory, device or profit information.
- `user_session` is not globally unique. Session analysis uses `(user_id, user_session)`.
- Category-level analysis uses `category_id` because category codes are frequently missing.
- Session-product combinations can include multiple products from one session.
- The same-product funnel uses the first timestamp of each event type. An earlier purchase event can therefore prevent a later valid cart-to-purchase sequence from being counted.
- The first-observed user classification does not establish true customer acquisition or lifetime history.

## 8. Next Analytical Direction

The next phase will investigate customer retention through monthly acquisition cohorts.

The objective is to understand whether customers return after their first observed activity, how retention differs across cohorts, and whether purchasing behaviour is associated with repeat engagement.

This will help connect the conversion analysis with the broader objective of improving both conversion and retention.