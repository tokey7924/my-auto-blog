import argparse
import io
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT_DIR = Path(__file__).resolve().parent.parent
POSTS_DIR = ROOT_DIR / "content" / "posts"
OG_DIR = ROOT_DIR / "static" / "og"
LOGO_CANDIDATES = [
    ROOT_DIR / "static" / "icon-192.png",
    ROOT_DIR / "static" / "logo.webp",
    ROOT_DIR / "static" / "logo.png",
]

WIDTH, HEIGHT = 1200, 630
BRAND_NAME = "科技脈動 TechPulse"
SITE_DOMAIN = "techpulsetw.com"

CATEGORY_STYLES = [
    ("每週週報", (109, 40, 217)),    # 紫色
    ("AI 趨勢", (3, 105, 161)),      # 深科技藍
    ("AI 外電", (2, 132, 199)),      # 科技藍
    ("科技產業", (5, 150, 105)),     # 翡翠綠
    ("3C 科技", (194, 65, 12)),      # 橘紅
    ("軟體與資安", (185, 28, 28)),   # 深紅
]
DEFAULT_ACCENT = (3, 105, 161)

LANCZOS = getattr(Image, "Resampling", Image).LANCZOS


def strip_quotes(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        val = val[1:-1]
    return val.replace('\\"', '"').replace("\\'", "'").strip()


def parse_front_matter(md_text: str) -> dict:
    info = {"title": "", "date": "", "tags": [], "cover": ""}
    m = re.match(r"^\s*(---|\+\+\+)\s*\r?\n(.*?)\r?\n\1(?:\r?\n|$)", md_text, re.DOTALL)
    if not m:
        return info

    fm = m.group(2)
    lines = fm.splitlines()

    # 1. title
    tm = re.search(r'^\s*title\s*[:=]\s*(.+)$', fm, re.MULTILINE)
    if tm:
        info["title"] = strip_quotes(tm.group(1))

    # 2. date (YYYY-MM-DD)
    dm = re.search(r'^\s*date\s*[:=]\s*["\']?(\d{4}-\d{2}-\d{2})', fm, re.MULTILINE)
    if dm:
        info["date"] = dm.group(1)

    # 3. tags (支援單行陣列與多行 YAML 列表)
    inline_tags = re.search(r'^\s*tags\s*[:=]\s*\[(.*?)\]', fm, re.MULTILINE)
    if inline_tags:
        raw_items = inline_tags.group(1).split(",")
        info["tags"] = [strip_quotes(x) for x in raw_items if strip_quotes(x)]
    else:
        in_tags = False
        for line in lines:
            if re.match(r"^\s*tags\s*:\s*$", line):
                in_tags = True
                continue
            if in_tags:
                item_m = re.match(r"^\s*-\s+(.+)$", line)
                if item_m:
                    val = strip_quotes(item_m.group(1))
                    if val:
                        info["tags"].append(val)
                elif line.strip() and not line.startswith(" "):
                    in_tags = False

    # 4. cover.image
    in_cover = False
    for line in lines:
        if re.match(r"^\s*(?:cover\s*:|\[cover\])\s*$", line):
            in_cover = True
            continue
        if in_cover:
            img_m = re.match(r"^\s+image\s*[:=]\s*(.+)$", line)
            if not img_m and line.strip().startswith("image"):
                img_m = re.match(r"^\s*image\s*[:=]\s*(.+)$", line)
            if img_m:
                info["cover"] = strip_quotes(img_m.group(1))
                break
            if line.strip() and not line.startswith((" ", "\t")) and not line.strip().startswith("#"):
                in_cover = False

    return info


def pick_category(tags: list) -> tuple[str, tuple[int, int, int]]:
    for cat_name, color in CATEGORY_STYLES:
        if cat_name in tags:
            return cat_name, color
    if tags:
        return tags[0], DEFAULT_ACCENT
    return "科技快訊", DEFAULT_ACCENT


def find_cjk_font_spec() -> tuple[str | None, int]:
    """尋找繁體中文粗體字型（優先支援 Ubuntu fonts-noto-cjk 與 Windows 微軟正黑體）"""
    explicit = [
        ROOT_DIR / "scripts" / "fonts" / "NotoSansTC-Bold.ttf",
        ROOT_DIR / "scripts" / "fonts" / "NotoSansTC-Bold.otf",
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
        Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc"),
        Path("C:/Windows/Fonts/msjhbd.ttc"),
        Path("C:/Windows/Fonts/msjh.ttc"),
        Path("/System/Library/Fonts/PingFang.ttc"),
    ]
    candidates = [p for p in explicit if p.is_file()]

    # 若系統路徑不同，掃描 /usr/share/fonts 尋找 NotoSansCJK Bold
    linux_fonts = Path("/usr/share/fonts")
    if not candidates and linux_fonts.is_dir():
        for root, _, files in os.walk(linux_fonts):
            for fname in files:
                low = fname.lower()
                if ("notosanscjk" in low or "notosanstc" in low) and "bold" in low and low.endswith((".ttc", ".otf", ".ttf")):
                    candidates.append(Path(root) / fname)

    for path in candidates:
        path_str = str(path)
        if path_str.lower().endswith(".ttc"):
            # 掃描 TTC 內建字面，優先挑出繁體中文（TC）
            fallback_idx = 0
            for idx in range(8):
                try:
                    font = ImageFont.truetype(path_str, 40, index=idx)
                    name = " ".join(str(x) for x in font.getname()).upper()
                    if "TC" in name or "TRADITIONAL" in name or "JHENGHEI" in name:
                        return path_str, idx
                    if "HK" in name:
                        fallback_idx = idx
                except Exception:
                    break
            return path_str, fallback_idx
        return path_str, 0

    return None, 0


def load_font(font_spec: tuple[str | None, int], size: int) -> ImageFont.FreeTypeFont:
    path, idx = font_spec
    if path:
        try:
            return ImageFont.truetype(path, size, index=idx)
        except Exception:
            pass
    return ImageFont.load_default()


def optimize_unsplash_url(url: str) -> str:
    if "images.unsplash.com" not in url:
        return url
    parsed = urllib.parse.urlsplit(url)
    qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=False)
    qs["w"] = ["1200"]
    qs["h"] = ["630"]
    qs["fit"] = ["crop"]
    qs["q"] = ["80"]
    qs["fm"] = ["jpg"]
    new_query = urllib.parse.urlencode(qs, doseq=True)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, new_query, ""))


