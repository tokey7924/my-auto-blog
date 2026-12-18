import json
import os
import random
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from google import genai

POSTS_DIR = "content/posts"
HISTORY_FILE = "scripts/history.json"
LOOKBACK_DAYS = 7          # 回溯過去幾天內的文章
MAX_INPUT_POSTS = 35       # 最多彙整最近幾篇作為週報素材
MIN_REQUIRED_POSTS = 3     # 至少要有幾篇文章才產出週報
MODEL_CANDIDATES = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]

FALLBACK_IMAGE_KEYWORDS = [
    "futuristic city skyline night",
    "modern tech newspaper desk",
    "abstract digital data wave",
    "semiconductor silicon wafer",
    "minimalist workspace laptop",
]

client = genai.Client()  # 自動讀取環境變數 GEMINI_API_KEY


def normalize_image_url(url):
    return str(url or "").split("?")[0].strip()


def yaml_escape(text):
    return " ".join(str(text or "").splitlines()).replace("\\", "\\\\").replace('"', '\\"').strip()


def unescape_yaml(val):
    val = str(val or "").strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        val = val[1:-1]
    return val.replace('\\"', '"').replace("\\\\", "\\").strip()


def load_history():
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


def fetch_unsplash_image(keyword, used_images):
    access_key = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
    if not access_key:
        return None, None

    fallbacks = FALLBACK_IMAGE_KEYWORDS.copy()
    random.shuffle(fallbacks)
    queries = [keyword] + fallbacks[:3]

    for query in queries:
        try:
            encoded = urllib.parse.quote(query)
            url = (
                f"https://api.unsplash.com/search/photos"
                f"?query={encoded}&per_page=20&page=1&orientation=landscape"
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
            fresh = [
                p for p in results
                if normalize_image_url(p.get("urls", {}).get("regular")) not in used_images
            ]
            if fresh:
                photo = random.choice(fresh[:3])
                img_url = photo["urls"]["regular"]
                author = photo.get("user", {}).get("name", "Unsplash")
                return img_url, f"Photo by {author} on Unsplash"
        except Exception as e:
            print(f"取得配圖失敗 ({query}): {e}")
            return None, None
    return None, None


def collect_recent_posts(now_tw):
    """掃描過去 7 天發布的一般新聞文章（排除週報與 _index.md）。"""
    cutoff = now_tw - timedelta(days=LOOKBACK_DAYS)
    posts = []
    if not os.path.isdir(POSTS_DIR):
        return posts

    for fname in os.listdir(POSTS_DIR):
        if not fname.endswith(".md") or fname == "_index.md" or fname.startswith("weekly-"):
            continue
        fpath = os.path.join(POSTS_DIR, fname)
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception:
            continue

        match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n(.*)$", content, re.DOTALL)
        if not match:
            continue
        fm, body = match.group(1), match.group(2)

        if "每週週報" in fm:
            continue

        date_m = re.search(r"^date:[ \t]*(.+)$", fm, re.MULTILINE)
        if not date_m:
            continue
        try:
            post_dt = datetime.fromisoformat(unescape_yaml(date_m.group(1)))
            if post_dt.tzinfo is None:
                post_dt = post_dt.replace(tzinfo=now_tw.tzinfo)
        except Exception:
            continue

        if post_dt < cutoff:
            continue

        title_m = re.search(r"^title:[ \t]*(.+)$", fm, re.MULTILINE)
        desc_m = re.search(r"^description:[ \t]*(.+)$", fm, re.MULTILINE)
        tags_m = re.search(r"^tags:[ \t]*(\[.*?\])", fm, re.MULTILINE)

        slug = os.path.splitext(fname)[0]
        title = unescape_yaml(title_m.group(1)) if title_m else slug
        desc = unescape_yaml(desc_m.group(1)) if desc_m else ""
        if not desc:
            plain = re.sub(r"[#>*`\[\]()_-]+", " ", body)
            desc = re.sub(r"\s+", " ", plain).strip()[:140]

        tags = []
        if tags_m:
            try:
                tags = json.loads(tags_m.group(1))
            except Exception:
                tags = []

        posts.append({
            "dt": post_dt,
            "date_str": post_dt.strftime("%m/%d"),
            "title": title,
            "description": desc,
            "category": tags[0] if tags else "科技焦點",
            "path": f"/posts/{slug}/",
        })

    posts.sort(key=lambda x: x["dt"], reverse=True)
    return posts[:MAX_INPUT_POSTS]


def generate_digest(posts, date_range_label, max_retries=3):
    catalog_lines = []
    for idx, p in enumerate(posts, 1):
        catalog_lines.append(
            f"{idx}. [{p['date_str']}][{p['category']}] {p['title']}\n"
            f"   站內連結：{p['path']}\n"
            f"   摘要：{p['description']}"
        )
    catalog_text = "\n".join(catalog_lines)

    prompt = f"""
    你是繁體中文科技媒體《科技脈動 TechPulse》的主編。請根據以下本站過去一週（{date_range_label}）發布的科技新聞清單，撰寫一篇高可讀性的「本週 AI 與 3C 焦點週報」。

    撰寫規範：
    1. 從清單中精選最具影響力的 6 到 10 則重點事件，按主題分類整理，切勿編造清單以外的事件或數據。
    2. 每一則被選中的焦點新聞，都必須用 Markdown 超連結附上本站對應的原始站內連結，格式例如：[點此閱讀完整解析](/posts/xxxx/) 或直接將標題做成連結；站內連結必須完全照抄清單提供的 `/posts/.../` 路徑，不可修改或憑空捏造網址。
    3. 輸出格式必須嚴格遵守以下四個部分，不要加任何開場白或程式碼區塊標記：

    第一行固定輸出「TITLE: 」加上本週週報標題，格式須包含日期區間與 2～3 個最熱門焦點關鍵字（例如：科技脈動週報（{date_range_label}）：...，單行、不要加引號）。
    第二行固定輸出「DESCRIPTION: 」加上 85 到 120 字的繁體中文 SEO 搜尋摘要，涵蓋本週最重要的科技趨勢關鍵字（單行、不要加引號）。
    第三行固定輸出「IMAGE_KEYWORD: 」加上 2 到 3 個有科技雜誌封面感的英文攝影關鍵字（例如 IMAGE_KEYWORD: futuristic semiconductor technology）。
    第四行起輸出純 Markdown 內文（約 1000～1400 字），必須包含以下三個 H2 區塊：
    ## 本週 3 大科技風向球
    （用 3 點高屋建瓴的條列，統整本週最核心的產業趨勢與共通訊號）
    ## 本週焦點新聞精選
    （依題材分為 2～3 個 H3 子區塊，例如「### AI 與模型演進」、「### 半導體與科技產業」、「### 3C 新品與軟體資安」；每則新聞簡明扼要交代重點與影響，並附上對應站內連結）
    ## 主編觀察：下週值得關注的方向
    （一段 120～180 字的總結與前瞻觀察，邀請讀者在下方留言分享看法）

    以下為本週站內文章清單：
    {catalog_text}
    """

    last_error = None
    for model_name in MODEL_CANDIDATES:
        for attempt in range(1, 3):
            try:
                print(f"使用模型 {model_name} 生成週報（第 {attempt} 次）...")
                resp = client.models.generate_content(model=model_name, contents=prompt)
                text = resp.text.strip()

                zh_title = f"科技脈動週報（{date_range_label}）：本週 AI 與 3C 科技焦點總整理"
                description = ""
                keyword = "futuristic technology abstract"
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
                    plain = re.sub(r"[#>*`\[\]()_-]+", " ", body)
                    plain = re.sub(r"\s+", " ", plain).strip()
                    description = plain[:115] + ("..." if len(plain) > 115 else "")
                return zh_title, description, keyword, body
            except Exception as e:
                last_error = e
                err_msg = str(e)
                if ("503" in err_msg or "429" in err_msg) and attempt < 2:
                    wait_sec = 15
                    print(f"模型 {model_name} 忙碌，等待 {wait_sec} 秒後重試...")
                    time.sleep(wait_sec)
                elif "503" in err_msg or "429" in err_msg or "404" in err_msg:
                    print(f"模型 {model_name} 暫時無法使用，切換下一個備援模型...")
                    break
                else:
                    raise
    raise last_error


def main():
    tz_tw = timezone(timedelta(hours=8))
    now_tw = datetime.now(tz_tw)
    slug = f"weekly-{now_tw.strftime('%Y%m%d')}"
    filepath = os.path.join(POSTS_DIR, f"{slug}.md")

    if os.path.exists(filepath):
        print(f"今日週報已存在（{filepath}），略過重複生成。")
        return

    posts = collect_recent_posts(now_tw)
    print(f"過去 {LOOKBACK_DAYS} 天共收集到 {len(posts)} 篇新聞素材。")
    if len(posts) < MIN_REQUIRED_POSTS:
        print(f"文章數不足 {MIN_REQUIRED_POSTS} 篇，暫不產出週報。")
        return

    start_date = (now_tw - timedelta(days=LOOKBACK_DAYS - 1)).strftime("%m/%d")
    end_date = now_tw.strftime("%m/%d")
    date_range_label = f"{start_date}–{end_date}"

    zh_title, description, keyword, body = generate_digest(posts, date_range_label)

    history = load_history()
    recorded_images = [normalize_image_url(u) for u in history["images"] if u]
    used_images = set(recorded_images) | collect_existing_post_images()

    img_url, img_caption = fetch_unsplash_image(keyword, used_images)
    if img_url:
        norm_img = normalize_image_url(img_url)
        if norm_img not in recorded_images:
            recorded_images.append(norm_img)

    safe_title = yaml_escape(zh_title)
    safe_desc = yaml_escape(description)
    tags_json = json.dumps(["每週週報", "AI 趨勢", "科技產業"], ensure_ascii=False)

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
        f"date: {now_tw.strftime('%Y-%m-%dT%H:%M:%S+08:00')}\n"
        f"draft: false\n"
        f"tags: {tags_json}\n"
        f"{cover_block}"
        f"---\n\n"
    )

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(front_matter + body)

    history["images"] = recorded_images
    save_history(history)
    print(f"已產出每週週報：{zh_title} -> {filepath}")


if __name__ == "__main__":
    main()
