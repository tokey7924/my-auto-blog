const CACHE_TTL_SECONDS = 90;
const CACHE_KEY_URL = "https://techpulsetw.com/__internal_cache/api-sc-quotes-v1";
const MAX_SUBREQUESTS = 46;

const BROWSER_UA =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

// 僅抓取 /api/market 尚未涵蓋的 28 檔擴充供應鏈企業（與既有 12 檔合併共 40 家）
const EXTRA_SYMBOLS = [
  "ARM", "SNPS", "AMAT", "LRCX", "KLAC", "3131.TWO", "3680.TWO",
  "MRVL", "3661.TW", "3443.TW", "5274.TWO",
  "INTC", "000660.KS", "005930.KS",
  "2449.TW", "3037.TW", "6515.TW",
  "3231.TW", "6669.TW", "3017.TW", "3324.TWO", "2345.TW", "ANET", "VRT",
  "MSFT", "AMZN", "GOOGL", "META"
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

async function fetchYahooOnHost(symbol, host) {
  try {
    const encoded = encodeURIComponent(symbol);
    const res = await fetchWithTimeout(
      `https://${host}/v8/finance/chart/${encoded}?range=1d&interval=15m`,
      {
        headers: {
          "User-Agent": BROWSER_UA,
          Accept: "application/json",
        },
      }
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
      symbol,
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

  let usedSubrequests = 0;
  const quotes = {};

  // 第一輪：28 檔並行抓取主節點
  const firstPass = await Promise.all(
    EXTRA_SYMBOLS.map(async (sym) => {
      usedSubrequests += 1;
      const q = await fetchYahooOnHost(sym, "query1.finance.yahoo.com");
      return { sym, q };
    })
  );

  const missed = [];
  for (const item of firstPass) {
    if (item.q) {
      quotes[item.sym] = item.q;
    } else {
      missed.push(item.sym);
    }
  }

  // 第二輪：僅針對失敗個股於連線額度內重試備援主機，絕不超過 50 次限制
  if (missed.length > 0 && usedSubrequests < MAX_SUBREQUESTS) {
    const retryBudget = MAX_SUBREQUESTS - usedSubrequests;
    const retryList = missed.slice(0, retryBudget);
    const secondPass = await Promise.all(
      retryList.map(async (sym) => {
        const q = await fetchYahooOnHost(sym, "query2.finance.yahoo.com");
        return { sym, q };
      })
    );
    for (const item of secondPass) {
      if (item.q) quotes[item.sym] = item.q;
    }
  }

  const count = Object.keys(quotes).length;
  const payload = {
    ok: count > 0,
    updatedAt: getTaipeiTimeString(),
    count,
    quotes,
  };

  const response = new Response(JSON.stringify(payload), {
    status: count > 0 ? 200 : 503,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": count > 0
        ? `public, max-age=${CACHE_TTL_SECONDS}, s-maxage=${CACHE_TTL_SECONDS}`
        : "no-store",
    },
  });

  if (count > 0) {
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
