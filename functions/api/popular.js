const BOT_UA_RE = /bot|crawl|spider|slurp|lighthouse|pagespeed|headless|preview|facebookexternalhit|line-poker/i;
const MAX_ENTRIES = 150;
const TTL_SECONDS = 60 * 60 * 24 * 21; // KV 備援用：保留 21 天後自動清除

function jsonResponse(data, status = 200, cacheControl = "no-store") {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": cacheControl,
    },
  });
}

function getTaipeiWeekId(offsetDays = 0) {
  const now = new Date(Date.now() + 8 * 3600 * 1000 + offsetDays * 86400 * 1000);
  const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
  const dayNum = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  const weekNo = Math.ceil(((d - yearStart) / 86400000 + 1) / 7);
  return `${d.getUTCFullYear()}-W${String(weekNo).padStart(2, "0")}`;
}

function normalizePath(raw) {
  if (typeof raw !== "string") return "";
  let p = raw.trim();
  try {
    p = decodeURIComponent(p);
  } catch (_) {}
  p = p.split("?")[0].split("#")[0];
  if (!p.startsWith("/posts/") || p.length > 300) return "";
  if (!p.endsWith("/")) p += "/";
  return p;
}

async function readWeekMap(kv, key) {
  const raw = await kv.get(key);
  if (!raw) return {};
  try {
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
  } catch (_) {
    return {};
  }
}

function mapToSortedList(map) {
  return Object.entries(map)
    .map(([path, info]) => ({
      path,
      title: typeof info?.title === "string" ? info.title.trim() : "",
      views: Number.isFinite(Number(info?.views)) ? Math.floor(Number(info.views)) : 0,
    }))
    .filter((item) => item.path.startsWith("/posts/") && item.title && item.views > 0)
    .sort((a, b) => b.views - a.views);
}

function normalizeRows(rows) {
  return (rows || [])
    .map((r) => ({
      path: typeof r?.path === "string" ? r.path : "",
      title: typeof r?.title === "string" ? r.title.trim() : "",
      views: Number.isFinite(Number(r?.views)) ? Math.floor(Number(r.views)) : 0,
    }))
    .filter((item) => item.path.startsWith("/posts/") && item.title && item.views > 0);
}

export async function onRequestGet({ request, env }) {
  const url = new URL(request.url);
  const limitParam = parseInt(url.searchParams.get("limit") || "5", 10);
  const limit = Number.isFinite(limitParam) ? Math.min(Math.max(limitParam, 1), 10) : 5;

  const thisWeekId = getTaipeiWeekId(0);
  const prevWeekId = getTaipeiWeekId(-7);

  // 優先使用 Cloudflare D1
  if (env && env.DB) {
    try {
      const curRes = await env.DB.prepare(
        "SELECT path, title, views FROM popular_weekly WHERE week_key = ? ORDER BY views DESC LIMIT ?"
      )
        .bind(thisWeekId, limit)
        .all();

      const items = normalizeRows(curRes.results).slice(0, limit);

      if (items.length < limit) {
        const prevRes = await env.DB.prepare(
          "SELECT path, title, views FROM popular_weekly WHERE week_key = ? ORDER BY views DESC LIMIT ?"
        )
          .bind(prevWeekId, limit)
          .all();

        const seen = new Set(items.map((x) => x.path));
        for (const item of normalizeRows(prevRes.results)) {
          if (items.length >= limit) break;
          if (!seen.has(item.path)) {
            seen.add(item.path);
            items.push(item);
          }
        }
      }

      return jsonResponse(
        { ok: true, storage: "d1", items },
        200,
        items.length > 0 ? "public, max-age=60, s-maxage=60" : "no-store"
      );
    } catch (_) {
      return jsonResponse({ ok: false, error: "d1_read_failed" }, 500);
    }
  }

  // 未綁定 DB 時退回原本的 COMMENTS_KV
  if (!env || !env.COMMENTS_KV) {
    return jsonResponse({ error: "Storage not configured" }, 500);
  }

  const currentList = mapToSortedList(
    await readWeekMap(env.COMMENTS_KV, `popular:week:${thisWeekId}`)
  );

  const items = currentList.slice(0, limit);
  if (items.length < limit) {
    const prevList = mapToSortedList(
      await readWeekMap(env.COMMENTS_KV, `popular:week:${prevWeekId}`)
    );
    const seen = new Set(items.map((x) => x.path));
    for (const item of prevList) {
      if (items.length >= limit) break;
      if (!seen.has(item.path)) {
        seen.add(item.path);
        items.push(item);
      }
    }
  }

  return jsonResponse(
    { ok: true, storage: "kv", items },
    200,
    items.length > 0 ? "public, max-age=60, s-maxage=60" : "no-store"
  );
}

export async function onRequestPost({ request, env }) {
  const ua = request.headers.get("User-Agent") || "";
  if (BOT_UA_RE.test(ua)) {
    return jsonResponse({ ok: true, skipped: true });
  }

  let body;
  try {
    body = await request.json();
  } catch (_) {
    return jsonResponse({ error: "Invalid JSON body" }, 400);
  }

  const path = normalizePath(body && body.path);
  const title = typeof body?.title === "string" ? body.title.trim().slice(0, 160) : "";
  if (!path || !title) {
    return jsonResponse({ error: "Invalid article path or title" }, 400);
  }

  const weekId = getTaipeiWeekId(0);

  // 優先寫入 Cloudflare D1（原子遞增，不覆蓋並發瀏覽數）
  if (env && env.DB) {
    try {
      const row = await env.DB.prepare(`
        INSERT INTO popular_weekly (week_key, path, title, views, updated_at)
        VALUES (?, ?, ?, 1, CURRENT_TIMESTAMP)
        ON CONFLICT(week_key, path) DO UPDATE SET
          title = excluded.title,
          views = views + 1,
          updated_at = CURRENT_TIMESTAMP
        RETURNING views
      `)
        .bind(weekId, path, title)
        .first();

      const views = Number.isFinite(Number(row?.views)) ? Math.floor(Number(row.views)) : 1;
      return jsonResponse({ ok: true, storage: "d1", views });
    } catch (_) {
      return jsonResponse({ ok: false, error: "d1_write_failed" }, 500);
    }
  }

  // 未綁定 DB 時退回原本的 COMMENTS_KV
  if (!env || !env.COMMENTS_KV) {
    return jsonResponse({ error: "Storage not configured" }, 500);
  }

  const weekKey = `popular:week:${weekId}`;
  const map = await readWeekMap(env.COMMENTS_KV, weekKey);
  const prevViews = Number.isFinite(Number(map[path]?.views)) ? Math.floor(Number(map[path].views)) : 0;
  map[path] = { title, views: prevViews + 1 };

  const entries = Object.entries(map);
  let nextMap = map;
  if (entries.length > MAX_ENTRIES) {
    entries.sort((a, b) => (Number(b[1]?.views) || 0) - (Number(a[1]?.views) || 0));
    nextMap = Object.fromEntries(entries.slice(0, MAX_ENTRIES));
  }

  await env.COMMENTS_KV.put(weekKey, JSON.stringify(nextMap), {
    expirationTtl: TTL_SECONDS,
  });

  return jsonResponse({ ok: true, storage: "kv", views: map[path].views });
}
