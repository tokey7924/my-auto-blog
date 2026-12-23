const CACHE_TTL_SECONDS = 90;
const CACHE_KEY_URL = "https://techpulsetw.com/__internal_cache/api-metals-v1";
const MAX_SUBREQUESTS = 44;

const BROWSER_UA =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

const TROY_OZ_GRAMS = 31.1034768;
const TAIWAN_QIAN_GRAMS = 3.75; // 台灣 1 台錢 = 3.75 公克
const LB_PER_METRIC_TON = 2204.62262;

const METALS_LIST = [
  // 貴金屬期貨（Precious Metals）
  {
    symbol: "GC=F", code: "XAU", name: "黃金", en: "Gold Futures", group: "precious",
    unit: "USD / 盎司", kind: "期貨", tag: "避險之王",
    techUse: "半導體封裝打線、高可靠度金手指與央行外匯儲備核心。",
    url: "https://finance.yahoo.com/quote/GC%3DF/"
  },
  {
    symbol: "SI=F", code: "XAG", name: "白銀", en: "Silver Futures", group: "precious",
    unit: "USD / 盎司", kind: "期貨", tag: "導電與貴金屬",
    techUse: "金屬中導電與導熱率第一，廣泛用於 AI 伺服器高頻 PCB、太陽能漿料與電動車。",
    url: "https://finance.yahoo.com/quote/SI%3DF/"
  },
  {
    symbol: "PL=F", code: "XPT", name: "白金（鉑金）", en: "Platinum Futures", group: "precious",
    unit: "USD / 盎司", kind: "期貨", tag: "工業貴金屬",
    techUse: "氫能燃料電池催化劑、精密感測器與硬碟磁性塗層關鍵材料。",
    url: "https://finance.yahoo.com/quote/PL%3DF/"
  },
  {
    symbol: "PA=F", code: "XPD", name: "鈀金", en: "Palladium Futures", group: "precious",
    unit: "USD / 盎司", kind: "期貨", tag: "電鍍與觸媒",
    techUse: "多層陶瓷電容（MLCC）、半導體封裝鍍層與車用觸媒轉化器原料。",
    url: "https://finance.yahoo.com/quote/PA%3DF/"
  },

  // 工業與算力基礎金屬期貨（Industrial Metals）
  {
    symbol: "HG=F", code: "CU", name: "銅", en: "Copper Futures", group: "industrial",
    unit: "USD / 磅", kind: "期貨", tag: "AI 電網與液冷",
    techUse: "AI 資料中心高速銅纜、水冷板、配電匯流排與全球電網升級不可替代的「算力血液」。",
    url: "https://finance.yahoo.com/quote/HG%3DF/"
  },
  {
    symbol: "ALI=F", code: "AL", name: "鋁", en: "Aluminum Futures", group: "industrial",
    unit: "USD / 公噸", kind: "期貨", tag: "機殼與散熱",
    techUse: "伺服器機櫃框架、高效率散熱鰭片、輕量化電動車與高壓輸電線核心金屬。",
    url: "https://finance.yahoo.com/quote/ALI%3DF/"
  },
  {
    symbol: "HRC=F", code: "STEEL", name: "熱軋鋼捲", en: "US HRC Steel", group: "industrial",
    unit: "USD / 短噸", kind: "期貨", tag: "機房鋼構基建",
    techUse: "超大型 AI 資料中心廠房鋼骨、機架結構與變電設施建置景氣先行指標。",
    url: "https://finance.yahoo.com/quote/HRC%3DF/"
  },

  // AI 能源與戰略關鍵金屬指標（ETF 追蹤代理）
  {
    symbol: "URA", code: "URANIUM", name: "鈾礦（核電金屬）", en: "Global X Uranium ETF", group: "tech",
    unit: "USD / 股 (ETF)", kind: "追蹤指標", tag: "AI 核能供電",
    techUse: "北美雲端巨頭為百兆瓦級 AI 園區鎖定零碳基載電力，直接引爆核能與鈾燃料需求。",
    url: "https://finance.yahoo.com/quote/URA/"
  },
  {
    symbol: "REMX", code: "REE", name: "稀土與戰略金屬", en: "VanEck Rare Earth ETF", group: "tech",
    unit: "USD / 股 (ETF)", kind: "追蹤指標", tag: "晶片與機器人",
    techUse: "釹鐵硼永磁馬達（人形機器人與電動車）、光學鏡頭與半導體拋光液關鍵戰略元素。",
    url: "https://finance.yahoo.com/quote/REMX/"
  },
  {
    symbol: "LIT", code: "LI", name: "鋰與電池金屬", en: "Global X Lithium ETF", group: "tech",
    unit: "USD / 股 (ETF)", kind: "追蹤指標", tag: "BBU 儲能電池",
    techUse: "AI 機櫃 BBU 備援鋰電池、電網級儲能站與全球電動車動力電池核心上游原料。",
    url: "https://finance.yahoo.com/quote/LIT/"
  },
  {
    symbol: "COPX", code: "CU-MINER", name: "全球銅礦產業", en: "Copper Miners ETF", group: "tech",
    unit: "USD / 股 (ETF)", kind: "追蹤指標", tag: "銅礦龍頭景氣",
    techUse: "一籃子追蹤全球前大銅礦開採巨頭，放大反映 AI 算力與綠能電網長期缺銅趨勢。",
    url: "https://finance.yahoo.com/quote/COPX/"
  },
  {
    symbol: "DBB", code: "BASE", name: "基礎金屬綜合（銅鋁鋅）", en: "Invesco Base Metals", group: "tech",
    unit: "USD / 股 (ETF)", kind: "追蹤指標", tag: "銅鋁鋅指數",
    techUse: "等權追蹤倫敦金屬交易所（LME）銅、鋁、鋅期貨合約，衡量全球製造業景氣溫度。",
    url: "https://finance.yahoo.com/quote/DBB/"
  },
];

