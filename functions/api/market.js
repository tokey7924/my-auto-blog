const CACHE_TTL_SECONDS = 90;
const CACHE_KEY_URL = "https://techpulsetw.com/__internal_cache/api-market-v5";

const BROWSER_UA =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

const STOCK_LIST = [
  { symbol: "2330.TW", label: "台積電", group: "tw", tag: "晶圓代工", currency: "TWD", url: "https://finance.yahoo.com/quote/2330.TW/" },
  { symbol: "2454.TW", label: "聯發科", group: "tw", tag: "IC 設計", currency: "TWD", url: "https://finance.yahoo.com/quote/2454.TW/" },
  { symbol: "2317.TW", label: "鴻海", group: "tw", tag: "AI 伺服器", currency: "TWD", url: "https://finance.yahoo.com/quote/2317.TW/" },
  { symbol: "2382.TW", label: "廣達", group: "tw", tag: "AI 伺服器", currency: "TWD", url: "https://finance.yahoo.com/quote/2382.TW/" },
  { symbol: "3711.TW", label: "日月光投控", group: "tw", tag: "先進封裝", currency: "TWD", url: "https://finance.yahoo.com/quote/3711.TW/" },
  { symbol: "2308.TW", label: "台達電", group: "tw", tag: "AI 電源散熱", currency: "TWD", url: "https://finance.yahoo.com/quote/2308.TW/" },
  { symbol: "NVDA", label: "NVIDIA", group: "us", tag: "AI GPU", currency: "USD", url: "https://finance.yahoo.com/quote/NVDA/" },
  { symbol: "TSM", label: "台積電 ADR", group: "us", tag: "晶圓代工", currency: "USD", url: "https://finance.yahoo.com/quote/TSM/" },
  { symbol: "AMD", label: "AMD", group: "us", tag: "AI 加速器", currency: "USD", url: "https://finance.yahoo.com/quote/AMD/" },
  { symbol: "AVGO", label: "博通", group: "us", tag: "客製化 ASIC", currency: "USD", url: "https://finance.yahoo.com/quote/AVGO/" },
  { symbol: "ASML", label: "ASML", group: "us", tag: "EUV 曝光機", currency: "USD", url: "https://finance.yahoo.com/quote/ASML/" },
  { symbol: "MU", label: "美光", group: "us", tag: "HBM 記憶體", currency: "USD", url: "https://finance.yahoo.com/quote/MU/" },
];

