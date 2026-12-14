# Clustering — text for Deliverable 3

Two blocks: **A** goes into the visual report (≈ 600 words, 3–4 figures), **B** into the technical report.
All numbers come from `python -m src.clustering` (tables in `reports/tables/cluster_*.csv`) and the figures from
`python -m src.make_figures fig16 fig17 fig18 fig19 fig20`.

---

## A. Visual report section

### Eight recipes: what a sweater is made of, and what that explains about its price

The previous sections compared brands. Here we turn the question around and group the garments themselves,
ignoring brand and price. We let a clustering algorithm sort all 1,557 models by fibre composition alone, and it
finds eight recipes (Figure 17). Five are mainly man-made fibres: **polyester-led**, **polyester–acrylic**,
**acrylic-led**, **viscose blends** and **cotton-led**. Three are built on animal fibre: **mohair–wool blends**,
near-pure **wool** and near-pure **cashmere**.

*[Figure 17 — fig17_cluster_recipes.png]*

Price was not given to the algorithm, but the recipes still line up on price: a median of $50 for the polyester
recipes, $60–70 for acrylic, viscose and cotton, $109 for the mohair blends, $129 for wool and $299 for cashmere.
The map in Figure 18 shows the same order, with synthetic recipes on the left and animal fibres on the right. The
mohair–wool blends sit between the two groups. Their median garment is 64 % animal fibre and 36 % synthetic, and 73 %
of them name an animal fibre in the product name. This is the recipe behind the "mohair blend" names discussed in Q3.

*[Figure 18 — fig18_cluster_map.png (optional if space is short)]*

**Segments sell different recipes.** 57 % of fast-fashion models fall into the three synthetic recipes, compared
with 7 % of mid/premium models. Without UNIQLO the mid/premium figure is 0.3 %. The pattern reverses for animal-fibre
recipes: 69 % of mid/premium models and 15 % of fast-fashion models (Figure 19). Bershka and H&M sell mostly
polyester and polyester–acrylic. Mango's largest recipe is viscose. & Other Stories, Massimo Dutti and COS sell
mostly wool (41–49 % of their models), and COS has the most cashmere (31 %). UNIQLO is the exception in its segment:
its recipes look like a mix of the two segments.

*[Figure 19 — fig19_cluster_brand_mix.png]*

**The same recipe does not cost the same everywhere.** When fast fashion and mid/premium sell the same recipe,
mid/premium charges 1.5–2.3 times more for viscose, cotton and all three animal-fibre recipes (Figure 20a). A wool
sweater has a median price of $50 at UNIQLO, $80 at Zara, $109 at H&M and $180 at Massimo Dutti. Synthetic recipes
are the only case where mid/premium is cheaper, and almost all of those models are UNIQLO.

*[Figure 20 — fig20_cluster_same_recipe_price.png]*

**How much of a brand's price premium is the recipe?** Before any adjustment, COS is 356 % more expensive than H&M.
When COS and H&M models of the same recipe are compared, the gap falls to 155 % (Figure 20b). About 38 % of COS's
price gap (on the log scale) is therefore explained by what its garments are made of. The share is 29 % for Massimo
Dutti and for & Other Stories. Fast-fashion brands are different. Mango and Zara sell recipes similar to H&M's, so
holding the recipe fixed hardly changes their premium; their premium is a pure brand effect. UNIQLO moves the other
way: it is 5 % cheaper than H&M overall and 21 % cheaper recipe for recipe, because it sells more expensive recipes
at fast-fashion prices.

Across all models, the recipe alone explains 52 % of the variation in (log) price, the brand alone 59 %, and the two
together 79 %. Composition and brand overlap a lot, because premium brands choose premium fibres. Each still adds
information the other does not: 20 points for the recipe and 26 for the brand.

**In short:** fibre composition separates fast fashion from mid/premium more cleanly than any single fibre share
does. It accounts for roughly a third of the premium brands' price gap. The rest is brand, together with quality
differences that we cannot observe, such as yarn grade, knit gauge and finishing.

---

## B. Technical report section

### B.1 Goal and design

