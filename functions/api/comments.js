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

async function verifyTurnstile(token, secret, clientIp) {
  const formData = new URLSearchParams();
  formData.append("secret", secret);
  formData.append("response", token);
  if (clientIp) {
    formData.append("remoteip", clientIp);
  }

  const resp = await fetch(
    "https://challenges.cloudflare.com/turnstile/v0/siteverify",
    {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: formData.toString(),
    }
  );

  if (!resp.ok) {
    return { success: false, codes: [`http-${resp.status}`] };
  }
  const data = await resp.json();
  return {
    success: Boolean(data && data.success),
    codes: (data && data["error-codes"]) || [],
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

  // 第一道防線：隱藏陷阱欄位（機器人自動填入即靜默忽略）
  if (body.hp && String(body.hp).trim() !== "") {
    return jsonResponse({ ok: true });
  }

  // 第二道防線：Cloudflare Turnstile 後端驗證
  const turnstileSecret = String(env.TURNSTILE_SECRET_KEY || "").trim();
  if (turnstileSecret) {
    const turnstileToken = String(body.turnstileToken || "").trim();
    if (!turnstileToken) {
      return jsonResponse({ error: "請等待人機驗證完成後再送出留言" }, 400);
    }
    const clientIp = request.headers.get("CF-Connecting-IP") || "";
    try {
      const verify = await verifyTurnstile(turnstileToken, turnstileSecret, clientIp);
      if (!verify.success) {
        return jsonResponse({ error: "人機驗證未通過或已過期，請重新驗證後再試" }, 403);
      }
    } catch (_) {
      return jsonResponse({ error: "人機驗證服務暫時異常，請稍後再試" }, 502);
    }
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
  await env.COMMENTS_KV.put(key, JSON.stringify(list.slice(0, 100)));

  return jsonResponse({ comment: toPublicComment(newItem) }, 201);
}
