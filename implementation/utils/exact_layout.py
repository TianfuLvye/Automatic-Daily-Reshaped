
"""Exact global page/area optimization for the previous article_layout renderer.
面向 article_layout 渲染器的全局精确页数/面积优化求解器。

Objective, in order:
    min pages; min allocated grid cells; min first-page corner penalty.
All local/global feasibility searches are exact. The optional final image-quality
refinement may be budget-limited; it cannot alter the optimized objective.
优化目标（按严格优先级排序）：
    1. 总页数最少；2. 分配的总网格数最少；3. 首页左下角留白惩罚最小。
所有局部与全局可行性搜索均为精确求解（Exact）。可选的最终图片质量微调受计算预算限制，
且仅在同等级最优解之间择优，绝不会破坏上述已优化的核心目标。
"""
from bisect import bisect_left
from dataclasses import dataclass
from functools import lru_cache
from heapq import heappop, heappush
from itertools import count
from math import ceil
from time import perf_counter

from .article_layout import (
    ArticleState, RegionLayout, PX, PAD, R, C, mask_at, crop_loss,
    validate_image_constraints, DEFAULT_MIN_IMAGE_CELLS,
    DEFAULT_MAX_IMAGE_CROP_LOSS,
)

CELLS = R*C
CORNER = 1 << ((R-1)*C)
START = ArticleState()
SHAPES = tuple(sorted(((w,h) for w in range(1,C+1) for h in range(1,R+1)),
                      key=lambda s:(s[0]*s[1],s)))

def area(s):
    return s[0]*s[1]

def shape_key(s):
    return (-area(s),-s[0],-s[1])

# Global page rectangles: preserve the old one-based coordinates.
PLACEMENTS = {
    (w,h):tuple((mask_at(x,y,w,h,C),(y+1,x+1,y+h,x+w))
                for y in range(R-h+1) for x in range(C-w+1))
    for w,h in SHAPES
}
BOX_MASK = {b:m for placements in PLACEMENTS.values() for m,b in placements}
CORNER_BOXES = tuple(sorted(
    ((mask_at(0,R-h,w,h,C),(R-h+1,1,R,w),w*h) for w,h in SHAPES),
    key=lambda item:-item[2]))

@lru_cache(maxsize=200_000)
def pack_shapes(shapes, occupied=0):
    """Exact shape-aware version of old layout.pack(). No position truncation."""
    if not shapes:
        return ()
    if sum(map(area,shapes)) > CELLS-occupied.bit_count():
        return None
    for mask,box in PLACEMENTS[shapes[0]]:
        if not occupied & mask:
            tail=pack_shapes(shapes[1:],occupied|mask)
            if tail is not None:
                return (box,)+tail
    return None

@lru_cache(maxsize=50_000)
def page_pack(shapes, corner_policy):
    """Pack exactly; optionally maximize a first-page blank corner rectangle."""
    used=sum(map(area,shapes))
    if corner_policy=="largest":
        for mask,box,a in CORNER_BOXES:
            if a<=CELLS-used:
                packed=pack_shapes(shapes,mask)
                if packed is not None:
                    return packed, CELLS-a, box
    elif corner_policy=="blank" and used<CELLS:
        packed=pack_shapes(shapes,CORNER)
        if packed is not None:
            return packed,0,(R,1,R,1)
    packed=pack_shapes(shapes,0)
    if packed is None:
        return None
    # In either preference mode, all solutions avoiding the corner
    # were tried first. "none" has no penalty.
    penalty = CELLS if corner_policy=="largest" else int(corner_policy=="blank")
    return packed,penalty,None

def local_mask(x,y,w,h,stride):
    # Column-major local masks, unlike global row-major masks.
    return sum(((1<<h)-1) << (c*stride+y) for c in range(x,x+w))

class Geometry:
    def __init__(self,w,h,title_height,line_height):
        self.w,self.h=w,h
        self.th,self.lh=title_height,line_height
        self.reserved=min(h,ceil((title_height+PAD)/PX)) if title_height else 0
        self.low=(1<<h)-1
        self.column_capacity=tuple(len(self.column_positions(m)) for m in range(1<<h))

    def column_positions(self,mask):
        ys=[]
        row=0
        while row<self.h:
            if mask & (1<<row):
                row+=1
                continue
            start=row
            while row<self.h and not mask&(1<<row):
                row+=1
            y=max(start*PX+PAD,self.th+PAD)
            while y+self.lh<=row*PX-PAD:
                ys.append(y)
                y+=self.lh
        return tuple(ys)

    def capacity(self,mask):
        return sum(self.column_capacity[(mask>>(c*self.h))&self.low]
                   for c in range(self.w))

    def slots(self,mask):
        return tuple((c*PX+PAD,y) for c in range(self.w)
                     for y in self.column_positions((mask>>(c*self.h))&self.low))

    @lru_cache(maxsize=8192)
    def placements(self,shapes):
        return tuple((local_mask(x,y,w,h,self.h),(x,y,w,h))
                     for w,h in shapes
                     for y in range(self.reserved,self.h-h+1)
                     for x in range(self.w-w,-1,-1))

