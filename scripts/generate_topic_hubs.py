import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from google import genai
from google.genai import types

ROOT_DIR = Path(__file__).resolve().parent.parent
POSTS_DIR = ROOT_DIR / "content" / "posts"
TOPICS_CONTENT_DIR = ROOT_DIR / "content" / "topics"
OUTPUT_PATH = ROOT_DIR / "data" / "topic_hubs.json"

TW_TZ = timezone(timedelta(hours=8))

MODEL_CANDIDATES = [
    "gemini-3.5-flash-lite",
]

# 核心追蹤科技巨頭清單（關鍵字皆挑選無歧義詞，避免誤配）
TOPIC_CONFIGS = [
    {
        "slug": "nvidia",
        "name": "NVIDIA 輝達",
        "subtitle": "AI 算力霸主・GPU 架構、伺服器與供應鏈動態",
        "keywords": ["nvidia", "輝達", "黃仁勳", "blackwell", "rubin", "geforce", "cuda"],
    },
    {
        "slug": "tsmc",
        "name": "台積電 TSMC",
        "subtitle": "全球晶圓代工核心・先進製程、CoWoS 封裝與海外擴廠",
        "keywords": ["tsmc", "台積電", "魏哲家", "cowos", "先進封裝", "2奈米"],
    },
    {
        "slug": "openai",
        "name": "OpenAI",
        "subtitle": "前沿模型領航者・ChatGPT 演進、推理架構與商業布局",
        "keywords": ["openai", "chatgpt", "gpt-", "sam altman", "奧特曼", "sora"],
    },
    {
        "slug": "apple",
        "name": "Apple 蘋果",
        "subtitle": "端側生態與旗艦硬體・iPhone、Mac、系統更新與 AI 策略",
        "keywords": ["apple", "蘋果", "iphone", "ipad", "macbook", "macos", "airpods", "vision pro", "wwdc"],
    },
    {
        "slug": "google-ai",
        "name": "Google AI",
        "subtitle": "全棧 AI 生態系・Gemini 模型、DeepMind、TPU 與 Android 整合",
        "keywords": ["google", "gemini", "deepmind", "android", "pixel", "alphabet"],
    },
]


def discover_backup_models(client: genai.Client, primary_models: list[str], max_total: int = 4) -> list[str]:
    candidates = list(primary_models)
    skip_tokens = (
        "embedding", "imagen", "veo", "tts", "audio", "live", "image",
        "robotics", "computer-use", "deep-research", "aqa", "2.5", "1.5", "1.0",
    )
    try:
        found = []
        for m in client.models.list():
            name = str(getattr(m, "name", "") or "").replace("models/", "").strip()
            if not name.startswith("gemini-") or name in candidates:
                continue
            low = name.lower()
            if any(tok in low for tok in skip_tokens):
                continue
            actions = (
                getattr(m, "supported_actions", None)
                or getattr(m, "supported_generation_methods", None)
                or []
            )
            if actions and "generateContent" not in actions:
                continue
            found.append(name)
        found.sort(key=lambda x: ("flash" not in x.lower(), "lite" not in x.lower(), x))
        for name in found:
            if len(candidates) >= max_total:
                break
            candidates.append(name)
    except Exception as e:
        print(f"[TOPICS] 自動偵測備援模型略過：{e}")
    return candidates


