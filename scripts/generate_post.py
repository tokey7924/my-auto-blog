import difflib
import html
import json
import os
import random
import re
import time
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
import feedparser
from google import genai

try:
    import trafilatura
    from trafilatura.settings import use_config as trafilatura_use_config
except ImportError:
    trafilatura = None
    trafilatura_use_config = None

# 多來源 RSS 清單
RSS_FEEDS = [
    {"name": "TechNews 科技新報", "url": "https://technews.tw/feed/", "tag": "科技產業"},
    {"name": "INSIDE", "url": "https://www.inside.com.tw/feed/rss", "tag": "AI 趨勢"},
    {"name": "TechOrange 科技報橘", "url": "https://buzzorange.com/techorange/feed/", "tag": "AI 趨勢"},
    {"name": "iThome", "url": "https://www.ithome.com.tw/rss.xml", "tag": "軟體與資安"},
    {"name": "Cool3c 癮科技", "url": "https://feeds.feedburner.com/cool3c-show", "tag": "3C 科技"},
    {"name": "ETtoday 3C新聞", "url": "https://feeds.feedburner.com/ettoday/teck3c", "tag": "3C 科技"},
    {"name": "The Verge AI", "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "tag": "AI 外電"},
]

# 備用圖庫關鍵字（當主關鍵字找不到未用過圖片時隨機輪替）
FALLBACK_IMAGE_KEYWORDS = [
    "futuristic technology",
    "microchip circuit",
    "data center server",
    "modern tech workspace",
    "digital network abstract",
    "robotics engineering",
    "smartphone hardware",
    "cybersecurity code",
]

# 主力模型（啟動時會自動偵測並補入帳號目前可用的其他備援模型）
MODEL_CANDIDATES = [
    "gemini-3.5-flash-lite",
]

# 第一層硬過濾：明確促銷、團購、廣編、抽獎與非科技話題（命中標題直接略過）
HARD_PROMO_KEYWORDS = [
    "廣編", "業配", "團購", "限時特賣", "超值優惠", "折扣碼", "優惠碼",
    "買一送一", "免運", "領券", "下殺", "搶便宜", "必買清單", "好物推薦",
    "開箱抽獎", "抽獎活動", "省錢攻略", "高cp值登場", "特價只要", "限時下殺",
    "威力彩", "大樂透", "刮刮樂", "星座運勢", "生肖運勢",
]

# 第一層生活雜訊詞：若標題未同時包含科技核心詞則直接濾除
LIFESTYLE_NOISE_KEYWORDS = [
    "無印良品", "muji", "uniqlo", "ikea", "全聯", "好市多", "costco",
    "7-eleven", "7-11", "全家便利", "星巴克", "麥當勞", "肯德基", "手搖飲",
    "美食", "甜點", "零食", "飲料", "咖啡廳", "餐廳",
    "毛毯", "棉被", "枕頭", "保暖衣", "發熱衣", "羽絨衣", "穿搭", "外套",
    "彩妝", "保養品", "香水", "洗髮精", "球鞋", "背包", "行李箱",
    "雨傘", "保溫杯", "馬克杯", "衛生紙", "洗衣精", "除濕盒",
    "寵物", "貓砂", "旅遊", "飯店", "住宿", "機票", "出國必買",
]

# 科技核心救回詞（避免誤殺如「IKEA 推出 Matter 智慧感測器」等真正科技新聞）
TECH_RESCUE_KEYWORDS = [
    "ai", "人工智慧", "晶片", "半導體", "gpu", "npu", "伺服器", "算力",
    "機器人", "資安", "漏洞", "駭客", "演算法", "模型", "軟體", "作業系統",
    "app", "智慧家居", "matter", "電動車", "自駕", "5g", "6g", "雲端",
    "衛星", "量子", "眼鏡", "耳機", "手機", "筆電", "顯示卡", "處理器",
]

# 內鏈比對排除的泛用字詞，避免無關新聞誤配
INTERNAL_LINK_STOP_TOKENS = {
    "科技", "新聞", "快訊", "最新", "推出", "發布", "宣布", "公布", "正式",
    "市場", "產業", "公司", "企業", "台灣", "全球", "美國", "中國", "日本",
    "系統", "功能", "服務", "產品", "平台", "技術", "應用", "版本", "更新",
    "使用", "用戶", "消費者", "手機", "電腦", "模型", "人工", "智慧", "焦點",
    "週報", "本週", "整理", "分析", "觀察", "趨勢", "影響", "未來", "計畫",
    "new", "the", "for", "and", "with", "from", "that", "this", "will",
    "tech", "news", "update", "launch", "launches", "announces", "report",
}

HISTORY_FILE = "scripts/history.json"
POSTS_DIR = "content/posts"
MAX_POSTS_PER_RUN = 2       # 每次執行總共發幾篇
MAX_POSTS_PER_SOURCE = 1    # 單一來源每次最多發幾篇
CANDIDATES_PER_SOURCE = 3   # 每個來源最多收幾則進入主編候選池
MAX_TOTAL_CANDIDATES = 18   # 單次交給 AI 主編評估的最大候選數
RECENT_TITLE_LIMIT = 80     # 比對最近幾篇標題以防止撞題
RECENT_POST_SCAN_LIMIT = 80 # 內鏈候選掃描最近幾篇站內文章
MAX_SOURCE_CHARS = 4500     # 餵給 AI 的原文最大字數上限

# 備援排序權重（僅當所有 AI 模型都無法執行選題時使用）
TAG_FALLBACK_PRIORITY = {
    "AI 趨勢": 5,
    "AI 外電": 5,
    "科技產業": 4,
    "軟體與資安": 3,
    "3C 科技": 2,
}

client = genai.Client()  # 自動讀取環境變數 GEMINI_API_KEY


def discover_backup_models(primary_models, max_total=4):
    """自動向 API 查詢此金鑰目前可用的 Gemini 文字模型作為備援，避免寫死過期型號撞 404。"""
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

        # 優先排列 flash 系列，其次其他文字模型
        found.sort(key=lambda x: ("flash" not in x.lower(), "lite" not in x.lower(), x))
        for name in found:
            if len(candidates) >= max_total:
                break
            candidates.append(name)
    except Exception as e:
        print(f"自動偵測備援模型略過：{e}")
    return candidates


MODEL_CANDIDATES = discover_backup_models(MODEL_CANDIDATES)
print(f"本次啟用模型清單：{MODEL_CANDIDATES}")


def normalize_image_url(url):
    """移除網址參數，僅保留圖片主路徑以便精準比對是否重複。"""
    return str(url or "").split("?")[0].strip()


def optimize_unsplash_url(raw_url, width=1200, quality=78):
    """保留 Unsplash 官方追蹤參數，加上 WebP/AVIF 自動轉檔與精準寬度壓縮。"""
    if not raw_url or "images.unsplash.com" not in raw_url:
        return raw_url
    parsed = urllib.parse.urlsplit(raw_url)
    params = dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True))
    params["auto"] = "format"
    params["fit"] = "crop"
    params["w"] = str(width)
    params["q"] = str(quality)
    new_query = urllib.parse.urlencode(params)
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path