The clustering is unsupervised and uses **composition only**. Price, brand and segment are kept out of the features
so that they can be used afterwards to describe and validate the clusters. Including price would make the price
comparisons in Figure 20 circular. Unit = model (as in Q1–Q3); the 5 models without a parsed composition are
excluded (n = 1,557).

### B.2 Features and transform

| Feature | Clean-table columns pooled |
|---|---|
| wool | `wool_pct` |
| cashmere | `cashmere_pct` |
| mohair, alpaca, silk | `mohair_pct`, `alpaca_pct`, `silk_pct`, `other_animal_pct` |
| cotton, linen | `cotton_pct`, `linen_pct` |
| viscose & other cellulosics | `viscose_pct`, `lyocell_pct`, `modal_pct`, `acetate_pct` |
| polyester | `polyester_pct` |
| acrylic | `acrylic_pct` |
| polyamide, elastane | `polyamide_pct`, `elastane_pct`, `other_pct` |

- **Why 8 groups, not 17 fibres:** 9 of the 17 fibres occur in fewer than 3 % of models (modal 0.9 %, acetate 0.2 %, …).
  Kept separate, they would create one-fibre micro-clusters. The fibres were pooled by type, and the two synthetics
  with different price and use (polyester, acrylic) were kept apart. Elastane (median 3 % when present) was pooled
  with polyamide, the fibre it is usually blended with.
- **Proportions:** each row sums to 1 (the shares were already normalised in `cleaning.py`).
- **Hellinger transform** (√p). The data are compositional and full of zeros: 77 % of models are at one of the ends
  (< 10 % or 100 % natural), and the median model contains only 2 of the 8 groups. Log-ratio transforms (CLR/ILR)
  are undefined at 0 and would need arbitrary zero replacement. Euclidean distance on √p is the Hellinger distance,
  a standard choice for compositions with zeros (Legendre & Gallagher, 2001). It is bounded and down-weights the
  dominant fibre less than raw proportions do. No standardisation is applied, because all features are on the same
  scale and standardising would inflate rare fibres.

### B.3 Algorithm

All four candidates were run on the same features (`cluster_algorithms.csv`; bootstrap fits are applied to all
models via the nearest bootstrap-cluster mean, so every method is scored in the same way):

| Algorithm | k | Silhouette | Smallest cluster | Bootstrap ARI (mean / 5th pct) |
|---|---|---|---|---|
| **k-means** | 8 | **0.468** | 78 | **0.967 / 0.944** |
| Ward | 8 | 0.456 | 64 | 0.865 / 0.824 |
| Average linkage | 8 | 0.444 | **6** | 0.896 / 0.878 |
| Gaussian mixture (diagonal) | 8 | 0.198 | 66 | 0.452 / 0.371 |

**k-means** was chosen. It has the highest separation and the highest stability, and its centroids are directly
readable as mean recipes. Ward gives a very similar partition (ARI 0.85 with k-means) but is less stable. Average
linkage splits off tiny groups (6 models) and leaves one large mixed cluster. Gaussian mixtures fail because many
models share identical compositions (712 distinct compositions among 1,557 models; for example, 100 % wool), which
makes the covariance estimates degenerate. Density-based methods (DBSCAN/HDBSCAN) were not retained for the same
reason: thousands of exact duplicates form artificial density peaks.

Settings: `KMeans(n_clusters=8, n_init=100, random_state=0)`. Single random starts reach the best solution only
about 80 % of the time (mean ARI 0.81 between single-start runs), so 100 starts are used. Five other seeds then give
the same partition (ARI ≥ 0.987).

### B.4 Number of clusters

`cluster_selection.csv`, Figure 16: k = 2–12; silhouette on Hellinger distance, Calinski–Harabasz, Davies–Bouldin,
and stability = ARI between the full-data partition and partitions fitted on 100 bootstrap resamples.

- Silhouette rises steadily with k (0.30 at k = 2 → 0.51 at k = 12), because identical compositions form tight
  groups. Its maximum is therefore not a usable criterion.