@lru_cache(maxsize=4096)
def geometry(w,h,th,lh):
    return Geometry(w,h,th,lh)

@dataclass(frozen=True)
class Template:
    capacity: int
    boxes: tuple

def minimal_sizes(allowed):
    """A contained, still-legal shape is sufficient for text-capacity feasibility."""
    return tuple(s for s in allowed if not any(
        t != s and t[0] <= s[0] and t[1] <= s[1] for t in allowed))


def profile_shapes(w, h, reserved, minimal_by_photo):
    """Canonical feasible prefix; identical sequences share the global cache."""
    result = []
    remaining = w * (h - reserved)
    for allowed in minimal_by_photo:
        fits = tuple(s for s in allowed if s[0] <= w and s[1] <= h-reserved)
        if not fits:
            break
        remaining -= min(map(area, fits))
        if remaining < 0:
            break
        result.append(fits)
    return tuple(result)


@lru_cache(maxsize=4096)
def profiles(w,h,th,lh,allowed_by_photo):
    """Maximum text capacity for each exact ordered picture-prefix length.

    Cache keys include each next image's legal minimal shapes (not its identity
    or raw aspect ratio). The full legal sets are used by final refinement.
    Only strict containment dominance is used; no beam or position cutoff.
    """
    if th+2*PAD>h*PX:
        return ()
    g=geometry(w,h,th,lh)
    limit=len(allowed_by_photo)
    if limit and all(s == ((1,1),) for s in allowed_by_photo):
        # Exact knapsack over the <=6-bit patterns of each column.
        # This avoids enumerating C(30,k) equivalent sets of unit pictures.
        choices={}
        for m in range(1<<h):
            if m&((1<<g.reserved)-1):
                continue
            k=m.bit_count()
            candidate=(g.column_capacity[m],m)
            if k not in choices or candidate[0]>choices[k][0]:
                choices[k]=candidate
        dp={0:(0,0)}
        for c in range(w):
            nxt={}
            for k,(cap,mask) in dp.items():
                for q,(value,cm) in choices.items():
                    if k+q>limit:
                        continue
                    cand=(cap+value,mask|(cm<<(c*h)))
                    if k+q not in nxt or cand[0]>nxt[k+q][0]:
                        nxt[k+q]=cand
            dp=nxt
        return tuple(Template(dp[k][0],tuple(
            (x,y,1,1) for y in range(h) for x in range(w-1,-1,-1)
            if dp[k][1]&(1<<(x*h+y))))
            for k in range(max(dp)+1))
    # Exact mask DP: image order is fixed, and for a given prefix the
    # occupied mask fully determines future placements and text capacity.
    layer={0:()}
    result=[Template(g.capacity(0),())]
    for allowed in allowed_by_photo:
        placements=g.placements(allowed)
        nxt={}
        for mask,boxes in layer.items():
            for m,b in placements:
                if not mask&m:
                    union=mask|m
                    if union not in nxt:
                        nxt[union]=boxes+(b,)
        if not nxt:
            break
        best=max(nxt,key=g.capacity)
        result.append(Template(g.capacity(best),nxt[best]))
        layer=nxt
    return tuple(result)

@dataclass(frozen=True)
class Option:
    w: int
    h: int
    end: ArticleState
    boxes: tuple

    @property
    def shape(self):
        return self.w,self.h

    @property
    def cells(self):
        return self.w*self.h

