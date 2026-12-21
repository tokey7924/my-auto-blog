const CACHE_TTL_SECONDS = 60;
const CACHE_KEY_URL = "https://techpulsetw.com/__internal_cache/api-market-v1";

const BROWSER_UA =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

const STOCK_LIST = [
  { symbol: "2330.TW", label: "台積電", market: "台股", currency: "TWD", url: "https://finance.yahoo.com/quote/2330.TW/" },
  { symbol: "2454.TW", label: "聯發科", market: "台股", currency: "TWD", url: "https://finance.yahoo.com/quote/2454.TW/" },
  { symbol: "NVDA", label: "NVIDIA", market: "美股", currency: "USD", url: "https://finance.yahoo.com/quote/NVDA/" },
  { symbol: "TSM", label: "台積電 ADR", market: "美股", currency: "USD", url: "https://finance.yahoo.com/quote/TSM/" },
  { symbol: "AMD", label: "AMD", market: "美股", currency: "USD", url: "https://finance.yahoo.com/quote/AMD/" },
  { symbol: "AVGO", label: "博通", market: "美股", currency: "USD", url: "https://finance.yahoo.com/quote/AVGO/" },
];

const CRYPTO_LIST = [
  { symbol: "BTC", cgId: "bitcoin", yahoo: "BTC-USD", label: "比特幣", url: "https://www.coingecko.com/zh-tw/coins/bitcoin" },
  { symbol: "ETH", cgId: "ethereum", yahoo: "ETH-USD", label: "以太幣", url: "https://www.coingecko.com/zh-tw/coins/ethereum" },
  { symbol: "SOL", cgId: "solana", yahoo: "SOL-USD", label: "Solana", url: "https://www.coingecko.com/zh-tw/coins/solana" },
  { symbol: "BNB", cgId: "binancecoin", yahoo: "BNB-USD", label: "BNB", url: "https://www.coingecko.com/zh-tw/coins/bnb" },
  { symbol: "XRP", cgId: "ripple", yahoo: "XRP-USD", label: "瑞波幣", url: "https://www.coingecko.com/zh-tw/coins/xrp" },
  { symbol: "DOGE", cgId: "dogecoin", yahoo: "DOGE-USD", label: "狗狗幣", url: "https://www.coingecko.com/zh-tw/coins/dogecoin" },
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

async function fetchYahooQuote(symbol) {
  const hosts = ["query1.finance.yahoo.com", "query2.finance.yahoo.com"];
  const encoded = encodeURIComponent(symbol);

  for (const host of hosts) {
    try {
      const res = await fetchWithTimeout(
        `https://${host}/v8/finance/chart/${encoded}?range=1d&interval=5m`,
        {
          headers: {
            "User-Agent": BROWSER_UA,
            Accept: "application/json",
          },
        }
      );
      if (!res.ok) continue;
      const json = await res.json();
      const meta = json?.chart?.result?.[0]?.meta;
      const price = Number(meta?.regularMarketPrice);
      const prev = Number(meta?.previousClose ?? meta?.chartPreviousClose);
      if (!Number.isFinite(price) || price <= 0) continue;

      const change = Number.isFinite(prev) && prev > 0 ? price - prev : 0;
      const changePct = Number.isFinite(prev) && prev > 0 ? (change / prev) * 100 : 0;

      return {
        price,
        change,
        changePct,
        state: mapMarketState(meta?.marketState),
      };
    } catch (_) {
      // 嘗試下一個主機
    }
  }
  return null;
}

async function fetchAllStocks() {
  const settled = await Promise.allSettled(
    STOCK_LIST.map(async (item) => {
      const q = await fetchYahooQuote(item.symbol);
      return {
        symbol: item.symbol,
        label: item.label,
        market: item.market,
        currency: item.currency,
        url: item.url,
        price: q ? q.price : null,
        change: q ? q.change : null,
        changePct: q ? q.changePct : null,
        state: q ? q.state : "",
      };
    })
  );

  return settled.map((r, idx) =>
    r.status === "fulfilled"
      ? r.value
      : {
          ...STOCK_LIST[idx],
          price: null,
          change: null,
          changePct: null,
          state: "",
        }
  );
}

async function fetchAllCrypto() {
  // 主來源：CoinGecko 單次批次抓取 6 幣種
  try {
    const ids = CRYPTO_LIST.map((c) => c.cgId).join(",");
    const res = await fetchWithTimeout(
      `https://api.coingecko.com/api/v3/simple/price?ids=${ids}&vs_currencies=usd&include_24hr_change=true`,
      {
        headers: {
          "User-Agent": BROWSER_UA,
          Accept: "application/json",
        },
      }
    );
    if (res.ok) {
      const data = await res.json();
      const parsed = CRYPTO_LIST.map((item) => {
        const entry = data?.[item.cgId];
        const price = Number(entry?.usd);
        const pct = Number(entry?.usd_24h_change);
        return {
          symbol: item.symbol,
          label: item.label,
          currency: "USD",
          url: item.url,
          price: Number.isFinite(price) && price > 0 ? price : null,
          changePct: Number.isFinite(pct) ? pct : null,
          state: "24H",
        };
      });
      if (parsed.some((x) => x.price !== null)) {
        return { items: parsed, source: "coingecko" };
      }
    }
  } catch (_) {
    // 失敗時自動切換 Yahoo Finance 備援
  }

  const settled = await Promise.allSettled(
    CRYPTO_LIST.map(async (item) => {
      const q = await fetchYahooQuote(item.yahoo);
      return {
        symbol: item.symbol,
        label: item.label,
        currency: "USD",
        url: item.url,
        price: q ? q.price : null,
        changePct: q ? q.changePct : null,
        state: "24H",
      };
    })
  );

  return {
    items: settled.map((r, idx) =>
      r.status === "fulfilled"
        ? r.value
        : {
            symbol: CRYPTO_LIST[idx].symbol,
            label: CRYPTO_LIST[idx].label,
            currency: "USD",
            url: CRYPTO_LIST[idx].url,
            price: null,
            changePct: null,
            state: "24H",
          }
    ),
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

  // 1. 先查 Cloudflare 邊緣快取（60 秒內直接秒回）
  try {
    const cached = await caches.default.match(cacheReq);
    if (cached) {
      return cached;
    }
  } catch (_) {}

  // 2. 平行抓取股市與加密貨幣報價
  const [stocks, cryptoRes] = await Promise.all([
    fetchAllStocks(),
    fetchAllCrypto(),
  ]);

  const hasData =
    stocks.some((s) => s.price !== null) ||
    cryptoRes.items.some((c) => c.price !== null);

  const payload = {
    ok: hasData,
    updatedAt: getTaipeiTimeString(),
    cryptoSource: cryptoRes.source,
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
