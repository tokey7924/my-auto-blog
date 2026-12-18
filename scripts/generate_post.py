import difflib
import html
import json
import os
import random
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
import feedparser
from google import genai

try:
    import trafilatura
    from trafilatura.settings import use_config as trafilatura_use_config
except ImportError:
    trafilatura = None
    trafilatura_use_config = None

# 多來源 RSS 清單
RSS_FEEDS = [
    {"name": "TechNews 科技新報", "url": "https://technews.tw/feed/", "tag": "科技產業"},
    {"name": "INSIDE", "url": "https://www.inside.com.tw/feed/rss", "tag": "AI 趨勢"},
    {"name": "TechOrange 科技報橘", "url": "https://buzzorange.com/techorange/feed/", "tag": "AI 趨勢"},
    {"name": "iThome", "url": "https://www.ithome.com.tw/rss.xml", "tag": "軟體與資安"},
    {"name": "Cool3c 癮科技", "url": "https://feeds.feedburner.com/cool3c-show", "tag": "3C 科技"},
    {"name": "ETtoday 3C新聞", "url": "https://feeds.feedburner.com/ettoday/teck3c", "tag": "3C 科技"},
    {"name": "The Verge AI", "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "tag": "AI 外電"},
]

# 備用圖庫關鍵字（當主關鍵字找不到未用過圖片時隨機輪替）
FALLBACK_IMAGE_KEYWORDS = [
    "futuristic technology",
    "microchip circuit",
    "data center server",
    "modern tech workspace",
    "digital network abstract",
    "robotics engineering",
    "smartphone hardware",
    "cybersecurity code",
]

# 模型備援清單（遇 503/429/404 自動往下切換）
MODEL_CANDIDATES = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]

HISTORY_FILE = "scripts/history.json"
POSTS_DIR = "content/posts"
MAX_POSTS_PER_RUN = 5       # 每次執行總共發幾篇
MAX_POSTS_PER_SOURCE = 1    # 單一來源每次最多抓幾篇
RECENT_TITLE_LIMIT = 80     # 比對最近幾篇標題以防止撞題
MAX_SOURCE_CHARS = 4500     # 餵給 AI 的原文最大字數上限

client = genai.Client()  # 自動讀取環境變數 GEMINI_API_KEY


def normalize_image_url(url):
    """移除網址參數，僅保留圖片主路徑以便精準比對是否重複。"""
    return str(url or "").split("?")[0].strip()


def load_history():
    """讀取歷史紀錄，自動相容舊版格式。"""
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return {"urls": data, "titles": [], "images": []}
        if isinstance(data, dict):
            return {
                "urls": data.get("urls", []),
                "titles": data.get("titles", []),
                "images": data.get("images", []),
            }
    return {"urls": [], "titles": [], "images": []}


def save_history(history):
    payload = {
        "urls": history.get("urls", [])[-1000:],
        "titles": history.get("titles", [])[-200:],
        "images": history.get("images", [])[-1000:],
    }
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def collect_existing_post_images():
    """掃描 content/posts/ 內所有既有文章已使用的封面圖，避免跟舊文章撞圖。"""
    used = set()
    if not os.path.isdir(POSTS_DIR):
        return used
    pattern = re.compile(r'^\s*image:\s*"?([^"\s]+)"?', re.MULTILINE)
    for fname in os.listdir(POSTS_DIR):
        if not fname.endswith(".md"):
            continue
        fpath = os.path.join(POSTS_DIR, fname)
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                head = f.read(1500)
            match = pattern.search(head)
            if match:
                norm = normalize_image_url(match.group(1))
                if norm:
                    used.add(norm)
        except Exception:
            continue
    return used


def yaml_escape(text):
    """清除換行並跳脫雙引號，避免破壞 Hugo Front Matter 格式。"""
    return " ".join(str(text or "").splitlines()).replace("\\", "\\\\").replace('"', '\\"').strip()


def clean_html_text(raw_html):
    text = html.unescape(str(raw_html or ""))
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def get_rss_fallback_text(entry):
    """優先讀取 RSS 內的完整 content 欄位，若無再退回 summary。"""
    contents = entry.get("content")
    if isinstance(contents, list) and contents:
        val = contents[0].get("value", "")
        cleaned = clean_html_text(val)
        if cleaned:
            return cleaned
    return clean_html_text(entry.get("summary", ""))


