const CACHE_TTL_SECONDS = 90;
const CACHE_KEY_URL = "https://techpulsetw.com/__internal_cache/api-forex-v1";
const MAX_SUBREQUESTS = 44;

const BROWSER_UA =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

// quoteMode: "usd_base" 表示 1 USD = X 外幣；"usd_quote" 表示 1 外幣 = X USD
const CURRENCY_LIST = [
  { code: "USD", name: "美元", flag: "🇺🇸", yahoo: "TWD=X", quoteMode: "twd_direct", group: "major", tag: "全球結算基準", url: "https://finance.yahoo.com/quote/TWD=X/" },
  { code: "JPY", name: "日圓", flag: "🇯🇵", yahoo: "JPY=X", quoteMode: "usd_base", group: "asia", tag: "旅日・半導體設備", url: "https://finance.yahoo.com/quote/JPY=X/" },
  { code: "EUR", name: "歐元", flag: "🇪🇺", yahoo: "EURUSD=X", quoteMode: "usd_quote", group: "major", tag: "歐洲主力貨幣", url: "https://finance.yahoo.com/quote/EURUSD=X/" },
  { code: "CNY", name: "人民幣", flag: "🇨🇳", yahoo: "CNY=X", quoteMode: "usd_base", group: "asia", tag: "亞洲供應鏈結算", url: "https://finance.yahoo.com/quote/CNY=X/" },
  { code: "KRW", name: "韓元", flag: "🇰🇷", yahoo: "KRW=X", quoteMode: "usd_base", group: "asia", tag: "HBM・記憶體大國", url: "https://finance.yahoo.com/quote/KRW=X/" },
  { code: "HKD", name: "港幣", flag: "🇭🇰", yahoo: "HKD=X", quoteMode: "usd_base", group: "asia", tag: "聯繫匯率", url: "https://finance.yahoo.com/quote/HKD=X/" },
  { code: "GBP", name: "英鎊", flag: "🇬🇧", yahoo: "GBPUSD=X", quoteMode: "usd_quote", group: "major", tag: "歐洲金融重鎮", url: "https://finance.yahoo.com/quote/GBPUSD=X/" },
  { code: "AUD", name: "澳幣", flag: "🇦🇺", yahoo: "AUDUSD=X", quoteMode: "usd_quote", group: "commodity", tag: "原物料商品貨幣", url: "https://finance.yahoo.com/quote/AUDUSD=X/" },
  { code: "SGD", name: "新加坡幣", flag: "🇸🇬", yahoo: "SGD=X", quoteMode: "usd_base", group: "asia", tag: "東南亞金融中心", url: "https://finance.yahoo.com/quote/SGD=X/" },
  { code: "CHF", name: "瑞士法郎", flag: "🇨🇭", yahoo: "CHF=X", quoteMode: "usd_base", group: "major", tag: "傳統避險貨幣", url: "https://finance.yahoo.com/quote/CHF=X/" },
  { code: "CAD", name: "加幣", flag: "🇨🇦", yahoo: "CAD=X", quoteMode: "usd_base", group: "commodity", tag: "能源商品貨幣", url: "https://finance.yahoo.com/quote/CAD=X/" },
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

async function fetchErApiFallback() {
  try {
    const res = await fetchWithTimeout("https://open.er-api.com/v6/latest/USD", {
      headers: { "User-Agent": BROWSER_UA, Accept: "application/json" },
    });
    if (!res.ok) return null;
    const json = await res.json();
    return json?.rates && typeof json.rates === "object" ? json.rates : null;
  } catch (_) {
    return null;
  }
}

function buildCrossSparkline(twdSpark, twdFallback, qSpark, mode) {
  if (!Array.isArray(qSpark) || qSpark.length < 2) return [];
  const hasTwdSpark = Array.isArray(twdSpark) && twdSpark.length >= 2;
  return qSpark.map((v, idx) => {
    let u = twdFallback;
    if (hasTwdSpark) {
      const tIdx = Math.round((idx / (qSpark.length - 1)) * (twdSpark.length - 1));
      u = twdSpark[tIdx] || twdFallback;
    }
    const cross = mode === "usd_quote" ? u * v : u / v;
    return Number(cross.toPrecision(6));
  });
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

  const symbols = ["DX-Y.NYB", ...CURRENCY_LIST.map((c) => c.yahoo)];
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
    used += retryList.length;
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

  // 若仍有缺漏則透過開放匯率 API 補齊基準價
  let erRates = null;
  const stillMissing = CURRENCY_LIST.some((c) => !qMap[c.yahoo]);
  if (stillMissing && used < MAX_SUBREQUESTS) {
    erRates = await fetchErApiFallback();
  }

  const dxyQ = qMap["DX-Y.NYB"] || null;
  const dxy = {
    symbol: "DX-Y.NYB",
    label: "美元指數（DXY）",
    url: "https://finance.yahoo.com/quote/DX-Y.NYB/",
    price: dxyQ ? dxyQ.price : null,
    prevClose: dxyQ ? dxyQ.prevClose : null,
    change: dxyQ ? dxyQ.change : null,
    changePct: dxyQ ? dxyQ.changePct : null,
    dayHigh: dxyQ ? dxyQ.dayHigh : null,
    dayLow: dxyQ ? dxyQ.dayLow : null,
    high52: dxyQ ? dxyQ.high52 : null,
    low52: dxyQ ? dxyQ.low52 : null,
    sparkline: dxyQ ? dxyQ.sparkline : [],
  };

  const twdQ = qMap["TWD=X"] || null;
  const usdTwd = twdQ?.price || (erRates?.TWD ? Number(erRates.TWD) : null);
  const usdTwdPrev = twdQ?.prevClose || usdTwd;

  const currencies = CURRENCY_LIST.map((item) => {
    const q = qMap[item.yahoo] || null;

    if (item.quoteMode === "twd_direct") {
      return {
        code: item.code,
        name: item.name,
        flag: item.flag,
        group: item.group,
        tag: item.tag,
        url: item.url,
        pairLabel: "USD / TWD",
        twdRate: usdTwd,
        twdChangePct: twdQ ? twdQ.changePct : null,
        twdDayLow: twdQ ? twdQ.dayLow : null,
        twdDayHigh: twdQ ? twdQ.dayHigh : null,
        twdSparkline: twdQ ? twdQ.sparkline : [],
        usdPairLabel: "USD / TWD",
        usdRate: usdTwd,
        usdChangePct: twdQ ? twdQ.changePct : null,
        usdSparkline: twdQ ? twdQ.sparkline : [],
        high52: twdQ ? twdQ.high52 : null,
        low52: twdQ ? twdQ.low52 : null,
      };
    }

    let rawPrice = q ? q.price : null;
    if (!rawPrice && erRates && erRates[item.code]) {
      const r = Number(erRates[item.code]);
      if (Number.isFinite(r) && r > 0) {
        rawPrice = item.quoteMode === "usd_quote" ? 1 / r : r;
      }
    }

    const rawPrev = q?.prevClose || rawPrice;
    let twdRate = null;
    let twdPrev = null;
    let twdChangePct = null;
    let twdDayLow = null;
    let twdDayHigh = null;
    let twdSparkline = [];

    if (usdTwd && rawPrice) {
      if (item.quoteMode === "usd_quote") {
        twdRate = usdTwd * rawPrice;
        twdPrev = usdTwdPrev && rawPrev ? usdTwdPrev * rawPrev : null;
        if (q?.dayLow && q?.dayHigh) {
          twdDayLow = usdTwd * q.dayLow;
          twdDayHigh = usdTwd * q.dayHigh;
        }
      } else {
        twdRate = usdTwd / rawPrice;
        twdPrev = usdTwdPrev && rawPrev ? usdTwdPrev / rawPrev : null;
        if (q?.dayLow && q?.dayHigh) {
          twdDayLow = usdTwd / q.dayHigh;
          twdDayHigh = usdTwd / q.dayLow;
        }
      }
      if (twdPrev && twdPrev > 0) {
        twdChangePct = ((twdRate - twdPrev) / twdPrev) * 100;
      }
      if (q?.sparkline?.length) {
        twdSparkline = buildCrossSparkline(twdQ?.sparkline, usdTwd, q.sparkline, item.quoteMode);
      }
    }

    return {
      code: item.code,
      name: item.name,
      flag: item.flag,
      group: item.group,
      tag: item.tag,
      url: item.url,
      pairLabel: `${item.code} / TWD`,
      twdRate,
      twdChangePct,
      twdDayLow,
      twdDayHigh,
      twdSparkline,
      usdPairLabel: item.quoteMode === "usd_quote" ? `${item.code} / USD` : `USD / ${item.code}`,
      usdRate: rawPrice,
      usdChangePct: q ? q.changePct : null,
      usdSparkline: q ? q.sparkline : [],
      high52: q ? q.high52 : null,
      low52: q ? q.low52 : null,
    };
  });

  const hasData = Boolean(usdTwd) && currencies.some((c) => typeof c.twdRate === "number");
  const payload = {
    ok: hasData,
    updatedAt: getTaipeiTimeString(),
    usdTwd,
    dxy,
    currencies,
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
