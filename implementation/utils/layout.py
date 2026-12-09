"""
该方法已弃用

文章排版(II)
你需要帮一家报社完成一次新闻排版任务。使用固定大小的版面：每个版面都是一个 6 行 5 列的方格，共 30 个格子；每个格子可以放下 W 个字。
对于每一个版面，你可以把这个 6×5 大方格切分成若干个新闻空位。切分必须满足：
每个新闻空位必须是一个矩形区域；矩形由完整的格子组成；所有矩形新闻空位互不重叠；所有矩形新闻空位的并集恰好覆盖整个 6×5 版面；不允许出现 L 形、凹形等非矩形空位。
一个矩形新闻空位的容量为：容量 = 该矩形包含的格子数 × W。
现在有 n 篇文章需要排版，每篇文章的字数会按固定顺序给出。文章按照输入顺序依次排版。
你需要对每个版面给出一种合法的矩形切分方案，然后按文章输入顺序把文章放入这些新闻空位中。填充的字数不能超过新闻空位的容量。
如果当前文章太长，当前新闻空位放不下，则先把这个新闻空位填满，剩余字数转到下一个新闻空位继续放；如果当前文章能在当前新闻空位中放完，则当前新闻空位中剩余的空间不能再放下一篇文章，只能浪费。
所谓「下一个新闻空位」，是指该新闻空位之后，下一页的任意新闻空位（注意，只能转到下一页的任意新闻空位）。
（例：当前第三页有一个新闻需要放到「下一个新闻空位」，那么它可以放到第四页的任意一个新闻空位中，但是不能放到第3,5,6……页的新闻空位中。）
你的答案应该具有最大的版面利用率，也就是：
∑(所有新闻空位容量 - 放入该空位的字数)最小。没有放任何文章的新闻空位也会计入这个求和，其「放入该空位的字数」为 0。
输入格式
第一行包含两个整数 W 和 n，分别表示每个格子可以放下的字数，以及文章数量。
第二行包含 n 个整数，按顺序给出每篇文章的字数。
其中：每个版面固定为 6×5；每个格子容量为 W；文章需要按照第二行给出的顺序排版。
输出格式
第一行输出一个整数 t，表示你一共使用了多少个版面。
接下来依次输出这 t 个版面的信息。对于每个版面，输出如下内容：
第一行，行首空两格，输出一个整数 m，表示本版面切分出的新闻空位数量。
接下来 m 行，每行行首空四格，描述一个矩形新闻空位。第 k 行描述本版面的第 k 个新闻空位，格式为：
id > (r1,c1) (r2,c2) x
其中：
id 代表当前新闻空位放的文章的序号（从 1 开始编号）；
(r1,c1) 是该矩形空位左上角格子的坐标；
(r2,c2) 是该矩形空位右下角格子的坐标；
坐标从 1 开始，行坐标范围为 1～6，列坐标范围为 1～5；
该矩形空位包含第 r1 行到第 r2 行、第 c1 列到第 c2 列的所有格子；
x 表示放入该新闻空位的字数；
如果该新闻空位没有放任何文章，则 x = 0。
如果当前文章在该新闻空位中没有放完，需要转到下一个新闻空位，则在 x 后面加上转页标记：「,转第k页」
如果当前文章在该新闻空位中已经放完，则 x 后面不加任何转页标记。
每个版面中的 m 个矩形新闻空位必须满足：
都在 6×5 的版面内；
都是矩形；
互不重叠；
并集恰好覆盖整个 6×5 版面。
目标
在所有满足文章顺序、矩形切分、容量限制的合法方案中，选择使总浪费 ∑(所有新闻空位容量 - 放入该空位的字数) 最小的方案。
如果存在多个总浪费相同的合法方案，在总浪费相同的情况下，优先使左下角格子所在空位的浪费最大.
如果仍然存在多个方案，则随便输出一种。

输入样例1
10 3
60 160 80

输出样例1
1
  3
    1 > (1,1) (6,1) 60
    2 > (1,2) (4,5) 160
    3 > (5,2) (6,5) 80

输入样例2
10 1
600

输出样例2
2
  1
    1 > (1,1) (6,5) 300, 转第2页
  1
    1 > (1,1) (6,5) 300

条件限制：W <= 1000, n <= 300, 文章字数 <= 50000. 运行时间限制：没有固定限制，最好在2s以内
"""


