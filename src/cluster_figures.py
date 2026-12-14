"""Figures for the fibre-recipe clustering (src/clustering.py). Same conventions as src/figures.py: each function
takes the clean model table `m` and returns a matplotlib Figure.

    python -m src.make_figures fig16 fig17 fig18 fig19 fig20
"""
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import silhouette_samples

from . import analysis as A
from . import clustering as C
from .config import SEGMENT, SHORT
from .style import (INK, INK2, MUTED, SURFACE, CAT, SEQ, SEG_COLOR, apply_style, price_axis, annotate_heatmap,
                    clean_heatmap_axes, colorbar)

apply_style()

_CACHE = {}


def _fit(m):
    """Fit the clustering once per model table (figures share the result)."""
    key = (id(m), len(m))
    if key not in _CACHE:
        _CACHE[key] = C.cluster_models(m)
    return _CACHE[key]


def _cluster_colors(order):
    """Fixed categorical colour per cluster, in price order (same colour in every figure)."""
    return dict(zip(order, CAT))


# ------------------------------------------------------------------ technical report: choice of k
def cluster_selection(m, n_boot=100):
    """(a) silhouette, (b) Calinski-Harabasz, (c) bootstrap stability for k = 2..12, (d) silhouette plot at k = 8."""
    res = _fit(m)
    sel = C.select_k(res["H"], n_boot=n_boot)
    ks = sel.index.values
    fig, axes = plt.subplots(2, 2, figsize=(10, 6.6))

    def mark(ax):
        ax.axvline(C.K, color=CAT[1], lw=1.2, ls="--")
        ax.set_xticks(ks)
        ax.set_xlabel("number of clusters k")

    ax = axes[0, 0]
    ax.plot(ks, sel["silhouette"], "o-", color=CAT[0], lw=2, ms=5)
    mark(ax)
    ax.set_ylabel("mean silhouette width")
    ax.set_title("a. Separation: silhouette (higher = better)")

    ax = axes[0, 1]
    ax.plot(ks, sel["calinski_harabasz"], "o-", color=CAT[0], lw=2, ms=5)
    mark(ax)
    ax.set_ylabel("Calinski–Harabasz index")
    ax.set_title("b. Compactness: gains flatten after k = 8")

    ax = axes[1, 0]
    ax.fill_between(ks, sel["boot_ari_p05"], sel["boot_ari_p95"], color=CAT[0], alpha=.18, lw=0,
                    label="5–95% of resamples")
    ax.plot(ks, sel["boot_ari_mean"], "o-", color=CAT[0], lw=2, ms=5, label="mean")
    mark(ax)
    ax.set_ylim(0, 1.02)
    ax.set_ylabel("adjusted Rand index vs full data")
    ax.set_title(f"c. Stability over {n_boot} bootstrap resamples")
    ax.legend(loc="lower right", fontsize=8)

    ax = axes[1, 1]
    sil = pd.Series(silhouette_samples(res["H"], res["km"].labels_), index=res["labels"].index)
    col = _cluster_colors(res["order"])
    y = 0
    for c in res["order"][::-1]:
        s = np.sort(sil[res["labels"] == c].values)
        ax.fill_betweenx(np.arange(y, y + len(s)), 0, s, color=col[c], lw=0)
        ax.text(-0.22, y + len(s) / 2, c, ha="right", va="center", fontsize=7.5, color=INK2)
        y += len(s) + 12
    ax.axvline(sil.mean(), color=INK2, lw=1, ls="--")
    ax.text(sil.mean() + 0.01, y - 5, f"mean {sil.mean():.2f}", fontsize=7.5, color=INK2, va="top")
    ax.set_yticks([])
    ax.grid(axis="y", visible=False)
    ax.set_xlim(-0.75, 1)
    ax.set_xticks([-0.2, 0, 0.2, 0.4, 0.6, 0.8, 1])
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("silhouette width of each model")
    ax.set_title(f"d. Silhouette plot, k = {C.K}", loc="right")
    fig.tight_layout()
    return fig


