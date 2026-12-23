const CACHE_TTL_API = 2400; // 啟用 API Key 時快取 40 分鐘（每天最多 36 次 × 200 單位 = 7,200，穩在免費 10,000 額度內）
const CACHE_TTL_RSS = 900;  // 純 RSS 模式快取 15 分鐘（零額度限制）
const HANDLE_CACHE_TTL = 604800; // @handle -> channelId 解析結果快取 7 天
const CACHE_KEY_URL = "https://techpulsetw.com/__internal_cache/api-yt-feed-v1";

const BROWSER_UA =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36";

// 精選 AI 半導體與科技頻道（可自由追加台灣頻道：填入 handle 或 channelId 即可）
// cat: "official" 官方晶片巨頭 | "analysis" 產業深度解析 | "finance" 財經與即時新聞
const CURATED_CHANNELS = [
  { handle: "@NVIDIA", name: "NVIDIA 官方", cat: "official", lang: "en" },
  { handle: "@AMD", name: "AMD 官方", cat: "official", lang: "en" },
  { handle: "@Intel", name: "Intel 官方", cat: "official", lang: "en" },
  { handle: "@ASML", name: "ASML 官方", cat: "official", lang: "en" },
  { handle: "@Arm", name: "Arm 官方", cat: "official", lang: "en" },
  { handle: "@GoogleCloudTech", name: "Google Cloud Tech", cat: "official", lang: "en" },
  { handle: "@Asianometry", name: "Asianometry 半導體深度", cat: "analysis", lang: "en" },
  { handle: "@BloombergTechnology", name: "Bloomberg Tech", cat: "finance", lang: "en" },
  { handle: "@CNBCtelevision", name: "CNBC Television", cat: "finance", lang: "en" },
  // 你也可以直接把常看的台灣頻道加在下面，例如：
  // { handle: "@你的頻道代號", channelId: "UC開頭24碼(選填)", name: "自訂頻道名稱", cat: "analysis", lang: "zh" },
];

const AI_SEMI_FILTER_RE =
  /(ai|gpu|cpu|npu|asic|tpu|hbm|cowos|euv|gaa|2nm|3nm|chip|semiconductor|foundry|tsmc|nvidia|amd|intel|asml|broadcom|blackwell|rubin|cuda|server|data\s*center|silicon|wafer|記憶體|半導體|晶片|台積電|輝達|超微|博通|算力|伺服器|液冷|法說|財報|封裝|製程)/i;

const LIVE_HINT_RE = /(live|livestream|keynote|earnings\s*call|直播|線上法說|法說會|發表會)/i;

async function fetchWithTimeout(url, options = {}, timeoutMs = 5500) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

function decodeXml(str) {
  return String(str || "")
    .replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;|&apos;|&#x27;/g, "'")
    .replace(/&#(\d+);/g, (_, n) => String.fromCharCode(Number(n)))
    .trim();
}

// 解析 @handle -> UC... channelId（自動寫入 7 天邊緣快取）
async function resolveChannelId(ch, waitUntil) {
  if (ch.channelId && /^UC[\w-]{20,}$/.test(ch.channelId)) return ch.channelId;
  if (!ch.handle) return null;

  const cleanHandle = ch.handle.startsWith("@") ? ch.handle : `@${ch.handle}`;
  const hCacheReq = new Request(
    `https://techpulsetw.com/__internal_cache/yt-handle-v1/${encodeURIComponent(cleanHandle.toLowerCase())}`
  );

  try {
    const cached = await caches.default.match(hCacheReq);
    if (cached) {
      const id = (await cached.text()).trim();
      if (/^UC[\w-]{20,}$/.test(id)) return id;
    }
  } catch (_) {}

  try {
    const res = await fetchWithTimeout(`https://www.youtube.com/${encodeURIComponent(cleanHandle)}`, {
      headers: {
        "User-Agent": BROWSER_UA,
        "Accept-Language": "en-US,en;q=0.9",
        Cookie: "SOCS=CAISHAgBEhJnd3NfMjAyMzA4MTAtMF9SQzIaAmVuIAEaBgiAo_CmBg",
      },
    });
    if (!res.ok) return null;
    const html = await res.text();
    const m =
      html.match(/feeds\/videos\.xml\?channel_id=(UC[\w-]{20,})/) ||
      html.match(/"externalId":"(UC[\w-]{20,})"/) ||
      html.match(/"channelId":"(UC[\w-]{20,})"/);
    if (!m || !m[1]) return null;

    const cid = m[1];
    const cacheResp = new Response(cid, {
      headers: { "Cache-Control": `public, max-age=${HANDLE_CACHE_TTL}` },
    });
    try {
      const p = caches.default.put(hCacheReq, cacheResp);
      if (typeof waitUntil === "function") waitUntil(p);
    } catch (_) {}
    return cid;
  } catch (_) {
    return null;
  }
}

function parseAtomFeed(xml, ch) {
  const entries = [];
  const blocks = xml.match(/<entry>[\s\S]*?<\/entry>/g) || [];

  for (const block of blocks.slice(0, 8)) {
    const idM = block.match(/<yt:videoId>([^<]+)<\/yt:videoId>/);
    const titleM = block.match(/<title>([\s\S]*?)<\/title>/);
    const pubM = block.match(/<published>([^<]+)<\/published>/);
    const authorM = block.match(/<author>[\s\S]*?<name>([\s\S]*?)<\/name>/);
    const viewsM = block.match(/views="(\d+)"/);
    const linkM = block.match(/<link[^>]+href="([^"]+)"/);

    if (!idM || !titleM) continue;
    const videoId = idM[1].trim();
    const title = decodeXml(titleM[1]);
    const href = linkM ? linkM[1] : `https://www.youtube.com/watch?v=${videoId}`;

    // 過濾 60 秒內雜訊 Shorts，或財經台非科技半導體影片
    if (href.includes("/shorts/")) continue;
    if (ch.cat === "finance" && !AI_SEMI_FILTER_RE.test(title)) continue;

    entries.push({
      videoId,
      title,
      channelTitle: ch.name || (authorM ? decodeXml(authorM[1]) : ""),
      publishedAt: pubM ? pubM[1].trim() : "",
      thumbnail: `https://i.ytimg.com/vi/${videoId}/hqdefault.jpg`,
      views: viewsM ? Number(viewsM[1]) : null,
      isLive: false,
      isKeynote: LIVE_HINT_RE.test(title),
      cat: ch.cat || "analysis",
      lang: ch.lang || "en",
      source: "rss",
    });
  }
  return entries;
}