def parse_front_matter(md_path: Path) -> dict | None:
    try:
        raw = md_path.read_text(encoding="utf-8", errors="ignore")[:2500]
    except Exception:
        return None

    if re.search(r"^\s*draft\s*:\s*true\b", raw, re.MULTILINE | re.IGNORECASE):
        return None

    t_match = re.search(r'^\s*title\s*:\s*"((?:[^"\\]|\\.)*)"\s*$', raw, re.MULTILINE)
    if not t_match:
        t_match = re.search(r"^\s*title\s*:\s*['\"]?(.+?)['\"]?\s*$", raw, re.MULTILINE)
    if not t_match:
        return None
    title = t_match.group(1).replace('\\"', '"').replace("\\\\", "\\").strip()

    d_match = re.search(r"^\s*date\s*:\s*['\"]?(\d{4}-\d{2}-\d{2})", raw, re.MULTILINE)
    if not d_match:
        return None
    date_str = d_match.group(1)

    desc_match = re.search(r'^\s*description\s*:\s*"((?:[^"\\]|\\.)*)"\s*$', raw, re.MULTILINE)
    desc = (
        desc_match.group(1).replace('\\"', '"').replace("\\\\", "\\").strip()
        if desc_match
        else ""
    )

    tags = []
    tags_inline = re.search(r"^\s*tags\s*:\s*(\[.*?\])\s*$", raw, re.MULTILINE)
    if tags_inline:
        try:
            parsed_tags = json.loads(tags_inline.group(1))
            if isinstance(parsed_tags, list):
                tags = [str(x).strip() for x in parsed_tags if str(x).strip()]
        except Exception:
            pass

    u_match = re.search(r'^\s*url\s*:\s*"?([^"\s]+)"?', raw, re.MULTILINE)
    s_match = re.search(r'^\s*slug\s*:\s*"?([^"\s]+)"?', raw, re.MULTILINE)
    if u_match:
        rel_path = u_match.group(1).strip()
    elif s_match:
        rel_path = f"/posts/{s_match.group(1).strip().lower()}/"
    else:
        rel_path = f"/posts/{md_path.stem.lower()}/"

    if not rel_path.startswith("/"):
        rel_path = "/" + rel_path
    if not rel_path.endswith("/"):
        rel_path += "/"

    return {
        "title": title,
        "description": desc,
        "date": date_str,
        "tags": tags,
        "path": rel_path,
    }


def collect_all_posts() -> list[dict]:
    posts = []
    if not POSTS_DIR.is_dir():
        return posts
    for md_path in POSTS_DIR.glob("*.md"):
        if md_path.name == "_index.md":
            continue
        item = parse_front_matter(md_path)
        if item:
            posts.append(item)
    posts.sort(key=lambda x: (x["date"], x["path"]), reverse=True)
    return posts


def match_topic_posts(all_posts: list[dict], keywords: list[str]) -> list[dict]:
    low_kws = [k.lower() for k in keywords]
    matched = []
    for p in all_posts:
        haystack = f"{p['title']} {' '.join(p['tags'])} {p['description']}".lower()
        if any(kw in haystack for kw in low_kws):
            matched.append(p)
    return matched


def extract_json_object(raw_text: str) -> dict:
    text = (raw_text or "").strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    return json.loads(text)


def build_fallback_topic_summary(cfg: dict, matched_posts: list[dict]) -> dict:
    """當 API 暫時無法回應時，直接以真實站內報導建立基礎時間軸，確保頁面永遠完整。"""
    if not matched_posts:
        return {
            "status": "持續追蹤中",
            "overview": f"目前持續監測 {cfg['name']} 最新產業與產品動態，將於新報導發布後自動補齊演進時間軸。",
            "timeline": [],
        }

    timeline = []
    for p in matched_posts[:5]:
        timeline.append({
            "date": p["date"],
            "milestone": p["title"][:42],
            "detail": (p["description"] or p["title"])[:90],
            "url": p["path"],
        })
    return {
        "status": "近期焦點追蹤" if len(matched_posts) >= 3 else "動態持續追蹤",
        "overview": f"站內已收錄 {len(matched_posts)} 篇 {cfg['name']} 相關報導，涵蓋最新技術進展、產品策略與供應鏈影響。",
        "timeline": timeline,
    }