# ------------------------------------------------------------------ visual report
def cluster_recipes(m):
    """Heatmap: mean fibre mix of each cluster (rows ordered by median price) + size and price on the right."""
    res = _fit(m)
    prof = (res["P"] * 100).groupby(res["labels"], observed=True).mean().loc[res["order"]]
    feats = list(C.FEATURES)
    vals = prof[feats].values
    mc = C.attach(m, res)
    n = mc.groupby("cluster", observed=True).size()
    med = mc.groupby("cluster", observed=True)["price_regular"].median()
    ff = mc.groupby("cluster", observed=True)["segment"].apply(lambda s: (s == "Fast fashion").mean() * 100)

    fig, ax = plt.subplots(figsize=(10, 4.6))
    im = ax.imshow(vals, cmap=SEQ, vmin=0, vmax=100, aspect="auto")
    annotate_heatmap(ax, vals, lambda x: f"{x:.0f}" if x >= 0.5 else "·", 100)
    ax.set_xticks(range(len(feats)), [C.FEATURE_LABEL[f] for f in feats], rotation=30, ha="right")
    ax.set_yticks(range(len(res["order"])), res["order"])
    clean_heatmap_axes(ax)
    for x in (2.5, 3.5, 4.5):                        # animal | plant | cellulosic | synthetic
        ax.axvline(x, color=SURFACE, lw=3)
    for x, lab in [(1, "animal"), (3, "plant"), (4, "cellulosic"), (6, "synthetic")]:
        ax.text(x, -0.85, lab, ha="center", fontsize=8, color=INK2)
    x0 = len(feats) - 0.2
    for i, c in enumerate(res["order"]):
        ax.text(x0, i, f"${med[c]:.0f}", ha="left", va="center", fontsize=8.5, color=INK, fontweight="bold")
        ax.text(x0 + 0.85, i, f"{n[c]}", ha="left", va="center", fontsize=8, color=INK2)
        ax.text(x0 + 1.6, i, f"{ff[c]:.0f}%", ha="left", va="center", fontsize=8, color=INK2)
    for dx, lab in [(0, "median\nprice"), (0.85, "models"), (1.6, "fast\nfashion")]:
        ax.text(x0 + dx, -0.75, lab, ha="left", va="bottom", fontsize=7.5, color=INK2)
    ax.set_xlim(-0.5, len(feats) + 2.3)
    colorbar(fig, im, ax, "mean % of the garment", pad=0.01)
    ax.set_title(r"Eight fibre recipes, from \$50 polyester to \$299 cashmere", pad=26)
    fig.text(0.01, 0.005, "k-means (k = 8) on the Hellinger-transformed fibre composition of 1,557 models; price was "
             "not used to form the clusters. Rows ordered by median regular price.", fontsize=7.5, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    return fig


def cluster_map(m, seed=0):
    """Hellinger PCA map of all models coloured by cluster, centroid labels and fibre directions."""
    res = _fit(m)
    scores, load, evr = C.pca_map(res)
    col = _cluster_colors(res["order"])
    rng = np.random.default_rng(seed)
    jit = rng.normal(0, 0.012, scores.shape)         # identical compositions would otherwise overlap exactly

    fig, ax = plt.subplots(figsize=(9.5, 6.8))
    for c in res["order"]:
        s = scores[res["labels"] == c] + jit[(res["labels"] == c).values]
        ax.scatter(s["pc1"], s["pc2"], s=9, color=col[c], alpha=.55, lw=0)
    # fibre directions in an inset (bottom right, an empty part of the map) so they do not hide the clusters
    ins = ax.inset_axes([0.73, 0.03, 0.25, 0.3])
    ins.set_xlim(-1.35, 1.35)
    ins.set_ylim(-1.35, 1.35)
    ins.set_aspect("equal")
    ins.axis("off")
    ins.add_patch(plt.Circle((0, 0), 1.33, fc=SURFACE, ec=MUTED, lw=0.6))
    ln = load / np.hypot(load["pc1"], load["pc2"]).max()
    for f, (x, y) in ln.iterrows():
        if np.hypot(x, y) < 0.35:                    # only the fibres that shape the two components
            continue
        ins.annotate("", xy=(x * 0.8, y * 0.8), xytext=(0, 0),
                     arrowprops=dict(arrowstyle="-|>", color=INK2, lw=0.9, mutation_scale=7))
        r = np.hypot(x, y)
        ins.text(x * 0.8 + 0.1 * x / r, y * 0.8 + 0.1 * y / r, C.FEATURE_LABEL[f].split(",")[0].split(" &")[0], fontsize=6.5,
                 color=INK2, ha="left" if x > 0.05 else ("right" if x < -0.05 else "center"),
                 va="bottom" if y > 0.05 else ("top" if y < -0.05 else "center"))
    ins.set_title("fibre directions", fontsize=7, color=INK2, loc="center", fontweight="normal", pad=1)
    med = C.attach(m, res).groupby("cluster", observed=True)["price_regular"].median()
    for c in res["order"]:
        x, y = scores[res["labels"] == c].median()
        ax.scatter(x, y, s=70, color=col[c], edgecolor=SURFACE, lw=1.5, zorder=4)
        ax.annotate(f"{c}  ${med[c]:.0f}", (x, y), xytext=(7, 6), textcoords="offset points", fontsize=8.5,
                    fontweight="bold", color=INK, zorder=5,
                    bbox=dict(boxstyle="round,pad=0.2", fc=SURFACE, ec="none", alpha=.85))
    ax.set_xlabel(f"component 1 ({evr[0]:.0%} of variation): synthetic  ←→  wool & other animal fibres")
    ax.set_ylabel(f"component 2 ({evr[1]:.0%})")
    ax.set_title("A map of 1,557 knitwear compositions: synthetic recipes on the left, animal fibres on the right")
    fig.text(0.01, 0.005, "Each dot is one model; position from a principal-component analysis of the "
             "Hellinger-transformed composition. Large dots = cluster median, with the cluster's median price. "
             "Inset: direction in which each fibre's share grows.", fontsize=7.5, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    return fig


def brand_recipe_mix(m):
    """Heatmap: % of each brand's models in each recipe (brands ordered by median price)."""
    res = _fit(m)
    tab = C.brand_cluster_shares(m, res)
    brands = tab.index.tolist()
    vals = tab.values
    fig, ax = plt.subplots(figsize=(10, 4.4))
    im = ax.imshow(vals, cmap=SEQ, vmin=0, vmax=60, aspect="auto")
    annotate_heatmap(ax, vals, lambda x: f"{x:.0f}" if x >= 0.5 else "·", 60)
    ax.set_xticks(range(len(res["order"])), res["order"], rotation=30, ha="right")
    ax.set_yticks(range(len(brands)), [f"{b}" for b in brands])
    for t, b in zip(ax.get_yticklabels(), brands):
        t.set_color(SEG_COLOR[SEGMENT[b]])
    clean_heatmap_axes(ax)
    ax.axvline(4.5, color=SURFACE, lw=3)            # synthetic / cellulosic / cotton | animal recipes
    ax.text(2, -0.8, "synthetic, viscose and cotton recipes", ha="center", fontsize=8, color=INK2)
    ax.text(6, -0.8, "animal-fibre recipes", ha="center", fontsize=8, color=INK2)
    colorbar(fig, im, ax, "% of the brand's models")
    ax.set_title("Each brand sells a different mix of recipes", pad=24)
    fig.text(0.01, 0.005, "Rows: brands ordered by median price; label colour = segment (blue fast fashion, "
             "orange mid / premium). Columns: recipes ordered by median price. Rows sum to 100%.",
             fontsize=7.5, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    return fig


def same_recipe_price(m, seed=0):
    """(a) price of each recipe in fast fashion vs mid/premium; (b) brand price gap with H&M before and after
    holding the recipe fixed."""
    res = _fit(m)
    mc = C.attach(m, res)
    gap = C.segment_gap_within_cluster(m, res)
    prem = C.brand_premium_same_recipe(m, res)
    rng = np.random.default_rng(seed)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.2), gridspec_kw={"width_ratios": [1.35, 1]})

    ax = axes[0]
    order = res["order"]
    for i, c in enumerate(order):
        for seg, off in [("Fast fashion", -0.17), ("Mid/premium", 0.17)]:
            p = mc.loc[(mc["cluster"] == c) & (mc["segment"] == seg), "price_regular"]
            if p.empty:
                continue
            ax.scatter(p, i + off + rng.uniform(-0.09, 0.09, len(p)), s=6, color=SEG_COLOR[seg], alpha=.35, lw=0)
            if len(p) >= 5:
                ax.plot([p.median()] * 2, [i + off - 0.14, i + off + 0.14], color=INK, lw=2.2)
        r = gap.loc[c, "ratio_mid_premium_vs_fast"]
        if r == r:
            ax.text(1150, i, f"×{r:.1f}", va="center", ha="right", fontsize=8.5, color=INK,
                    fontweight="bold" if gap.loc[c, "p_BH"] < 0.05 else "normal")
    ax.text(1150, -0.85, "mid / premium ÷\nfast fashion", va="bottom", ha="right", fontsize=7.5, color=INK2)
    price_axis(ax)
    ax.set_xticks([10, 20, 50, 100, 200, 500, 1000], ["$10", "$20", "$50", "$100", "$200", "$500", "$1000"])
    ax.set_xlim(12, 1200)
    ax.set_yticks(range(len(order)), order)
    ax.set_ylim(len(order) - 0.5, -0.9)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("regular price (USD, log scale)")
    ax.set_title("a. Same recipe, different segment")
    for seg, colr in SEG_COLOR.items():
        ax.scatter([], [], s=25, color=colr, label=seg)
    ax.plot([], [], color=INK, lw=2.2, label="median (≥ 5 models)")
    ax.legend(loc="lower left", fontsize=8, bbox_to_anchor=(0, -0.28), ncol=3)

    ax = axes[1]
    p = prem.drop("H&M")
    ys = np.arange(len(p))
    ax.hlines(ys, p["premium_same_recipe_pct"], p["premium_raw_pct"], color=MUTED, lw=1.5)
    ax.plot(p["premium_raw_pct"], ys, "o", color=MUTED, ms=7, mec=SURFACE, mew=1, label="raw gap")
    ax.plot(p["premium_same_recipe_pct"], ys, "o", color=CAT[0], ms=7, mec=SURFACE, mew=1,
            label="same recipe (cluster held fixed)")
    ax.hlines(ys, p["ci_low_pct"], p["ci_high_pct"], color=CAT[0], lw=2.5, alpha=.5)
    for y, (b, r) in zip(ys, p.iterrows()):
        sh = r["share_of_gap_due_to_recipe_pct"]
        if sh == sh and sh > 0:
            ax.text(max(r["premium_raw_pct"], r["premium_same_recipe_pct"]) + 12, y,
                    f"{sh:.0f}% due to recipe", va="center", fontsize=7.5, color=INK2)
    ax.axvline(0, color=INK2, lw=0.9)
    ax.set_yticks(ys, [SHORT.get(b, b) for b in p.index])
    for t, b in zip(ax.get_yticklabels(), p.index):
        t.set_color(SEG_COLOR[SEGMENT[b]])
    ax.grid(axis="y", visible=False)
    ax.set_xlim(-45, 470)
    ax.set_xlabel("price difference with H&M (%)")
    ax.set_title("b. Brand price gap before and after fixing the recipe")
    ax.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    return fig


# file name -> (function, needs the raw colour table?)  — merged into figures.ALL_FIGURES
CLUSTER_FIGURES = {
    "fig16_cluster_selection": (lambda m, vr: cluster_selection(m), False),
    "fig17_cluster_recipes": (lambda m, vr: cluster_recipes(m), False),
    "fig18_cluster_map": (lambda m, vr: cluster_map(m), False),
    "fig19_cluster_brand_mix": (lambda m, vr: brand_recipe_mix(m), False),
    "fig20_cluster_same_recipe_price": (lambda m, vr: same_recipe_price(m), False),
}
