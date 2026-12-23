#!/usr/bin/env python3
"""
自動抓取台灣 9 大 AI 供應鏈核心企業月營收（億元 TWD）
主來源：FinMind 公開介面（2015 年至今完整月營收，精準判定創歷史新高與近 12 月走勢）
備援源：TWSE 證交所 / TPEX 櫃買中心官方 OpenAPI（自動補齊當月最新公告）
輸出：data/tw_revenue.json
"""

import datetime
import json
import os
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

OUTPUT_PATH = os.path.join("data", "tw_revenue.json")
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

COMPANIES = [
    {
        "code": "2330",
        "ticker": "2330.TW",
        "market": "listed",
        "name": "台積電",
        "role": "先進製程 ＆ CoWoS 封裝",
        "driver": "受惠 AI GPU 與雲端自研 ASIC 雙線滿載，3nm／2nm 與 CoWoS 擴產直接驅動營收規模。",
        "glossary": "cowos",
    },
    {
        "code": "2317",
        "ticker": "2317.TW",
        "market": "listed",
        "name": "鴻海",
        "role": "旗艦 AI 機櫃整機組裝",
        "driver": "掌握高密度液冷 AI 機櫃主力份額，隨北美四大 CSP 資本支出拉升推升雲端網路占比。",
        "glossary": "liquid-cooling",
    },
    {
        "code": "2382",
        "ticker": "2382.TW",
        "market": "listed",
        "name": "廣達",
        "role": "雲端 AI 伺服器主力代工",
        "driver": "深度綁定北美超大型資料中心客戶，高單價液冷機櫃放量成為營收年增核心引擎。",
        "glossary": "liquid-cooling",
    },
    {
        "code": "6669",
        "ticker": "6669.TW",
        "market": "listed",
        "name": "緯穎",
        "role": "純雲端 AI 伺服器 ODM",
        "driver": "高純度服務 Meta、微軟與 AWS，同時受惠旗艦 GPU 機櫃與雲端自研 ASIC 伺服器放量。",
        "glossary": "asic",
    },
    {
        "code": "3711",
        "ticker": "3711.TW",
        "market": "listed",
        "name": "日月光投控",
        "role": "先進封裝與高階測試",
        "driver": "承接 CoWoS 後段封測外溢與 FOCoS 訂單，高階 AI 晶片測試稼動率與毛利同步走升。",
        "glossary": "cowos",
    },
    {
        "code": "2308",
        "ticker": "2308.TW",
        "market": "listed",
        "name": "台達電",
        "role": "高瓦數電源、BBU 與液冷",
        "driver": "單機櫃功耗跨過百千瓦門檻，高壓直流電源、BBU 備援電池與液冷 CDU 出貨同步加速。",
        "glossary": "bbu",
    },
    {
        "code": "3017",
        "ticker": "3017.TW",
        "market": "listed",
        "name": "奇鋐",
        "role": "水冷板與液冷散熱龍頭",
        "driver": "掌握水冷板、分歧管到快接頭完整產能，隨新世代高瓦數晶片全面液冷化推升營收創高。",
        "glossary": "cdu",
    },
    {
        "code": "5274",
        "ticker": "5274.TWO",
        "market": "otc",
        "name": "信驊",
        "role": "伺服器 BMC 管理晶片霸主",
        "driver": "全球市占逾七成，AI 伺服器單櫃 BMC 用量翻倍，營收曲線堪稱全球伺服器出貨晴雨表。",
        "glossary": "bmc",
    },
    {
        "code": "2345",
        "ticker": "2345.TW",
        "market": "listed",
        "name": "智邦",
        "role": "800G AI 資料中心交換器",
        "driver": "受惠萬卡級 AI 叢集高速東西向網路升級，800G 白牌交換器與 AI 加速卡模組需求強勁。",
        "glossary": "optical-transceiver",
    },
]


def http_get_json(url, timeout=20, allow_insecure_fallback=False):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, ssl.SSLError):
        if not allow_insecure_fallback:
            raise
        ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))