def fetch_article_text(url, entry):
    """嘗試擷取原始新聞完整內文；若受防爬蟲阻擋則自動退回 RSS 內容。"""
    fallback = get_rss_fallback_text(entry)

    if trafilatura is not None:
        try:
            cfg = trafilatura_use_config()
            cfg.set("DEFAULT", "DOWNLOAD_TIMEOUT", "12")
            downloaded = trafilatura.fetch_url(url, config=cfg)
            if downloaded:
                extracted = trafilatura.extract(
                    downloaded,
                    include_comments=False,
                    include_tables=True,
                )
                if extracted:
                    cleaned_full = re.sub(r"\n{3,}", "\n\n", extracted).strip()
                    if len(cleaned_full) >= max(180, len(fallback)):
                        return cleaned_full[:MAX_SOURCE_CHARS], "完整原文"
        except Exception as e:
            print(f"擷取原文時發生例外，改用 RSS 摘要 ({url}): {e}")
    else:
        print("提醒：未安裝 trafilatura，目前改用 RSS 摘要（請確認 requirements.txt 已加入 trafilatura）。")

    return fallback[:MAX_SOURCE_CHARS], "RSS 摘要"


def normalize_title(text):
    return re.sub(r"[^\w\u4e00-\u9fff]+", "", str(text or "").lower())


def extract_tokens(text):
    text = str(text or "").lower()
    eng_tokens = set(re.findall(r"[a-z0-9]{2,}", text))
    cjk_chars = "".join(re.findall(r"[\u4e00-\u9fff]+", text))
    cjk_bigrams = (
        {cjk_chars[i : i + 2] for i in range(len(cjk_chars) - 1)}
        if len(cjk_chars) >= 2
        else set()
    )
    return eng_tokens | cjk_bigrams


def is_duplicate_title(candidate_title, recent_titles):
    """比對標題字面相似度與關鍵字重疊度，過濾不同媒體報導的同一則新聞。"""
    norm_cand = normalize_title(candidate_title)
    if len(norm_cand) < 4:
        return False
    cand_tokens = extract_tokens(candidate_title)

    for old_title in recent_titles[-RECENT_TITLE_LIMIT:]:
        norm_old = normalize_title(old_title)
        if not norm_old:
            continue
        if difflib.SequenceMatcher(None, norm_cand, norm_old).ratio() >= 0.52:
            return True
        old_tokens = extract_tokens(old_title)
        if len(cand_tokens) >= 4 and len(old_tokens) >= 4:
            union = cand_tokens | old_tokens
            if union and (len(cand_tokens & old_tokens) / len(union)) >= 0.32:
                return True
    return False


def build_fallback_description(body):
    plain = re.sub(r"[#>*`\[\]()_-]+", " ", body)
    plain = re.sub(r"\s+", " ", plain).strip()
    return plain[:115] + ("..." if len(plain) > 115 else "")


