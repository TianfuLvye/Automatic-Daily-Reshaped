
"""Image-aware layout. All grid sizes are (width, height).
图文感知版面布局核心模块。注：本模块中所有网格尺寸均表示为 (宽度列数, 高度行数)。
"""
from dataclasses import dataclass
from functools import lru_cache
from bisect import bisect_right
from math import ceil, isfinite
from PIL import Image, ImageDraw, ImageFont, ImageOps
from markdown_it import MarkdownIt

PX = 496
PAD = 12
R, C = 6, 5
FULL = (1 << (R * C)) - 1
DEFAULT_MIN_IMAGE_CELLS = 3
DEFAULT_MAX_IMAGE_CROP_LOSS = 0.20


def image_pixel_size(w, h):
    """The actual padded image box, also used by the renderer."""
    return w * PX - 2 * PAD, h * PX - 2 * PAD


def crop_loss(image, w, h):
    """Fraction lost by a centered aspect-preserving crop, or left blank
    by contain(), ignoring rounding to whole pixels."""
    tw, th = image_pixel_size(w, h)
    if min(image.width, image.height, tw, th) <= 0:
        raise ValueError("Image and target dimensions must be positive.")
    a, b = image.width * th, image.height * tw
    return (max(a, b) - min(a, b)) / max(a, b)


def validate_image_constraints(min_cells, max_crop_loss):
    if type(min_cells) is not int or not 1 <= min_cells <= R * C:
        raise ValueError(f"min_image_cells must be an integer in [1, {R*C}].")
    if not isfinite(max_crop_loss) or not 0 <= max_crop_loss < 1:
        raise ValueError("max_image_crop_loss must be in [0, 1).")


def allowed_image_sizes(image, min_cells=DEFAULT_MIN_IMAGE_CELLS,
                        max_crop_loss=DEFAULT_MAX_IMAGE_CROP_LOSS):
    """All legal (width, height) shapes on the page, without an extra side cap."""
    validate_image_constraints(min_cells, max_crop_loss)
    return tuple((w, h) for w in range(1, C+1) for h in range(1, R+1)
                 if w*h >= min_cells and crop_loss(image, w, h) <= max_crop_loss)


@dataclass(frozen=True)
class ArticleState:
    text_offset: int = 0
    image_offset: int = 0
    title_pending: bool = True

@dataclass(frozen=True)
class RegionLayout:
    width: int
    height: int
    start: ArticleState
    end: ArticleState
    title_height: int
    images: tuple  # (image index, column, row, width, height)
    text: tuple    # (line index, x, y)

def mask_at(x, y, w, h, stride):
    return sum(((1 << w) - 1) << (r * stride + x)
               for r in range(y, y+h))

def wrap(text, font, width):
    """Measure actual glyph advances; preserve every non-newline character."""
    lines = []
    for paragraph in text.split('\n'):
        line = ''
        for ch in paragraph:
            if line and font.getlength(line + ch) > width:
                lines.append(line)
                line = ''
            line += ch
        lines.append(line)
    return lines

def markdown_text(source):
    """Readable Markdown subset; inline markup is flattened, not rendered as HTML."""
    result = []
    for token in MarkdownIt().parse(source):
        if token.type == 'inline':
            result.append(''.join(
                t.content if t.type in ('text', 'code_inline', 'image', 'html_inline')
                else '\n' if t.type in ('softbreak', 'hardbreak') else ''
                for t in (token.children or [])
            ))
        elif token.type in ('fence', 'code_block', 'html_block'):
            result.append(token.content.rstrip('\n'))
        elif token.type == 'hr':
            result.append('——')
    return '\n'.join(result)