from functools import lru_cache
from collections import defaultdict
import sys

R, C = 6, 5
AREAS = sorted({h * w for h in range(1, R + 1)
                for w in range(1, C + 1)})
NONUNIT = [a for a in AREAS if a > 1]

PLACEMENTS = {a: [] for a in NONUNIT}
BOX_OF_MASK = {}

for h in range(1, R + 1):
    for w in range(1, C + 1):
        if h * w == 1:
            continue
        for r in range(R - h + 1):
            for c in range(C - w + 1):
                mask = 0
                for rr in range(r, r + h):
                    for cc in range(c, c + w):
                        mask |= 1 << (rr * C + cc)

                box = (r + 1, c + 1, r + h, c + w)
                if mask not in BOX_OF_MASK:
                    BOX_OF_MASK[mask] = box
                    PLACEMENTS[h * w].append(mask)

for a in PLACEMENTS:
    PLACEMENTS[a] = tuple(PLACEMENTS[a])

CORNER_RECTS = defaultdict(list)

for h in range(1, R + 1):
    for w in range(1, C + 1):
        mask = 0
        r0 = R - h

        for rr in range(r0, R):
            for cc in range(w):
                mask |= 1 << (rr * C + cc)

        CORNER_RECTS[h * w].append(
            (mask, (r0 + 1, 1, R, w))
        )


@lru_cache(maxsize=200000)
def pack(rect_areas, occupied):
    if not rect_areas:
        return ()

    a = rect_areas[0]

    for mask in PLACEMENTS[a]:
        if mask & occupied:
            continue

        rest = pack(rect_areas[1:], occupied | mask)
        if rest is not None:
            return (mask,) + rest

    return None


ALL_B = [()]


def gen_multisets(start, remain, cur):
    for idx in range(start, len(NONUNIT)):
        a = NONUNIT[idx]

        if a <= remain:
            nxt = cur + (a,)
            ALL_B.append(tuple(sorted(nxt, reverse=True)))
            gen_multisets(idx, remain - a, nxt)


gen_multisets(0, 30, ())

PAGE_CANDIDATES = [[] for _ in range(31)]
FULL_PAGE_CANDIDATES = [[] for _ in range(31)]

for B in ALL_B:
    b = len(B)
    s = sum(B)

    for q in range(b, min(30, b + 30 - s) + 1):
        P = B + (1,) * (q - b)
        PAGE_CANDIDATES[q].append(P)

        if sum(P) == 30:
            FULL_PAGE_CANDIDATES[q].append(P)

PARTIAL_CANDIDATES = [[[] for _ in range(31)] for _ in range(31)]

for q in range(1, 31):
    for P in PAGE_CANDIDATES[q]:
        for p in set(P):
            PARTIAL_CANDIDATES[q][p].append(P)

MAX_CORNER_AREA = [0] * 31

for free in range(31):
    MAX_CORNER_AREA[free] = max(
        (a for a in CORNER_RECTS if a <= free),
        default=0
    )


BLANK_BONUS = 10 ** 9   # 空白角的分数加成：有空白角 > 没空白角


def ceil_div(a, b):
    return (a + b - 1) // b


def remove_one(seq, x):
    arr = list(seq)

    try:
        arr.remove(x)
    except ValueError:
        return None

    return tuple(arr)


def match_articles(items, capacities, W):
    if len(items) != len(capacities):
        return None

    ordered_items = sorted(
        items,
        key=lambda z: (-ceil_div(z[1], W), -z[1], z[0])
    )
    ordered_caps = sorted(capacities, reverse=True)

    if any(
        ceil_div(length, W) > area
        for (_, length), area in zip(ordered_items, ordered_caps)
    ):
        return None

    return {
        item[0]: area
        for item, area in zip(ordered_items, ordered_caps)
    }


