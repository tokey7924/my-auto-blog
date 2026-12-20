const VALID_TYPES = ["useful", "shock", "watch"];
const KV_PREFIX = "reactions:";

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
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

function sanitizeCounts(obj) {
  const counts = { useful: 0, shock: 0, watch: 0 };
  if (!obj || typeof obj !== "object") return counts;
  for (const key of VALID_TYPES) {
    const val = Number(obj[key]);
    counts[key] = Number.isFinite(val) && val > 0 ? Math.floor(val) : 0;
  }
  return counts;
}

async function readCounts(kv, path) {
  const raw = await kv.get(KV_PREFIX + path);
  if (!raw) return { useful: 0, shock: 0, watch: 0 };
  try {
    return sanitizeCounts(JSON.parse(raw));
  } catch (_) {
    return { useful: 0, shock: 0, watch: 0 };
  }
}

export async function onRequestGet({ request, env }) {
  if (!env || !env.COMMENTS_KV) {
    return jsonResponse({ error: "KV storage not configured" }, 500);
  }
  const url = new URL(request.url);
  const path = normalizePath(url.searchParams.get("path") || "");
  if (!path) {
    return jsonResponse({ error: "Invalid article path" }, 400);
  }
  const counts = await readCounts(env.COMMENTS_KV, path);
  return jsonResponse({ ok: true, counts });
}

export async function onRequestPost({ request, env }) {
  if (!env || !env.COMMENTS_KV) {
    return jsonResponse({ error: "KV storage not configured" }, 500);
  }

  let body;
  try {
    body = await request.json();
  } catch (_) {
    return jsonResponse({ error: "Invalid JSON body" }, 400);
  }

  const path = normalizePath(body && body.path);
  if (!path) {
    return jsonResponse({ error: "Invalid article path" }, 400);
  }

  const add = typeof body.add === "string" && VALID_TYPES.includes(body.add) ? body.add : "";
  const remove = typeof body.remove === "string" && VALID_TYPES.includes(body.remove) ? body.remove : "";

  if (!add && !remove) {
    return jsonResponse({ error: "Invalid reaction type" }, 400);
  }
  if (add && remove && add === remove) {
    const counts = await readCounts(env.COMMENTS_KV, path);
    return jsonResponse({ ok: true, counts });
  }

  const counts = await readCounts(env.COMMENTS_KV, path);
  if (remove && counts[remove] > 0) {
    counts[remove] -= 1;
  }
  if (add) {
    counts[add] += 1;
  }

  await env.COMMENTS_KV.put(KV_PREFIX + path, JSON.stringify(counts));
  return jsonResponse({ ok: true, counts });
}