class Local:
    """Exact article profiles and relaxed minimum-cell bound."""
    def __init__(self,article,min_cells=DEFAULT_MIN_IMAGE_CELLS,
                 max_image_crop_loss=DEFAULT_MAX_IMAGE_CROP_LOSS):
        self.a=article
        self.min_cells=min_cells
        self.max_image_crop_loss=max_image_crop_loss
        self.lines=len(article.lines)
        self.photos=len(article.photos)
        self.image_sizes=article.image_sizes(min_cells,max_image_crop_loss)
        self.minimal_by_photo=tuple(minimal_sizes(s) for s in self.image_sizes)
        self.catalog={}
        for title in (False,True):
            for w,h in SHAPES:
                th=self.title_height(title,w)
                g=geometry(w,h,th,article.line_height)
                for offset in range(self.photos+1):
                    shapes=profile_shapes(w,h,g.reserved,self.minimal_by_photo[offset:])
                    self.catalog[title,offset,w,h]=profiles(
                        w,h,th,article.line_height,shapes)
        if not any(self.catalog[True,0,w,h] for w,h in SHAPES):
            raise ValueError(f"Article {article.article.title!r}: title cannot fit in any region.")
        if self.lines and not any(
            self.catalog[False,0,w,h][0].capacity>0 for w,h in SHAPES):
            raise ValueError(f"Article {article.article.title!r}: body line cannot fit in any region.")
        self._build_lower_bound()

    def title_height(self,pending,w):
        titles=self.a.titles[w] if pending else ()
        return len(titles)*self.a.title_line_height+(PAD if titles else 0)

    def _relaxed_items(self,offset,title):
        best={}
        for w,h in SHAPES:
            for k,t in enumerate(self.catalog[title,offset,w,h]):
                key=(k,w*h)
                best[key]=max(best.get(key,-1),t.capacity)
        # In the relaxed problem, a cheaper rectangle with >= capacity for
        # the same *ordered* photo prefix dominates a more expensive item.
        result=[]
        high={}
        for (k,cells),capacity in sorted(best.items()):
            if capacity>high.get(k,-1):
                if title or k or capacity:
                    result.append((k,cells,capacity))
                high[k]=capacity
        return tuple(result)

    def _build_lower_bound(self):
        """Exact cell cost in a relaxed problem ignoring page packing.

        cap[i][b] is the maximum number of text lines that can accompany
        all photos i..p-1 within b cells of independent title-free rectangles.
        title_cap[i][b] additionally requires the first rectangle to carry
        the title. We consume ordered prefixes, so heterogeneous photos
        cannot accidentally inherit a bound for some other suffix.
        """
        p=self.photos
        items=[self._relaxed_items(i,False) for i in range(p+1)]
        title_items=[self._relaxed_items(i,True) for i in range(p+1)]
        self.cap=[[0] if i==p else [-1] for i in range(p+1)]
        self.title_cap=[[-1] for _ in range(p+1)]
        b=0
        # Every photo has at least one full-page legal shape; the title and
        # text were validated separately. Independent rectangles can thus
        # always meet these bounds in finitely many cells.
        while min(t[-1] for t in self.cap+self.title_cap)<self.lines:
            b+=1
            for i in range(p+1):
                value=self.cap[i][-1]
                for k,cells,capacity in items[i]:
                    if cells<=b:
                        prev=self.cap[i+k][b-cells]
                        if prev>=0:
                            value=max(value,prev+capacity)
                self.cap[i].append(value)
                value=self.title_cap[i][-1]
                for k,cells,capacity in title_items[i]:
                    if cells<=b:
                        prev=self.cap[i+k][b-cells]
                        if prev>=0:
                            value=max(value,prev+capacity)
                self.title_cap[i].append(value)

    def lower_bound(self,state):
        remain=self.lines-state.text_offset
        table=self.title_cap if state.title_pending else self.cap
        return bisect_left(table[state.image_offset],remain)

    def for_shape(self,state,w,h):
        result=[]
        for k,t in enumerate(self.catalog[state.title_pending,state.image_offset,w,h]):
            if state.image_offset+k>self.photos:
                break
            end=ArticleState(min(self.lines,state.text_offset+t.capacity),
                             state.image_offset+k,False)
            if end!=state:
                result.append(Option(w,h,end,t.boxes))
        return tuple(result)

    @lru_cache(maxsize=16384)
    def options(self,state):
        opts=[o for w,h in SHAPES for o in self.for_shape(state,w,h)]
        kept=[]
        for o in opts:
            # Same picture count, contained shape, >= text progress:
            # exact dominance, not a beam cutoff.
            if any(p.end.image_offset==o.end.image_offset
                   and p.end.text_offset>=o.end.text_offset
                   and p.w<=o.w and p.h<=o.h for p in kept):
                continue
            kept.append(o)
        return tuple(kept)

    def _refine(self,g,start,boxes,required,budget,stats):
        """Minimize the previous image score at a fixed content allocation.

        Only this optional cosmetic optimization may be stopped by a budget.
        Seed is the exact capacity witness, so stopping cannot lose content.
        """
        k=len(boxes)
        if not k or budget==0:
            return boxes
        def score(j,b):
            x,y,w,h=b
            im=self.a.photos[start.image_offset+j]
            loss=crop_loss(im,w,h)
            return loss+.20*abs(w*h-4)/4+.001*(y*g.w+g.w-1-x)
        candidates=[tuple(sorted(
            ((score(j,b),m,b) for m,b in
             g.placements(self.image_sizes[start.image_offset+j])),
            key=lambda x:x[0])) for j in range(k)]
        best=sum(score(j,b) for j,b in enumerate(boxes))
        best_boxes=boxes
        suffix=[0.]*(k+1)
        for j in range(k-1,-1,-1):
            suffix[j]=suffix[j+1]+candidates[j][0][0]
        visited={}
        nodes=0
        limited=False
        def dfs(j,mask,cost,chosen):
            nonlocal nodes,limited,best,best_boxes
            if budget is not None and nodes>=budget:
                limited=True
                return
            nodes+=1
            if cost+suffix[j]>=best-1e-12:
                return
            if j==k:
                best,best_boxes=cost,chosen
                return
            key=(j,mask)
            if visited.get(key,float("inf"))<=cost:
                return
            visited[key]=cost
            for price,m,b in candidates[j]:
                if cost+price+suffix[j+1]>=best-1e-12:
                    break
                if not mask&m and g.capacity(mask|m)>=required:
                    dfs(j+1,mask|m,cost+price,chosen+(b,))
                    if limited:
                        break
        dfs(0,0,0.,())
        stats["quality_nodes"]+=nodes
        stats["quality_limited_regions"]+=int(limited)
        return best_boxes

    def render_plan(self,start,o,quality_budget,stats):
        th=self.title_height(start.title_pending,o.w)
        g=geometry(o.w,o.h,th,self.a.line_height)
        needed=o.end.text_offset-start.text_offset
        boxes=self._refine(g,start,o.boxes,needed,quality_budget,stats)
        mask=0
        for j,(x,y,w,h) in enumerate(boxes):
            assert (w,h) in self.image_sizes[start.image_offset+j]
            assert 0<=x<=g.w-w and g.reserved<=y<=g.h-h
            m=local_mask(x,y,w,h,g.h)
            assert not mask&m
            mask|=m
        slots=g.slots(mask)
        assert len(slots)>=needed
        text=tuple((start.text_offset+i,x,y) for i,(x,y) in enumerate(slots[:needed]))
        pictures=tuple((start.image_offset+i,*b) for i,b in enumerate(boxes))
        return RegionLayout(o.w,o.h,start,o.end,th,pictures,text)