async function fetchWithTimeout(url, options = {}, timeoutMs = 5500) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

function downsample(arr, maxPoints = 24) {
  const nums = (arr || []).filter((v) => typeof v === "number" && Number.isFinite(v) && v > 0);
  if (nums.length <= maxPoints) return nums.map((n) => Number(n.toPrecision(6)));
  const step = (nums.length - 1) / (maxPoints - 1);
  const out = [];
  for (let i = 0; i < maxPoints; i++) {
    out.push(Number(nums[Math.round(i * step)].toPrecision(6)));
  }
  return out;
}

async function fetchYahooOnHost(symbol, host) {
  try {
    const encoded = encodeURIComponent(symbol);
    const res = await fetchWithTimeout(
      `https://${host}/v8/finance/chart/${encoded}?range=1d&interval=15m`,
      { headers: { "User-Agent": BROWSER_UA, Accept: "application/json" } }
    );
    if (!res.ok) return null;
    const json = await res.json();
    const result = json?.chart?.result?.[0];
    const meta = result?.meta;
    const price = Number(meta?.regularMarketPrice);
    const prev = Number(meta?.chartPreviousClose ?? meta?.previousClose);
    if (!Number.isFinite(price) || price <= 0) return null;

    const change = Number.isFinite(prev) && prev > 0 ? price - prev : 0;
    const changePct = Number.isFinite(prev) && prev > 0 ? (change / prev) * 100 : 0;
    const sparkline = downsample(result?.indicators?.quote?.[0]?.close || [], 24);

    const rawHigh = Number(meta?.regularMarketDayHigh);
    const rawLow = Number(meta?.regularMarketDayLow);
    const dayHigh = Number.isFinite(rawHigh) && rawHigh > 0 ? rawHigh : (sparkline.length ? Math.max(...sparkline) : null);
    const dayLow = Number.isFinite(rawLow) && rawLow > 0 ? rawLow : (sparkline.length ? Math.min(...sparkline) : null);
    const high52 = Number(meta?.fiftyTwoWeekHigh);
    const low52 = Number(meta?.fiftyTwoWeekLow);

    return {
      price,
      prevClose: Number.isFinite(prev) && prev > 0 ? prev : null,
      change,
      changePct,
      dayHigh,
      dayLow,
      high52: Number.isFinite(high52) && high52 > 0 ? high52 : null,
      low52: Number.isFinite(low52) && low52 > 0 ? low52 : null,
      sparkline,
    };
  } catch (_) {
    return null;
  }
}