def fetch_background(cover: str) -> Image.Image:
    if cover:
        try:
            if cover.startswith(("http://", "https://")):
                req = urllib.request.Request(
                    optimize_unsplash_url(cover),
                    headers={"User-Agent": "TechPulse-OG-Generator/1.0"},
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    img = Image.open(io.BytesIO(resp.read())).convert("RGB")
            else:
                local_path = ROOT_DIR / "static" / cover.lstrip("/")
                if local_path.is_file():
                    img = Image.open(local_path).convert("RGB")
                else:
                    img = None

            if img is not None:
                # 等比例填滿 1200x630 並置中裁切
                src_w, src_h = img.size
                scale = max(WIDTH / src_w, HEIGHT / src_h)
                new_w, new_h = int(src_w * scale + 0.5), int(src_h * scale + 0.5)
                img = img.resize((new_w, new_h), LANCZOS)
                left = (new_w - WIDTH) // 2
                top = (new_h - HEIGHT) // 2
                img = img.crop((left, top, left + WIDTH, top + HEIGHT))
                return img.filter(ImageFilter.GaussianBlur(radius=1.2))
        except Exception as e:
            print(f"[OG] 背景下載失敗，改用預設科技底圖 ({e})", file=sys.stderr)

    # 預設深藍科技漸層底圖（永不因缺圖中斷流程）
    base = Image.new("RGB", (WIDTH, HEIGHT), (15, 23, 42))
    draw = ImageDraw.Draw(base)
    for y in range(HEIGHT):
        t = y / HEIGHT
        r = int(12 + 12 * t)
        g = int(24 + 42 * t)
        b = int(48 + 68 * t)
        draw.line([(0, y), (WIDTH, y)], fill=(r, g, b))
    return base


def build_scrim() -> Image.Image:
    """深色漸層遮罩，確保白字在任何亮色照片上都有極高對比度"""
    scrim = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(scrim)
    for y in range(HEIGHT):
        ratio = y / HEIGHT
        alpha = int(175 + 58 * ratio)  # 上方約 68% 不透明，底部約 91% 不透明
        draw.line([(0, y), (WIDTH, y)], fill=(9, 15, 28, alpha))
    return scrim


def wrap_cjk_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int, max_lines: int = 3) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []

    # 拆成「英文/數字詞組」或「單一中文字元」，避免英文單字被截斷
    tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9._+-]*\s*|\s+|.", text)
    lines = []
    cur = ""

    for idx, tok in enumerate(tokens):
        candidate = (cur + tok).lstrip()
        if draw.textlength(candidate, font=font) <= max_width:
            cur = candidate
        else:
            if cur:
                lines.append(cur.rstrip())
                cur = tok.lstrip()
            else:
                # 單一超長英文詞硬拆
                for ch in tok:
                    if draw.textlength(cur + ch, font=font) <= max_width:
                        cur += ch
                    else:
                        lines.append(cur)
                        cur = ch
            if len(lines) == max_lines:
                break

    if cur and len(lines) < max_lines:
        lines.append(cur.rstrip())

    # 檢查是否還有殘餘文字，若有則在最後一行結尾加上省略號
    joined = "".join(lines).replace(" ", "")
    raw_compact = text.replace(" ", "")
    if len(lines) == max_lines and len(joined) < len(raw_compact):
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > max_width:
            last = last[:-1]
        lines[-1] = last.rstrip() + "…"

    return lines


def load_rounded_logo(size: int = 52) -> Image.Image | None:
    for path in LOGO_CANDIDATES:
        if path.is_file():
            try:
                logo = Image.open(path).convert("RGBA").resize((size, size), LANCZOS)
                mask = Image.new("L", (size, size), 0)
                ImageDraw.Draw(mask).rounded_rectangle([(0, 0), (size, size)], radius=12, fill=255)
                out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
                out.paste(logo, (0, 0), mask)
                return out
            except Exception:
                continue
    return None


