"""Fibre-recipe clustering (Deliverable 3).

Groups the models by fibre composition only (price is NOT an input) and then asks how price, brand and segment
line up with the resulting "recipes".

Method
------
* Features: the composition of each model, merged into 8 fibre groups (proportions that sum to 1).
* Transform: Hellinger (square root of the proportions). Euclidean distance on these values is the Hellinger
  distance, which suits compositions with many zeros (log-ratio transforms are undefined at 0) and keeps
  small fibre shares from dominating.
* Algorithm: k-means (100 random starts) on the Hellinger values, k = 8 (see `select_k` and the technical report).
* Validation: silhouette, Calinski-Harabasz and Davies-Bouldin for k = 2..12; bootstrap stability (adjusted Rand
  index between the full-data partition and partitions fitted on bootstrap resamples); robustness to brand size
  (balanced samples), to the algorithm (Ward) and to the transform (raw proportions).

    python -m src.clustering              # writes reports/tables/cluster_*.csv and prints a summary
    python -m src.clustering --boot 30    # quicker model selection
"""
import argparse
import warnings

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import pdist, squareform
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import (adjusted_rand_score, calinski_harabasz_score, davies_bouldin_score,
                             silhouette_samples, silhouette_score)
from statsmodels.formula.api import ols

from . import analysis as A
from .config import NAMED_FIBRES

K = 8            # chosen number of clusters (justification: technical report, section "Clustering")
SEED = 0
N_INIT = 100     # random k-means starts for the final model (single starts reach the same optimum only ~80% of the time)

# fibre group -> columns of the clean model table (percent of the garment)
FEATURES = {
    "wool": ["wool_pct"],
    "cashmere": ["cashmere_pct"],
    "mohair_alpaca": ["mohair_pct", "alpaca_pct", "silk_pct", "other_animal_pct"],
    "cotton": ["cotton_pct", "linen_pct"],
    "viscose": ["viscose_pct", "lyocell_pct", "modal_pct", "acetate_pct"],
    "polyester": ["polyester_pct"],
    "acrylic": ["acrylic_pct"],
    "polyamide": ["polyamide_pct", "elastane_pct", "other_pct"],
}
FEATURE_LABEL = {"wool": "Wool", "cashmere": "Cashmere", "mohair_alpaca": "Mohair, alpaca, silk",
                 "cotton": "Cotton, linen", "viscose": "Viscose & other cellulosics", "polyester": "Polyester",
                 "acrylic": "Acrylic", "polyamide": "Polyamide, elastane"}

# Reference recipes used only to NAME the clusters (k-means numbers are arbitrary). Each fitted centroid is matched
# one-to-one to the closest reference (Hungarian algorithm on Hellinger distance); a centroid further than
# NAME_TOLERANCE from its reference gets an automatic name instead, so a different k or data never gets a wrong name.
REFERENCE_RECIPES = {
    "Polyester-led": {"polyester": .80, "polyamide": .12, "wool": .04, "viscose": .04},
    "Polyester–acrylic": {"polyester": .48, "acrylic": .35, "polyamide": .12, "wool": .05},
    "Acrylic-led": {"acrylic": .72, "polyamide": .15, "wool": .07, "viscose": .06},
    "Viscose blend": {"viscose": .63, "polyamide": .19, "polyester": .18},
    "Cotton-led": {"cotton": .72, "polyester": .10, "viscose": .09, "polyamide": .05, "acrylic": .04},
    "Mohair–wool blend": {"wool": .35, "polyamide": .32, "mohair_alpaca": .25, "viscose": .05, "cashmere": .03},
    "Wool": {"wool": .94, "cotton": .04, "cashmere": .02},
    "Cashmere": {"cashmere": .96, "wool": .04},
}
NAME_TOLERANCE = 0.35


# ------------------------------------------------------------------ features
def feature_matrix(m):
    """Fibre-group proportions (rows sum to 1) for the models with a known composition."""
    has = m["has_composition"].fillna(False).astype(bool)
    d = m.loc[has]
    P = pd.DataFrame({f: d[cols].fillna(0).sum(axis=1) for f, cols in FEATURES.items()}, index=d.index)
    return P.div(P.sum(axis=1), axis=0)


def hellinger(P):
    """Square-root transform: Euclidean distance between rows = Hellinger distance between compositions."""
    return np.sqrt(np.asarray(P, dtype=float))