def generate_topic_timeline(
    client: genai.Client,
    models_to_try: list[str],
    cfg: dict,
    recent_posts: list[dict],
    now_tw: datetime,
) -> dict | None:
    lines = []
    for idx, p in enumerate(recent_posts, start=1):
        lines.append(f"[{idx}] ({p['date']}) {p['title']} — {p['description'][:110]}")
    corpus = "\n".join(lines)
    max_nodes = min(6, len(recent_posts))

    prompt = f"""你是台灣專業科技媒體《科技脈動 TechPulse》的專題主編，今天是 {now_tw.strftime('%Y-%m-%d')}。
請根據下方站內關於「{cfg['name']}」的最新 {len(recent_posts)} 篇報導，整理一份精煉的「事件演進時間軸」。

【撰寫與驗證規則（務必嚴格遵守）】
1. 全文使用台灣繁體中文，所有節點與結論都必須忠於下方報導，嚴禁捏造清單以外的事件。
2. `status`：4～6 字的現階段動態標籤（例如「高熱度焦點」「策略轉折期」「穩健推進中」）。
3. `overview`：45～85 字的編輯室總評，點出 {cfg['name']} 近期最核心的脈絡與產業意義。
4. `timeline`：挑出最具代表性的 {max_nodes} 個關鍵時間點（依日期由**新到舊**排列，避免重複納入高度相似的同事件）：
   - `post_id`：對應下方清單的整數編號（1～{len(recent_posts)}）。
   - `milestone`：10～22 字精煉事件小標（直指核心結論）。
   - `detail`：28～55 字白話補充該事件的重要數據或影響。
5. 僅輸出純 JSON 物件，不要加任何前言或解說。

【JSON 格式】
{{
  "status": "高熱度焦點",
  "overview": "...",
  "timeline": [
    {{"post_id": 1, "milestone": "...", "detail": "..."}}
  ]
}}

【站內 {cfg['name']} 相關報導清單】
{corpus}
"""

    retry_waits = [10, 20]
    for model_name in models_to_try:
        max_attempts = len(retry_waits) + 1
        for attempt in range(1, max_attempts + 1):
            try:
                print(f"[TOPICS:{cfg['slug']}] 使用 {model_name} 彙整 {len(recent_posts)} 篇（第 {attempt}/{max_attempts} 次）...")
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.25,
                        response_mime_type="application/json",
                    ),
                )
                raw = getattr(resp, "text", None)
                if not raw:
                    raise ValueError("模型回傳空內容")
                parsed = extract_json_object(raw)

                status = str(parsed.get("status") or "").strip()[:10] or "持續追蹤中"
                overview = str(parsed.get("overview") or "").strip()[:150]
                raw_tl = parsed.get("timeline")
                if len(overview) < 12 or not isinstance(raw_tl, list) or not raw_tl:
                    raise ValueError("overview 或 timeline 缺失")

                seen_urls = set()
                timeline = []
                for node in raw_tl[:6]:
                    if not isinstance(node, dict):
                        continue
                    try:
                        pid = int(node.get("post_id"))
                    except (TypeError, ValueError):
                        continue
                    if not (1 <= pid <= len(recent_posts)):
                        continue
                    post = recent_posts[pid - 1]
                    if post["path"] in seen_urls:
                        continue
                    milestone = str(node.get("milestone") or "").strip()[:45]
                    detail = str(node.get("detail") or "").strip()[:100]
                    if not milestone or not detail:
                        continue
                    seen_urls.add(post["path"])
                    timeline.append({
                        "date": post["date"],
                        "milestone": milestone,
                        "detail": detail,
                        "url": post["path"],
                    })

                if not timeline:
                    raise ValueError("驗證後無有效時間軸節點")

                timeline.sort(key=lambda x: x["date"], reverse=True)
                print(f"[TOPICS:{cfg['slug']}] 成功產出 {len(timeline)} 個時間軸節點")
                return {
                    "status": status,
                    "overview": overview,
                    "timeline": timeline,
                }
            except Exception as e:
                err_msg = str(e)
                print(f"[TOPICS:{cfg['slug']}] 模型 {model_name} 失敗：{err_msg}", file=sys.stderr)
                if "404" in err_msg or "NOT_FOUND" in err_msg:
                    break
                if attempt < max_attempts:
                    wait_sec = retry_waits[attempt - 1]
                    time.sleep(wait_sec)
    return None