def generate_card(md_path: Path, out_path: Path, font_spec: tuple[str | None, int], logo_img: Image.Image | None) -> bool:
    text = md_path.read_text(encoding="utf-8", errors="ignore")
    meta = parse_front_matter(text)
    title = meta["title"] or md_path.stem
    cat_name, accent = pick_category(meta["tags"])
    date_str = meta["date"]

    canvas = fetch_background(meta["cover"]).convert("RGBA")
    canvas = Image.alpha_composite(canvas, build_scrim())
    draw = ImageDraw.Draw(canvas)

    # 左側品牌分類色條
    draw.rectangle([(0, 0), (14, HEIGHT)], fill=accent + (255,))

    pad_x = 76
    content_w = WIDTH - pad_x * 2

    # 頂部：分類膠囊 + 日期
    font_badge = load_font(font_spec, 26)
    font_date = load_font(font_spec, 24)
    badge_text_w = draw.textlength(cat_name, font=font_badge)
    pill_w = int(badge_text_w + 40)
    pill_h = 48
    pill_y = 66

    draw.rounded_rectangle(
        [(pad_x, pill_y), (pad_x + pill_w, pill_y + pill_h)],
        radius=24,
        fill=accent + (255,),
    )
    draw.text((pad_x + 20, pill_y + 8), cat_name, font=font_badge, fill=(255, 255, 255, 255))

    if date_str:
        date_w = draw.textlength(date_str, font=font_date)
        draw.text((WIDTH - pad_x - date_w, pill_y + 10), date_str, font=font_date, fill=(203, 213, 225, 255))

    # 中央：自動換行文章標題（長標自動微調字級）
    title_size = 56 if len(title) <= 28 else 48
    font_title = load_font(font_spec, title_size)
    lines = wrap_cjk_text(draw, title, font_title, content_w, max_lines=3)
    if len(lines) == 3 and title_size == 56:
        font_title = load_font(font_spec, 50)
        lines = wrap_cjk_text(draw, title, font_title, content_w, max_lines=3)

    line_h = int(font_title.size * 1.38)
    total_h = line_h * len(lines)
    # 垂直置中於頂部膠囊與底部分隔線之間（y: 145 ~ 485）
    start_y = int(145 + (340 - total_h) / 2)

    for i, line in enumerate(lines):
        y = start_y + i * line_h
        # 細緻陰影提升銳利度
        draw.text((pad_x + 2, y + 3), line, font=font_title, fill=(0, 0, 0, 150))
        draw.text((pad_x, y), line, font=font_title, fill=(255, 255, 255, 255))

    # 底部：細分隔線 + Logo + 品牌名 + 網域
    footer_line_y = 508
    draw.line([(pad_x, footer_line_y), (WIDTH - pad_x, footer_line_y)], fill=(255, 255, 255, 55), width=2)

    brand_y = 536
    brand_x = pad_x
    if logo_img is not None:
        canvas.paste(logo_img, (brand_x, brand_y - 4), logo_img)
        brand_x += logo_img.width + 18

    font_brand = load_font(font_spec, 30)
    font_domain = load_font(font_spec, 24)
    draw.text((brand_x, brand_y + 4), BRAND_NAME, font=font_brand, fill=(248, 250, 252, 255))

    domain_w = draw.textlength(SITE_DOMAIN, font=font_domain)
    draw.text((WIDTH - pad_x - domain_w, brand_y + 10), SITE_DOMAIN, font=font_domain, fill=(148, 163, 184, 255))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, format="JPEG", quality=82, optimize=True, progressive=True)
    return True


def main():
    parser = argparse.ArgumentParser(description="自動為科技脈動文章產生 1200x630 社群分享 OG 縮圖")
    parser.add_argument("--force", action="store_true", help="強制重新產生所有既有 OG 圖")
    args = parser.parse_args()

    if not POSTS_DIR.is_dir():
        print(f"[OG] 找不到文章目錄：{POSTS_DIR}")
        return

    font_spec = find_cjk_font_spec()
    if not font_spec[0]:
        print("[OG] 警告：未偵測到中文字型，請確認已安裝 fonts-noto-cjk", file=sys.stderr)
    else:
        print(f"[OG] 使用字型：{font_spec[0]} (index={font_spec[1]})")

    logo_img = load_rounded_logo(52)
    created = 0
    skipped = 0

    for md_path in sorted(POSTS_DIR.glob("*.md")):
        if md_path.name == "_index.md":
            continue
        out_path = OG_DIR / f"{md_path.stem}.jpg"
        if out_path.is_file() and not args.force:
            skipped += 1
            continue
        try:
            generate_card(md_path, out_path, font_spec, logo_img)
            created += 1
            print(f"[OG] 已產生：{out_path.relative_to(ROOT_DIR)}")
        except Exception as e:
            print(f"[OG] 產生失敗 {md_path.name}：{e}", file=sys.stderr)

    print(f"[OG] 完成！新產生 {created} 張，略過既有 {skipped} 張。")


if __name__ == "__main__":
    main()