- Calinski–Harabasz rises until k = 8 (818) and is flat after (817–827).
- Stability is high for k = 4–10 (mean ARI 0.89–0.98) and falls for k ≥ 11.
- **k = 8** was retained. Compared with k = 5, it splits wool into near-pure wool and mohair–wool blends (median $129
  vs $109, the recipe behind Q3's "blend" names), and splits the synthetic family into polyester-led,
  polyester–acrylic and acrylic-led. k = 9 and 10 only split the cotton and viscose clusters by their secondary
  polyester share, which adds no new fibre type. The k = 8 solution nests almost exactly in the k = 5 solution
  (`cluster_nesting_k5.csv`): 96 % of models stay in the matching coarse group.

### B.5 Naming the clusters

k-means numbers are arbitrary and can change between runs. Each centroid (mean proportions) is matched one-to-one to
a reference recipe (`REFERENCE_RECIPES` in `clustering.py`) by the Hungarian algorithm on Hellinger distance. If a
centroid is further than 0.35 from its match, it gets an automatic name instead ("<top fibre>-led" or
"<fibre 1>–<fibre 2> blend"), so a different k or new data can never receive a misleading name. Clusters are
ordered by median regular price in all tables and figures, and every figure uses the same colour per cluster.

### B.6 Validation and robustness

| Check | Result |
|---|---|
| Cluster-wise bootstrap Jaccard (Hennig 2007), 100 resamples | 0.81 (mohair–wool blend) to 0.99 (cashmere); all > 0.75 |
| Mean silhouette per cluster | 0.32 (polyester-led, mohair–wool) to 0.88 (cashmere) |
| Other random seeds (5) | ARI ≥ 0.987 |
| Ward on the same features | ARI 0.85 |
| k-means on raw proportions (no transform) | ARI 0.80 |
| Balanced samples, 60 models per brand (50 draws; fitted on the sample, applied to all) | mean ARI 0.81 (min 0.66) |

The balanced-sample check matters because H&M contributes 423 models and COS 68. The same eight recipes appear in
the balanced samples, but some borderline blends move between the neighbouring synthetic clusters. The boundaries
between polyester-led, polyester–acrylic and acrylic-led are therefore the least firm part of the result.

### B.7 Price analyses built on the clusters

- **Same recipe, different segment** (`cluster_segment_gap.csv`): median price per segment within each cluster,
  ratio of medians, Cliff's δ and Mann–Whitney p with Benjamini–Hochberg correction. A cluster needs at least 5
  models per segment, so the polyester-led cluster (2 mid/premium models) gets no test.
- **Brand premium at constant recipe** (`cluster_brand_premium.csv`): OLS of log price on cluster + brand (H&M =
  reference, HC3 errors), compared with log price on brand only. "Share of the gap due to recipe" =
  (raw log gap − same-recipe log gap) / raw log gap. It is reported only for brands whose raw gap exceeds 25 %;
  below that, the ratio is unstable.
- **Variance decomposition** (`cluster_price_decomposition.csv`): R² of log price on cluster only (0.52), brand only
  (0.59), both (0.79) and with interaction (0.83). Unique cluster = R²(both) − R²(brand) = 0.20; unique brand = 0.26;
  shared = 0.32.

### B.8 Limitations

1. Clusters describe **fibre type only**. Yarn quality (micron, ply), knit gauge, weight and finishing are not
   observed. The "brand" part of the price gap therefore also contains quality differences.
2. Proportions are those printed on the label; outer-shell composition only, as parsed in `cleaning.py`.
3. k-means assumes roughly spherical clusters in Hellinger space. Mixed blends near the boundaries (silhouette < 0)
   are assigned to the nearest recipe, about 2 % of models.
4. Brand imbalance moves some synthetic-cluster boundaries (B.6). The recipes themselves stay the same.
5. Single snapshot (22–26 October 2026), so the clusters reflect the autumn assortment.

**References.** Legendre, P. & Gallagher, E. D. (2001). Ecologically meaningful transformations for ordination of
species data. *Oecologia* 129, 271–280. — Hennig, C. (2007). Cluster-wise assessment of cluster stability.
*Computational Statistics & Data Analysis* 52, 258–271.
