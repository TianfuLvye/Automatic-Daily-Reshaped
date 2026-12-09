
"""
Public API for the image-aware newspaper layout.
图文混排报纸版面布局系统的对外公共 API。
"""
from math import sqrt
from typing import Literal
from functools import lru_cache
from time import perf_counter
from PIL import Image, ImageDraw, ImageFont
from PIL.Image import Image as ImageType
from pydantic import BaseModel, Field
from .utils import Article
from .utils.article_layout import (
    PreparedArticle, PX, R, C, DEFAULT_MIN_IMAGE_CELLS,
    DEFAULT_MAX_IMAGE_CROP_LOSS,
)
from .utils.layout import solve, solve_articles, solve_articles_exact

PX_PER_GRID = PX

# At 300 DPI, 3 px is about 0.25 mm.
ARTICLE_SEPARATOR_COLOR = "#bcbcbc"
ARTICLE_SEPARATOR_WIDTH = 3

class NewspaperGridLayout(BaseModel):
    words_per_cell: int = Field(default=100, alias="W", gt=0)
    font_path: str = "NotoSansCJK-Regular.ttc"
    title_font_path: str | None = None
    body_font_size: int | None = Field(default=None, gt=0)
    title_font_size: int | None = Field(default=None, gt=0)
    beam_width: int = Field(default=32, gt=0)
    search: Literal["beam", "exact"] = "beam"
    min_image_cells: int = Field(default=DEFAULT_MIN_IMAGE_CELLS, ge=1, le=R*C)
    max_image_crop_loss: float = Field(
        default=DEFAULT_MAX_IMAGE_CROP_LOSS, ge=0, lt=1,
        description="Maximum crop loss for photos / blank fraction for charts",
    )
    corner_policy: Literal["blank", "largest", "none"] = "blank"
    quality_budget: int | None = Field(default=50000, ge=0)
    max_states: int | None = Field(default=None, gt=0)

class SingleNewsLayout:
    def __init__(self, data: Article, size, *, prepared=None, plans=(), locations=()):
        self.title = data.title
        self.content = data.content
        self.image = data.image
        self.image_types = data.image_types
        self.size = list(size)  # grid units, as in existing get_article_layout_sizes
        self.prepared = prepared
        self.plans = tuple(plans)
        self.locations = tuple(locations)  # (zero-based page index, 1-based box)

    def produce_html(self):
        raise NotImplementedError("This renderer outputs PIL images.")

    def produce_image(self) -> list[ImageType]:
        if self.prepared is None:
            raise ValueError("Use publish() or create_article_layout() first.")
        return [self.prepared.render(p) for p in self.plans]

def generate_newspaper_layout(newspaperGridLayout, data_lengths):
    """Legacy pure-text capacity solver."""
    return solve(newspaperGridLayout.words_per_cell, data_lengths, edge="blank")

def get_article_layout_sizes(article_id, solution):
    return [(c2-c1+1,r2-r1+1) for page in solution
            for aid,(r1,c1,r2,c2),_,_ in page["records"] if aid==article_id]

def prepare(content, config):
    # Approximate the requested density for Chinese full-width glyphs.
    # Actual capacity is always measured, not inferred from this target.
    size = config.body_font_size or max(8,round((PX-24)/sqrt(config.words_per_cell*1.35)))
    title_size = config.title_font_size or round(size*1.65)
    try:
        body = ImageFont.truetype(config.font_path,size)
        title = ImageFont.truetype(config.title_font_path or config.font_path,title_size)
    except OSError as exc:
        raise ValueError("Set font_path to an installed Chinese font (.ttf/.ttc/.otf).") from exc
    return PreparedArticle(content,body,title,config.words_per_cell)