function getTaipeiTimeString() {
  const tw = new Date(Date.now() + 8 * 3600 * 1000);
  const hh = String(tw.getUTCHours()).padStart(2, "0");
  const mm = String(tw.getUTCMinutes()).padStart(2, "0");
  return `${hh}:${mm}`;
}

export async function onRequestGet({ waitUntil }) {
  const cacheReq = new Request(CACHE_KEY_URL, { method: "GET" });

  try {
    const cached = await caches.default.match(cacheReq);
    if (cached) return cached;
  } catch (_) {}

  const symbols = ["TWD=X", ...METALS_LIST.map((m) => m.symbol)];
  let used = symbols.length;

  const firstPass = await Promise.all(
    symbols.map(async (sym) => ({
      sym,
      q: await fetchYahooOnHost(sym, "query1.finance.yahoo.com"),
    }))
  );

  const qMap = {};
  const missed = [];
  for (const r of firstPass) {
    if (r.q) qMap[r.sym] = r.q;
    else missed.push(r.sym);
  }

  if (missed.length > 0 && used < MAX_SUBREQUESTS) {
    const retryList = missed.slice(0, MAX_SUBREQUESTS - used);
    const secondPass = await Promise.all(
      retryList.map(async (sym) => ({
        sym,
        q: await fetchYahooOnHost(sym, "query2.finance.yahoo.com"),
      }))
    );
    for (const r of secondPass) {
      if (r.q) qMap[r.sym] = r.q;
    }
  }

  const usdTwd = qMap["TWD=X"]?.price || 32.5;

  const metals = METALS_LIST.map((item) => {
    const q = qMap[item.symbol] || null;
    const price = q ? q.price : null;

    let twdPerQian = null;
    let twdPerGram = null;
    let usdPerTon = null;

    if (price && item.group === "precious") {
      twdPerGram = (price * usdTwd) / TROY_OZ_GRAMS;
      twdPerQian = twdPerGram * TAIWAN_QIAN_GRAMS;
    }
    if (price && item.symbol === "HG=F") {
      usdPerTon = price * LB_PER_METRIC_TON;
    }

    return {
      symbol: item.symbol,
      code: item.code,
      name: item.name,
      en: item.en,
      group: item.group,
      unit: item.unit,
      kind: item.kind,
      tag: item.tag,
      techUse: item.techUse,
      url: item.url,
      price,
      prevClose: q ? q.prevClose : null,
      change: q ? q.change : null,
      changePct: q ? q.changePct : null,
      dayHigh: q ? q.dayHigh : null,
      dayLow: q ? q.dayLow : null,
      high52: q ? q.high52 : null,
      low52: q ? q.low52 : null,
      sparkline: q ? q.sparkline : [],
      twdPerQian,
      twdPerGram,
      usdPerTon,
    };
  });

  const goldPrice = qMap["GC=F"]?.price || null;
  const silverPrice = qMap["SI=F"]?.price || null;
  const goldSilverRatio = goldPrice && silverPrice ? goldPrice / silverPrice : null;

  const hasData = metals.some((m) => typeof m.price === "number");
  const payload = {
    ok: hasData,
    updatedAt: getTaipeiTimeString(),
    usdTwd,
    goldSilverRatio,
    metals,
  };

  const response = new Response(JSON.stringify(payload), {
    status: hasData ? 200 : 503,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": hasData
        ? `public, max-age=${CACHE_TTL_SECONDS}, s-maxage=${CACHE_TTL_SECONDS}`
        : "no-store",
    },
  });

  if (hasData) {
    try {
      const putPromise = caches.default.put(cacheReq, response.clone());
      if (typeof waitUntil === "function") waitUntil(putPromise);
      else await putPromise;
    } catch (_) {}
  }

  return response;
}
