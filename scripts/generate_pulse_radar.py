import json
import os
import re
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from google import genai
from google.genai import types

ROOT_DIR = Path(__file__).resolve().parent.parent
POSTS_DIR = ROOT_DIR / "content" / "posts"
OUTPUT_PATH = ROOT_DIR / "data" / "pulse_radar.json"

TW_TZ = timezone(timedelta(hours=8))

MODEL_CANDIDATES = [
    "gemini-3.5-flash-lite",
]

# 固定五維雷達軸線名稱（順序對應前端五角形頂點）
SECTOR_NAMES = [
    "AI 模型",
    "半導體算力",
    "消費 3C",
    "資安法規",
    "產業供應鏈",
]

VALID_SENTIMENTS = {"bullish", "neutral", "cautious"}
VALID_SIGNALS = {"opportunity", "risk", "trend"}

# 排除媒體來源名稱，僅統計純內容分類標籤
SOURCE_TAGS = {
    "TechNews 科技新報",
    "INSIDE",
    "TechOrange 科技報橘",
    "iThome",
    "Cool3c 癮科技",
    "ETtoday 3C新聞",
    "The Verge AI",
}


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


def collect_posts(now_tw: datetime) -> tuple[list[dict], list[dict], str]:
    """收集近 7 天文章（若不足 6 篇則自動補齊至最新 14 篇），並產出每日發文量統計。"""
    all_posts = []
    if POSTS_DIR.is_dir():
        for md_path in POSTS_DIR.glob("*.md"):
            if md_path.name == "_index.md":
                continue
            item = parse_front_matter(md_path)
            if item:
                all_posts.append(item)

    all_posts.sort(key=lambda x: (x["date"], x["path"]), reverse=True)

    today = now_tw.date()
    start_7d = today - timedelta(days=6)
    posts_7d = [p for p in all_posts if p["date"] >= start_7d.strftime("%Y-%m-%d")]

    if len(posts_7d) >= 6:
        target_posts = posts_7d[:36]
        period_label = f"近 7 天（{start_7d.strftime('%m/%d')} – {today.strftime('%m/%d')}）"
    else:
        target_posts = all_posts[:14]
        period_label = f"近期最新 {len(target_posts)} 篇快訊"

    # 近 7 日每日文章數（固定 7 根柱狀圖）
    date_counter = Counter(p["date"] for p in all_posts)
    daily_trend = []
    for offset in range(6, -1, -1):
        d = today - timedelta(days=offset)
        key = d.strftime("%Y-%m-%d")
        daily_trend.append({
            "date": d.strftime("%m/%d"),
            "count": int(date_counter.get(key, 0)),
        })

    return target_posts, daily_trend, period_label


def compute_category_share(posts: list[dict]) -> list[dict]:
    counter = Counter()
    for p in posts:
        for t in p.get("tags", []):
            if t not in SOURCE_TAGS:
                counter[t] += 1
    total = sum(counter.values()) or 1
    result = []
    for name, cnt in counter.most_common(5):
        result.append({
            "name": name,
            "count": int(cnt),
            "pct": max(1, int(round(cnt * 100 / total))),
        })
    return result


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


def clamp_int(val: object, lo: int, hi: int, default: int) -> int:
    try:
        n = int(round(float(val)))
        return max(lo, min(hi, n))
    except (TypeError, ValueError):
        return default


def sentiment_label_from_score(score: int) -> str:
    if score >= 75:
        return "正向擴張"
    if score >= 58:
        return "審慎樂觀"
    if score >= 42:
        return "中性觀望"
    return "風險警戒"