@dataclass(frozen=True)
class Move:
    target: tuple
    cells: int
    penalty: int
    entries: tuple
    boxes: tuple
    corner: tuple | None

@dataclass
class Node:
    state: tuple
    g: tuple
    parent: object=None
    move: Move | None=None

def page_moves(locals_,source,corner_policy):
    """Enumerate all undominated feasible page transitions.
    Pack by shapes only, not by individual layout position combinations.
    """
    n=len(locals_)
    best={}
    def visit(i,state,entries,used):
        local=locals_[i]
        for o in local.options(state):
            new_used=used+o.cells
            if new_used>CELLS:
                break
            new_entries=entries+((i,state,o),)
            # Stable sorting ensures the returned boxes map back to articles.
            indices=sorted(range(len(new_entries)),key=lambda k:shape_key(new_entries[k][2].shape))
            shapes=tuple(new_entries[k][2].shape for k in indices)
            complete=local.a.done(o.end)
            target=(i+1,START) if complete else (i,o.end)
            old=best.get(target)
            # A candidate with more area may still have useful intra-page
            # geometry for subsequent articles, so only skip recording it.
            pack=page_pack(shapes,corner_policy)
            if pack is None:
                continue
            packed,penalty,corner=pack
            if old is None or (new_used,penalty)<(old.cells,old.penalty):
                ordered=[None]*len(indices)
                for k,b in zip(indices,packed):
                    ordered[k]=b
                best[target]=Move(target,new_used,penalty,new_entries,tuple(ordered),corner)
            if complete and i+1<n and new_used<CELLS:
                visit(i+1,START,new_entries,new_used)
    if source[0]<n:
        visit(*source,(),0)
    return best.values()