def parse_float(val):
    if val is None:
        return None
    s = str(val).strip().replace(",", "").replace("%", "")
    if not s or s.upper() in ("N/A", "NULL", "-", "--"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def fetch_finmind_revenue(stock_code, token=""):
    """回傳 {(year, month): revenue_ntd}"""
    params = {
        "dataset": "TaiwanStockMonthRevenue",
        "data_id": stock_code,
        "start_date": "2015-01-01",
    }
    if token:
        params["token"] = token
    url = "https://api.finmindtrade.com/api/v4/data?" + urllib.parse.urlencode(params)
    data = http_get_json(url, timeout=20)
    rows = data.get("data") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        return {}

    monthly = {}
    for r in rows:
        try:
            y = int(r.get("revenue_year"))
            m = int(r.get("revenue_month"))
            rev = float(r.get("revenue"))
            if y >= 2010 and 1 <= m <= 12 and rev > 0:
                monthly[(y, m)] = rev
        except (TypeError, ValueError):
            continue
    return monthly


def fetch_official_latest_map():
    """從證交所與櫃買中心官方 OpenAPI 抓最新單月營收作為備援／補齊"""
    result = {}
    endpoints = [
        "https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
        "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O",
    ]
    target_codes = {c["code"] for c in COMPANIES}

    for ep in endpoints:
        try:
            rows = http_get_json(ep, timeout=25, allow_insecure_fallback=True)
            if not isinstance(rows, list):
                continue
            for r in rows:
                code = str(r.get("公司代號", "")).strip()
                if code not in target_codes:
                    continue
                ym_raw = str(r.get("資料年月", "")).strip()
                if len(ym_raw) < 4 or not ym_raw.isdigit():
                    continue
                roc_year = int(ym_raw[:-2])
                month = int(ym_raw[-2:])
                year = roc_year + 1911
                rev_k = parse_float(r.get("營業收入-當月營收"))
                if not rev_k or rev_k <= 0 or not (1 <= month <= 12):
                    continue
                result[code] = {
                    "ym_tuple": (year, month),
                    "revenue_ntd": rev_k * 1000.0,
                    "mom": parse_float(r.get("營業收入-上月比較增減(%)")),
                    "yoy": parse_float(r.get("營業收入-去年同月增減(%)")),
                    "ytd_yoy": parse_float(r.get("累計營業收入-前期比較增減(%)")),
                }
        except Exception as exc:
            print(f"[warn] 官方 OpenAPI 抓取失敗 ({ep}): {exc}")

    return result


def prev_ym(y, m):
    return (y - 1, 12) if m == 1 else (y, m - 1)


def build_company_entry(meta, monthly_ntd, official_patch=None, prev_existing=None):
    # 若既有 JSON 有歷史紀錄，先併入避免漏月
    merged = {}
    if prev_existing and isinstance(prev_existing.get("history"), list):
        for h in prev_existing["history"]:
            ym_str = str(h.get("ym", ""))
            rev_yi = parse_float(h.get("rev"))
            if len(ym_str) == 7 and "-" in ym_str and rev_yi:
                y, m = int(ym_str[:4]), int(ym_str[5:7])
                merged[(y, m)] = rev_yi * 1e8

    merged.update(monthly_ntd)

    if official_patch:
        ym_t = official_patch["ym_tuple"]
        if ym_t not in merged:
            merged[ym_t] = official_patch["revenue_ntd"]

    if not merged:
        return prev_existing

    sorted_keys = sorted(merged.keys())
    latest_y, latest_m = sorted_keys[-1]
    latest_rev = merged[(latest_y, latest_m)]

    # 歷史最高判定（至少要有 24 個月以上基準才標記創歷史新高）
    all_max = max(merged.values())
    prior_max = max((v for k, v in merged.items() if k != (latest_y, latest_m)), default=0.0)
    is_record_high = len(merged) >= 24 and latest_rev >= all_max and latest_rev > prior_max

    def calc_pct(cur, ref):
        if ref and ref > 0:
            return round(((cur - ref) / ref) * 100.0, 2)
        return None

    # 整理近 12 個月序列
    last_12_keys = sorted_keys[-12:]
    history = []
    for y, m in last_12_keys:
        rev = merged[(y, m)]
        pm = merged.get(prev_ym(y, m))
        ly = merged.get((y - 1, m))
        mom = calc_pct(rev, pm)
        yoy = calc_pct(rev, ly)

        # 若該月正好是官方備援補進且缺少前月／去年同期，沿用官方計算值
        if official_patch and (y, m) == official_patch["ym_tuple"]:
            if mom is None and official_patch["mom"] is not None:
                mom = round(official_patch["mom"], 2)
            if yoy is None and official_patch["yoy"] is not None:
                yoy = round(official_patch["yoy"], 2)

        history.append(
            {
                "ym": f"{y}-{m:02d}",
                "rev": round(rev / 1e8, 2),
                "mom": mom,
                "yoy": yoy,
            }
        )

    # 計算今年累計營收與累計年增率（YTD YoY）
    ytd_cur_list = [merged.get((latest_y, m)) for m in range(1, latest_m + 1)]
    ytd_prev_list = [merged.get((latest_y - 1, m)) for m in range(1, latest_m + 1)]
    ytd_rev_yi = None
    ytd_yoy = None
    if all(v is not None for v in ytd_cur_list):
        ytd_cur_sum = sum(ytd_cur_list)
        ytd_rev_yi = round(ytd_cur_sum / 1e8, 2)
        if all(v is not None for v in ytd_prev_list):
            ytd_prev_sum = sum(ytd_prev_list)
            ytd_yoy = calc_pct(ytd_cur_sum, ytd_prev_sum)

    if ytd_yoy is None and official_patch and (latest_y, latest_m) == official_patch["ym_tuple"]:
        if official_patch["ytd_yoy"] is not None:
            ytd_yoy = round(official_patch["ytd_yoy"], 2)

    latest_row = history[-1]
    return {
        "code": meta["code"],
        "ticker": meta["ticker"],
        "name": meta["name"],
        "role": meta["role"],
        "driver": meta["driver"],
        "glossary": meta["glossary"],
        "latest": {
            "ym": latest_row["ym"],
            "rev": latest_row["rev"],
            "mom": latest_row["mom"],
            "yoy": latest_row["yoy"],
            "ytd_rev": ytd_rev_yi,
            "ytd_yoy": ytd_yoy,
            "is_record_high": is_record_high,
        },
        "history": history,
    }


def main():
    token = os.environ.get("FINMIND_TOKEN", "").strip()

    existing_by_code = {}
    if os.path.exists(OUTPUT_PATH):
        try:
            with open(OUTPUT_PATH, "r", encoding="utf-8") as f:
                old_doc = json.load(f)
                for c in old_doc.get("companies", []):
                    if c and c.get("code"):
                        existing_by_code[c["code"]] = c
        except Exception:
            pass

    official_map = fetch_official_latest_map()
    print(f"[info] 官方 OpenAPI 取得 {len(official_map)} 家最新營收快訊")

    out_companies = []
    finmind_ok = 0

    for meta in COMPANIES:
        code = meta["code"]
        monthly = {}
        try:
            monthly = fetch_finmind_revenue(code, token=token)
            if monthly:
                finmind_ok += 1
                print(f"[ok] FinMind {code} {meta['name']}: {len(monthly)} 個月歷史")
        except Exception as exc:
            print(f"[warn] FinMind {code} 抓取失敗: {exc}")

        entry = build_company_entry(
            meta=meta,
            monthly_ntd=monthly,
            official_patch=official_map.get(code),
            prev_existing=existing_by_code.get(code),
        )
        if entry:
            out_companies.append(entry)
        time.sleep(0.35)

    if not out_companies:
        raise SystemExit("無法取得任何台廠月營收資料，中止寫入以保護現有檔案。")

    latest_months = [c["latest"]["ym"] for c in out_companies if c.get("latest", {}).get("ym")]
    latest_month = max(latest_months) if latest_months else ""

    tw_now = datetime.datetime.utcnow() + datetime.timedelta(hours=8)
    payload = {
        "updatedAt": tw_now.strftime("%Y-%m-%d %H:%M"),
        "latestMonth": latest_month,
        "source": "finmind+twse_tpex" if finmind_ok > 0 else "twse_tpex_only",
        "companies": out_companies,
    }

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"[done] 已寫入 {len(out_companies)} 家台廠月營收至 {OUTPUT_PATH}（最新月份：{latest_month}）")


if __name__ == "__main__":
    main()
