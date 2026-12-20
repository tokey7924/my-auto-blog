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
DATA_PATH = ROOT_DIR / "data" / "ai_directory.json"
PAGE_PATH = ROOT_DIR / "content" / "ai-tools.md"
POSTS_DIR = ROOT_DIR / "content" / "posts"

TW_TZ = timezone(timedelta(hours=8))

# 與現有自動化流程一致的模型備援順序
FALLBACK_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash-lite",
]

VALID_TIERS = {"free", "oss", "paid"}


def collect_recent_ai_headlines(limit: int = 20) -> list[str]:
    """讀取站內最新文章標題作為近況參考，讓常青頁與近期快訊同步"""
    if not POSTS_DIR.is_dir():
        return []

    records = []
    for md_path in POSTS_DIR.glob("*.md"):
        if md_path.name == "_index.md":
            continue
        try:
            head = md_path.read_text(encoding="utf-8", errors="ignore")[:1500]
        except Exception:
            continue
        tm = re.search(r'^\s*title\s*[:=]\s*["\']?(.+?)["\']?\s*$', head, re.MULTILINE)
        dm = re.search(r'^\s*date\s*[:=]\s*["\']?(\d{4}-\d{2}-\d{2})', head, re.MULTILINE)
        if tm:
            date_str = dm.group(1) if dm else "0000-00-00"
            records.append((date_str, tm.group(1).strip()))

    records.sort(key=lambda x: x[0], reverse=True)
    return [f"- [{d}] {t}" for d, t in records[:limit]]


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


def is_valid_https_url(url: object) -> bool:
    return isinstance(url, str) and url.startswith("https://") and len(url) <= 200 and " " not in url


def validate_directory(data: object) -> tuple[bool, str]:
    """嚴格驗證 JSON 結構，確保絕對不會破壞 Hugo 建置或頁面排版"""
    if not isinstance(data, dict):
        return False, "根節點不是 JSON 物件"

    # 1. categories
    categories = data.get("categories")
    if not isinstance(categories, list) or len(categories) < 4:
        return False, "categories 欄位缺失或少於 4 項"
    cat_set = set()
    for c in categories:
        if not isinstance(c, str) or not c.strip():
            return False, "categories 含有空白項目"
        cat_set.add(c.strip())

    # 2. models
    models = data.get("models")
    if not isinstance(models, list) or len(models) < 5:
        return False, "models 欄位缺失或少於 5 項"
    for idx, m in enumerate(models):
        if not isinstance(m, dict):
            return False, f"models[{idx}] 不是物件"
        for k in ("name", "provider", "strength", "free_tier", "best_for"):
            if not isinstance(m.get(k), str) or not m[k].strip():
                return False, f"models[{idx}].{k} 缺失或為空"
        if not is_valid_https_url(m.get("url")):
            return False, f"models[{idx}].url 非合法 https 網址"

    # 3. tools
    tools = data.get("tools")
    if not isinstance(tools, list) or len(tools) < 10:
        return False, "tools 欄位缺失或少於 10 項"
    for idx, t in enumerate(tools):
        if not isinstance(t, dict):
            return False, f"tools[{idx}] 不是物件"
        for k in ("name", "category", "tier_label", "desc"):
            if not isinstance(t.get(k), str) or not t[k].strip():
                return False, f"tools[{idx}].{k} 缺失或為空"
        if t["category"] not in cat_set:
            return False, f"tools[{idx}].category ({t['category']}) 不在 categories 清單內"
        if t.get("tier") not in VALID_TIERS:
            return False, f"tools[{idx}].tier ({t.get('tier')}) 必須是 free / oss / paid"
        tags = t.get("tags")
        if not isinstance(tags, list) or not (1 <= len(tags) <= 5) or not all(isinstance(x, str) and x.strip() for x in tags):
            return False, f"tools[{idx}].tags 格式不符"
        if not is_valid_https_url(t.get("url")):
            return False, f"tools[{idx}].url 非合法 https 網址"

    # 4. faqs
    faqs = data.get("faqs")
    if not isinstance(faqs, list) or len(faqs) < 3:
        return False, "faqs 欄位缺失或少於 3 題"
    for idx, f in enumerate(faqs):
        if not isinstance(f, dict):
            return False, f"faqs[{idx}] 不是物件"
        if not isinstance(f.get("q"), str) or not f["q"].strip():
            return False, f"faqs[{idx}].q 缺失"
        if not isinstance(f.get("a"), str) or not f["a"].strip():
            return False, f"faqs[{idx}].a 缺失"

    return True, "OK"


