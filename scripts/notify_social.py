import html
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

HUGO_CONFIG = "hugo.toml"
POSTS_DIR = "content/posts"
THREADS_API_BASE = "https://graph.threads.net/v1.0"


def get_base_url():
    if os.path.exists(HUGO_CONFIG):
        with open(HUGO_CONFIG, "r", encoding="utf-8") as f:
            text = f.read()
        match = re.search(r'^baseURL\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE)
        if match:
            return match.group(1).rstrip("/")
    return "https://my-auto-blog-ezv.pages.dev"


def get_newly_added_posts():
    """從最新一次 commit 取得剛新增的文章檔案清單。"""
    cmd = [
        "git",
        "-c",
        "core.quotepath=false",
        "diff-tree",
        "--no-commit-id",
        "--name-only",
        "-r",
        "--diff-filter=A",
        "HEAD",
        "--",
        POSTS_DIR,
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    if not out:
        return []
    return [
        p for p in out.splitlines()
        if p.endswith(".md") and not p.endswith("_index.md") and os.path.exists(p)
    ]


def unescape_yaml(val):
    val = str(val or "").strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        val = val[1:-1]
    return val.replace('\\"', '"').replace("\\\\", "\\").strip()


def extract_tldr(body):
    """從 Markdown 內文擷取『30 秒重點懶人包』條列，整理為純文字。"""
    match = re.search(
        r"##\s*30\s*秒重點懶人包\s*\r?\n(.*?)(?=\r?\n##\s|\Z)",
        body,
        re.DOTALL,
    )
    if not match:
        return ""
    lines = []
    for raw in match.group(1).splitlines():
        line = raw.strip()
        if not line:
            continue
        line = re.sub(r"^[-*•]\s+", "", line)
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        line = re.sub(r"[*_`]", "", line).strip()
        if line:
            lines.append(f"• {line}")
    return "\n".join(lines[:3])


def parse_post(filepath, base_url):
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n(.*)$", content, re.DOTALL)
    fm = match.group(1) if match else ""
    body = match.group(2) if match else content

    title_m = re.search(r"^title:[ \t]*(.+)$", fm, re.MULTILINE)
    desc_m = re.search(r"^description:[ \t]*(.+)$", fm, re.MULTILINE)
    img_m = re.search(r"^[ \t]*image:[ \t]*(.+)$", fm, re.MULTILINE)
    tags_m = re.search(r"^tags:[ \t]*(\[.*?\])", fm, re.MULTILINE)

    tags = []
    if tags_m:
        try:
            tags = json.loads(tags_m.group(1))
        except Exception:
            tags = []

    slug = os.path.splitext(os.path.basename(filepath))[0]
    return {
        "title": unescape_yaml(title_m.group(1)) if title_m else slug,
        "description": unescape_yaml(desc_m.group(1)) if desc_m else "",
        "tldr": extract_tldr(body),
        "image": unescape_yaml(img_m.group(1)) if img_m else "",
        "tags": tags,
        "url": f"{base_url}/posts/{slug}/",
    }


def wait_until_live(url, max_wait_sec=180):
    """等待 Cloudflare Pages 部署生效，確保社群平台能正確抓到預覽卡片。"""
    print(f"等待網站部署上線：{url}")
    deadline = time.time() + max_wait_sec
    while time.time() < deadline:
        try:
            req = urllib.request.Request(
                url,
                method="HEAD",
                headers={"User-Agent": "TechPulseNotifier/1.0"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    print("文章已成功上線，等待 5 秒讓快取同步後開始推播...")
                    time.sleep(5)
                    return True
        except Exception:
            pass
        time.sleep(10)
    print("等待超時，將直接嘗試送出推播。")
    return False


def build_threads_text(post):
    """組裝適合 Threads 閱讀的貼文並嚴格控制在 500 字內。"""
    tag_prefix = f"【{post['tags'][0]}】" if post["tags"] else ""
    header = f"{tag_prefix}{post['title']}"
    footer = f"完整解讀👇\n{post['url']}"
    summary = post["tldr"] or post["description"]

    max_len = 490
    fixed_len = len(header) + len(footer) + 4  # 兩段空白換行
    avail = max_len - fixed_len

    if summary and avail > 30:
        if len(summary) > avail:
            summary = summary[: avail - 1].rstrip() + "…"
        return f"{header}\n\n{summary}\n\n{footer}"
    return f"{header}\n\n{footer}"[:max_len]


def threads_api_request(endpoint, params=None, method="GET"):
    url = f"{THREADS_API_BASE}/{endpoint.lstrip('/')}"
    data = None
    headers = {"User-Agent": "TechPulseNotifier/1.0"}
    if method == "GET" and params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    elif method == "POST":
        data = urllib.parse.urlencode(params or {}).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"HTTP {e.code}: {err_body}") from e


def get_threads_user_id(access_token):
    data = threads_api_request(
        "me",
        params={"fields": "id,username", "access_token": access_token},
        method="GET",
    )
    return data["id"]


def send_threads(access_token, user_id, post):
    text = build_threads_text(post)
    # 1. 建立文字貼文容器
    created = threads_api_request(
        f"{user_id}/threads",
        params={
            "media_type": "TEXT",
            "text": text,
            "access_token": access_token,
        },
        method="POST",
    )
    creation_id = created["id"]

    # 等待伺服器處理容器後正式發布
    time.sleep(5)
    published = threads_api_request(
        f"{user_id}/threads_publish",
        params={
            "creation_id": creation_id,
            "access_token": access_token,
        },
        method="POST",
    )
    return published.get("id")


def send_discord(webhook_url, post):
    embed = {
        "title": post["title"],
        "url": post["url"],
        "description": post["description"][:300] if post["description"] else "點擊閱讀最新科技快訊深度解讀。",
        "color": 3718904,
        "footer": {
            "text": "科技脈動 TechPulse" + (f" ｜ {' · '.join(post['tags'])}" if post["tags"] else "")
        },
    }
    if post["image"].startswith("http"):
        embed["image"] = {"url": post["image"]}

    payload = json.dumps({
        "username": "科技脈動 TechPulse",
        "embeds": [embed],
    }).encode("utf-8")

    req = urllib.request.Request(
        webhook_url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "TechPulseNotifier/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status


def send_telegram(bot_token, chat_id, post):
    tag_prefix = f"【{html.escape(post['tags'][0])}】" if post["tags"] else ""
    safe_title = html.escape(post["title"])
    safe_desc = html.escape(post["description"])
    safe_url = html.escape(post["url"], quote=True)

    lines = [f"<b>{tag_prefix}{safe_title}</b>"]
    if safe_desc:
        lines.append(safe_desc)
    lines.append(f'🔗 <a href="{safe_url}">閱讀完整快訊</a>')

    payload = json.dumps({
        "chat_id": chat_id,
        "text": "\n\n".join(lines),
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }).encode("utf-8")

    api_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    req = urllib.request.Request(
        api_url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.status


def main():
    threads_token = os.environ.get("THREADS_ACCESS_TOKEN", "").strip()
    discord_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

    if not threads_token and not discord_url and not (tg_token and tg_chat):
        print("未設定任何推播 Secret（Threads / Discord / Telegram），略過推播步驟。")
        return

    new_files = get_newly_added_posts()
    if not new_files:
        print("本次沒有新增文章，略過推播。")
        return

    base_url = get_base_url()
    posts = [parse_post(f, base_url) for f in new_files]

    wait_until_live(posts[0]["url"])

    threads_user_id = None
    if threads_token:
        try:
            threads_user_id = get_threads_user_id(threads_token)
        except Exception as e:
            print(f"取得 Threads 帳號 ID 失敗（請檢查權杖是否過期或未接受測試邀請）：{e}")

    for post in posts:
        if threads_token and threads_user_id:
            try:
                post_id = send_threads(threads_token, threads_user_id, post)
                print(f"已推播至 Threads (ID: {post_id})：{post['title']}")
            except Exception as e:
                print(f"Threads 推播失敗 ({post['title']})：{e}")

        if discord_url:
            try:
                send_discord(discord_url, post)
                print(f"已推播至 Discord：{post['title']}")
            except Exception as e:
                print(f"Discord 推播失敗 ({post['title']})：{e}")

        if tg_token and tg_chat:
            try:
                send_telegram(tg_token, tg_chat, post)
                print(f"已推播至 Telegram：{post['title']}")
            except Exception as e:
                print(f"Telegram 推播失敗 ({post['title']})：{e}")

        time.sleep(3)


if __name__ == "__main__":
    main()
