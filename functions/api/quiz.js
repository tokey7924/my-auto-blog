const JSON_HEADERS = {
  "Content-Type": "application/json; charset=utf-8",
  "Cache-Control": "no-store",
};

function sanitizeSlug(raw) {
  const cleaned = String(raw || "")
    .trim()
    .replace(/^\/+|\/+$/g, "")
    .toLowerCase();
  if (!cleaned || cleaned.length > 120 || !/^[a-z0-9/_-]+$/.test(cleaned)) {
    return null;
  }
  return cleaned;
}

function normalizeStats(data) {
  const counts = Array.isArray(data?.counts) && data.counts.length === 3
    ? data.counts.map((n) => Math.max(0, parseInt(n, 10) || 0))
    : [
        Math.max(0, parseInt(data?.c0, 10) || 0),
        Math.max(0, parseInt(data?.c1, 10) || 0),
        Math.max(0, parseInt(data?.c2, 10) || 0),
      ];
  const total = Math.max(
    parseInt(data?.total, 10) || 0,
    counts[0] + counts[1] + counts[2]
  );
  const correct = Math.min(total, Math.max(0, parseInt(data?.correct, 10) || 0));
  return { total, correct, counts };
}

export async function onRequestGet({ request, env }) {
  const url = new URL(request.url);
  const slug = sanitizeSlug(url.searchParams.get("slug"));
  if (!slug) {
    return new Response(JSON.stringify({ ok: false, error: "invalid_slug" }), {
      status: 400,
      headers: JSON_HEADERS,
    });
  }

  // 優先使用 Cloudflare D1
  if (env.DB) {
    try {
      const row = await env.DB.prepare(
        "SELECT total, correct, c0, c1, c2 FROM quiz_stats WHERE slug = ?"
      )
        .bind(slug)
        .first();
      const stats = normalizeStats(row);
      return new Response(
        JSON.stringify({ ok: true, storage: "d1", ...stats }),
        { status: 200, headers: JSON_HEADERS }
      );
    } catch (err) {
      return new Response(
        JSON.stringify({ ok: false, error: "d1_read_failed" }),
        { status: 500, headers: JSON_HEADERS }
      );
    }
  }

  // 未綁定 DB 時自動退回原本的 COMMENTS_KV
  const kv = env.COMMENTS_KV;
  if (!kv) {
    return new Response(
      JSON.stringify({ ok: true, storage: "none", total: 0, correct: 0, counts: [0, 0, 0] }),
      { status: 200, headers: JSON_HEADERS }
    );
  }

  try {
    const raw = await kv.get(`quiz:${slug}`, "json");
    const stats = normalizeStats(raw);
    return new Response(
      JSON.stringify({ ok: true, storage: "kv", ...stats }),
      { status: 200, headers: JSON_HEADERS }
    );
  } catch (err) {
    return new Response(
      JSON.stringify({ ok: false, error: "kv_read_failed" }),
      { status: 500, headers: JSON_HEADERS }
    );
  }
}

export async function onRequestPost({ request, env }) {
  let body;
  try {
    body = await request.json();
  } catch {
    return new Response(JSON.stringify({ ok: false, error: "invalid_json" }), {
      status: 400,
      headers: JSON_HEADERS,
    });
  }

  const slug = sanitizeSlug(body?.slug);
  const choice = Number(body?.choice);
  const isCorrect = Boolean(body?.isCorrect);

  if (!slug || !Number.isInteger(choice) || choice < 0 || choice > 2) {
    return new Response(JSON.stringify({ ok: false, error: "invalid_params" }), {
      status: 400,
      headers: JSON_HEADERS,
    });
  }

  // 優先寫入 Cloudflare D1（原子遞增並直接回傳最新結果）
  if (env.DB) {
    try {
      const row = await env.DB.prepare(`
        INSERT INTO quiz_stats (slug, total, correct, c0, c1, c2)
        VALUES (?, 1, ?, ?, ?, ?)
        ON CONFLICT(slug) DO UPDATE SET
          total = total + 1,
          correct = correct + excluded.correct,
          c0 = c0 + excluded.c0,
          c1 = c1 + excluded.c1,
          c2 = c2 + excluded.c2
        RETURNING total, correct, c0, c1, c2
      `)
        .bind(
          slug,
          isCorrect ? 1 : 0,
          choice === 0 ? 1 : 0,
          choice === 1 ? 1 : 0,
          choice === 2 ? 1 : 0
        )
        .first();
      const stats = normalizeStats(row);
      return new Response(
        JSON.stringify({ ok: true, storage: "d1", ...stats }),
        { status: 200, headers: JSON_HEADERS }
      );
    } catch (err) {
      return new Response(
        JSON.stringify({ ok: false, error: "d1_write_failed" }),
        { status: 500, headers: JSON_HEADERS }
      );
    }
  }

  // 未綁定 DB 時自動退回原本的 COMMENTS_KV
  const kv = env.COMMENTS_KV;
  if (!kv) {
    const counts = [0, 0, 0];
    counts[choice] = 1;
    return new Response(
      JSON.stringify({
        ok: true,
        storage: "none",
        total: 1,
        correct: isCorrect ? 1 : 0,
        counts,
      }),
      { status: 200, headers: JSON_HEADERS }
    );
  }

  try {
    const key = `quiz:${slug}`;
    const existing = await kv.get(key, "json");
    const stats = normalizeStats(existing);
    stats.total += 1;
    stats.counts[choice] += 1;
    if (isCorrect) {
      stats.correct += 1;
    }
    await kv.put(key, JSON.stringify(stats));
    return new Response(
      JSON.stringify({ ok: true, storage: "kv", ...stats }),
      { status: 200, headers: JSON_HEADERS }
    );
  } catch (err) {
    return new Response(
      JSON.stringify({ ok: false, error: "kv_write_failed" }),
      { status: 500, headers: JSON_HEADERS }
    );
  }
}
