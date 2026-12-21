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
    : [0, 0, 0];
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

  const kv = env.COMMENTS_KV;
  if (!kv) {
    return new Response(
      JSON.stringify({ ok: true, total: 0, correct: 0, counts: [0, 0, 0] }),
      { status: 200, headers: JSON_HEADERS }
    );
  }

  try {
    const raw = await kv.get(`quiz:${slug}`, "json");
    const stats = normalizeStats(raw);
    return new Response(JSON.stringify({ ok: true, ...stats }), {
      status: 200,
      headers: JSON_HEADERS,
    });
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

  const kv = env.COMMENTS_KV;
  if (!kv) {
    const counts = [0, 0, 0];
    counts[choice] = 1;
    return new Response(
      JSON.stringify({
        ok: true,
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
    return new Response(JSON.stringify({ ok: true, ...stats }), {
      status: 200,
      headers: JSON_HEADERS,
    });
  } catch (err) {
    return new Response(
      JSON.stringify({ ok: false, error: "kv_write_failed" }),
      { status: 500, headers: JSON_HEADERS }
    );
  }
}