def build_page(P, complete_items, W, partial=None, corner_policy='waste'):
    if partial is None:
        complete_caps = P
    else:
        complete_caps = remove_one(P, partial[2])

        if complete_caps is None:
            return None

    base_assign = match_articles(complete_items, complete_caps, W)

    if base_assign is None:
        return None

    B = tuple(a for a in P if a > 1)
    total_used = sum(P)
    best = None

    def consider(score, corner_mask, corner_box, corner_kind,
                 corner_id, corner_area, remaining_B,
                 remaining_caps, remaining_items):

        nonlocal best

        if best is not None and score <= best[0]:
            return

        placed = pack(
            tuple(sorted(remaining_B, reverse=True)),
            corner_mask
        )

        if placed is None:
            return

        assign = match_articles(
            remaining_items, remaining_caps, W
        )

        if assign is None:
            return

        best = (
            score, corner_mask, corner_box,
            corner_kind, corner_id, corner_area,
            tuple(sorted(remaining_B, reverse=True)),
            placed, assign
        )

    free = 30 - total_used

    if free > 0:
        for area in sorted(
            (a for a in CORNER_RECTS if a <= free),
            reverse=True
        ):
            for mask, box in CORNER_RECTS[area]:
                consider(
                    area * W, mask, box, 'blank', 0, area,
                    B, complete_caps, complete_items
                )

            if best is not None and best[0] >= area * W:
                break

    if corner_policy == 'waste':
        if partial is not None:
            aid, rem, pa = partial

            if pa == 1:
                corner_mask = 1 << ((R - 1) * C)

                consider(
                    0, corner_mask, (R, 1, R, 1),
                    'partial', aid, pa,
                    B, complete_caps, complete_items
                )
            else:
                remB = remove_one(B, pa)

                if remB is not None:
                    for mask, box in CORNER_RECTS[pa]:
                        consider(
                            0, mask, box, 'partial', aid, pa,
                            remB, complete_caps, complete_items
                        )

        for area in sorted(set(complete_caps), reverse=True):
            possible_items = [
                it for it in complete_items
                if it[1] <= area * W
            ]

            possible_items.sort(
                key=lambda it: area * W - it[1],
                reverse=True
            )

            for chosen in possible_items:
                rem_caps = remove_one(complete_caps, area)

                rem_items = [
                    it for it in complete_items
                    if it[0] != chosen[0]
                ]

                if match_articles(rem_items, rem_caps, W) is None:
                    continue

                if area == 1:
                    corner_mask = 1 << ((R - 1) * C)

                    consider(
                        W - chosen[1],
                        corner_mask, (R, 1, R, 1),
                        'article', chosen[0], area,
                        B, rem_caps, rem_items
                    )
                else:
                    remB = remove_one(B, area)

                    for mask, box in CORNER_RECTS[area]:
                        consider(
                            area * W - chosen[1],
                            mask, box, 'article',
                            chosen[0], area,
                            remB, rem_caps, rem_items
                        )

    if best is None:
        return None

    (
        score, corner_mask, corner_box,
        corner_kind, corner_id, corner_area,
        remB, placed, assign_rem
    ) = best

    if corner_kind == 'article':
        assignments = dict(assign_rem)
        assignments[corner_id] = corner_area
    else:
        assignments = dict(base_assign)

    slot_entries = []

    for aid, length in complete_items:
        area = assignments[aid]
        slot_entries.append((area, aid, length, False))

    if partial is not None:
        aid, rem, pa = partial
        slot_entries.append((pa, aid, pa * W, True))

    fixed_entry = None
    blank_corner = None

    if corner_kind in ('article', 'partial'):
        fixed_entry = (corner_area, corner_id)
    elif corner_kind == 'blank':
        blank_corner = corner_box

    coords_by_id = {}

    if fixed_entry is not None:
        coords_by_id[fixed_entry[1]] = corner_box

    packed_entries = [
        e for e in slot_entries
        if e[0] > 1 and (
            fixed_entry is None or e[1] != fixed_entry[1]
        )
    ]

    packed_entries.sort(key=lambda e: -e[0])

    for entry, mask in zip(packed_entries, placed):
        coords_by_id[entry[1]] = BOX_OF_MASK[mask]

    occupied = corner_mask

    for mask in placed:
        occupied |= mask

    free_cells = [
        p for p in range(R * C)
        if not ((occupied >> p) & 1)
    ]

    unit_entries = [
        e for e in slot_entries
        if e[0] == 1 and (
            fixed_entry is None or e[1] != fixed_entry[1]
        )
    ]

    unit_entries.sort(key=lambda e: e[1])

    if len(free_cells) < len(unit_entries):
        return None

    for e, p in zip(unit_entries, free_cells):
        r, c = divmod(p, C)
        coords_by_id[e[1]] = (r + 1, c + 1, r + 1, c + 1)
        occupied |= 1 << p

    records = []

    for aid, length in complete_items:
        records.append((
            aid, coords_by_id[aid], length, False
        ))

    if partial is not None:
        aid, rem, pa = partial
        records.append((
            aid, coords_by_id[aid], pa * W, True
        ))

    if blank_corner is not None:
        records.append((0, blank_corner, 0, False))

    for p in range(R * C):
        if not ((occupied >> p) & 1):
            r, c = divmod(p, C)
            records.append((
                0, (r + 1, c + 1, r + 1, c + 1), 0, False
            ))

    return {
        'score': score,
        'corner_kind': corner_kind,
        'corner_area': corner_area,
        'records': records
    }


