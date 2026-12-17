import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
import feedparser
from google import genai

RSS_URL = "https://technews.tw/feed/"
HISTORY_FILE = "scripts/history.json"
POSTS_DIR = "content/posts"
MAX_POSTS_PER_RUN = 2
MODEL_NAME = "gemini-3.5-flash-lite"

client = genai.Client()  # 自動讀取環境變數 GEMINI_API_KEY

def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history[-500:], f, ensure_ascii=False, indent=2)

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

def generate_article(title, summary, link, max_retries=3):
    prompt = f"""
    第一行請固定輸出「IMAGE_KEYWORD: 」加上 2 到 3 個最貼合本篇新聞主題的英文關鍵字（用於搜尋封面配圖，例如 IMAGE_KEYWORD: microchip technology）。
    第二行開始請以繁體中文撰寫一篇結構清晰的科技解讀文章（約 600 字），必須包含 H2 小標題、重點條列，並在文末附上資料來源連結。
    請直接輸出內容，不要加任何前言或程式碼區塊標記。

    原標題：{title}
    摘要：{summary}
    來源：{link}
    """
    for attempt in range(1, max_retries + 1):
        try:
            resp = client.models.generate_content(model=MODEL_NAME, contents=prompt)
            text = resp.text.strip()
            lines = text.splitlines()
            keyword = "technology"
            body = text
            if lines and lines[0].upper().startswith("IMAGE_KEYWORD:"):
                kw = lines[0].split(":", 1)[1].strip()
                if kw:
                    keyword = kw
                body = "\n".join(lines[1:]).lstrip()
            return keyword, body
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
    feed = feedparser.parse(RSS_URL)
    count = 0

    for entry in feed.entries:
        if entry.link in history or count >= MAX_POSTS_PER_RUN:
            continue

        try:
            keyword, body = generate_article(
                entry.title, entry.get("summary", ""), entry.link
            )
            img_url, img_caption = fetch_unsplash_image(keyword)

            tz_tw = timezone(timedelta(hours=8))
            now = datetime.now(tz_tw)
            slug = f"{now.strftime('%Y%m%d-%H%M%S')}-{count}"
            safe_title = entry.title.replace('"', '\\"')

            cover_block = ""
            if img_url:
                safe_caption = (img_caption or "").replace('"', '\\"')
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
                f'tags: ["科技快訊"]\n'
                f"{cover_block}"
                f"---\n\n"
            )

            filepath = os.path.join(POSTS_DIR, f"{slug}.md")
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(front_matter + body)

            history.append(entry.link)
            count += 1
            time.sleep(3)
        except Exception as e:
            print(f"處理失敗 {entry.link}: {e}")

    if count > 0:
        save_history(history)

if __name__ == "__main__":
    main()