def fetch_unsplash_image(keyword, used_images):
    """抓取與主題相符且尚未在網站出現過的 Unsplash 橫幅圖片。"""
    access_key = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
    if not access_key:
        return None, None

    fallbacks = FALLBACK_IMAGE_KEYWORDS.copy()
    random.shuffle(fallbacks)
    queries = [keyword] + fallbacks[:3]

    for idx, query in enumerate(queries):
        pages = [1, 2] if idx == 0 else [1]
        for page in pages:
            try:
                encoded = urllib.parse.quote(query)
                url = (
                    f"https://api.unsplash.com/search/photos"
                    f"?query={encoded}&per_page=20&page={page}&orientation=landscape"
                )
                req = urllib.request.Request(
                    url,
                    headers={
                        "Authorization": f"Client-ID {access_key}",
                        "Accept-Version": "v1",
                    },
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                results = data.get("results", [])
                if not results:
                    break

                fresh_photos = [
                    p for p in results
                    if normalize_image_url(p.get("urls", {}).get("regular")) not in used_images
                ]
                if fresh_photos:
                    photo = random.choice(fresh_photos[:3])
                    img_url = photo["urls"]["regular"]
                    author = photo.get("user", {}).get("name", "Unsplash")
                    return img_url, f"Photo by {author} on Unsplash"
            except Exception as e:
                print(f"取得配圖失敗 ({query}, p{page}): {e}")
                return None, None
    return None, None


def generate_article(title, source_text, source_mode, link, source_name, attempts_per_model=2):
    prompt = f"""
    請根據以下新聞資訊，撰寫一篇繁體中文的科技快訊深度解讀文章（若原文為英文請直接翻譯並在地化）。
    重要原則：所有產品型號、規格、價格、時間點、官方引言與統計數據，必須嚴格依據下方提供的原文內容撰寫，切勿自行捏造原文未提及的數字或細節；請用獨立媒體編輯視角重新消化撰寫，不可直接複製貼上原句。

    輸出格式必須嚴格遵守以下四個部分，不要加任何開場白或程式碼區塊標記：

    第一行固定輸出「TITLE: 」加上一個吸引人且包含關鍵字的繁體中文新聞標題（單行、不要加引號）。
    第二行固定輸出「DESCRIPTION: 」加上 80 到 120 字的繁體中文 SEO 搜尋摘要，精準點出新聞重點與關鍵字（單行、不要加引號）。
    第三行固定輸出「IMAGE_KEYWORD: 」加上 2 到 3 個具體、有畫面感的英文攝影場景關鍵字，避免只寫 technology 或 ai（例如 IMAGE_KEYWORD: silicon wafer cleanroom 或 IMAGE_KEYWORD: electric car dashboard）。
    第四行起輸出純 Markdown 內文（約 750～950 字），必須包含以下三個 H2 區塊：
    ## 30 秒重點懶人包
    （以 3 點條列整理最核心結論與關鍵數字）
    ## 事件脈絡與核心解析
    （深入整理原文中的技術細節、產品規格、數據對比或關鍵背景）
    ## 產業與消費者影響觀察
    （分析對科技產業鏈、競爭格局或台灣一般消費者的實際影響）
    文末請附上資料來源媒體名稱與原始連結。

    來源媒體：{source_name}
    原標題：{title}
    原始內容（{source_mode}）：
    {source_text}
    原始連結：{link}
    """

    last_error = None
    for model_name in MODEL_CANDIDATES:
        for attempt in range(1, attempts_per_model + 1):
            try:
                print(f"使用模型 {model_name} 生成文章（第 {attempt} 次）...")
                resp = client.models.generate_content(model=model_name, contents=prompt)
                text = (resp.text or "").strip()
                if not text:
                    raise RuntimeError("模型回傳空白內容")

                zh_title = title
                description = ""
                keyword = "futuristic hardware"
                body_lines = []
                parsing_header = True

                for line in text.splitlines():
                    stripped = line.strip()
                    upper = stripped.upper()
                    if parsing_header and upper.startswith("TITLE:"):
                        val = stripped.split(":", 1)[1].strip().strip('"').strip("「」")
                        if val:
                            zh_title = val
                    elif parsing_header and upper.startswith("DESCRIPTION:"):
                        val = stripped.split(":", 1)[1].strip().strip('"').strip("「」")
                        if val:
                            description = val
                    elif parsing_header and upper.startswith("IMAGE_KEYWORD:"):
                        val = stripped.split(":", 1)[1].strip()
                        if val:
                            keyword = val
                    elif parsing_header and stripped == "":
                        continue
                    else:
                        parsing_header = False
                        body_lines.append(line)

                body = "\n".join(body_lines).strip() or text
                if not description:
                    description = build_fallback_description(body)
                return zh_title, description, keyword, body
            except Exception as e:
                last_error = e
                err_msg = str(e)
                is_busy = any(
                    token in err_msg
                    for token in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "空白內容")
                )
                is_missing = "404" in err_msg or "NOT_FOUND" in err_msg

                if is_busy and attempt < attempts_per_model:
                    wait_sec = 15
                    print(f"模型 {model_name} 忙碌，等待 {wait_sec} 秒後重試...")
                    time.sleep(wait_sec)
                elif is_busy or is_missing:
                    print(f"模型 {model_name} 暫時無法使用，切換下一個備援模型...")
                    break
                else:
                    raise

    raise last_error