def build_prompt(posts: list[dict], now_tw: datetime) -> str:
    lines = []
    for idx, p in enumerate(posts, start=1):
        tags_str = " / ".join(t for t in p["tags"] if t not in SOURCE_TAGS) or "科技"
        desc_short = p["description"][:90]
        lines.append(f"[{idx}] ({p['date']} | {tags_str}) {p['title']} — {desc_short}")
    corpus = "\n".join(lines)

    return f"""你是台灣專業科技媒體《科技脈動 TechPulse》的數據主編，今天是 {now_tw.strftime('%Y-%m-%d')}。
請根據下方本站近期發布的 {len(posts)} 篇科技新聞，產出《科技脈動風向儀》的結構化情報數據。

【分析與輸出規則（務必嚴格遵守）】
1. 全文使用台灣繁體中文，所有評分與結論都必須忠於下方新聞清單，切勿捏造未出現的事件。
2. `sentiment_score`：0～100 的整數，代表目前科技產業整體情緒溫度（0=高度警戒保守、50=多空拉鋸觀望、100=突破創新高度樂觀）。
3. `sentiment_label`：4 個字的精煉定調（例如「審慎樂觀」「正向擴張」「中性觀望」「風險警戒」）。
4. `summary`：45～75 字的一句話總結，精準點出本週科技圈的核心主旋律。
5. `sectors`：必須嚴格依序輸出這 5 個領域，不可增刪改名：
   `["AI 模型", "半導體算力", "消費 3C", "資安法規", "產業供應鏈"]`
   每項包含 `name`、`score`（20～98 整數，反映新聞出現頻率與影響力）與 `note`（10～20 字精簡現況短評）。
6. `hot_topics`：挑出 6 個本週最具討論度的具體議題（由熱度高到低排序），每項包含：
   - `name`：6～14 字具體議題名稱（例如「AI 伺服器出口管制」「次世代旗艦手機規格戰」）。
   - `heat`：35～99 整數（熱度指標）。
   - `sentiment`：只能是 `"bullish"`（偏多突破）、`"neutral"`（中性演進）或 `"cautious"`（警戒風險）三選一。
   - `brief`：22～42 字白話解讀重點。
   - `post_id`：最能代表此議題的新聞編號（整數，必須存在於下方清單 1～{len(posts)}）。
7. `watch_signals`：列出 3 條「接下來關鍵觀察點」，每項包含：
   - `type`：只能是 `"opportunity"`（機會）、`"risk"`（風險）或 `"trend"`（趨勢）。
   - `title`：6～12 字小標。
   - `text`：25～48 字具體觀察說明。
8. 僅輸出純 JSON 物件，不要加任何前言或解說文字。

【JSON 格式範例】
{{
  "sentiment_score": 66,
  "sentiment_label": "審慎樂觀",
  "summary": "...",
  "sectors": [
    {{"name": "AI 模型", "score": 88, "note": "推理模型突破帶動企業導入"}},
    {{"name": "半導體算力", "score": 80, "note": "先進封裝與出口管制雙重拉鋸"}},
    {{"name": "消費 3C", "score": 68, "note": "新機外觀與端側隱私升級成焦點"}},
    {{"name": "資安法規", "score": 55, "note": "系統層級權限控管持續收緊"}},
    {{"name": "產業供應鏈", "score": 74, "note": "伺服器產能轉移歐美趨勢顯著"}}
  ],
  "hot_topics": [
    {{"name": "...", "heat": 94, "sentiment": "bullish", "brief": "...", "post_id": 1}}
  ],
  "watch_signals": [
    {{"type": "trend", "title": "...", "text": "..."}}
  ]
}}

【本站近期新聞清單】
{corpus}
"""


def validate_and_normalize(raw_data: object, posts: list[dict]) -> tuple[bool, str, dict]:
    if not isinstance(raw_data, dict):
        return False, "根節點非 JSON 物件", {}

    score = clamp_int(raw_data.get("sentiment_score"), 10, 95, 55)
    label = str(raw_data.get("sentiment_label") or "").strip() or sentiment_label_from_score(score)
    summary = str(raw_data.get("summary") or "").strip()
    if len(summary) < 15:
        return False, "summary 過短或缺失", {}

    # 強制對齊 5 大雷達軸線順序
    raw_sectors = raw_data.get("sectors")
    if not isinstance(raw_sectors, list) or len(raw_sectors) < 5:
        return False, "sectors 少於 5 項", {}
    sec_map = {}
    for s in raw_sectors:
        if isinstance(s, dict) and isinstance(s.get("name"), str):
            sec_map[s["name"].strip()] = s

    sectors = []
    for idx, fixed_name in enumerate(SECTOR_NAMES):
        src = sec_map.get(fixed_name)
        if src is None and idx < len(raw_sectors) and isinstance(raw_sectors[idx], dict):
            src = raw_sectors[idx]
        if not src:
            return False, f"缺少領域 {fixed_name}", {}
        sectors.append({
            "name": fixed_name,
            "score": clamp_int(src.get("score"), 20, 98, 55),
            "note": str(src.get("note") or "近期動態平穩發展").strip()[:40],
        })

    # 驗證熱門議題並將 post_id 轉為白名單真實站內網址
    raw_topics = raw_data.get("hot_topics")
    if not isinstance(raw_topics, list) or len(raw_topics) < 4:
        return False, "hot_topics 少於 4 項", {}

    topics = []
    for t in raw_topics[:6]:
        if not isinstance(t, dict):
            continue
        name = str(t.get("name") or "").strip()
        brief = str(t.get("brief") or "").strip()
        if not name or not brief:
            continue
        sent = str(t.get("sentiment") or "neutral").strip().lower()
        if sent not in VALID_SENTIMENTS:
            sent = "neutral"
        pid = clamp_int(t.get("post_id"), 1, len(posts), 1)
        matched_post = posts[pid - 1]
        topics.append({
            "name": name[:28],
            "heat": clamp_int(t.get("heat"), 25, 99, 70),
            "sentiment": sent,
            "brief": brief[:80],
            "related_title": matched_post["title"],
            "related_url": matched_post["path"],
        })

    if len(topics) < 4:
        return False, "有效 hot_topics 不足 4 項", {}
    topics.sort(key=lambda x: x["heat"], reverse=True)

    # 驗證觀察點
    raw_signals = raw_data.get("watch_signals")
    signals = []
    if isinstance(raw_signals, list):
        for sig in raw_signals[:3]:
            if not isinstance(sig, dict):
                continue
            st = str(sig.get("type") or "trend").strip().lower()
            if st not in VALID_SIGNALS:
                st = "trend"
            st_title = str(sig.get("title") or "").strip()
            st_text = str(sig.get("text") or "").strip()
            if st_title and st_text:
                signals.append({
                    "type": st,
                    "title": st_title[:24],
                    "text": st_text[:90],
                })

    if len(signals) < 2:
        return False, "watch_signals 不足 2 項", {}

    return True, "OK", {
        "sentiment_score": score,
        "sentiment_label": label[:8],
        "summary": summary[:140],
        "sectors": sectors,
        "hot_topics": topics,
        "watch_signals": signals,
    }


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
        print(f"[RADAR] 自動偵測備援模型略過：{e}")
    return candidates


