import json
import os
import random
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
import feedparser
from google import genai

# 多來源 RSS 清單（想增減來源直接修改這個列表即可）
RSS_FEEDS = [
    {"name": "TechNews 科技新報", "url": "https://technews.tw/feed/", "tag": "科技產業"},
    {"name": "INSIDE", "url": "https://www.inside.com.tw/feed/rss", "tag": "AI 趨勢"},
    {"name": "TechOrange 科技報橘", "url": "https://buzzorange.com/techorange/feed/", "tag": "AI 趨勢"},
    {"name": "iThome", "url": "https://www.ithome.com.tw/rss.xml", "tag": "軟體與資安"},
    {"name": "Cool3c 癮科技", "url": "https://feeds.feedburner.com/cool3c-show", "tag": "3C 科技"},
    {"name": "ETtoday 3C新聞", "url": "https://feeds.feedburner.com/ettoday/teck3c", "tag": "3C 科技"},
    {"name": "The Verge AI", "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "tag": "AI 外電"},
]

HISTORY_FILE = "scripts/history.json"
POSTS_DIR = "content/posts"
MAX_POSTS_PER_RUN = 5       # 每次執行總共發幾篇
MAX_POSTS_PER_SOURCE = 1    # 單一來源每次最多抓幾篇（確保來源多元）
MODEL_NAME = "gemini-3.5-flash-lite"

client = genai.Client()  # 自動讀取環境變數 GEMINI_API_KEY

def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history[-1000:], f, ensure_ascii=False, indent=2)

def fetch_unsplash_image(keyword):
    access_key = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
    if not access_key:
        return None, None

    for query in [keyword, "technology"]:
        try:
            encoded = urllib.parse.quote(query)
            url = f"https://api.unsplash.com/search/photos?query={encoded}&per_page=1&orientation=landscape"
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
            if results:
                photo = results[0]
                img_url = photo["urls"]["regular"]
                author = photo.get("user", {}).get("name", "Unsplash")
                return img_url, f"Photo by {author} on Unsplash"
        except Exception as e:
            print(f"取得配圖失敗 ({query}): {e}")
            break
    return None, None

def generate_article(title, summary, link, source_name, max_retries=3):
    prompt = f"""
    請根據以下新聞資訊，改寫為繁體中文的科技快訊解讀文章（若原文為英文請直接翻譯並在地化）。
    輸出格式必須嚴格遵守：
    第一行固定輸出「TITLE: 」加上一個吸引人的繁體中文新聞標題（不要加引號）。
    第二行固定輸出「IMAGE_KEYWORD: 」加上 2 到 3 個最貼合主題的英文關鍵字（例如 IMAGE_KEYWORD: smartphone chip）。
    第三行起輸出純 Markdown 內文（約 600 字），必須包含 H2 小標題、重點條列，並在文末附上資料來源名稱與連結。
    不要加任何開場白或程式碼區塊標記。

    來源媒體：{source_name}
    原標題：{title}
    摘要：{summary}
    連結：{link}
    """
    for attempt in range(1, max_retries + 1):
        try:
            resp = client.models.generate_content(model=MODEL_NAME, contents=prompt)
            text = resp.text.strip()

            zh_title = title
            keyword = "technology"
            body_lines = []
            parsing_header = True

            for line in text.splitlines():
                stripped = line.strip()
                if parsing_header and stripped.upper().startswith("TITLE:"):
                    val = stripped.split(":", 1)[1].strip().strip('"').strip("「」")
                    if val:
                        zh_title = val
                elif parsing_header and stripped.upper().startswith("IMAGE_KEYWORD:"):
                    val = stripped.split(":", 1)[1].strip()
                    if val:
                        keyword = val
                elif parsing_header and stripped == "":
                    continue
                else:
                    parsing_header = False
                    body_lines.append(line)

            body = "\n".join(body_lines).strip() or text
            return zh_title, keyword, body
        except Exception as e:
            err_msg = str(e)
            if ("503" in err_msg or "429" in err_msg) and attempt < max_retries:
                wait_sec = attempt * 10
                print(f"伺服器忙碌，等待 {wait_sec} 秒後第 {attempt + 1} 次重試...")
                time.sleep(wait_sec)
            else:
                raise

def main():
    os.makedirs(POSTS_DIR, exist_ok=True)
    history = load_history()
    feeds = RSS_FEEDS.copy()
    random.shuffle(feeds)  # 每次執行隨機打亂順序，輪流收錄各網站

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
        for entry in feed.entries[:10]:  # 每個來源只看最新 10 篇
            link = entry.get("link")
            if not link or link in history:
                continue
            if source_count >= MAX_POSTS_PER_SOURCE or total_count >= MAX_POSTS_PER_RUN:
                break

            try:
                zh_title, keyword, body = generate_article(
                    entry.get("title", "科技快訊"),
                    entry.get("summary", ""),
                    link,
                    feed_cfg["name"],
                )
                img_url, img_caption = fetch_unsplash_image(keyword)

                tz_tw = timezone(timedelta(hours=8))
                now = datetime.now(tz_tw)
                slug = f"{now.strftime('%Y%m%d-%H%M%S')}-{total_count}"
                safe_title = zh_title.replace("\\", "\\\\").replace('"', '\\"')
                tags_json = json.dumps([feed_cfg["tag"], feed_cfg["name"]], ensure_ascii=False)

                cover_block = ""
                if img_url:
                    safe_caption = (img_caption or "").replace("\\", "\\\\").replace('"', '\\"')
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
                    f"date: {now.strftime('%Y-%m-%dT%H:%M:%S+08:00')}\n"
                    f"draft: false\n"
                    f"tags: {tags_json}\n"
                    f"{cover_block}"
                    f"---\n\n"
                )

                filepath = os.path.join(POSTS_DIR, f"{slug}.md")
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(front_matter + body)

                history.append(link)
                source_count += 1
                total_count += 1
                print(f"已產出 [{feed_cfg['name']}]：{zh_title}")
                time.sleep(4)  # 間隔 4 秒避免觸發 API 限流
            except Exception as e:
                print(f"處理失敗 {link}: {e}")

    if total_count > 0:
        save_history(history)

if __name__ == "__main__":
    main()