def main():
    os.makedirs(POSTS_DIR, exist_ok=True)
    history = load_history()
    seen_urls = history["urls"]
    recent_titles = history["titles"]
    recorded_images = [normalize_image_url(u) for u in history["images"] if u]

    existing_post_images = collect_existing_post_images()
    used_images = set(recorded_images) | existing_post_images
    for img in existing_post_images:
        if img not in recorded_images:
            recorded_images.append(img)

    print(f"已載入不重複圖片黑名單：共 {len(used_images)} 張")

    feeds = RSS_FEEDS.copy()
    random.shuffle(feeds)
    total_count = 0

    for feed_cfg in feeds:
        if total_count >= MAX_POSTS_PER_RUN:
            break

        print(f"讀取來源：{feed_cfg['name']}")
        try:
            feed = feedparser.parse(
                feed_cfg["url"],
                request_headers={"User-Agent": "Mozilla/5.0"},
            )
        except Exception as e:
            print(f"無法讀取 {feed_cfg['name']}: {e}")
            continue

        source_count = 0
        for entry in feed.entries[:10]:
            link = entry.get("link")
            raw_title = entry.get("title", "科技快訊")
            if not link or link in seen_urls:
                continue
            if source_count >= MAX_POSTS_PER_SOURCE or total_count >= MAX_POSTS_PER_RUN:
                break

            if is_duplicate_title(raw_title, recent_titles):
                print(f"略過重複題材 [{feed_cfg['name']}]：{raw_title}")
                seen_urls.append(link)
                continue

            try:
                source_text, source_mode = fetch_article_text(link, entry)
                print(f"素材讀取 [{feed_cfg['name']}]：{source_mode}（{len(source_text)} 字）")

                zh_title, description, keyword, body = generate_article(
                    raw_title,
                    source_text,
                    source_mode,
                    link,
                    feed_cfg["name"],
                )

                if is_duplicate_title(zh_title, recent_titles):
                    print(f"略過重複翻譯題材 [{feed_cfg['name']}]：{zh_title}")
                    seen_urls.append(link)
                    continue

                img_url, img_caption = fetch_unsplash_image(keyword, used_images)
                if img_url:
                    norm_img = normalize_image_url(img_url)
                    used_images.add(norm_img)
                    if norm_img not in recorded_images:
                        recorded_images.append(norm_img)

                tz_tw = timezone(timedelta(hours=8))
                now = datetime.now(tz_tw)
                slug = f"{now.strftime('%Y%m%d-%H%M%S')}-{total_count}"

                safe_title = yaml_escape(zh_title)
                safe_desc = yaml_escape(description)
                tags_json = json.dumps([feed_cfg["tag"], feed_cfg["name"]], ensure_ascii=False)

                cover_block = ""
                if img_url:
                    safe_caption = yaml_escape(img_caption)
                    cover_block = (
                        f"cover:\n"
                        f'  image: "{img_url}"\n'
                        f'  alt: "{safe_title}"\n'
                        f'  caption: "{safe_caption}"\n'
                        f"  relative: false\n"
                    )

                front_matter = (
                    f"---\n"
                    f'title: "{safe_title}"\n'
                    f'description: "{safe_desc}"\n'
                    f"date: {now.strftime('%Y-%m-%dT%H:%M:%S+08:00')}\n"
                    f"draft: false\n"
                    f"tags: {tags_json}\n"
                    f"{cover_block}"
                    f"---\n\n"
                )

                filepath = os.path.join(POSTS_DIR, f"{slug}.md")
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(front_matter + body)

                seen_urls.append(link)
                recent_titles.append(raw_title)
                if zh_title != raw_title:
                    recent_titles.append(zh_title)

                source_count += 1
                total_count += 1
                print(f"已產出 [{feed_cfg['name']}]：{zh_title}（配圖關鍵字：{keyword}）")
                time.sleep(4)
            except Exception as e:
                print(f"處理失敗 {link}: {e}")

    if total_count > 0 or len(seen_urls) > 0:
        save_history({
            "urls": seen_urls,
            "titles": recent_titles,
            "images": recorded_images,
        })


if __name__ == "__main__":
    main()
