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
INDEXNOW_KEY = "4e8b2c9f1a6d4073b5e29f1c8a3d6e4b"
INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow"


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


def wait_until_live(url, max_wait_sec=180):
    """等待 Cloudflare Pages 部署生效，避免搜尋引擎先抓到 404。"""
    print(f"等待網站部署上線：{url}")
    deadline = time.time() + max_wait_sec
    while time.time() < deadline:
        try:
            req = urllib.request.Request(
                url,
                method="HEAD",
                headers={"User-Agent": "TechPulseIndexNow/1.0"},
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    print("新文章已確認上線，等待 5 秒後送出 IndexNow 通知...")
                    time.sleep(5)
                    return True
        except Exception:
            pass
        time.sleep(10)
    print("等待超時，直接送出 IndexNow 通知。")
    return False


def submit_indexnow(base_url, urls):
    host = urllib.parse.urlparse(base_url).netloc
    payload = {
        "host": host,
        "key": INDEXNOW_KEY,
        "keyLocation": f"{base_url}/{INDEXNOW_KEY}.txt",
        "urlList": urls,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        INDEXNOW_ENDPOINT,
        data=data,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "TechPulseIndexNow/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            print(f"IndexNow 提交通知成功（HTTP {resp.status}），共送出 {len(urls)} 個網址：")
            for u in urls:
                print(f"  - {u}")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        print(f"IndexNow 提交失敗（HTTP {e.code}）：{err_body}")
    except Exception as e:
        print(f"IndexNow 連線異常：{e}")


def main():
    new_files = get_newly_added_posts()
    if not new_files:
        print("本次沒有新增文章，略過 IndexNow 通知。")
        return

    base_url = get_base_url()
    post_urls = [
        f"{base_url}/posts/{os.path.splitext(os.path.basename(f))[0]}/"
        for f in new_files
    ]
    # 連同首頁一起提交，讓搜尋引擎同步更新首頁文章清單
    submit_urls = post_urls + [f"{base_url}/"]

    wait_until_live(post_urls[0])
    submit_indexnow(base_url, submit_urls)


if __name__ == "__main__":
    main()