async function fetchRssVideos(waitUntil) {
  const resolved = await Promise.all(
    CURATED_CHANNELS.map(async (ch) => ({
      ch,
      cid: await resolveChannelId(ch, waitUntil),
    }))
  );

  const valid = resolved.filter((x) => x.cid);
  const feedResults = await Promise.allSettled(
    valid.map(async ({ ch, cid }) => {
      const res = await fetchWithTimeout(
        `https://www.youtube.com/feeds/videos.xml?channel_id=${encodeURIComponent(cid)}`,
        { headers: { "User-Agent": BROWSER_UA, Accept: "application/atom+xml,text/xml" } }
      );
      if (!res.ok) return [];
      const xml = await res.text();
      return parseAtomFeed(xml, ch);
    })
  );

  const all = [];
  for (const r of feedResults) {
    if (r.status === "fulfilled" && Array.isArray(r.value)) {
      all.push(...r.value);
    }
  }
  return all;
}

// 選配升級引擎：YouTube Data API v3（自動抓取全網即時 LIVE 直播 ＋ 最新 AI 半導體中文／全球影片）
async function fetchYouTubeApi(apiKey) {
  const base = "https://www.googleapis.com/youtube/v3/search";
  const sinceIso = new Date(Date.now() - 14 * 86400 * 1000).toISOString();

  const liveUrl =
    `${base}?part=snippet&type=video&eventType=live&maxResults=8` +
    `&q=${encodeURIComponent("AI 半導體 OR 台積電 OR NVIDIA OR 美股 半導體")}` +
    `&key=${encodeURIComponent(apiKey)}`;

  const latestUrl =
    `${base}?part=snippet&type=video&order=date&maxResults=24&publishedAfter=${encodeURIComponent(sinceIso)}` +
    `&q=${encodeURIComponent("台積電 OR AI 晶片 OR NVIDIA Blackwell OR CoWoS OR HBM4 OR 半導體 供應鏈")}` +
    `&relevanceLanguage=zh-Hant&key=${encodeURIComponent(apiKey)}`;

  const [liveRes, latestRes] = await Promise.allSettled([
    fetchWithTimeout(liveUrl, { headers: { Accept: "application/json" } }),
    fetchWithTimeout(latestUrl, { headers: { Accept: "application/json" } }),
  ]);

  const mapItems = (items, forceLive) =>
    (Array.isArray(items) ? items : [])
      .map((it) => {
        const vid = it?.id?.videoId;
        const sn = it?.snippet;
        if (!vid || !sn) return null;
        const title = decodeXml(sn.title);
        const isZh = /[\u4e00-\u9fff]/.test(title + (sn.channelTitle || ""));
        const isLive = forceLive || sn.liveBroadcastContent === "live";
        return {
          videoId: vid,
          title,
          channelTitle: decodeXml(sn.channelTitle),
          publishedAt: sn.publishedAt || "",
          thumbnail: sn?.thumbnails?.high?.url || `https://i.ytimg.com/vi/${vid}/hqdefault.jpg`,
          views: null,
          isLive,
          isKeynote: isLive || LIVE_HINT_RE.test(title),
          cat: isLive ? "live" : (isZh ? "zh" : "analysis"),
          lang: isZh ? "zh" : "en",
          source: "api",
        };
      })
      .filter(Boolean);

  let liveItems = [];
  let latestItems = [];

  if (liveRes.status === "fulfilled" && liveRes.value.ok) {
    const j = await liveRes.value.json();
    liveItems = mapItems(j.items, true);
  }
  if (latestRes.status === "fulfilled" && latestRes.value.ok) {
    const j = await latestRes.value.json();
    latestItems = mapItems(j.items, false);
  }

  return { liveItems, latestItems };
}

