""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


def _weighted_mean(v: np.ndarray, w: np.ndarray) -> np.ndarray:
    ww = np.maximum(w, 1e-9)
    ww = ww / ww.sum()
    return (v * ww[:, None]).sum(axis=0)  # (d,)


def _kmeans_labels(v: np.ndarray, k: int, *, rng: np.random.Generator,
                   n_init: int = 8, max_iter: int = 40) -> np.ndarray:
    ""
    n = len(v)
    best_labels = np.zeros(n, dtype=np.int32)
    best_inertia = float("inf")
    for _ in range(n_init):
        centers = v[rng.choice(n, size=k, replace=False)]
        labels = np.zeros(n, dtype=np.int32)
        for _ in range(max_iter):
            dist = ((v[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
            new_labels = dist.argmin(axis=1).astype(np.int32)
            if np.array_equal(new_labels, labels):
                break
            labels = new_labels
            for c in range(k):
                mask = labels == c
                if mask.any():
                    centers[c] = v[mask].mean(axis=0)
        inertia = float(((v - centers[labels]) ** 2).sum())
        if inertia < best_inertia:
            best_inertia = inertia
            best_labels = labels.copy()
    return best_labels


def age_weight(age_days: float, half_life_days: float = 180.0) -> float:
    ""
    return 0.5 ** (max(age_days, 0.0) / half_life_days)


@dataclass
class TasteProfile:
    ""
    centroids: np.ndarray
    cluster_sizes: np.ndarray
    mu_len: float
    sigma_len: float
    k: int = 0

    @classmethod
    def fit(cls, vectors: np.ndarray, lengths: list[int], k: int | None = None,
            min_cluster: int = 3, sample_weights: np.ndarray | None = None) -> "TasteProfile":
        ""
        v = np.asarray(vectors, dtype=np.float32)
        v = v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)
        n = len(v)
        w = np.ones(n, dtype=np.float64) if sample_weights is None else np.asarray(
            sample_weights, dtype=np.float64
        )
        if k is None:
            k = int(np.clip(round(math.sqrt(n / 2)), 2, 8))
        k = min(k, max(1, n // min_cluster))

        if k <= 1:
            cents = _weighted_mean(v, w)[None, :]
            sizes = np.array([n])
        else:
            labels = _kmeans_labels(v, k, rng=np.random.default_rng(42))
            cents, sizes = [], []
            for c in range(k):
                mask = labels == c
                if mask.sum() < min_cluster:
                    continue
                cents.append(_weighted_mean(v[mask], w[mask]))
                sizes.append(int(mask.sum()))
            cents = np.stack(cents) if cents else _weighted_mean(v, w)[None, :]
            sizes = np.array(sizes) if sizes else np.array([n])

        cents = cents / (np.linalg.norm(cents, axis=1, keepdims=True) + 1e-9)

        L = np.log(np.maximum(np.asarray(lengths, dtype=np.float64), 50.0))
        return cls(centroids=cents, cluster_sizes=sizes,
                   mu_len=float(L.mean()),
                   sigma_len=float(max(L.std(), 0.35)),
                   k=len(cents))

    def sim(self, vec: np.ndarray) -> float:
        ""
        e = np.asarray(vec, dtype=np.float32)
        e = e / (np.linalg.norm(e) + 1e-9)
        cos = self.centroids @ e                       # (k,)
        conf = np.sqrt(self.cluster_sizes / self.cluster_sizes.sum())
        conf = conf / conf.max()
        return float(np.max(cos * (0.7 + 0.3 * conf)))

    def len_score(self, length: int) -> float:
        ""
        L = math.log(max(length, 50))
        return math.exp(-((L - self.mu_len) ** 2) / (2 * self.sigma_len ** 2))


def hot_score(heat: float | None = None, rank: int | None = None,
              ref_heat: float = 1e6) -> float:
    ""
    if heat:
        return min(1.0, math.log1p(heat) / math.log1p(ref_heat))
    if rank:
        return max(0.0, 1.0 - math.log1p(rank) / math.log1p(50))
    return 0.3


def freshness(age_hours: float, half_life: float = 12.0) -> float:
    ""
    return 0.5 ** (age_hours / half_life)


@dataclass
class Weights:
    sim: float = 0.30
    len: float = 0.10
    llm: float = 0.30
    hot: float = 0.15
    kw: float = 0.15
    dup_penalty: float = 0.20
    fresh: float = 1.0

    @classmethod
    def morning(cls) -> "Weights":
        ""
        return cls(sim=0.28, len=0.10, llm=0.28, hot=0.12, kw=0.22)

    @classmethod
    def evening(cls) -> "Weights":
        ""
        return cls(sim=0.35, len=0.15, llm=0.35, hot=0.05, kw=0.10)


@dataclass
class ScoreBreakdown:
    total: float
    parts: dict = field(default_factory=dict)


def final_score(*, sim: float, len_s: float, llm: float, hot: float, kw: float,
                dup_count: int = 0, age_hours: float = 0.0,
                w: Weights | None = None, half_life: float = 12.0) -> ScoreBreakdown:
    ""
    w = w or Weights()
    base = (w.sim * sim + w.len * len_s + w.llm * llm
            + w.hot * hot + w.kw * kw)
    penalty = w.dup_penalty * math.log1p(max(dup_count, 0)) / math.log(5)
    total = max(0.0, base - penalty) * freshness(age_hours, half_life)
    return ScoreBreakdown(total, {
        "sim": sim, "len": len_s, "llm": llm, "hot": hot, "kw": kw,
        "dup_penalty": penalty, "fresh": freshness(age_hours, half_life),
    })


def apply_exploration(ranked: list, n_slots: int, explore_ratio: float = 0.15,
                      sim_key=lambda x: x[1].parts["sim"],
                      llm_key=lambda x: x[1].parts["llm"],
                      seed: int | None = None) -> list:
    ""
    import random
    rng = random.Random(seed)
    n_exp = max(1, int(n_slots * explore_ratio))
    n_exp = min(n_exp, n_slots // 2)

    main = ranked[:n_slots - n_exp]
    chosen = {id(x) for x in main}
    pool = [x for x in ranked[n_slots - n_exp:]
            if id(x) not in chosen and sim_key(x) < 0.55 and llm_key(x) >= 0.7]
    rng.shuffle(pool)
    explore = pool[:n_exp]
    if len(explore) < n_exp:
        rest = [x for x in ranked[n_slots - n_exp:] if id(x) not in chosen
                and x not in explore]
        explore += rest[:n_exp - len(explore)]
    return main + explore


def apply_mmr(ranked: list, vectors: np.ndarray, n_slots: int,
              lambda_: float = 0.7, score_key=lambda x: x[1].total) -> list:
    ""
    if not ranked or n_slots <= 0:
        return []
    v = np.asarray(vectors, dtype=np.float32)
    v = v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)
    remaining = list(range(len(ranked)))
    selected: list[int] = []
    first = max(remaining, key=lambda i: score_key(ranked[i]))
    selected.append(first)
    remaining.remove(first)
    while remaining and len(selected) < n_slots:
        best_i = remaining[0]
        best_s = -1e9
        for i in remaining:
            sim_sel = float(np.max(v[i] @ v[selected].T))
            mmr = lambda_ * float(score_key(ranked[i])) - (1.0 - lambda_) * sim_sel
            if mmr > best_s:
                best_s = mmr
                best_i = i
        selected.append(best_i)
        remaining.remove(best_i)
    return [ranked[i] for i in selected]
