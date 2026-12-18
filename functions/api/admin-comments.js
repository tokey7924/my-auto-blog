function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Robots-Tag": "noindex, nofollow",
    },
  });
}

async function isPasswordValid(provided, expected) {
  if (!provided || !expected) return false;
  const enc = new TextEncoder();
  const [hashA, hashB] = await Promise.all([
    crypto.subtle.digest("SHA-256", enc.encode(String(provided))),
    crypto.subtle.digest("SHA-256", enc.encode(String(expected))),
  ]);
  const viewA = new Uint8Array(hashA);
  const viewB = new Uint8Array(hashB);
  let diff = 0;
  for (let i = 0; i < viewA.length; i++) {
    diff |= viewA[i] ^ viewB[i];
  }
  return diff === 0;
}

async function requireAdmin(request, env) {
  if (!env.COMMENTS_KV) {
    return jsonResponse({ error: "留言資料庫尚未完成 KV 綁定" }, 503);
  }
  const expected = String(env.ADMIN_PASSWORD || "").trim();
  if (!expected) {
    return jsonResponse({ error: "尚未在 Cloudflare Pages 設定 ADMIN_PASSWORD 環境變數" }, 503);
  }
  const provided = String(request.headers.get("X-Admin-Password") || "").trim();
  const ok = await isPasswordValid(provided, expected);
  if (!ok) {
    return jsonResponse({ error: "管理密碼錯誤" }, 401);
  }
  return null;
}

export async function onRequestGet({ request, env }) {
  const authError = await requireAdmin(request, env);
  if (authError) return authError;

  const url = new URL(request.url);
  const cursor = url.searchParams.get("cursor") || undefined;

  // 每次最多讀取 35 篇有留言的文章，確保穩定低於 Cloudflare 免費版單次子請求上限
  const listed = await env.COMMENTS_KV.list({
    prefix: "comments:",
    limit: 35,
    cursor,
  });

  const keys = (listed && listed.keys) || [];
  const entries = await Promise.all(
    keys.map(async (k) => {
      const items = (await env.COMMENTS_KV.get(k.name, "json")) || [];
      const path = k.name.slice("comments:".length);
      return items.map((item) => ({
        kvKey: k.name,
        path,
        id: item.id || "",
        name: item.name || "訪客",
        email: item.email || "",
        website: item.website || "",
        content: item.content || "",
        createdAt: item.createdAt || "",
      }));
    })
  );

  const comments = entries.flat().sort((a, b) => {
    const timeA = Date.parse(a.createdAt) || 0;
    const timeB = Date.parse(b.createdAt) || 0;
    return timeB - timeA;
  });

  return jsonResponse({
    comments,
    articleCount: keys.length,
    nextCursor: listed && !listed.list_complete ? listed.cursor : null,
  });
}

async function handleDelete({ request, env }) {
  const authError = await requireAdmin(request, env);
  if (authError) return authError;

  let body;
  try {
    body = await request.json();
  } catch (_) {
    return jsonResponse({ error: "請求格式錯誤" }, 400);
  }

  const kvKey = String(body.kvKey || "").trim();
  const id = String(body.id || "").trim();

  if (!kvKey.startsWith("comments:") || !id) {
    return jsonResponse({ error: "缺少有效的文章鍵值或留言 ID" }, 400);
  }

  const list = (await env.COMMENTS_KV.get(kvKey, "json")) || [];
  const nextList = list.filter((item) => String(item.id || "") !== id);

  if (nextList.length === list.length) {
    return jsonResponse({ error: "找不到該則留言（可能已被刪除）" }, 404);
  }

  if (nextList.length === 0) {
    await env.COMMENTS_KV.delete(kvKey);
  } else {
    await env.COMMENTS_KV.put(kvKey, JSON.stringify(nextList));
  }

  return jsonResponse({ ok: true, remaining: nextList.length });
}

export async function onRequestPost(context) {
  return handleDelete(context);
}

export async function onRequestDelete(context) {
  return handleDelete(context);
}
