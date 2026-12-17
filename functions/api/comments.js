function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

function normalizePath(rawPath) {
  let p = String(rawPath || "").trim();
  try {
    p = decodeURIComponent(p);
  } catch (_) {}
  p = "/" + p.replace(/^\/+|\/+$/g, "");
  return p.slice(0, 200);
}

function toPublicComment(item) {
  return {
    id: item.id,
    name: item.name,
    website: item.website || "",
    content: item.content,
    createdAt: item.createdAt,
  };
}

export async function onRequestGet({ request, env }) {
  if (!env.COMMENTS_KV) {
    return jsonResponse({ error: "留言資料庫尚未完成 KV 綁定" }, 503);
  }
  const url = new URL(request.url);
  const path = normalizePath(url.searchParams.get("path"));
  if (!path || path === "/") {
    return jsonResponse({ comments: [] });
  }

  const list = (await env.COMMENTS_KV.get(`comments:${path}`, "json")) || [];
  return jsonResponse({ comments: list.map(toPublicComment) });
}

export async function onRequestPost({ request, env }) {
  if (!env.COMMENTS_KV) {
    return jsonResponse({ error: "留言資料庫尚未完成 KV 綁定" }, 503);
  }

  let body;
  try {
    body = await request.json();
  } catch (_) {
    return jsonResponse({ error: "請求格式錯誤" }, 400);
  }

  // 隱藏陷阱欄位：若被機器人自動填入則靜默忽略
  if (body.hp && String(body.hp).trim() !== "") {
    return jsonResponse({ ok: true });
  }

  const path = normalizePath(body.path);
  const name = String(body.name || "").trim().slice(0, 40);
  const email = String(body.email || "").trim().slice(0, 100);
  const content = String(body.content || "").trim().slice(0, 1000);
  const rawWebsite = String(body.website || "").trim().slice(0, 200);

  if (!path || path === "/") {
    return jsonResponse({ error: "無效的文章路徑" }, 400);
  }
  if (!name) {
    return jsonResponse({ error: "請填寫名稱" }, 400);
  }
  if (!content) {
    return jsonResponse({ error: "請撰寫留言內容" }, 400);
  }

  let safeWebsite = "";
  if (rawWebsite) {
    if (/^https?:\/\//i.test(rawWebsite)) {
      safeWebsite = rawWebsite;
    } else if (/^[a-z0-9.-]+\.[a-z]{2,}/i.test(rawWebsite)) {
      safeWebsite = "https://" + rawWebsite;
    }
  }

  const key = `comments:${path}`;
  const list = (await env.COMMENTS_KV.get(key, "json")) || [];

  const newItem = {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    name,
    email,
    website: safeWebsite,
    content,
    createdAt: new Date().toISOString(),
  };

  list.unshift(newItem);
  // 單篇文章最多保留最新 100 則留言
  await env.COMMENTS_KV.put(key, JSON.stringify(list.slice(0, 100)));

  return jsonResponse({ comment: toPublicComment(newItem) }, 201);
}
