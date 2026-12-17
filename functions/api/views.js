export async function onRequestGet(context) {
  const { env, request } = context;
  const headers = {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
  };

  if (!env.VIEWS_KV) {
    return new Response(
      JSON.stringify({ error: "尚未綁定 VIEWS_KV", today: 0, total: 0 }),
      { status: 500, headers }
    );
  }

  // 以台灣時間作為每日歸零基準 (YYYY-MM-DD)
  const twDate = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Taipei",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());

  const todayKey = `daily:${twDate}`;
  const totalKey = "total_views";
  const url = new URL(request.url);
  const shouldIncrement = url.searchParams.get("inc") === "1";

  let todayCount = parseInt((await env.VIEWS_KV.get(todayKey)) || "0", 10);
  let totalCount = parseInt((await env.VIEWS_KV.get(totalKey)) || "0", 10);

  if (shouldIncrement) {
    todayCount += 1;
    totalCount += 1;
    await Promise.all([
      env.VIEWS_KV.put(todayKey, String(todayCount), { expirationTtl: 2592000 }),
      env.VIEWS_KV.put(totalKey, String(totalCount)),
    ]);
  }

  return new Response(
    JSON.stringify({ date: twDate, today: todayCount, total: totalCount }),
    { headers }
  );
}