# ------------------------------------------------------------------ fitting
def fit_kmeans(H, k=K, seed=SEED, n_init=N_INIT):
    return KMeans(n_clusters=k, n_init=n_init, random_state=seed).fit(H)


def bootstrap_ari(H, labels, k, n_boot=100, seed=SEED, n_init=10):
    """Stability: refit k-means on bootstrap resamples, assign every model to the nearest bootstrap centroid and
    compare with the full-data partition (adjusted Rand index, 1 = identical, 0 = chance)."""
    rng = np.random.default_rng(seed)
    out = []
    for b in range(n_boot):
        idx = rng.integers(0, len(H), len(H))
        km = KMeans(n_clusters=k, n_init=n_init, random_state=b).fit(H[idx])
        out.append(adjusted_rand_score(labels, km.predict(H)))
    return np.array(out)


def cluster_jaccard(H, labels, k, n_boot=100, seed=SEED, n_init=10):
    """Cluster-wise stability (Hennig 2007): for each cluster, the mean over bootstrap resamples of its best
    Jaccard similarity with a cluster of the resample's partition (> 0.85 highly stable, < 0.6 dissolving)."""
    rng = np.random.default_rng(seed)
    labels = np.asarray(labels)
    J = np.zeros((n_boot, k))
    for b in range(n_boot):
        idx = rng.integers(0, len(H), len(H))
        uniq = np.unique(idx)                    # distinct models drawn in this resample
        lb = KMeans(n_clusters=k, n_init=n_init, random_state=b).fit(H[idx]).predict(H[uniq])
        orig = labels[uniq]
        for c in range(k):
            a = orig == c
            J[b, c] = max((a & (lb == d)).sum() / (a | (lb == d)).sum() for d in range(k)) if a.any() else np.nan
    return np.nanmean(J, axis=0)


def select_k(H, ks=range(2, 13), n_boot=100, seed=SEED):
    """Internal validity and stability for each candidate k (one row per k)."""
    D = squareform(pdist(H))
    rows = []
    for k in ks:
        km = fit_kmeans(H, k, seed, n_init=50)
        lab = km.labels_
        ari = bootstrap_ari(H, lab, k, n_boot, seed)
        rows.append({"k": k, "inertia": km.inertia_,
                     "silhouette": silhouette_score(D, lab, metric="precomputed"),
                     "calinski_harabasz": calinski_harabasz_score(H, lab),
                     "davies_bouldin": davies_bouldin_score(H, lab),
                     "boot_ari_mean": ari.mean(), "boot_ari_p05": np.percentile(ari, 5),
                     "boot_ari_p95": np.percentile(ari, 95),
                     "smallest_cluster": int(np.bincount(lab).min())})
    return pd.DataFrame(rows).set_index("k")


def compare_algorithms(H, ks=(5, 8, 10), n_boot=30, seed=SEED):
    """k-means vs Ward / average-linkage hierarchical clustering vs a Gaussian mixture on the same features:
    silhouette, smallest cluster and bootstrap stability (bootstrap fits applied to all models via the nearest
    bootstrap-cluster mean, so every algorithm is scored the same way)."""
    from sklearn.mixture import GaussianMixture
    fitters = {
        "k-means": lambda X, k, s: KMeans(n_clusters=k, n_init=20, random_state=s).fit_predict(X),
        "Ward": lambda X, k, s: AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(X),
        "average linkage": lambda X, k, s: AgglomerativeClustering(n_clusters=k, linkage="average").fit_predict(X),
        "Gaussian mixture (diag.)": lambda X, k, s: GaussianMixture(k, covariance_type="diag", n_init=3,
                                                                     random_state=s).fit_predict(X),
    }
    D = squareform(pdist(H))
    rng = np.random.default_rng(seed)
    rows = []
    for name, fit in fitters.items():
        for k in ks:
            lab = fit(H, k, seed)
            aris = []
            for b in range(n_boot):
                idx = rng.integers(0, len(H), len(H))
                lb = fit(H[idx], k, b)
                cent = np.array([H[idx][lb == c].mean(axis=0) for c in np.unique(lb)])
                aris.append(adjusted_rand_score(lab, ((H[:, None, :] - cent[None]) ** 2).sum(-1).argmin(1)))
            rows.append({"algorithm": name, "k": k, "silhouette": silhouette_score(D, lab, metric="precomputed"),
                         "smallest_cluster": int(np.bincount(lab).min()), "boot_ari_mean": np.mean(aris),
                         "boot_ari_p05": np.percentile(aris, 5)})
    return pd.DataFrame(rows).set_index(["algorithm", "k"])


