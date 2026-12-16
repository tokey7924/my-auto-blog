import json
import os
import time
from datetime import datetime, timezone, timedelta
import feedparser
from google import genai

RSS_URL = "https://technews.tw/feed/"  # 換成你想追蹤的 RSS 來源
HISTORY_FILE = "scripts/history.json"
POSTS_DIR = "content/posts"
MAX_POSTS_PER_RUN = 3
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

def generate_markdown(title, summary, link, max_retries=3):
    prompt = f"""
    請根據以下新聞資訊，以繁體中文撰寫一篇結構清晰的科技解讀文章（約 600 字），
    必須包含 H2 小標題、重點條列，並在文末附上資料來源連結。
    請直接輸出純 Markdown 內文，不要加任何前言或程式碼區塊標記。

    原標題：{title}
    摘要：{summary}
    來源：{link}
    """
    for attempt in range(1, max_retries + 1):
        try:
            resp = client.models.generate_content(model=MODEL_NAME, contents=prompt)
            return resp.text.strip()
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
            body = generate_markdown(entry.title, entry.get("summary", ""), entry.link)
            tz_tw = timezone(timedelta(hours=8))
            now = datetime.now(tz_tw)
            slug = f"{now.strftime('%Y%m%d-%H%M%S')}-{count}"
            safe_title = entry.title.replace('"', '\\"')

            front_matter = (
                f"---\n"
                f'title: "{safe_title}"\n'
                f"date: {now.strftime('%Y-%m-%dT%H:%M:%S+08:00')}\n"
                f"draft: false\n"
                f'tags: ["科技快訊"]\n'
                f"---\n\n"
            )

            filepath = os.path.join(POSTS_DIR, f"{slug}.md")
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(front_matter + body)

            history.append(entry.link)
            count += 1
            time.sleep(3)  # 每篇寫完稍停 3 秒，避免連續觸發限流
        except Exception as e:
            print(f"處理失敗 {entry.link}: {e}")

    if count > 0:
        save_history(history)

if __name__ == "__main__":
    main()