// 24 大加密貨幣：major 主流公鏈(10) / ai AI與DePIN(8) / defi DeFi、RWA與L2(6)
const CRYPTO_LIST = [
  { symbol: "BTC", cgId: "bitcoin", yahoo: "BTC-USD", group: "major", label: "比特幣", tag: "數位黃金", url: "https://www.coingecko.com/zh-tw/coins/bitcoin" },
  { symbol: "ETH", cgId: "ethereum", yahoo: "ETH-USD", group: "major", label: "以太幣", tag: "智能合約", url: "https://www.coingecko.com/zh-tw/coins/ethereum" },
  { symbol: "SOL", cgId: "solana", yahoo: "SOL-USD", group: "major", label: "Solana", tag: "高速公鏈", url: "https://www.coingecko.com/zh-tw/coins/solana" },
  { symbol: "BNB", cgId: "binancecoin", yahoo: "BNB-USD", group: "major", label: "BNB", tag: "交易所生態", url: "https://www.coingecko.com/zh-tw/coins/bnb" },
  { symbol: "XRP", cgId: "ripple", yahoo: "XRP-USD", group: "major", label: "瑞波幣", tag: "跨境支付", url: "https://www.coingecko.com/zh-tw/coins/xrp" },
  { symbol: "SUI", cgId: "sui", yahoo: "SUI20947-USD", group: "major", label: "Sui", tag: "Move 高速鏈", url: "https://www.coingecko.com/zh-tw/coins/sui" },
  { symbol: "ADA", cgId: "cardano", yahoo: "ADA-USD", group: "major", label: "Cardano", tag: "學術公鏈", url: "https://www.coingecko.com/zh-tw/coins/cardano" },
  { symbol: "AVAX", cgId: "avalanche-2", yahoo: "AVAX-USD", group: "major", label: "Avalanche", tag: "子網公鏈", url: "https://www.coingecko.com/zh-tw/coins/avalanche" },
  { symbol: "TON", cgId: "the-open-network", yahoo: "TON11419-USD", group: "major", label: "TON", tag: "Telegram 生態", url: "https://www.coingecko.com/zh-tw/coins/toncoin" },
  { symbol: "DOGE", cgId: "dogecoin", yahoo: "DOGE-USD", group: "major", label: "狗狗幣", tag: "迷因龍頭", url: "https://www.coingecko.com/zh-tw/coins/dogecoin" },

  { symbol: "TAO", cgId: "bittensor", yahoo: "TAO22974-USD", group: "ai", label: "Bittensor", tag: "去中心化 AI 網", url: "https://www.coingecko.com/zh-tw/coins/bittensor" },
  { symbol: "NEAR", cgId: "near", yahoo: "NEAR-USD", group: "ai", label: "NEAR", tag: "AI 代理公鏈", url: "https://www.coingecko.com/zh-tw/coins/near" },
  { symbol: "RENDER", cgId: "render-token", yahoo: "RENDER-USD", group: "ai", label: "Render", tag: "去中心化 GPU", url: "https://www.coingecko.com/zh-tw/coins/render" },
  { symbol: "FET", cgId: "fetch-ai", yahoo: "FET-USD", group: "ai", label: "ASI (FET)", tag: "自主 AI 代理", url: "https://www.coingecko.com/zh-tw/coins/artificial-superintelligence-alliance" },
  { symbol: "ICP", cgId: "internet-computer", yahoo: "ICP-USD", group: "ai", label: "ICP", tag: "鏈上 AI 運算雲", url: "https://www.coingecko.com/zh-tw/coins/internet-computer" },
  { symbol: "FIL", cgId: "filecoin", yahoo: "FIL-USD", group: "ai", label: "Filecoin", tag: "去中心化儲存", url: "https://www.coingecko.com/zh-tw/coins/filecoin" },
  { symbol: "WLD", cgId: "worldcoin-wld", yahoo: "WLD-USD", group: "ai", label: "Worldcoin", tag: "AI 真人身份", url: "https://www.coingecko.com/zh-tw/coins/worldcoin" },
  { symbol: "AKT", cgId: "akash-network", yahoo: "AKT-USD", group: "ai", label: "Akash", tag: "去中心化算力雲", url: "https://www.coingecko.com/zh-tw/coins/akash-network" },

  { symbol: "LINK", cgId: "chainlink", yahoo: "LINK-USD", group: "defi", label: "Chainlink", tag: "預言機／RWA", url: "https://www.coingecko.com/zh-tw/coins/chainlink" },
  { symbol: "HYPE", cgId: "hyperliquid", yahoo: "HYPE32196-USD", group: "defi", label: "Hyperliquid", tag: "鏈上永續 DEX", url: "https://www.coingecko.com/zh-tw/coins/hyperliquid" },
  { symbol: "UNI", cgId: "uniswap", yahoo: "UNI7083-USD", group: "defi", label: "Uniswap", tag: "DEX 龍頭", url: "https://www.coingecko.com/zh-tw/coins/uniswap" },
  { symbol: "AAVE", cgId: "aave", yahoo: "AAVE-USD", group: "defi", label: "Aave", tag: "去中心化借貸", url: "https://www.coingecko.com/zh-tw/coins/aave" },
  { symbol: "ONDO", cgId: "ondo-finance", yahoo: "ONDO-USD", group: "defi", label: "Ondo", tag: "RWA 美債代幣", url: "https://www.coingecko.com/zh-tw/coins/ondo" },
  { symbol: "ARB", cgId: "arbitrum", yahoo: "ARB11841-USD", group: "defi", label: "Arbitrum", tag: "以太坊 Layer 2", url: "https://www.coingecko.com/zh-tw/coins/arbitrum" },
];