# ------------------------------------------------------------------ naming
def _auto_name(c):
    top = c.sort_values(ascending=False)
    if top.iloc[0] >= 0.6:
        return f"{FEATURE_LABEL[top.index[0]].split(',')[0]}-led"
    return "–".join(FEATURE_LABEL[f].split(",")[0] for f in top.index[:2]) + " blend"


def name_clusters(centroids_prop):
    """Readable name for each cluster (rows of `centroids_prop` = mean proportions per cluster)."""
    ref = pd.DataFrame(REFERENCE_RECIPES).T.reindex(columns=centroids_prop.columns).fillna(0)
    cost = squareform(pdist(np.vstack([hellinger(centroids_prop), hellinger(ref)])))[:len(centroids_prop),
                                                                                      len(centroids_prop):]
    rows, cols = linear_sum_assignment(cost)
    names = {c: _auto_name(centroids_prop.loc[c]) for c in centroids_prop.index}
    for r, c in zip(rows, cols):
        if cost[r, c] <= NAME_TOLERANCE:
            names[centroids_prop.index[r]] = ref.index[c]
    return names


# ------------------------------------------------------------------ main entry point
def cluster_models(m, k=K, seed=SEED):
    """Fit the final model. Returns a dict with
    labels   : Series model_key -> cluster name (ordered categorical, cheapest cluster first)
    P, H     : proportions and Hellinger features
    km       : fitted KMeans
    order    : cluster names ordered by median regular price
    """
    P = feature_matrix(m)
    H = hellinger(P)
    km = fit_kmeans(H, k, seed)
    raw = pd.Series(km.labels_, index=P.index)
    names = name_clusters(P.groupby(raw).mean())
    lab = raw.map(names)
    order = m.loc[P.index, "price_regular"].groupby(lab).median().sort_values(kind="stable").index.tolist()
    lab = pd.Series(pd.Categorical(lab, categories=order, ordered=True), index=P.index, name="cluster")
    return {"labels": lab, "P": P, "H": H, "km": km, "order": order}


def attach(m, res):
    """Clean model table restricted to clustered models, with a `cluster` column."""
    return m.loc[res["labels"].index].assign(cluster=res["labels"])


# ------------------------------------------------------------------ description of the clusters
def cluster_profiles(m, res):
    """One row per cluster: size, mean fibre mix (%), price, segment and brand mix, Q2/Q3 indicators."""
    mc = attach(m, res)
    P = res["P"] * 100
    g = mc.groupby("cluster", observed=True)
    prof = P.groupby(mc["cluster"], observed=True).mean().rename(columns=lambda c: f"{c}_pct")
    prof.insert(0, "n_models", g.size())
    prof.insert(1, "share_of_models_pct", 100 * g.size() / len(mc))
    prof["median_price"] = g["price_regular"].median()
    prof["price_q1"] = g["price_regular"].quantile(.25)
    prof["price_q3"] = g["price_regular"].quantile(.75)
    prof["fast_fashion_pct"] = 100 * g["segment"].apply(lambda s: (s == "Fast fashion").mean())
    prof["n_brands"] = g["brand"].nunique()
    prof["top_brand"] = g["brand"].agg(lambda s: s.value_counts().index[0])
    prof["top_brand_share_pct"] = 100 * g["brand"].agg(lambda s: s.value_counts(normalize=True).iloc[0])
    prof["cardigan_pct"] = 100 * g["category"].apply(lambda s: (s == "cardigan").mean())
    prof["name_mentions_animal_fibre_pct"] = 100 * g["name_premium_fibre"].mean()
    jac = cluster_jaccard(res["H"], res["km"].labels_, res["km"].n_clusters)
    raw_to_name = pd.Series(res["labels"].values, index=res["km"].labels_).groupby(level=0).first()
    prof["jaccard_stability"] = pd.Series(jac, index=raw_to_name.loc[range(len(jac))].astype(str).values)
    prof["mean_silhouette"] = pd.Series(silhouette_samples(res["H"], res["km"].labels_),
                                        index=mc.index).groupby(mc["cluster"], observed=True).mean()
    return prof


def brand_cluster_shares(m, res, brands=None):
    """% of each brand's models in each cluster (rows: brands, columns: clusters ordered by price)."""
    mc = attach(m, res)
    tab = pd.crosstab(mc["brand"], mc["cluster"], normalize="index") * 100
    return tab.loc[brands or A.brands_by_price(m), res["order"]]


