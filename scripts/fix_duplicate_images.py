import json
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request

POSTS_DIR = "content/posts"
HISTORY_FILE = "scripts/history.json"

# 依照文章原有標籤對應較貼切的英文攝影關鍵字
TAG_QUERY_MAP = {
    "AI 趨勢": ["artificial intelligence abstract", "futuristic robot technology", "neural network light"],
    "AI 外電": ["artificial intelligence computing", "futuristic digital tech", "robotics laboratory"],
    "科技產業": ["semiconductor microchip", "server room data center", "silicon wafer technology"],
    "軟體與資安": ["programming code monitor", "cybersecurity network", "software developer workspace"],
    "3C 科技": ["modern smartphone desk", "laptop hardware setup", "consumer electronics gadget"],
}

FALLBACK_QUERIES = [
    "futuristic technology",
    "microchip circuit board",
    "modern tech workspace",
    "digital network abstract",
    "server rack lights",
    "electronic hardware closeup",
]


def normalize_image_url(url):
    return str(url or "").split("?")[0].strip()


def yaml_escape(text):
    return " ".join(str(text or "").splitlines()).replace("\\", "\\\\").replace('"', '\\"').strip()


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


def split_front_matter(content):
    match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n(.*)$", content, re.DOTALL)
    if not match:
        return None, None
    return match.group(1), match.group(2)


def get_queries_for_front_matter(fm):
    queries = []
    for tag, q_list in TAG_QUERY_MAP.items():
        if tag in fm:
            shuffled = q_list.copy()
            random.shuffle(shuffled)
            queries.extend(shuffled)
    fallbacks = FALLBACK_QUERIES.copy()
    random.shuffle(fallbacks)
    queries.extend(fallbacks)
    return queries


def fetch_fresh_photo(queries, used_images, pool_cache, access_key):
    """使用快取池向 Unsplash 抓取未重複圖片，大幅減少 API 請求次數。"""
    for query in queries:
        state = pool_cache.setdefault(query, {"page": 1, "exhausted": False, "items": []})
        while True:
            while state["items"]:
                photo = state["items"].pop(0)
                img_url = photo.get("urls", {}).get("regular", "")
                norm = normalize_image_url(img_url)
                if norm and norm not in used_images:
                    author = photo.get("user", {}).get("name", "Unsplash")
                    return img_url, f"Photo by {author} on Unsplash"

            if state["exhausted"] or state["page"] > 3:
                break

            try:
                encoded = urllib.parse.quote(query)
                url = (
                    f"https://api.unsplash.com/search/photos"
                    f"?query={encoded}&per_page=30&page={state['page']}&orientation=landscape"
                )
                req = urllib.request.Request(
                    url,
                    headers={
                        "Authorization": f"Client-ID {access_key}",
                        "Accept-Version": "v1",
                    },
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                results = data.get("results", [])
                if not results:
                    state["exhausted"] = True
                    break
                random.shuffle(results)
                state["items"].extend(results)
                state["page"] += 1
                time.sleep(0.5)
            except Exception as e:
                print(f"查詢 Unsplash 失敗 ({query}, p{state['page']}): {e}")
                state["exhausted"] = True
                break
    return None, None


def replace_cover_in_front_matter(fm, new_url, new_caption):
    safe_caption = yaml_escape(new_caption)
    new_fm = re.sub(
        r'^([ \t]*image:[ \t]*)(["\']?)([^"\'\r\n]+)\2',
        lambda m: f'{m.group(1)}"{new_url}"',
        fm,
        count=1,
        flags=re.MULTILINE,
    )
    if re.search(r"^[ \t]*caption:", new_fm, flags=re.MULTILINE):
        new_fm = re.sub(
            r'^([ \t]*caption:[ \t]*)(["\']?)([^"\'\r\n]*)\2',
            lambda m: f'{m.group(1)}"{safe_caption}"',
            new_fm,
            count=1,
            flags=re.MULTILINE,
        )
    return new_fm


def main():
    access_key = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
    if not access_key:
        print("錯誤：找不到環境變數 UNSPLASH_ACCESS_KEY，無法抓圖。")
        sys.exit(1)

    if not os.path.isdir(POSTS_DIR):
        print(f"找不到文章資料夾：{POSTS_DIR}")
        return

    history = load_history()
    recorded_images = [normalize_image_url(u) for u in history["images"] if u]
    all_used_images = set(recorded_images)

    # 依檔名由新到舊排序：最新文章優先保留原圖，較舊的撞圖文章改換新圖
    md_files = sorted(
        [f for f in os.listdir(POSTS_DIR) if f.endswith(".md")],
        reverse=True,
    )

    kept_images = set()
    duplicates_to_fix = []
    img_pattern = re.compile(r'^[ \t]*image:[ \t]*["\']?([^"\'\r\n]+)["\']?', re.MULTILINE)

    for fname in md_files:
        fpath = os.path.join(POSTS_DIR, fname)
        with open(fpath, "r", encoding="utf-8") as f:
            content = f.read()

        fm, body = split_front_matter(content)
        if fm is None:
            continue

        match = img_pattern.search(fm)
        if not match:
            continue

        norm_url = normalize_image_url(match.group(1))
        if not norm_url:
            continue

        all_used_images.add(norm_url)
        if norm_url in kept_images:
            duplicates_to_fix.append((fname, fpath, fm, body))
        else:
            kept_images.add(norm_url)

    print(f"共掃描 {len(md_files)} 篇文章，找到 {len(duplicates_to_fix)} 篇封面圖重複的舊文章。")
    if not duplicates_to_fix:
        print("目前所有文章封面圖皆無重複，不需修改。")
        return

    pool_cache = {}
    fixed_count = 0

    for fname, fpath, fm, body in duplicates_to_fix:
        queries = get_queries_for_front_matter(fm)
        new_url, new_caption = fetch_fresh_photo(queries, all_used_images, pool_cache, access_key)
        if not new_url:
            print(f"略過 {fname}：目前無法從 Unsplash 取得更多未重複圖片。")
            continue

        new_fm = replace_cover_in_front_matter(fm, new_url, new_caption)
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(f"---\n{new_fm}\n---\n{body}")

        norm_new = normalize_image_url(new_url)
        all_used_images.add(norm_new)
        if norm_new not in recorded_images:
            recorded_images.append(norm_new)

        fixed_count += 1
        print(f"已換圖 [{fixed_count}/{len(duplicates_to_fix)}]：{fname}")

    for img in kept_images:
        if img not in recorded_images:
            recorded_images.append(img)

    history["images"] = recorded_images
    save_history(history)
    print(f"完成！共替換 {fixed_count} 篇舊文章的重複封面圖，並已更新 {HISTORY_FILE}。")


if __name__ == "__main__":
    main()