def generate_ai_radar(client: genai.Client, posts: list[dict], now_tw: datetime) -> dict | None:
    prompt = build_prompt(posts, now_tw)
    retry_waits = [12, 25, 40]  # 遇 503/429 尖峰塞車時的退避等待秒數

    models_to_try = discover_backup_models(client, MODEL_CANDIDATES)
    print(f"[RADAR] 本次啟用模型清單：{models_to_try}")

    for model_name in models_to_try:
        max_attempts = len(retry_waits) + 1
        for attempt in range(1, max_attempts + 1):
            try:
                print(f"[RADAR] 使用模型 {model_name} 分析 {len(posts)} 篇站內快訊（第 {attempt}/{max_attempts} 次）...")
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
                ok, reason, normalized = validate_and_normalize(parsed, posts)
                if not ok:
                    raise ValueError(f"驗證未通過：{reason}")
                print(f"[RADAR] 模型 {model_name} 分析成功（情緒指數：{normalized['sentiment_score']}）")
                return normalized
            except Exception as e:
                err_msg = str(e)
                print(f"[RADAR] 模型 {model_name} 第 {attempt} 次失敗：{err_msg}", file=sys.stderr)
                if "404" in err_msg or "NOT_FOUND" in err_msg:
                    break
                if attempt < max_attempts:
                    wait_sec = retry_waits[attempt - 1]
                    print(f"[RADAR] 模型忙碌或暫時失敗，等待 {wait_sec} 秒後重試...")
                    time.sleep(wait_sec)
    return None


def main() -> None:
    now_tw = datetime.now(TW_TZ)
    posts, daily_trend, period_label = collect_posts(now_tw)
    if not posts:
        print("[RADAR] 找不到已發布文章，略過更新")
        return

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("::warning::[RADAR] 未設定 GEMINI_API_KEY，略過風向儀更新")
        return

    client = genai.Client(api_key=api_key)
    ai_data = generate_ai_radar(client, posts, now_tw)
    if not ai_data:
        print("::warning::[RADAR] 所有備援模型暫時無法更新風向儀，保留現有資料檔")
        return

    payload = {
        "updated": now_tw.strftime("%Y-%m-%d %H:%M"),
        "period_label": period_label,
        "analyzed_count": len(posts),
        "sentiment_score": ai_data["sentiment_score"],
        "sentiment_label": ai_data["sentiment_label"],
        "summary": ai_data["summary"],
        "sectors": ai_data["sectors"],
        "hot_topics": ai_data["hot_topics"],
        "watch_signals": ai_data["watch_signals"],
        "daily_trend": daily_trend,
        "category_share": compute_category_share(posts),
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[RADAR] 已更新 {OUTPUT_PATH.relative_to(ROOT_DIR)}（分析 {len(posts)} 篇，共 {len(payload['hot_topics'])} 大熱門議題）")


if __name__ == "__main__":
    main()