# ------------------------------------------------------------------ price: recipe vs brand
def price_decomposition(m, res):
    """How much of the variation in log price is explained by the recipe (cluster), by the brand, and by both.
    unique_* = R² lost when that factor is dropped from the joint model; shared = overlap."""
    mc = attach(m, res).assign(cluster=lambda d: d["cluster"].astype(str))
    r2 = {f: ols(f"log_price ~ {f}", data=mc).fit().rsquared for f in ["C(cluster)", "C(brand)"]}
    both = ols("log_price ~ C(cluster) + C(brand)", data=mc).fit()
    with warnings.catch_warnings():                  # empty brand x cluster cells make the design rank-deficient
        warnings.simplefilter("ignore")
        inter = ols("log_price ~ C(cluster) * C(brand)", data=mc).fit()
    u_c, u_b = both.rsquared - r2["C(brand)"], both.rsquared - r2["C(cluster)"]
    return pd.Series({"n": int(both.nobs), "r2_cluster_only": r2["C(cluster)"], "r2_brand_only": r2["C(brand)"],
                      "r2_cluster_plus_brand": both.rsquared, "r2_with_interaction": inter.rsquared,
                      "unique_cluster": u_c, "unique_brand": u_b, "shared": both.rsquared - u_c - u_b})


def segment_gap_within_cluster(m, res, min_n=5):
    """Same recipe, different segment: median price of fast-fashion vs mid/premium models in each cluster,
    ratio of medians, Cliff's delta (mid/premium vs fast fashion) and BH-adjusted Mann-Whitney p."""
    from scipy import stats
    mc = attach(m, res)
    rows = []
    for c in res["order"]:
        g = mc[mc["cluster"] == c]
        ff = g.loc[g["segment"] == "Fast fashion", "price_regular"]
        mp = g.loc[g["segment"] == "Mid/premium", "price_regular"]
        ok = len(ff) >= min_n and len(mp) >= min_n
        rows.append({"cluster": c, "n_fast": len(ff), "n_mid_premium": len(mp),
                     "median_fast": ff.median(), "median_mid_premium": mp.median(),
                     "ratio_mid_premium_vs_fast": mp.median() / ff.median() if ok else np.nan,
                     "cliffs_delta": A.cliffs_delta(mp, ff) if ok else np.nan,
                     "p": stats.mannwhitneyu(mp, ff).pvalue if ok else np.nan})
    out = pd.DataFrame(rows).set_index("cluster")
    out["p_BH"] = A.bh(out["p"])
    return out


def brand_premium_same_recipe(m, res):
    """Brand price index controlling for recipe: % price difference of each brand vs H&M from
    log price ~ cluster + brand (HC3 95% CI)."""
    mc = attach(m, res).assign(cluster=lambda d: d["cluster"].astype(str))
    f = ols("log_price ~ C(cluster) + C(brand, Treatment('H&M'))", data=mc).fit(cov_type="HC3")
    raw = ols("log_price ~ C(brand, Treatment('H&M'))", data=mc).fit(cov_type="HC3")
    rows = [{"brand": "H&M", "premium_same_recipe_pct": 0.0, "ci_low_pct": 0.0, "ci_high_pct": 0.0,
             "premium_raw_pct": 0.0}]
    ci = f.conf_int()
    for t in f.params.index:
        if "brand" in t:
            b = t.split("[T.")[1].rstrip("]")
            rows.append({"brand": b, "premium_same_recipe_pct": 100 * (np.exp(f.params[t]) - 1),
                         "ci_low_pct": 100 * (np.exp(ci.loc[t, 0]) - 1), "ci_high_pct": 100 * (np.exp(ci.loc[t, 1]) - 1),
                         "premium_raw_pct": 100 * (np.exp(raw.params[t]) - 1)})
    out = pd.DataFrame(rows).set_index("brand").sort_values("premium_same_recipe_pct")
    # share of the brand's raw (log) price gap with H&M that disappears once the recipe is held fixed
    lr, ls = np.log1p(out["premium_raw_pct"] / 100), np.log1p(out["premium_same_recipe_pct"] / 100)
    out["share_of_gap_due_to_recipe_pct"] = (100 * (lr - ls) / lr).where(lr.abs() > np.log(1.25))
    return out