async function fetchWithTimeout(url, options = {}, timeoutMs = 6000) {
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

function mapMarketState(state) {
  switch (String(state || "").toUpperCase()) {
    case "REGULAR":
      return "交易中";
    case "PRE":
      return "盤前";
    case "POST":
      return "盤後";
    default:
      return "收盤";
  }
}

function mapFngLabel(score, rawClass) {
  const cls = String(rawClass || "").toLowerCase();
  if (cls.includes("extreme fear") || score < 25) return { zh: "極度恐懼", level: "extreme-fear" };
  if (cls.includes("fear") || score < 47) return { zh: "恐懼", level: "fear" };
  if (cls.includes("neutral") || score <= 54) return { zh: "中性", level: "neutral" };
  if (cls.includes("extreme greed") || score >= 75) return { zh: "極度貪婪", level: "extreme-greed" };
  return { zh: "貪婪", level: "greed" };
}

async function fetchYahooQuote(symbol) {
  const hosts = ["query1.finance.yahoo.com", "query2.finance.yahoo.com"];
  const encoded = encodeURIComponent(symbol);

  for (const host of hosts) {
    try {
      const res = await fetchWithTimeout(
        `https://${host}/v8/finance/chart/${encoded}?range=1d&interval=15m`,
        {
          headers: {
            "User-Agent": BROWSER_UA,
            Accept: "application/json",
          },
        }
      );
      if (!res.ok) continue;
      const json = await res.json();
      const result = json?.chart?.result?.[0];
      const meta = result?.meta;
      const price = Number(meta?.regularMarketPrice);
      const prev = Number(meta?.chartPreviousClose ?? meta?.previousClose);
      if (!Number.isFinite(price) || price <= 0) continue;

      const change = Number.isFinite(prev) && prev > 0 ? price - prev : 0;
      const changePct = Number.isFinite(prev) && prev > 0 ? (change / prev) * 100 : 0;

      const closes = result?.indicators?.quote?.[0]?.close || [];
      const sparkline = downsample(closes, 24);

      const rawHigh = Number(meta?.regularMarketDayHigh);
      const rawLow = Number(meta?.regularMarketDayLow);
      const dayHigh = Number.isFinite(rawHigh) && rawHigh > 0
        ? rawHigh
        : (sparkline.length ? Math.max(...sparkline) : null);
      const dayLow = Number.isFinite(rawLow) && rawLow > 0
        ? rawLow
        : (sparkline.length ? Math.min(...sparkline) : null);

      const high52 = Number(meta?.fiftyTwoWeekHigh);
      const low52 = Number(meta?.fiftyTwoWeekLow);
      const volume = Number(meta?.regularMarketVolume);

      return {
        price,
        prevClose: Number.isFinite(prev) && prev > 0 ? prev : null,
        change,
        changePct,
        dayHigh,
        dayLow,
        high52: Number.isFinite(high52) && high52 > 0 ? high52 : null,
        low52: Number.isFinite(low52) && low52 > 0 ? low52 : null,
        volume: Number.isFinite(volume) && volume > 0 ? volume : null,
        state: mapMarketState(meta?.marketState),
        sparkline,
      };
    } catch (_) {
      // 嘗試備援主機
    }
  }
  return null;
}

async function fetchTaiex() {
  const q = await fetchYahooQuote("^TWII");
  return {
    symbol: "^TWII",
    label: "台灣加權股價指數",
    shortLabel: "台股加權指數",
    url: "https://finance.yahoo.com/quote/%5ETWII/",
    price: q ? q.price : null,
    prevClose: q ? q.prevClose : null,
    change: q ? q.change : null,
    changePct: q ? q.changePct : null,
    dayHigh: q ? q.dayHigh : null,
    dayLow: q ? q.dayLow : null,
    high52: q ? q.high52 : null,
    low52: q ? q.low52 : null,
    state: q ? q.state : "",
    sparkline: q ? q.sparkline : [],
  };
}

async function fetchSox() {
  const q = await fetchYahooQuote("^SOX");
  return {
    symbol: "^SOX",
    label: "費城半導體指數",
    url: "https://finance.yahoo.com/quote/%5ESOX/",
    price: q ? q.price : null,
    prevClose: q ? q.prevClose : null,
    change: q ? q.change : null,
    changePct: q ? q.changePct : null,
    dayHigh: q ? q.dayHigh : null,
    dayLow: q ? q.dayLow : null,
    high52: q ? q.high52 : null,
    low52: q ? q.low52 : null,
    state: q ? q.state : "",
    sparkline: q ? q.sparkline : [],
  };
}

async function fetchUsdTwd() {
  const q = await fetchYahooQuote("TWD=X");
  return {
    symbol: "TWD=X",
    label: "美元／新台幣",
    price: q ? q.price : null,
    prevClose: q ? q.prevClose : null,
    change: q ? q.change : null,
    changePct: q ? q.changePct : null,
    state: q ? q.state : "",
  };
}

async function fetchFearGreed() {
  try {
    const res = await fetchWithTimeout(
      "https://api.alternative.me/fng/?limit=2",
      {
        headers: {
          "User-Agent": BROWSER_UA,
          Accept: "application/json",
        },
      }
    );
    if (!res.ok) return null;
    const json = await res.json();
    const list = Array.isArray(json?.data) ? json.data : [];
    const today = list[0];
    const yesterday = list[1];
    const value = parseInt(today?.value, 10);
    if (!Number.isFinite(value)) return null;

    const prevValue = parseInt(yesterday?.value, 10);
    const mapped = mapFngLabel(value, today?.value_classification);

    return {
      value: Math.max(0, Math.min(100, value)),
      classification: today?.value_classification || "",
      labelZh: mapped.zh,
      level: mapped.level,
      prevValue: Number.isFinite(prevValue) ? prevValue : null,
      delta: Number.isFinite(prevValue) ? value - prevValue : null,
      url: "https://alternative.me/crypto/fear-and-greed-index/",
    };
  } catch (_) {
    return null;
  }
}

async function fetchAllStocks() {
  const settled = await Promise.allSettled(
    STOCK_LIST.map(async (item) => {
      const q = await fetchYahooQuote(item.symbol);
      return {
        symbol: item.symbol,
        label: item.label,
        group: item.group,
        market: item.group === "tw" ? "台股" : "美股",
        tag: item.tag,
        currency: item.currency,
        url: item.url,
        price: q ? q.price : null,
        prevClose: q ? q.prevClose : null,
        change: q ? q.change : null,
        changePct: q ? q.changePct : null,
        dayHigh: q ? q.dayHigh : null,
        dayLow: q ? q.dayLow : null,
        high52: q ? q.high52 : null,
        low52: q ? q.low52 : null,
        volume: q ? q.volume : null,
        state: q ? q.state : "",
        sparkline: q ? q.sparkline : [],
      };
    })
  );

  return settled.map((r, idx) =>
    r.status === "fulfilled"
      ? r.value
      : {
          ...STOCK_LIST[idx],
          market: STOCK_LIST[idx].group === "tw" ? "台股" : "美股",
          price: null,
          prevClose: null,
          change: null,
          changePct: null,
          dayHigh: null,
          dayLow: null,
          high52: null,
          low52: null,
          volume: null,
          state: "",
          sparkline: [],
        }
  );
}

async function fetchAllCrypto() {
  try {
    const ids = CRYPTO_LIST.map((c) => c.cgId).join(",");
    const res = await fetchWithTimeout(
      `https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&ids=${ids}&order=market_cap_desc&per_page=30&page=1&sparkline=true&price_change_percentage=24h,7d`,
      {
        headers: {
          "User-Agent": BROWSER_UA,
          Accept: "application/json",
        },
      }
    );
    if (res.ok) {
      const rows = await res.json();
      if (Array.isArray(rows) && rows.length > 0) {
        const byId = {};
        for (const r of rows) {
          if (r && r.id) byId[r.id] = r;
        }
        const parsed = CRYPTO_LIST.map((item) => {
          const e = byId[item.cgId];
          const price = Number(e?.current_price);
          const pct24 = Number(e?.price_change_percentage_24h);
          const pct7d = Number(e?.price_change_percentage_7d_in_currency);
          const high24 = Number(e?.high_24h);
          const low24 = Number(e?.low_24h);
          const mcap = Number(e?.market_cap);
          const vol24 = Number(e?.total_volume);
          const spark = downsample(e?.sparkline_in_7d?.price, 28);

          return {
            symbol: item.symbol,
            label: item.label,
            group: item.group,
            tag: item.tag,
            currency: "USD",
            url: item.url,
            price: Number.isFinite(price) && price > 0 ? price : null,
            changePct: Number.isFinite(pct24) ? pct24 : null,
            change7d: Number.isFinite(pct7d) ? pct7d : null,
            high24: Number.isFinite(high24) && high24 > 0 ? high24 : null,
            low24: Number.isFinite(low24) && low24 > 0 ? low24 : null,
            marketCap: Number.isFinite(mcap) && mcap > 0 ? mcap : null,
            volume24: Number.isFinite(vol24) && vol24 > 0 ? vol24 : null,
            state: "24H",
            sparkLabel: "7日走勢",
            sparkline: spark,
          };
        });
        if (parsed.some((x) => x.price !== null)) {
          return { items: parsed, source: "coingecko" };
        }
      }
    }
  } catch (_) {
    // 遇限流或逾時切換 Yahoo Finance 備援（僅抓前 10 檔以確保不超過 Worker 連線上限）
  }

  const fallbackTargets = CRYPTO_LIST.slice(0, 10);
  const settled = await Promise.allSettled(
    fallbackTargets.map((item) => fetchYahooQuote(item.yahoo))
  );

  return {
    items: CRYPTO_LIST.map((item, idx) => {
      const q = idx < settled.length && settled[idx].status === "fulfilled" ? settled[idx].value : null;
      return {
        symbol: item.symbol,
        label: item.label,
        group: item.group,
        tag: item.tag,
        currency: "USD",
        url: item.url,
        price: q ? q.price : null,
        changePct: q ? q.changePct : null,
        change7d: null,
        high24: q ? q.dayHigh : null,
        low24: q ? q.dayLow : null,
        marketCap: null,
        volume24: q ? q.volume : null,
        state: "24H",
        sparkLabel: "24H走勢",
        sparkline: q ? q.sparkline : [],
      };
    }),
    source: "yahoo_fallback",
  };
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
    if (cached) {
      return cached;
    }
  } catch (_) {}

  const [taiex, sox, usdtwd, stocks, cryptoRes, fearGreed] = await Promise.all([
    fetchTaiex(),
    fetchSox(),
    fetchUsdTwd(),
    fetchAllStocks(),
    fetchAllCrypto(),
    fetchFearGreed(),
  ]);

  const hasData =
    (taiex && taiex.price !== null) ||
    (sox && sox.price !== null) ||
    stocks.some((s) => s.price !== null) ||
    cryptoRes.items.some((c) => c.price !== null);

  const payload = {
    ok: hasData,
    updatedAt: getTaipeiTimeString(),
    cryptoSource: cryptoRes.source,
    taiex,
    sox,
    usdtwd,
    fearGreed,
    stocks,
    crypto: cryptoRes.items,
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
      if (typeof waitUntil === "function") {
        waitUntil(putPromise);
      } else {
        await putPromise;
      }
    } catch (_) {}
  }

  return response;
}