def build_prompt(current_data: dict, recent_headlines: list[str], ym_str: str) -> str:
    headlines_block = "\n".join(recent_headlines) if recent_headlines else "（無近期標題）"
    current_json = json.dumps(current_data, ensure_ascii=False, indent=2)

    return f"""你是台灣專業科技媒體《科技脈動 TechPulse》的主編，現在是 {ym_str}。
請校訂並更新下方這份常青 SEO 專頁資料檔（data/ai_directory.json），讓內容與目前最新的主流 AI 模型版本、免費額度現況及熱門工具保持同步。

【更新規則（務必嚴格遵守）】
1. 全文使用台灣繁體中文與台灣科技圈慣用語（例如：軟體、影片、算力、開源、本機）。
2. `updated` 必須固定設為 `"{ym_str}"`。
3. `models` 維持 6～7 個台灣讀者最常使用的主流模型家族（如 Google Gemini、OpenAI ChatGPT/GPT、Anthropic Claude、DeepSeek、Meta Llama、xAI Grok 等），請將 `strength`、`free_tier`、`best_for` 更新為目前最新世代與實際特色，語句精煉不誇大。
4. `categories` 維持這 6 個分類名稱不變：`["對話與寫作", "搜尋與研究", "程式開發", "圖像與設計", "影音與語音", "本機與開源"]`。
5. `tools` 維持 14～16 個高實用度工具：
   - 保留核心主流工具並更新過時描述，可適度替換或新增 1～2 個近期爆紅且穩定的工具。
   - 每個工具的 `category` 必須完全符合上述 6 個分類之一。
   - `tier` 只能是 `"free"`、`"oss"` 或 `"paid"` 三選一。
   - `tags` 維持 2～3 個簡短關鍵字（不含 `#` 符號）。
   - 所有 `url` 必須是真實存在的官方 `https://` 網址，嚴禁編造或猜測網址。
6. `faqs` 維持 4 題貼近台灣新手與進階用戶搜尋意圖的實用問答，回答客觀中立、避免寫死容易過期的精確價格數字。
7. 僅輸出合法的純 JSON 物件，不要加任何前言、結語或額外說明文字。

【本站近期最新報導標題參考】
{headlines_block}

【目前現有資料檔（請以此為基礎校訂更新）】
{current_json}
"""


def generate_updated_directory(client: genai.Client, prompt: str) -> dict:
    last_err = None

    for model_name in FALLBACK_MODELS:
        # 優先嘗試：啟用 Google Search 連網查核最新模型與工具資訊
        modes = [
            ("search", types.GenerateContentConfig(
                temperature=0.3,
                tools=[types.Tool(google_search=types.GoogleSearch())],
            )),
            ("json", types.GenerateContentConfig(
                temperature=0.3,
                response_mime_type="application/json",
            )),
        ]

        for mode_label, cfg in modes:
            try:
                print(f"[AI-DIR] 嘗試模型 {model_name}（模式：{mode_label}）...")
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=cfg,
                )
                raw = getattr(resp, "text", None)
                if not raw:
                    raise ValueError("模型回傳空內容")

                parsed = extract_json_object(raw)
                ok, reason = validate_directory(parsed)
                if not ok:
                    raise ValueError(f"JSON 驗證未通過：{reason}")

                print(f"[AI-DIR] 模型 {model_name}（{mode_label}）產出並驗證成功！")
                return parsed
            except Exception as e:
                last_err = e
                print(f"[AI-DIR] 模型 {model_name}（{mode_label}）失敗：{e}", file=sys.stderr)
                time.sleep(2)

    raise RuntimeError(f"所有備援模型皆無法產出合法資料：{last_err}")


def update_page_front_matter(now_tw: datetime) -> None:
    """跨年時自動更新標題年份，並寫入最新 lastmod 通知搜尋引擎"""
    if not PAGE_PATH.is_file():
        return

    raw = PAGE_PATH.read_text(encoding="utf-8")
    m = re.match(r"^(---\r?\n)(.*?)(\r?\n---)(.*)$", raw, re.DOTALL)
    if not m:
        return

    prefix, fm, suffix, body = m.groups()
    year_str = now_tw.strftime("%Y")
    lastmod_str = now_tw.strftime("%Y-%m-%dT%H:%M:%S+08:00")

    # 若標題開頭為 20xx 年份，自動更新為今年
    fm = re.sub(
        r'^(title:\s*["\']?)20\d{2}',
        rf"\g<1>{year_str}",
        fm,
        count=1,
        flags=re.MULTILINE,
    )

    if re.search(r"^lastmod\s*:", fm, re.MULTILINE):
        fm = re.sub(
            r"^lastmod\s*:.*$",
            f"lastmod: {lastmod_str}",
            fm,
            count=1,
            flags=re.MULTILINE,
        )
    else:
        fm = re.sub(
            r"^(title\s*:.*)$",
            rf"\1\nlastmod: {lastmod_str}",
            fm,
            count=1,
            flags=re.MULTILINE,
        )

    PAGE_PATH.write_text(prefix + fm + suffix + body, encoding="utf-8")
    print(f"[AI-DIR] 已更新 {PAGE_PATH.relative_to(ROOT_DIR)}（年份 {year_str} / lastmod {lastmod_str}）")


def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("[AI-DIR] 錯誤：未設定 GEMINI_API_KEY 環境變數", file=sys.stderr)
        sys.exit(1)

    if not DATA_PATH.is_file():
        print(f"[AI-DIR] 錯誤：找不到現有資料檔 {DATA_PATH}", file=sys.stderr)
        sys.exit(1)

    current_data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    now_tw = datetime.now(TW_TZ)
    ym_str = now_tw.strftime("%Y-%m")

    recent_headlines = collect_recent_ai_headlines(limit=20)
    prompt = build_prompt(current_data, recent_headlines, ym_str)

    client = genai.Client(api_key=api_key)
    updated_data = generate_updated_directory(client, prompt)
    updated_data["updated"] = ym_str

    DATA_PATH.write_text(
        json.dumps(updated_data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"[AI-DIR] 已寫入 {DATA_PATH.relative_to(ROOT_DIR)}："
        f"{len(updated_data['models'])} 個模型、{len(updated_data['tools'])} 個工具、{len(updated_data['faqs'])} 題 FAQ"
    )

    update_page_front_matter(now_tw)


if __name__ == "__main__":
    main()