class PreparedArticle:
    def __init__(self, article, body_font, title_font, words_per_cell=100):
        self.article = article
        self.photos = tuple(ImageOps.exif_transpose(im) for im in (article.image or []))
        types = getattr(article, "image_types", None)
        self.image_types = tuple(types) if types is not None else ("photo",) * len(self.photos)
        # Recheck here because callers can mutate the Pydantic model after creation.
        if len(self.image_types) != len(self.photos):
            raise ValueError("image_types must contain exactly one type per image.")
        if any(t not in ("photo", "chart") for t in self.image_types):
            raise ValueError("image_types entries must be 'photo' or 'chart'.")
        self.body_font = body_font
        self.title_font = title_font
        self.line_height = max(sum(body_font.getmetrics()) + 3,
                               int(body_font.size * 1.25))
        self.title_line_height = sum(title_font.getmetrics()) + 6
        plain = markdown_text(article.content)
        self.lines = tuple(wrap(plain, body_font, PX-2*PAD)) if plain else ()
        self.titles = {
            w: tuple(wrap(article.title, title_font, w*PX-2*PAD))
            if article.title else () for w in range(1, C+1)
        }
        self.target_area = 4

    def done(self, state):
        return (state.text_offset == len(self.lines)
                and state.image_offset == len(self.photos)
                and not state.title_pending)

    @lru_cache(maxsize=4096)
    def image_sizes(self, min_cells=DEFAULT_MIN_IMAGE_CELLS,
                    max_crop_loss=DEFAULT_MAX_IMAGE_CROP_LOSS):
        """One candidate tuple per EXIF-normalized image; fail before search
        if a hard constraint cannot be met, never silently relax it."""
        validate_image_constraints(min_cells, max_crop_loss)
        result = []
        for i, im in enumerate(self.photos):
            sizes = allowed_image_sizes(im, min_cells, max_crop_loss)
            if not sizes:
                raise ValueError(
                    f"Article {self.article.title!r}, image {i+1} "
                    f"({im.width}x{im.height}, {self.image_types[i]}): "
                    f"no legal grid shape on a {C}x{R} page with "
                    f"min_image_cells={min_cells}, "
                    f"max_image_crop_loss={max_crop_loss}. "
                    "Adjust the constraints or preprocess the source image."
                )
            result.append(sizes)
        return tuple(result)

    @lru_cache(maxsize=2048)
    def region(self, state, w, h, min_cells=DEFAULT_MIN_IMAGE_CELLS,
               max_crop_loss=DEFAULT_MAX_IMAGE_CROP_LOSS):
        """Return a bounded set of alternatives, including different image counts."""
        allowed_by_photo = self.image_sizes(min_cells, max_crop_loss)
        titles = self.titles[w] if state.title_pending else ()
        th = len(titles)*self.title_line_height + (PAD if titles else 0)
        if th + 2*PAD > h*PX:
            return ()
        # Reserve whole rows for pictures only; text can use partial rows.
        reserved = ceil((th+PAD)/PX) if th else 0
        initial = mask_at(0, 0, w, min(reserved,h), w)
        variants = [(initial, (), 0.0)]
        all_variants = list(variants)
        for idx in range(state.image_offset, len(self.photos)):
            im = self.photos[idx]
            nxt = []
            for occupied, placements, cost in variants:
                for iw, ih in allowed_by_photo[idx]:
                    if iw > w or ih > h-reserved:
                        continue
                    loss = crop_loss(im, iw, ih)
                    score = loss + .20*abs(iw*ih-4)/4
                    for y in range(reserved,h-ih+1):
                        for x in range(w-iw,-1,-1):
                            m = mask_at(x,y,iw,ih,w)
                            if m & occupied:
                                continue
                            nxt.append((occupied|m, placements+((idx,x,y,iw,ih),),
                                        cost+score+.001*(y*w+w-1-x)))
            if not nxt:
                break
            # Beam search: retain distinct occupancy patterns.
            variants = []
            seen = set()
            for v in sorted(nxt,key=lambda v:v[2]):
                if v[0] not in seen:
                    variants.append(v)
                    seen.add(v[0])
                if len(variants)>=12:
                    break
            all_variants.extend(variants)
        best = {}
        for _, pictures, cost in all_variants:
            image_mask = 0
            for _,x,y,iw,ih in pictures:
                image_mask |= mask_at(x,y,iw,ih,w)
            offset = state.text_offset
            text = []
            for col in range(w):
                row = 0
                while row<h:
                    if image_mask & (1<<(row*w+col)):
                        row += 1
                        continue
                    start = row
                    while row<h and not image_mask & (1<<(row*w+col)):
                        row += 1
                    y = max(start*PX+PAD, th+PAD)
                    while y+self.line_height <= row*PX-PAD and offset<len(self.lines):
                        text.append((offset,col*PX+PAD,y))
                        offset += 1
                        y += self.line_height
            end = ArticleState(offset,state.image_offset+len(pictures),False)
            if end == state:
                continue
            plan = RegionLayout(w,h,state,end,th,pictures,tuple(text))
            if end not in best or cost<best[end][0]:
                best[end]=(cost,plan)
        return tuple(p for _,p in best.values())

    def _end_mark_box(self, plan, draw):
        """Return the pixel box for the final black square (■).

        Prefer an inline end mark, then the next free text slot. A fully
        packed region (including an image-only continuation) uses a small
        mark in its existing bottom-right padding instead of adding a page.
        """
        if not self.done(plan.end):
            return None

        side = max(4, round(self.body_font.size * .5))
        side = min(side, self.line_height, PX-2*PAD)
        gap = max(2, round(self.body_font.size * .15))
        dy = max(0, (min(self.line_height, self.body_font.size)-side)//2)

        def square(x, y, size=side):
            return (x, y, x+size-1, y+size-1)

        after = (-1, -1)
        if plan.text:
            i,x,y = plan.text[-1]
            line = self.lines[i]
            # Use both the advance and ink bounds, including glyph overhangs.
            right = max(x+ceil(self.body_font.getlength(line)),
                        draw.textbbox((x,y),line,font=self.body_font,anchor='lt')[2])
            mark_x = right + (gap if line else 0)
            if mark_x+side <= (x//PX+1)*PX-PAD:
                return square(mark_x,y+dy)
            after = (x//PX,y)
        elif plan.images:
            # Image-only final fragment: seek a text slot after the images
            # in the same column-major reading order as the body.
            after = max((x+w-1,(y+h)*PX-PAD)
                        for _,x,y,w,h in plan.images)

        # Search the existing free text slots; the same geometry is used
        # by the layout engine. No content is moved and no space is reserved.
        mask = 0
        for _,x,y,w,h in plan.images:
            mask |= mask_at(x,y,w,h,plan.width)
        for col in range(plan.width):
            row = 0
            while row < plan.height:
                if mask & (1 << (row*plan.width+col)):
                    row += 1
                    continue
                start = row
                while row < plan.height and not mask & (1 << (row*plan.width+col)):
                    row += 1
                y = max(start*PX+PAD,plan.title_height+PAD)
                while y+self.line_height <= row*PX-PAD:
                    if (col,y) > after:
                        return square(col*PX+PAD,y+dy)
                    y += self.line_height

        # Guaranteed white padding. Leave two pixels clear of the region
        # edge so the page-level separator cannot overwrite the square.
        size = PAD-3
        return square(plan.width*PX-PAD+1,
                      plan.height*PX-PAD+1,size)

    def render(self, plan):
        canvas = Image.new('RGB',(plan.width*PX,plan.height*PX),'white')
        draw = ImageDraw.Draw(canvas)
        if plan.start.title_pending:
            for j,line in enumerate(self.titles[plan.width]):
                draw.text((PAD,PAD+j*self.title_line_height),line,font=self.title_font,
                          fill='black',anchor='lt')
        for idx,x,y,w,h in plan.images:
            im = self.photos[idx].convert('RGB')
            size = image_pixel_size(w, h)
            # Both solvers enforce the same padded-box ratio constraint.
            # The image type determines rendering, not feasibility.
            if self.image_types[idx] == "photo":
                im = ImageOps.fit(im, size, method=Image.Resampling.LANCZOS)
            else:
                im = ImageOps.contain(im, size, method=Image.Resampling.LANCZOS)
            canvas.paste(im,(x*PX+PAD+(size[0]-im.width)//2,
                             y*PX+PAD+(size[1]-im.height)//2))
        for i,x,y in plan.text:
            draw.text((x,y),self.lines[i],font=self.body_font,fill='black',anchor='lt')
        # Draw a true square instead of relying on the font containing U+25A0.
        # done() includes both text and images, so continuation regions never
        # receive an end mark prematurely.
        end_mark = self._end_mark_box(plan,draw)
        if end_mark is not None:
            draw.rectangle(end_mark,fill="black")
        return canvas

def solve_articles(articles, *, beam_width=64,
                   min_image_cells=DEFAULT_MIN_IMAGE_CELLS,
                   max_image_crop_loss=DEFAULT_MAX_IMAGE_CROP_LOSS):
    """Page-by-page beam search. One rectangle per article per page.
    Returns pages with legacy records and actual plans by article ID.
    Not a proof of global optimality.
    """
    if beam_width<1:
        raise ValueError('beam_width must be positive')
    validate_image_constraints(min_image_cells, max_image_crop_loss)
    for article in articles:
        article.image_sizes(min_image_cells, max_image_crop_loss)
    n = len(articles)
    if not n:
        return []
    initial = ArticleState()
    # Frontier holds (article index, state, page history, accumulated allocated cells).
    frontier = [(0,initial,(),0)]
    sizes = sorted(((w,h) for w in range(1,C+1) for h in range(1,R+1)),
                   key=lambda s:s[0]*s[1])
    placements = {(w,h):tuple((mask_at(x,y,w,h,C),(y+1,x+1,y+h,x+w))
                             for y in range(R-h+1) for x in range(C-w+1))
                  for w,h in sizes}
    def progress(i,s):
        if i==n:
            return float(n)
        a=articles[i]
        return i+(s.text_offset+s.image_offset*4+(not s.title_pending))/max(
            1,len(a.lines)+len(a.photos)*4+1)
    def finish_page(entries,occupied):
        records = [(aid,box,len(plan.text),not articles[aid-1].done(plan.end))
                   for aid,box,plan in entries]
        for pos in range(30):
            if not occupied & (1<<pos):
                y,x=divmod(pos,C)
                records.append((0,(y+1,x+1,y+1,x+1),0,False))
        return {'records':records,'plans':tuple(entries)}
    while frontier:
        next_states={}
        completed=[]
        for i,state,history,total in frontier:
            # Within-page beam. A continuation must end this page.
            active=[(i,state,0,())]
            while active:
                expanded=[]
                for j,s,occupied,entries in active:
                    if entries:
                        page=finish_page(entries,occupied)
                        new=(j,s,history+(page,),total+occupied.bit_count())
                        if j==n:
                            completed.append(new)
                        else:
                            key=(j,s)
                            old=next_states.get(key)
                            if old is None or new[3]<old[3]:
                                next_states[key]=new
                    if j==n:
                        continue
                    a=articles[j]
                    for w,h in sizes:
                        if w*h>30-occupied.bit_count():
                            break
                        plans=a.region(s,w,h,min_image_cells,max_image_crop_loss)
                        if not plans:
                            continue
                        # Keep several positions to avoid committing to a bad shape.
                        slots=[(m,b) for m,b in placements[w,h] if not m&occupied]
                        slots.sort(key=lambda mb: bool(mb[0] & (1<<25)))
                        for m,box in slots[:4]:
                            for plan in plans:
                                e=entries+((j+1,box,plan),)
                                occ=occupied|m
                                if a.done(plan.end):
                                    expanded.append((j+1,initial,occ,e))
                                else:
                                    page=finish_page(e,occ)
                                    new=(j,plan.end,history+(page,),total+occ.bit_count())
                                    key=(j,plan.end)
                                    old=next_states.get(key)
                                    if old is None or new[3]<old[3]:
                                        next_states[key]=new
                unique={}
                for item in expanded:
                    key=item[:3]
                    unique.setdefault(key,item)
                active=sorted(unique.values(),
                              key=lambda v:(-progress(v[0],v[1]),v[2].bit_count(),
                                            bool(v[2]&(1<<25))))[:beam_width]
        if completed:
            return list(min(completed,key=lambda v:(
                v[3], not any(aid==0 and r1<=6<=r2 and c1<=1<=c2
                              for aid,(r1,c1,r2,c2),_,_ in v[2][0]['records'])
            ))[2])
        frontier=sorted(next_states.values(),
                        key=lambda v:(-progress(v[0],v[1]),v[3]))[:beam_width]
    raise ValueError('No layout found; check title size, fonts, or increase beam_width.')