function getTaipeiTimeString() {
  const tw = new Date(Date.now() + 8 * 3600 * 1000);
  const hh = String(tw.getUTCHours()).padStart(2, "0");
  const mm = String(tw.getUTCMinutes()).padStart(2, "0");
  return `${hh}:${mm}`;
}

const FORCE_COOLDOWN_MS = 60 * 1000;

export async function onRequestGet({ request, env, waitUntil }) {
  const url = new URL(request.url);
  const force = url.searchParams.get("force") === "1";
  const cacheReq = new Request(CACHE_KEY_URL, { method: "GET" });

  try {
    const cached = await caches.default.match(cacheReq);
    if (cached) {
      if (!force) {
        return new Response(cached.body, {
          status: cached.status,
          headers: {
            "Content-Type": "application/json; charset=utf-8",
            "Cache-Control": "no-store",
          },
        });
      }

      const cachedJson = await cached.clone().json();
      const elapsed = Date.now() - (Number(cachedJson.fetchedAt) || 0);
      if (cachedJson.fetchedAt && elapsed < FORCE_COOLDOWN_MS) {
        const cooldownSec = Math.max(1, Math.ceil((FORCE_COOLDOWN_MS - elapsed) / 1000));
        return new Response(
          JSON.stringify({ ...cachedJson, fromCache: true, cooldownSec }),
          {
            status: 200,
            headers: {
              "Content-Type": "application/json; charset=utf-8",
              "Cache-Control": "no-store",
            },
          }
        );
      }
    }
  } catch (_) {}

  const apiKey = String(env?.YOUTUBE_API_KEY || "").trim();
  const hasApiKey = apiKey.length > 10;

  const [apiData, rssItems] = await Promise.all([
    hasApiKey ? fetchYouTubeApi(apiKey) : Promise.resolve({ liveItems: [], latestItems: [] }),
    fetchRssVideos(waitUntil),
  ]);

  const byId = new Map();
  const pushList = (list) => {
    for (const item of list) {
      if (!item || !item.videoId) continue;
      if (!byId.has(item.videoId)) {
        byId.set(item.videoId, item);
      } else if (item.isLive) {
        byId.get(item.videoId).isLive = true;
      }
    }
  };

  pushList(apiData.liveItems);
  pushList(apiData.latestItems);
  pushList(rssItems);

  const all = Array.from(byId.values());
  const live = all.filter((v) => v.isLive);
  const videos = all
    .filter((v) => !v.isLive)
    .sort((a, b) => (Date.parse(b.publishedAt) || 0) - (Date.parse(a.publishedAt) || 0))
    .slice(0, 36);

  const hasData = live.length > 0 || videos.length > 0;
  const ttl = hasApiKey ? CACHE_TTL_API : CACHE_TTL_RSS;

  const payload = {
    ok: hasData,
    mode: hasApiKey ? "api+rss" : "rss_only",
    updatedAt: getTaipeiTimeString(),
    fetchedAt: Date.now(),
    fromCache: false,
    liveCount: live.length,
    videoCount: videos.length,
    live,
    videos,
  };

  const bodyStr = JSON.stringify(payload);

  if (hasData) {
    try {
      const cacheResp = new Response(bodyStr, {
        status: 200,
        headers: {
          "Content-Type": "application/json; charset=utf-8",
          "Cache-Control": `public, max-age=${ttl}`,
        },
      });
      const p = caches.default.put(cacheReq, cacheResp);
      if (typeof waitUntil === "function") waitUntil(p);
      else await p;
    } catch (_) {}
  }

  return new Response(bodyStr, {
    status: hasData ? 200 : 503,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}
