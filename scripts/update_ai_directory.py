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
DIR_DATA_PATH = ROOT_DIR / "data" / "ai_directory.json"
DIR_PAGE_PATH = ROOT_DIR / "content" / "ai-tools.md"
CALC_DATA_PATH = ROOT_DIR / "data" / "ai_calculator.json"
CALC_PAGE_PATH = ROOT_DIR / "content" / "ai-calculator.md"
POSTS_DIR = ROOT_DIR / "content" / "posts"

TW_TZ = timezone(timedelta(hours=8))

# 與現有自動化流程一致的模型備援順序
FALLBACK_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash-lite",
]

VALID_TIERS = {"free", "oss", "paid"}


def is_number(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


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
    """嚴格驗證 ai_directory.json 結構，確保不破壞導覽頁建置與篩選"""
    if not isinstance(data, dict):
        return False, "根節點不是 JSON 物件"

    categories = data.get("categories")
    if not isinstance(categories, list) or len(categories) < 4:
        return False, "categories 欄位缺失或少於 4 項"
    cat_set = set()
    for c in categories:
        if not isinstance(c, str) or not c.strip():
            return False, "categories 含有空白項目"
        cat_set.add(c.strip())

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


def validate_calculator(data: object) -> tuple[bool, str]:
    """嚴格驗證 ai_calculator.json 結構與數值合理性，防止前端試算表出錯"""
    if not isinstance(data, dict):
        return False, "根節點不是 JSON 物件"

    fx = data.get("default_fx_twd")
    if not is_number(fx) or not (20.0 <= float(fx) <= 50.0):
        return False, f"default_fx_twd ({fx}) 超出合理台幣匯率區間"
    data["default_fx_twd"] = round(float(fx), 2)

    ratio = data.get("zh_char_to_token")
    if not is_number(ratio) or not (1.0 <= float(ratio) <= 3.0):
        return False, f"zh_char_to_token ({ratio}) 超出合理區間"
    data["zh_char_to_token"] = round(float(ratio), 2)

    api_models = data.get("api_models")
    if not isinstance(api_models, list) or len(api_models) < 6:
        return False, "api_models 欄位缺失或少於 6 項"
    for idx, m in enumerate(api_models):
        if not isinstance(m, dict):
            return False, f"api_models[{idx}] 不是物件"
        for k in ("name", "provider", "tier", "note"):
            if not isinstance(m.get(k), str) or not m[k].strip():
                return False, f"api_models[{idx}].{k} 缺失或為空"
        in_p = m.get("input_per_1m")
        out_p = m.get("output_per_1m")
        if not is_number(in_p) or not (0.0 <= float(in_p) <= 200.0):
            return False, f"api_models[{idx}].input_per_1m ({in_p}) 數值異常"
        if not is_number(out_p) or not (0.0 <= float(out_p) <= 500.0):
            return False, f"api_models[{idx}].output_per_1m ({out_p}) 數值異常"
        m["input_per_1m"] = round(float(in_p), 3)
        m["output_per_1m"] = round(float(out_p), 3)

    local_tiers = data.get("local_tiers")
    if not isinstance(local_tiers, list) or len(local_tiers) < 4:
        return False, "local_tiers 欄位缺失或少於 4 項"
    for idx, t in enumerate(local_tiers):
        if not isinstance(t, dict):
            return False, f"local_tiers[{idx}] 不是物件"
        for k in ("label", "examples", "use_case", "ollama_cmd"):
            if not isinstance(t.get(k), str) or not t[k].strip():
                return False, f"local_tiers[{idx}].{k} 缺失或為空"
        params = t.get("params")
        if not is_number(params) or not (1 <= float(params) <= 1000):
            return False, f"local_tiers[{idx}].params ({params}) 數值異常"
        t["params"] = int(round(float(params)))
        cmd = t["ollama_cmd"].strip()
        if not cmd.startswith("ollama run ") or "\n" in cmd or len(cmd) > 80:
            return False, f"local_tiers[{idx}].ollama_cmd ({cmd}) 格式不合法"
        t["ollama_cmd"] = cmd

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


def build_directory_prompt(current_data: dict, recent_headlines: list[str], ym_str: str) -> str:
    headlines_block = "\n".join(recent_headlines) if recent_headlines else "（無近期標題）"
    current_json = json.dumps(current_data, ensure_ascii=False, indent=2)

    return f"""你是台灣專業科技媒體《科技脈動 TechPulse》的主編，現在是 {ym_str}。
請校訂並更新下方這份常青 SEO 專頁資料檔（data/ai_directory.json），讓內容與目前最新的主流 AI 模型版本、免費額度現況及熱門工具保持同步。

【更新規則（務必嚴格遵守）】
1. 全文使用台灣繁體中文與台灣科技圈慣用語（例如：軟體、影片、算力、開源、本機）。
2. `updated` 必須固定設為 `"{ym_str}"`。
3. `models` 維持 6～7 個台灣讀者最常使用的主流模型家族（如 Google Gemini、OpenAI ChatGPT/GPT、Anthropic Claude、DeepSeek、Meta Llama、xAI Grok 等），將 `strength`、`free_tier`、`best_for` 更新為目前最新世代與實際特色，語句精煉不誇大。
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


def build_calculator_prompt(current_data: dict, recent_headlines: list[str], ym_str: str) -> str:
    headlines_block = "\n".join(recent_headlines) if recent_headlines else "（無近期標題）"
    current_json = json.dumps(current_data, ensure_ascii=False, indent=2)

    return f"""你是台灣專業科技媒體《科技脈動 TechPulse》的主編，現在是 {ym_str}。
請透過搜尋查核最新資訊，校訂並更新下方這份互動式計算機資料檔（data/ai_calculator.json），確保 API 費率、台幣匯率與本機開源大模型代表清單皆反映最新現況。

【更新規則（務必嚴格遵守）】
1. 全文使用台灣繁體中文與台灣科技圈慣用語。
2. `updated` 必須固定設為 `"{ym_str}"`。
3. `default_fx_twd` 請更新為目前接近市場行情的美元兌新台幣匯率數字（例如 32.5），`zh_char_to_token` 維持 `1.6`。
4. `api_models` 維持 8～10 個台灣開發者最常比較的代表性 API 模型（涵蓋 Google Gemini、OpenAI、Anthropic Claude、DeepSeek 等輕量、主力與旗艦級距）：
   - `input_per_1m` 與 `output_per_1m` 必須為純數字（單位：美元 / 百萬標準 Tokens，嚴禁加上 `$` 符號或文字）。
   - 若主流模型已換代（例如最新世代 Flash / GPT / Claude / DeepSeek），請更新名稱與對應官方標準單價；查不到確切新價時保留現有可靠參考值，勿憑空杜撰。
5. `local_tiers` 維持 5 個本機參數級距（約 4B、8B、14B、32B、70B）：
   - `params` 必須是純整數。
   - 更新 `examples` 與 `ollama_cmd` 為目前 Ollama 官方庫中最新且繁中表現優良的熱門開源模型（`ollama_cmd` 必須以 `"ollama run "` 開頭且為真實存在於 Ollama Library 的名稱）。
6. `faqs` 維持 4 題與 API 計費、Token 換算、Ollama 量化或顯卡／Mac 記憶體選擇相關的實用問答。
7. 僅輸出合法的純 JSON 物件，不要加任何前言、結語或額外說明文字。

【本站近期最新報導標題參考】
{headlines_block}

【目前現有資料檔（請以此為基礎校訂更新）】
{current_json}
"""


def generate_validated_json(client: genai.Client, prompt: str, validator_fn, label: str) -> dict:
    last_err = None

    for model_name in FALLBACK_MODELS:
        modes = [
            ("search", types.GenerateContentConfig(
                temperature=0.25,
                tools=[types.Tool(google_search=types.GoogleSearch())],
            )),
            ("json", types.GenerateContentConfig(
                temperature=0.25,
                response_mime_type="application/json",
            )),
        ]

        for mode_label, cfg in modes:
            try:
                print(f"[{label}] 嘗試模型 {model_name}（模式：{mode_label}）...")
                resp = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=cfg,
                )
                raw = getattr(resp, "text", None)
                if not raw:
                    raise ValueError("模型回傳空內容")

                parsed = extract_json_object(raw)
                ok, reason = validator_fn(parsed)
                if not ok:
                    raise ValueError(f"JSON 驗證未通過：{reason}")

                print(f"[{label}] 模型 {model_name}（{mode_label}）產出並驗證成功！")
                return parsed
            except Exception as e:
                last_err = e
                print(f"[{label}] 模型 {model_name}（{mode_label}）失敗：{e}", file=sys.stderr)
                time.sleep(2)

    raise RuntimeError(f"[{label}] 所有備援模型皆無法產出合法資料：{last_err}")


def update_page_front_matter(page_path: Path, now_tw: datetime, label: str) -> None:
    """跨年時自動更新標題年份，並寫入最新 lastmod 通知搜尋引擎"""
    if not page_path.is_file():
        return

    raw = page_path.read_text(encoding="utf-8")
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

    page_path.write_text(prefix + fm + suffix + body, encoding="utf-8")
    print(f"[{label}] 已更新 {page_path.relative_to(ROOT_DIR)}（lastmod {lastmod_str}）")


def run_directory_update(client: genai.Client, recent_headlines: list[str], now_tw: datetime, ym_str: str) -> bool:
    if not DIR_DATA_PATH.is_file():
        print(f"[AI-DIR] 略過：找不到 {DIR_DATA_PATH}", file=sys.stderr)
        return False

    current_data = json.loads(DIR_DATA_PATH.read_text(encoding="utf-8"))
    prompt = build_directory_prompt(current_data, recent_headlines, ym_str)
    updated_data = generate_validated_json(client, prompt, validate_directory, "AI-DIR")
    updated_data["updated"] = ym_str

    DIR_DATA_PATH.write_text(
        json.dumps(updated_data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"[AI-DIR] 已寫入 {DIR_DATA_PATH.relative_to(ROOT_DIR)}："
        f"{len(updated_data['models'])} 個模型、{len(updated_data['tools'])} 個工具、{len(updated_data['faqs'])} 題 FAQ"
    )
    update_page_front_matter(DIR_PAGE_PATH, now_tw, "AI-DIR")
    return True


def run_calculator_update(client: genai.Client, recent_headlines: list[str], now_tw: datetime, ym_str: str) -> bool:
    if not CALC_DATA_PATH.is_file():
        print(f"[AI-CALC] 略過：找不到 {CALC_DATA_PATH}", file=sys.stderr)
        return False

    current_data = json.loads(CALC_DATA_PATH.read_text(encoding="utf-8"))
    prompt = build_calculator_prompt(current_data, recent_headlines, ym_str)
    updated_data = generate_validated_json(client, prompt, validate_calculator, "AI-CALC")
    updated_data["updated"] = ym_str

    CALC_DATA_PATH.write_text(
        json.dumps(updated_data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"[AI-CALC] 已寫入 {CALC_DATA_PATH.relative_to(ROOT_DIR)}："
        f"匯率 {updated_data['default_fx_twd']}、{len(updated_data['api_models'])} 個 API 模型、{len(updated_data['local_tiers'])} 個本機級距"
    )
    update_page_front_matter(CALC_PAGE_PATH, now_tw, "AI-CALC")
    return True


def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("[ERROR] 未設定 GEMINI_API_KEY 環境變數", file=sys.stderr)
        sys.exit(1)

    now_tw = datetime.now(TW_TZ)
    ym_str = now_tw.strftime("%Y-%m")
    recent_headlines = collect_recent_ai_headlines(limit=20)
    client = genai.Client(api_key=api_key)

    results = {}
    for name, fn in (
        ("AI-DIR", run_directory_update),
        ("AI-CALC", run_calculator_update),
    ):
        try:
            results[name] = fn(client, recent_headlines, now_tw, ym_str)
        except Exception as e:
            results[name] = False
            print(f"::warning::[{name}] 更新失敗（不影響其他檔案）：{e}", file=sys.stderr)
        time.sleep(3)

    if not any(results.values()):
        print("::error::常青工具導覽與計算機資料皆未能成功更新", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