def sync_topic_markdown_pages(now_tw: datetime) -> None:
    """自動建立與更新 content/topics/ 下的總覽頁與各巨頭專頁 Front Matter。"""
    TOPICS_CONTENT_DIR.mkdir(parents=True, exist_ok=True)
    lastmod_str = now_tw.strftime("%Y-%m-%dT%H:%M:%S+08:00")

    index_md = (
        "---\n"
        'title: "重大科技專題追蹤：巨頭事件演進時間軸"\n'
        'description: "一站追蹤 NVIDIA 輝達、台積電 TSMC、OpenAI、Apple 蘋果與 Google AI 近 30 天關鍵大事記時間軸與站內深度解析全收錄。"\n'
        f"lastmod: {lastmod_str}\n"
        "ShowToc: false\n"
        "hidemeta: true\n"
        "comments: false\n"
        "---\n"
    )
    (TOPICS_CONTENT_DIR / "_index.md").write_text(index_md, encoding="utf-8")

    for cfg in TOPIC_CONFIGS:
        page_md = (
            "---\n"
            f'title: "{cfg["name"]} 專題追蹤：事件演進時間軸與最新報導"\n'
            f'description: "即時整理 {cfg["name"]}（{cfg["subtitle"]}）近期關鍵大事記時間軸，並完整彙整《科技脈動 TechPulse》所有相關快訊與產業解析。"\n'
            f'topic_key: "{cfg["slug"]}"\n'
            f"lastmod: {lastmod_str}\n"
            "ShowToc: false\n"
            "hidemeta: true\n"
            "comments: false\n"
            "---\n"
        )
        (TOPICS_CONTENT_DIR / f"{cfg['slug']}.md").write_text(page_md, encoding="utf-8")

    print(f"[TOPICS] 已同步 {len(TOPIC_CONFIGS) + 1} 個專題頁面至 content/topics/")


def main() -> None:
    now_tw = datetime.now(TW_TZ)
    all_posts = collect_all_posts()

    prev_map = {}
    if OUTPUT_PATH.is_file():
        try:
            old_payload = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
            for item in old_payload.get("topics", []):
                if isinstance(item, dict) and item.get("slug"):
                    prev_map[item["slug"]] = item
        except Exception:
            pass

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    client = genai.Client(api_key=api_key) if api_key else None
    models_to_try = discover_backup_models(client, MODEL_CANDIDATES) if client else []
    if models_to_try:
        print(f"[TOPICS] 本次啟用模型清單：{models_to_try}")

    cutoff_30d = (now_tw.date() - timedelta(days=30)).strftime("%Y-%m-%d")
    topics_out = []

    for cfg in TOPIC_CONFIGS:
        matched = match_topic_posts(all_posts, cfg["keywords"])
        recent_30d = [p for p in matched if p["date"] >= cutoff_30d]
        sample_for_ai = (recent_30d if len(recent_30d) >= 3 else matched)[:15]

        ai_result = None
        if client and sample_for_ai:
            ai_result = generate_topic_timeline(client, models_to_try, cfg, sample_for_ai, now_tw)
            time.sleep(3)

        if ai_result:
            summary_block = ai_result
        elif cfg["slug"] in prev_map and prev_map[cfg["slug"]].get("timeline"):
            summary_block = {
                "status": prev_map[cfg["slug"]].get("status", "持續追蹤中"),
                "overview": prev_map[cfg["slug"]].get("overview", ""),
                "timeline": prev_map[cfg["slug"]].get("timeline", []),
            }
        else:
            summary_block = build_fallback_topic_summary(cfg, matched)

        topics_out.append({
            "slug": cfg["slug"],
            "name": cfg["name"],
            "subtitle": cfg["subtitle"],
            "keywords": cfg["keywords"],
            "post_count": len(matched),
            "latest_date": matched[0]["date"] if matched else "",
            "status": summary_block["status"],
            "overview": summary_block["overview"],
            "timeline": summary_block["timeline"],
        })

    payload = {
        "updated": now_tw.strftime("%Y-%m-%d %H:%M"),
        "topics": topics_out,
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[TOPICS] 已寫入 {OUTPUT_PATH.relative_to(ROOT_DIR)}（共 {len(topics_out)} 個巨頭專題）")

    sync_topic_markdown_pages(now_tw)


if __name__ == "__main__":
    main()