# ------------------------------------------------------------------ map (for the figure)
def pca_map(res):
    """2-D PCA of the Hellinger features (a 'Hellinger PCA'): scores, loadings and explained variance.
    Signs are fixed so that wool points right on component 1 (the figure reads synthetic -> animal, left to right)."""
    pca = PCA(n_components=2, random_state=SEED).fit(res["H"])
    scores = pd.DataFrame(pca.transform(res["H"]), index=res["P"].index, columns=["pc1", "pc2"])
    load = pd.DataFrame(pca.components_.T, index=res["P"].columns, columns=["pc1", "pc2"])
    sign = np.sign(load.loc["wool"])                 # PCA signs are arbitrary: wool to the right, and up on pc2
    sign[sign == 0] = 1
    scores, load = scores * sign.values, load * sign.values
    return scores, load, pca.explained_variance_ratio_


# ------------------------------------------------------------------ robustness
def robustness(m, res, reps=50, n=60, seed=SEED):
    """Agreement (ARI) of the final partition with alternatives:
    balanced samples (n models per brand, fitted on the sample, applied to all models), Ward clustering on the same
    features, k-means on raw proportions, and other random seeds."""
    H, lab = res["H"], res["km"].labels_
    idx_by_brand = pd.Series(np.arange(len(H)), index=res["P"].index).groupby(m.loc[res["P"].index, "brand"])
    rng = np.random.default_rng(seed)
    bal = []
    for r in range(reps):
        idx = np.concatenate([rng.choice(v.values, min(n, len(v)), replace=False) for _, v in idx_by_brand])
        km = KMeans(n_clusters=K, n_init=20, random_state=r).fit(H[idx])
        bal.append(adjusted_rand_score(lab, km.predict(H)))
    ward = AgglomerativeClustering(n_clusters=K, linkage="ward").fit_predict(H)
    rawp = KMeans(n_clusters=K, n_init=N_INIT, random_state=seed).fit_predict(res["P"].values)
    seeds = [adjusted_rand_score(lab, fit_kmeans(H, K, s, n_init=N_INIT).labels_) for s in range(1, 6)]
    return pd.DataFrame([
        {"check": f"balanced samples ({n} models per brand, {reps} draws)", "ari_mean": np.mean(bal),
         "ari_min": np.min(bal)},
        {"check": "Ward hierarchical clustering (same features, k=8)", "ari_mean": adjusted_rand_score(lab, ward),
         "ari_min": np.nan},
        {"check": "k-means on raw proportions (no Hellinger transform)", "ari_mean": adjusted_rand_score(lab, rawp),
         "ari_min": np.nan},
        {"check": "k-means, 5 other random seeds", "ari_mean": np.mean(seeds), "ari_min": np.min(seeds)},
    ]).set_index("check")


def nesting(m, res, k_coarse=5):
    """Cross-table of the k=8 clusters against a coarser k-means solution (shows that k=8 refines k=5)."""
    coarse = fit_kmeans(res["H"], k_coarse).labels_
    P = res["P"]
    cn = pd.Series(coarse, index=P.index).map(name_clusters(P.groupby(coarse).mean()))
    return pd.crosstab(res["labels"], cn.rename(f"k={k_coarse}"))


# ------------------------------------------------------------------ command line
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--boot", type=int, default=100, help="bootstrap resamples per k in the model selection")
    args = ap.parse_args()

    from .cleaning import load_clean
    from .paths import REPORTS
    out = REPORTS / "tables"
    out.mkdir(parents=True, exist_ok=True)
    _, m = load_clean()
    res = cluster_models(m)

    tables = {
        "cluster_selection": select_k(res["H"], n_boot=args.boot),
        "cluster_algorithms": compare_algorithms(res["H"]),
        "cluster_profiles": cluster_profiles(m, res),
        "cluster_brand_shares": brand_cluster_shares(m, res),
        "cluster_price_decomposition": price_decomposition(m, res).to_frame("value"),
        "cluster_segment_gap": segment_gap_within_cluster(m, res),
        "cluster_brand_premium": brand_premium_same_recipe(m, res),
        "cluster_robustness": robustness(m, res),
        "cluster_nesting_k5": nesting(m, res),
    }
    for name, t in tables.items():
        t.round(4).to_csv(out / f"{name}.csv")
    res["labels"].astype(str).to_frame().to_csv(out / "cluster_assignments.csv")

    with pd.option_context("display.width", 200, "display.max_columns", 40, "display.precision", 3):
        for name, t in tables.items():
            print(f"\n=== {name}\n{t}")
    print("\nsaved tables to", out)


if __name__ == "__main__":
    main()