def page_best(complete_items, W, partial=None, allow_empty=True,
              corner_policy='waste'):
    q = len(complete_items) + (partial is not None)

    if q == 0:
        return None

    demands = sorted(
        (ceil_div(length, W) for _, length in complete_items),
        reverse=True
    )

    partial_area = partial[2] if partial is not None else 0

    if sum(demands) + partial_area > 30:
        return None

    min_len = min(
        (length for _, length in complete_items),
        default=10**100
    )

    if partial is not None:
        candidate_list = PARTIAL_CANDIDATES[q][partial_area]
    elif allow_empty:
        candidate_list = PAGE_CANDIDATES[q]
    else:
        candidate_list = FULL_PAGE_CANDIDATES[q]

    options = []

    for P in candidate_list:
        if partial is not None:
            caps = remove_one(P, partial_area)

            if caps is None:
                continue
        else:
            caps = P

        if len(caps) != len(demands):
            continue

        if any(d > a for d, a in zip(demands, caps)):
            continue

        if pack(tuple(a for a in P if a > 1), 0) is None:
            continue

        free = 30 - sum(P)
        blank_bound = MAX_CORNER_AREA[free] * W

        if corner_policy == 'blank' and free > 0:
            # 可能摆出左下角空白，分数上限 = 加成 + 最大空白面积
            bound = BLANK_BONUS + blank_bound
        else:
            complete_max = max(caps, default=0)

            article_bound = (
                complete_max * W - min_len
                if complete_items else 0
            )

            bound = max(blank_bound, article_bound, 0)

        options.append((bound, P))

    options.sort(key=lambda z: z[0], reverse=True)

    best = None

    for bound, P in options:
        if best is not None and bound <= best['score']:
            break

        layout = build_page(P, complete_items, W, partial, corner_policy)

        if layout is not None and corner_policy == 'blank':
            # 留出了左下角空白：加分，保证优先于“没有空白角”的方案
            layout['score'] += BLANK_BONUS
        elif layout is None and corner_policy == 'blank':
            # 这个形状摆不出左下角空白，退回原来的“浪费优先”
            layout = build_page(P, complete_items, W, partial, 'waste')

        if layout is not None:
            if best is None or layout['score'] > best['score']:
                best = layout

    return best


