const CACHE_TTL_SECONDS = 90;
const CACHE_KEY_URL = "https://techpulsetw.com/__internal_cache/api-crypto-v1";
const MAX_SUBREQUESTS = 46;

const BROWSER_UA =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

// 24 大加密貨幣：major 主流公鏈(10) / ai AI與DePIN(8) / defi DeFi、RWA與L2(6)
const CRYPTO_LIST = [
  { symbol: "BTC", cgId: "bitcoin", yahoo: "BTC-USD", cc: ["BTC"], group: "major", label: "比特幣", tag: "數位黃金", url: "https://www.coingecko.com/zh-tw/coins/bitcoin" },
  { symbol: "ETH", cgId: "ethereum", yahoo: "ETH-USD", cc: ["ETH"], group: "major", label: "以太幣", tag: "智能合約", url: "https://www.coingecko.com/zh-tw/coins/ethereum" },
  { symbol: "SOL", cgId: "solana", yahoo: "SOL-USD", cc: ["SOL"], group: "major", label: "Solana", tag: "高速公鏈", url: "https://www.coingecko.com/zh-tw/coins/solana" },
  { symbol: "BNB", cgId: "binancecoin", yahoo: "BNB-USD", cc: ["BNB"], group: "major", label: "BNB", tag: "交易所生態", url: "https://www.coingecko.com/zh-tw/coins/bnb" },
  { symbol: "XRP", cgId: "ripple", yahoo: "XRP-USD", cc: ["XRP"], group: "major", label: "瑞波幣", tag: "跨境支付", url: "https://www.coingecko.com/zh-tw/coins/xrp" },
  { symbol: "SUI", cgId: "sui", yahoo: "SUI20947-USD", cc: ["SUI"], group: "major", label: "Sui", tag: "Move 高速鏈", url: "https://www.coingecko.com/zh-tw/coins/sui" },
  { symbol: "ADA", cgId: "cardano", yahoo: "ADA-USD", cc: ["ADA"], group: "major", label: "Cardano", tag: "學術公鏈", url: "https://www.coingecko.com/zh-tw/coins/cardano" },
  { symbol: "AVAX", cgId: "avalanche-2", yahoo: "AVAX-USD", cc: ["AVAX"], group: "major", label: "Avalanche", tag: "子網公鏈", url: "https://www.coingecko.com/zh-tw/coins/avalanche" },
  { symbol: "TON", cgId: "the-open-network", yahoo: "TON11419-USD", cc: ["TON"], group: "major", label: "TON", tag: "Telegram 生態", url: "https://www.coingecko.com/zh-tw/coins/toncoin" },
  { symbol: "DOGE", cgId: "dogecoin", yahoo: "DOGE-USD", cc: ["DOGE"], group: "major", label: "狗狗幣", tag: "迷因龍頭", url: "https://www.coingecko.com/zh-tw/coins/dogecoin" },

  { symbol: "TAO", cgId: "bittensor", yahoo: "TAO22974-USD", cc: ["TAO"], group: "ai", label: "Bittensor", tag: "去中心化 AI 網", url: "https://www.coingecko.com/zh-tw/coins/bittensor" },
  { symbol: "NEAR", cgId: "near", yahoo: "NEAR-USD", cc: ["NEAR"], group: "ai", label: "NEAR", tag: "AI 代理公鏈", url: "https://www.coingecko.com/zh-tw/coins/near" },
  { symbol: "RENDER", cgId: "render-token", yahoo: "RENDER-USD", cc: ["RENDER", "RNDR"], group: "ai", label: "Render", tag: "去中心化 GPU", url: "https://www.coingecko.com/zh-tw/coins/render" },
  { symbol: "FET", cgId: "fetch-ai", yahoo: "FET-USD", cc: ["FET"], group: "ai", label: "ASI (FET)", tag: "自主 AI 代理", url: "https://www.coingecko.com/zh-tw/coins/artificial-superintelligence-alliance" },
  { symbol: "ICP", cgId: "internet-computer", yahoo: "ICP-USD", cc: ["ICP"], group: "ai", label: "ICP", tag: "鏈上 AI 運算雲", url: "https://www.coingecko.com/zh-tw/coins/internet-computer" },
  { symbol: "FIL", cgId: "filecoin", yahoo: "FIL-USD", cc: ["FIL"], group: "ai", label: "Filecoin", tag: "去中心化儲存", url: "https://www.coingecko.com/zh-tw/coins/filecoin" },
  { symbol: "WLD", cgId: "worldcoin-wld", yahoo: "WLD-USD", cc: ["WLD"], group: "ai", label: "Worldcoin", tag: "AI 真人身份", url: "https://www.coingecko.com/zh-tw/coins/worldcoin" },
  { symbol: "AKT", cgId: "akash-network", yahoo: "AKT-USD", cc: ["AKT"], group: "ai", label: "Akash", tag: "去中心化算力雲", url: "https://www.coingecko.com/zh-tw/coins/akash-network" },

  { symbol: "LINK", cgId: "chainlink", yahoo: "LINK-USD", cc: ["LINK"], group: "defi", label: "Chainlink", tag: "預言機／RWA", url: "https://www.coingecko.com/zh-tw/coins/chainlink" },
  { symbol: "HYPE", cgId: "hyperliquid", yahoo: "HYPE32196-USD", cc: ["HYPE"], group: "defi", label: "Hyperliquid", tag: "鏈上永續 DEX", url: "https://www.coingecko.com/zh-tw/coins/hyperliquid" },
  { symbol: "UNI", cgId: "uniswap", yahoo: "UNI7083-USD", cc: ["UNI"], group: "defi", label: "Uniswap", tag: "DEX 龍頭", url: "https://www.coingecko.com/zh-tw/coins/uniswap" },
  { symbol: "AAVE", cgId: "aave", yahoo: "AAVE-USD", cc: ["AAVE"], group: "defi", label: "Aave", tag: "去中心化借貸", url: "https://www.coingecko.com/zh-tw/coins/aave" },
  { symbol: "ONDO", cgId: "ondo-finance", yahoo: "ONDO-USD", cc: ["ONDO"], group: "defi", label: "Ondo", tag: "RWA 美債代幣", url: "https://www.coingecko.com/zh-tw/coins/ondo" },
  { symbol: "ARB", cgId: "arbitrum", yahoo: "ARB11841-USD", cc: ["ARB"], group: "defi", label: "Arbitrum", tag: "以太坊 Layer 2", url: "https://www.coingecko.com/zh-tw/coins/arbitrum" },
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

function pickPos(a, b) {
  if (typeof a === "number" && Number.isFinite(a) && a > 0) return a;
  if (typeof b === "number" && Number.isFinite(b) && b > 0) return b;
  return null;
}

function pickSigned(a, b) {
  if (typeof a === "number" && Number.isFinite(a)) return a;
  if (typeof b === "number" && Number.isFinite(b)) return b;
  return null;
}

function mapFngLabel(score, rawClass) {
  const cls = String(rawClass || "").toLowerCase();
  if (cls.includes("extreme fear") || score < 25) return { zh: "極度恐懼", level: "extreme-fear" };
  if (cls.includes("fear") || score < 47) return { zh: "恐懼", level: "fear" };
  if (cls.includes("neutral") || score <= 54) return { zh: "中性", level: "neutral" };
  if (cls.includes("extreme greed") || score >= 75) return { zh: "極度貪婪", level: "extreme-greed" };
  return { zh: "貪婪", level: "greed" };
}

async function fetchFearGreed() {
  try {
    const res = await fetchWithTimeout("https://api.alternative.me/fng/?limit=2", {
      headers: { "User-Agent": BROWSER_UA, Accept: "application/json" },
    });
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

// 來源 1：CoinGecko（單次請求取得 24 幣、總市值與 7 日走勢）
async function fetchCoinGecko() {
  try {
    const ids = CRYPTO_LIST.map((c) => c.cgId).join(",");
    const res = await fetchWithTimeout(
      `https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&ids=${ids}&order=market_cap_desc&per_page=30&page=1&sparkline=true&price_change_percentage=24h,7d`,
      { headers: { "User-Agent": BROWSER_UA, Accept: "application/json" } }
    );
    if (!res.ok) return null;
    const rows = await res.json();
    if (!Array.isArray(rows) || rows.length === 0) return null;

    const byId = {};
    for (const r of rows) {
      if (r && r.id) byId[r.id] = r;
    }

    const parsed = CRYPTO_LIST.map((item) => {
      const e = byId[item.cgId];
      return {
        symbol: item.symbol,
        label: item.label,
        group: item.group,
        tag: item.tag,
        currency: "USD",
        url: item.url,
        price: pickPos(Number(e?.current_price), null),
        changePct: pickSigned(Number(e?.price_change_percentage_24h), null),
        change7d: pickSigned(Number(e?.price_change_percentage_7d_in_currency), null),
        high24: pickPos(Number(e?.high_24h), null),
        low24: pickPos(Number(e?.low_24h), null),
        marketCap: pickPos(Number(e?.market_cap), null),
        volume24: pickPos(Number(e?.total_volume), null),
        state: "24H",
        sparkLabel: "7日走勢",
        sparkline: downsample(e?.sparkline_in_7d?.price, 28),
      };
    });

    const validCount = parsed.filter((x) => x.price !== null).length;
    return validCount >= 18 ? parsed : null;
  } catch (_) {
    return null;
  }
}

// 來源 2：CryptoCompare 批次端點（單次請求補齊全部 24 幣報價、24H 漲跌、成交量與總市值）
async function fetchCryptoCompareBatch() {
  try {
    const syms = Array.from(new Set(CRYPTO_LIST.flatMap((c) => c.cc))).join(",");
    const res = await fetchWithTimeout(
      `https://min-api.cryptocompare.com/data/pricemultifull?fsyms=${encodeURIComponent(syms)}&tsyms=USD`,
      { headers: { "User-Agent": BROWSER_UA, Accept: "application/json" } }
    );
    if (!res.ok) return {};
    const json = await res.json();
    const raw = json?.RAW || {};
    const out = {};

    for (const item of CRYPTO_LIST) {
      for (const k of item.cc) {
        const d = raw[k]?.USD;
        if (d && Number.isFinite(Number(d.PRICE)) && Number(d.PRICE) > 0) {
          out[item.symbol] = {
            price: Number(d.PRICE),
            changePct: Number.isFinite(Number(d.CHANGEPCT24HOUR)) ? Number(d.CHANGEPCT24HOUR) : null,
            high24: pickPos(Number(d.HIGH24HOUR), null),
            low24: pickPos(Number(d.LOW24HOUR), null),
            marketCap: pickPos(Number(d.MKTCAP), null),
            volume24: pickPos(Number(d.TOTALVOLUME24HTO), Number(d.VOLUME24HOURTO)),
          };
          break;
        }
      }
    }
    return out;
  } catch (_) {
    return {};
  }
}

// 來源 3：Yahoo Finance 單幣日內走勢圖與備援報價
async function fetchYahooOnHost(yahooSymbol, host) {
  try {
    const encoded = encodeURIComponent(yahooSymbol);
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

    const changePct = Number.isFinite(prev) && prev > 0 ? ((price - prev) / prev) * 100 : null;
    const sparkline = downsample(result?.indicators?.quote?.[0]?.close || [], 24);
    const dayHigh = pickPos(Number(meta?.regularMarketDayHigh), sparkline.length ? Math.max(...sparkline) : null);
    const dayLow = pickPos(Number(meta?.regularMarketDayLow), sparkline.length ? Math.min(...sparkline) : null);
    const volume = pickPos(Number(meta?.regularMarketVolume), null);

    return { price, changePct, dayHigh, dayLow, volume, sparkline };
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

  let usedSubrequests = 2; // FearGreed + CoinGecko
  const [fearGreed, cgItems] = await Promise.all([
    fetchFearGreed(),
    fetchCoinGecko(),
  ]);

  let items = cgItems;
  let source = "coingecko";

  // CoinGecko 遇限流時：CryptoCompare 補齊總市值＋Yahoo 補齊全部 24 幣即時報價與走勢圖
  if (!items) {
    source = "cc_yahoo_hybrid";
    usedSubrequests += 1 + CRYPTO_LIST.length; // 1 次 CryptoCompare + 24 次 Yahoo query1

    const [ccMap, firstPass] = await Promise.all([
      fetchCryptoCompareBatch(),
      Promise.all(
        CRYPTO_LIST.map(async (item) => ({
          symbol: item.symbol,
          yahoo: item.yahoo,
          q: await fetchYahooOnHost(item.yahoo, "query1.finance.yahoo.com"),
        }))
      ),
    ]);

    const yMap = {};
    const missed = [];
    for (const r of firstPass) {
      if (r.q) yMap[r.symbol] = r.q;
      else missed.push(r);
    }

    // 針對漏網幣種在連線額度內重試備援節點
    if (missed.length > 0 && usedSubrequests < MAX_SUBREQUESTS) {
      const retryList = missed.slice(0, MAX_SUBREQUESTS - usedSubrequests);
      const secondPass = await Promise.all(
        retryList.map(async (r) => ({
          symbol: r.symbol,
          q: await fetchYahooOnHost(r.yahoo, "query2.finance.yahoo.com"),
        }))
      );
      for (const r of secondPass) {
        if (r.q) yMap[r.symbol] = r.q;
      }
    }

    items = CRYPTO_LIST.map((item) => {
      const y = yMap[item.symbol] || null;
      const cc = ccMap[item.symbol] || null;
      return {
        symbol: item.symbol,
        label: item.label,
        group: item.group,
        tag: item.tag,
        currency: "USD",
        url: item.url,
        price: pickPos(y?.price, cc?.price),
        changePct: pickSigned(y?.changePct, cc?.changePct),
        change7d: null,
        high24: pickPos(y?.dayHigh, cc?.high24),
        low24: pickPos(y?.dayLow, cc?.low24),
        marketCap: pickPos(cc?.marketCap, null),
        volume24: pickPos(cc?.volume24, y?.volume),
        state: "24H",
        sparkLabel: "24H走勢",
        sparkline: y?.sparkline || [],
      };
    });
  }

  const hasData = items.some((c) => c.price !== null);
  const payload = {
    ok: hasData,
    updatedAt: getTaipeiTimeString(),
    source,
    fearGreed,
    crypto: items,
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