def _make_page(move,locals_,quality_budget,stats):
    records=[]
    plans=[]
    occupied=0
    for (i,start,o),box in zip(move.entries,move.boxes):
        local=locals_[i]
        plan=local.render_plan(start,o,quality_budget,stats)
        records.append((i+1,box,len(plan.text),not local.a.done(plan.end)))
        plans.append((i+1,box,plan))
        m=BOX_MASK[box]
        assert not occupied&m
        occupied|=m
    if move.corner is not None:
        m=BOX_MASK[move.corner]
        assert not occupied&m
        occupied|=m
        records.append((0,move.corner,0,False))
    for pos in range(CELLS):
        if not occupied&(1<<pos):
            y,x=divmod(pos,C)
            records.append((0,(y+1,x+1,y+1,x+1),0,False))
    return {"records":records,"plans":tuple(plans)}

def solve_articles_exact(articles, *, min_image_cells=DEFAULT_MIN_IMAGE_CELLS,
                         max_image_crop_loss=DEFAULT_MAX_IMAGE_CROP_LOSS,
                         corner_policy="blank", quality_budget=50_000,
                         stats=None, max_states=None):
    """Exact A* / memoized DP over page-boundary article states.

    min_image_cells: hard minimum picture area (1..30).
    max_image_crop_loss: hard maximum aspect-ratio mismatch, also bounding
        blank area for chart/contain rendering. No extra image-side limit.
    corner_policy: "blank" (old beam binary preference), "largest"
        (maximize first-page empty bottom-left rectangle), or "none".
    quality_budget: per-region cosmetic refinement node limit, None = unlimited,
        0 = skip. Does not affect global pages/cells/corner optimality.
    max_states: optional guard; if exceeded, raise rather than claim optimality.
    """
    validate_image_constraints(min_image_cells,max_image_crop_loss)
    if corner_policy not in ("blank","largest","none"):
        raise ValueError("invalid corner_policy")
    if quality_budget is not None and quality_budget<0:
        raise ValueError("quality_budget must be nonnegative or None")
    if max_states is not None and max_states<1:
        raise ValueError("max_states must be positive or None")
    t0=perf_counter()
    articles=tuple(articles)
    n=len(articles)
    st=stats if stats is not None else {}
    st.update(expanded_states=0,generated_moves=0,relaxed_states=0,
              quality_nodes=0,quality_limited_regions=0,optimal=False)
    if not n:
        st.update(objective=(0,0,0),optimal=True,seconds=perf_counter()-t0)
        return []
    loc=[Local(a,min_image_cells,max_image_crop_loss) for a in articles]
    suffix=[0]*(n+1)
    for i in range(n-1,-1,-1):
        suffix[i]=suffix[i+1]+loc[i].lower_bound(START)
    st["initial_cell_lower_bound"]=suffix[0]
    st["initial_page_lower_bound"]=ceil(suffix[0]/CELLS)
    st["precompute_seconds"]=perf_counter()-t0
    def heuristic(state):
        i,s=state
        return loc[i].lower_bound(s)+suffix[i+1] if i<n else 0
    def key(node):
        lb=heuristic(node.state)
        p,c,k=node.g
        return (p+ceil(lb/CELLS),c+lb,k,-p)
    start=Node((0,START),(0,0,0))
    best_g={start.state:start.g}
    seq=count()
    heap=[(key(start),next(seq),start)]
    while heap:
        _,_,node=heappop(heap)
        if best_g.get(node.state)!=node.g:
            continue
        if node.state[0]==n:
            chain=[]
            goal=node
            while node.parent is not None:
                chain.append(node.move)
                node=node.parent
            pages=[_make_page(m,loc,quality_budget,st) for m in reversed(chain)]
            st.update(objective=goal.g,optimal=True,seconds=perf_counter()-t0,
                      known_states=len(best_g),pack_cache=pack_shapes.cache_info()._asdict())
            return pages
        st["expanded_states"]+=1
        if max_states is not None and st["expanded_states"]>max_states:
            raise RuntimeError("Exact search exceeded max_states; optimum not certified.")
        first=node.g[0]==0
        for move in page_moves(loc,node.state,corner_policy if first else "none"):
            st["generated_moves"]+=1
            g=(node.g[0]+1,node.g[1]+move.cells,node.g[2]+move.penalty)
            if move.target in best_g and best_g[move.target]<=g:
                continue
            child=Node(move.target,g,node,move)
            best_g[move.target]=g
            st["relaxed_states"]+=1
            heappush(heap,(key(child),next(seq),child))
    raise ValueError("No feasible layout with the given constraints.")