def create_article_layout(content, output_size, config=None):
    """Layout into explicitly supplied regions; dimensions are in grid units."""
    config = config or NewspaperGridLayout()
    p = prepare(content,config)
    from .utils.article_layout import ArticleState
    if config.search == "exact":
        from .utils.exact_layout import Local
        local = Local(p, config.min_image_cells, config.max_image_crop_loss)
    else:
        p.image_sizes(config.min_image_cells, config.max_image_crop_loss)
    @lru_cache(maxsize=None)
    def search(k,state):
        if k==len(output_size):
            return () if p.done(state) else None
        w,h=output_size[k]
        if not (1<=w<=5 and 1<=h<=6):
            raise ValueError("Region size must be in grid units (width 1–5, height 1–6).")
        if p.done(state):
            return ()
        candidates = (local.for_shape(state,w,h) if config.search == "exact"
                      else p.region(state,w,h,config.min_image_cells,config.max_image_crop_loss))
        for candidate in sorted(candidates,key=lambda x:(x.end.image_offset,x.end.text_offset),reverse=True):
            tail=search(k+1,candidate.end)
            if tail is not None:
                if config.search == "exact":
                    plan=local.render_plan(state,candidate,config.quality_budget,
                        {"quality_nodes":0,"quality_limited_regions":0})
                else:
                    plan=candidate
                return (plan,)+tail
        return None
    plans=search(0,ArticleState())
    if plans is None:
        raise ValueError("The supplied regions cannot fit all content.")
    return SingleNewsLayout(content,[(p.width,p.height) for p in plans],prepared=p,plans=plans)

def publish(datus: list[Article], newspaperGridLayout: NewspaperGridLayout, *, search_stats=None):
    """Return one SingleNewsLayout per input article, preserving input order."""
    prepared=[prepare(a,newspaperGridLayout) for a in datus]
    config = newspaperGridLayout
    if config.search == "exact":
        pages=solve_articles_exact(
            prepared,min_image_cells=config.min_image_cells,
            max_image_crop_loss=config.max_image_crop_loss,
            corner_policy=config.corner_policy,quality_budget=config.quality_budget,
            max_states=config.max_states,stats=search_stats,
        )
    else:
        if config.corner_policy != "blank":
            raise ValueError("Custom corner constraints require search='exact'")
        t=perf_counter()
        pages=solve_articles(prepared,beam_width=config.beam_width,
                             min_image_cells=config.min_image_cells,
                             max_image_crop_loss=config.max_image_crop_loss)
        if search_stats is not None:
            search_stats.update(optimal=False,seconds=perf_counter()-t)
    plans=[[] for _ in datus]
    locations=[[] for _ in datus]
    for page_index,page in enumerate(pages):
        for aid,box,plan in page["plans"]:
            plans[aid-1].append(plan)
            locations[aid-1].append((page_index,box))
    return [SingleNewsLayout(a,[(p.width,p.height) for p in plans[i]],
                             prepared=prepared[i],plans=plans[i],locations=locations[i])
            for i,a in enumerate(datus)]

def _draw_article_separators(page, owners, top):
    """Draw only shared edges belonging to different, nonempty articles."""
    draw = ImageDraw.Draw(page)
    color = ARTICLE_SEPARATOR_COLOR
    width = ARTICLE_SEPARATOR_WIDTH

    # Vertical seams: between two adjacent columns.
    for r in range(R):
        for c in range(1, C):
            left, right = owners[r][c-1], owners[r][c]
            if left and right and left != right:
                x = c * PX
                draw.line((x, top+r*PX, x, top+(r+1)*PX-1),
                          fill=color, width=width)

    # Horizontal seams: between two adjacent rows.
    for r in range(1, R):
        for c in range(C):
            above, below = owners[r-1][c], owners[r][c]
            if above and below and above != below:
                y = top + r * PX
                draw.line((c*PX, y, (c+1)*PX-1, y),
                          fill=color, width=width)


def compose_pages(layouts):
    """Compose article images into A4-ish raster pages at 300 DPI.

    The ownership grid includes continued articles. Draw shared article
    boundaries after pasting all regions, without adding an outer frame or
    drawing lines between cells within a single article.
    """
    count=max((i for a in layouts for i,_ in a.locations),default=-1)+1
    height=round(297/25.4*300)
    width=C*PX
    top=(height-R*PX)//2
    pages=[Image.new("RGB",(width,height),"white") for _ in range(count)]
    owners=[[[0]*C for _ in range(R)] for _ in range(count)]
    for aid,a in enumerate(layouts,1):
        for (i,(r1,c1,r2,c2)),im in zip(a.locations,a.produce_image()):
            pages[i].paste(im,((c1-1)*PX,top+(r1-1)*PX))
            for r in range(r1-1,r2):
                for c in range(c1-1,c2):
                    owners[i][r][c]=aid
    for page,owner in zip(pages,owners):
        _draw_article_separators(page,owner,top)
    return pages