def solve(W, lengths, edge='waste'):
    """返回版面列表（每个元素是 dict: score / records）。

    edge='waste'  并列最优时让左下角空位的浪费最大（题面规则，默认）
    edge='blank'  并列最优时优先让左下角空位留白，且空白越大越好；
                  摆不出空白角时自动退回 'waste' 的规则
    """
    n = len(lengths)
    memo = {}

    def better(a, b):
        if b is None:
            return True

        if a[0] != b[0]:
            return a[0] < b[0]

        return a[1] > b[1]

    def dfs(i, rem, first=False):
        key = (i, rem, first)

        if key in memo:
            return memo[key]

        if i == n:
            return (0, (), ())

        best = None

        policy = 'blank' if first else 'waste'

        need_current = ceil_div(rem, W)

        for p in AREAS:
            if p >= need_current:
                continue

            partial = (i + 1, rem, p)
            layout = page_best([], W, partial,
                               corner_policy=policy)

            if layout is None:
                continue

            future = dfs(i, rem - p * W)

            candidate = (
                1 + future[0],
                (layout['score'],) + future[1],
                (layout,) + future[2]
            )

            if better(candidate, best):
                best = candidate

        max_k = min(30, n - i) if rem <= 30 * W else 0
        complete_items = []

        for k in range(1, max_k + 1):
            article_idx = i + k - 1

            article_len = (
                rem if article_idx == i
                else lengths[article_idx]
            )

            complete_items.append((
                article_idx + 1, article_len
            ))

            layout = page_best(
                complete_items,
                W,
                None,
                allow_empty=(i + k == n),
                corner_policy=policy,
            )

            if layout is not None:
                if i + k == n:
                    candidate = (
                        1,
                        (layout['score'],),
                        (layout,)
                    )
                else:
                    future = dfs(i + k, lengths[i + k])

                    candidate = (
                        1 + future[0],
                        (layout['score'],) + future[1],
                        (layout,) + future[2]
                    )

                if better(candidate, best):
                    best = candidate

            if i + k < n and k < 30:
                j = i + k
                spill_len = lengths[j]
                need = ceil_div(spill_len, W)

                for p in AREAS:
                    if p >= need:
                        continue

                    partial = (j + 1, spill_len, p)

                    layout = page_best(
                        complete_items, W, partial,
                        corner_policy=policy,
                    )

                    if layout is None:
                        continue

                    future = dfs(j, spill_len - p * W)

                    candidate = (
                        1 + future[0],
                        (layout['score'],) + future[1],
                        (layout,) + future[2]
                    )

                    if better(candidate, best):
                        best = candidate

        memo[key] = best
        return best

    if n == 0:
        return []

    sys.setrecursionlimit(1_000_000)

    result = dfs(0, lengths[0], edge == 'blank')
    return result[2]


def main():
    edge = 'blank' if '--blank-corner' in sys.argv[1:] else 'waste'

    data = list(map(int, sys.stdin.buffer.read().split()))

    if not data:
        return

    W, n = data[:2]
    lengths = data[2:2 + n]

    pages = solve(W, lengths, edge=edge)

    out = [str(len(pages))]

    for page_index, page in enumerate(pages):
        records = page['records']

        out.append('  ' + str(len(records)))

        for aid, (r1, c1, r2, c2), x, transfer in records:
            line = (
                f'    {aid} > ({r1},{c1}) '
                f'({r2},{c2}) {x}'
            )

            if transfer:
                line += f', 转第{page_index + 2}页'

            out.append(line)

    sys.stdout.write('\n'.join(out))


if __name__ == '__main__':
    main()

def solve_articles(*args, **kwargs):
    from .article_layout import solve_articles as implementation
    return implementation(*args, **kwargs)


def solve_articles_exact(*args, **kwargs):
    """Image-aware exact optimizer; legacy pure-text solve() is unchanged."""
    from .exact_layout import solve_articles_exact as implementation
    return implementation(*args, **kwargs)
