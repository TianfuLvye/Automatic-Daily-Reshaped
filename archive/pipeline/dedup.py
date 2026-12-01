""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from collections.abc import Iterable, Sequence

import numpy as np

_HASH_BITS = 64


def tokenize(text: str) -> list[str]:
    ""
    text = re.sub(r"[^\w\u4e00-\u9fff]+", " ", text.lower())
    toks: list[str] = []
    for seg in text.split():
        if re.fullmatch(r"[a-z0-9]+", seg):
            toks.append(seg)
        else:
            cjk = re.findall(r"[\u4e00-\u9fff]", seg)
            toks += ["".join(cjk[i:i + 2]) for i in range(len(cjk) - 1)]
    return toks


def simhash(text: str, bits: int = _HASH_BITS) -> int:
    ""
    v = [0] * bits
    freq: dict[str, int] = defaultdict(int)
    for t in tokenize(text):
        freq[t] += 1
    if not freq:
        return 0
    for tok, w in freq.items():
        h = int.from_bytes(hashlib.md5(tok.encode()).digest()[:8], "big")
        for i in range(bits):
            v[i] += w if (h >> i) & 1 else -w
    out = 0
    for i in range(bits):
        if v[i] > 0:
            out |= 1 << i
    return out


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


class SimHashIndex:
    ""

    def __init__(self, threshold: int = 3, segments: int = 4):
        assert threshold < segments, "阈值必须小于分段数,否则鸽笼原理不成立"
        self.threshold = threshold
        self.segments = segments
        self.seg_bits = _HASH_BITS // segments
        self.buckets: list[dict[int, list[str]]] = [defaultdict(list) for _ in range(segments)]
        self.hashes: dict[str, int] = {}

    def _keys(self, h: int) -> list[int]:
        mask = (1 << self.seg_bits) - 1
        return [(h >> (i * self.seg_bits)) & mask for i in range(self.segments)]

    def add(self, key: str, text: str) -> None:
        h = simhash(text)
        self.hashes[key] = h
        for i, k in enumerate(self._keys(h)):
            self.buckets[i][k].append(key)

    def find_dupes(self, key: str) -> list[str]:
        h = self.hashes[key]
        cand: set[str] = set()
        for i, k in enumerate(self._keys(h)):
            cand.update(self.buckets[i].get(k, []))
        cand.discard(key)
        return [c for c in cand if hamming(h, self.hashes[c]) <= self.threshold]


def dedup_by_simhash(items: Sequence, key=lambda i: i.content_hash,
                     text=lambda i: f"{i.title} {i.summary or ''}",
                     score=lambda i: i.score or 0.0,
                     threshold: int = 3) -> tuple[list, dict[str, list[str]]]:
    ""
    idx = SimHashIndex(threshold=threshold)
    for it in items:
        idx.add(key(it), text(it))

    order = sorted(items, key=lambda i: -score(i))
    kept, folded, taken = [], {}, set()
    for it in order:
        k = key(it)
        if k in taken:
            continue
        dupes = [d for d in idx.find_dupes(k) if d not in taken]
        kept.append(it)
        taken.add(k)
        taken.update(dupes)
        if dupes:
            folded[k] = dupes
    return kept, folded


def fold_events(items: Sequence, vectors, *,
                simhash_threshold: int = 3,
                cosine_threshold: float = 0.82,
                key=lambda i: i.content_hash,
                text=lambda i: f"{i.title} {i.summary or ''}",
                score=lambda i: i.score or 0.0) -> tuple[list, dict[str, list[str]]]:
    ""
    kept, folded = dedup_by_simhash(
        items, key=key, text=text, score=score, threshold=simhash_threshold
    )
    if len(kept) <= 1:
        return kept, folded

    key_to_vec = {}
    raw = list(items)
    vecs = np.asarray(vectors, dtype=np.float32)
    if len(vecs) != len(raw):
        raise ValueError("vectors 必须与 items 等长")
    for it, vec in zip(raw, vecs):
        key_to_vec[key(it)] = vec

    kept_vecs = [key_to_vec[key(it)] for it in kept]
    labels = cluster_by_embedding(kept_vecs, threshold=cosine_threshold)
    groups: dict[int, list] = defaultdict(list)
    for it, cluster_id in zip(kept, labels):
        groups[cluster_id].append(it)

    out, extra = [], dict(folded)
    taken: set[str] = set()
    cluster_reps = []
    for members in groups.values():
        members = sorted(members, key=lambda i: -score(i))
        cluster_reps.append(members)
    cluster_reps.sort(key=lambda m: -score(m[0]))
    for members in cluster_reps:
        primary = members[0]
        pk = key(primary)
        if pk in taken:
            continue
        out.append(primary)
        taken.add(pk)
        rel = extra.get(pk, [])
        for other in members[1:]:
            ok = key(other)
            if ok in taken:
                continue
            taken.add(ok)
            rel.append(ok)
        if rel:
            extra[pk] = rel
    return out, extra


def cluster_by_embedding(vectors, threshold: float = 0.82) -> list[int]:
    ""
    import numpy as np
    v = np.asarray(vectors, dtype=np.float32)
    if len(v) == 0:
        return []
    v = v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)
    sim = v @ v.T

    n = len(v)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(n):
        for j in range(i + 1, n):
            if sim[i, j] >= threshold:
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[max(ri, rj)] = min(ri, rj)
    return [find(i) for i in range(n)]
