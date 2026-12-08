const VALID_CATEGORIES = new Set([
  "Bug Report",
  "Alarm / Chat Parsing",
  "Voice / Audio",
  "FiveM Capture",
  "Updater / Install",
  "Feature Request",
  "Auto Error",
]);

const VALID_SEVERITIES = new Set(["Low", "Normal", "High"]);
const SEVERITY_COLORS = {
  High: 0xef4444,
  Normal: 0x3b82f6,
  Low: 0x64748b,
};

const MAX_BODY_BYTES = 16 * 1024;
const MAX_PER_HOUR_PER_IP = 3;
const MIN_COOLDOWN_SEC = 60;
const DEDUP_WINDOW_SEC = 1800;

function jsonResp(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

function redact(text) {
  let out = String(text || "");
  out = out.replace(
    /\b(api[_-]?key|apikey|token|secret|password|authorization|bearer|cookie|xi-api-key)\b\s*[:=]\s*\S+/gi,
    "$1: [redacted]"
  );
  out = out.replace(/\b[A-Za-z0-9_\-]{32,}\b/g, "[redacted]");
  out = out.replace(/([A-Z]:\\Users\\)[^\\\s/]+/gi, "$1<user>");
  out = out.replace(/@everyone/gi, "@\u200beveryone").replace(/@here/gi, "@\u200bhere");
  out = out.replace(/<@[!&]?\d+>/g, "[mention]");
  return out.replace(/```/g, "'''").trim();
}

function isSpam(msg) {
  if (/(.)\1{10,}/.test(msg)) return "repeated character spam";
  const urls = msg.match(/https?:\/\/\S+/gi) || [];
  if (urls.length > 2) return "excessive links";
  if (/discord\.gg\/|discordapp\.com\/invite\//i.test(msg)) return "discord invite spam";
  return null;
}

async function sha256Hex(str) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(str));
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function checkRateLimit(cache, ipHash, contentHash) {
  const now = Math.floor(Date.now() / 1000);

  const dupKey = new Request(`https://ratelimit.internal/dup/${contentHash}`);
  if (await cache.match(dupKey)) {
    return { ok: false, status: 429, error: "Duplicate report recently submitted." };
  }

  const ipKey = new Request(`https://ratelimit.internal/ip/${ipHash}`);
  let stamps = [];
  const hit = await cache.match(ipKey);
  if (hit) {
    try {
      const parsed = await hit.json();
      if (Array.isArray(parsed)) stamps = parsed.filter((t) => now - t < 3600);
    } catch {
      stamps = [];
    }
  }
  if (stamps.length > 0 && now - stamps[stamps.length - 1] < MIN_COOLDOWN_SEC) {
    return { ok: false, status: 429, error: "Please wait a minute before submitting again." };
  }
  if (stamps.length >= MAX_PER_HOUR_PER_IP) {
    return { ok: false, status: 429, error: "Hourly report limit reached (3/hour)." };
  }

  stamps.push(now);
  await cache.put(
    ipKey,
    new Response(JSON.stringify(stamps), {
      headers: { "Cache-Control": "public, max-age=3600" },
    })
  );
  await cache.put(
    dupKey,
    new Response("1", {
      headers: { "Cache-Control": `public, max-age=${DEDUP_WINDOW_SEC}` },
    })
  );
  return { ok: true };
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/health") {
      return jsonResp({ ok: true, service: "911-dispatch-relay-reports" });
    }
    if (request.method !== "POST" || (url.pathname !== "/report" && url.pathname !== "/")) {
      return jsonResp({ ok: false, error: "Not found" }, 404);
    }
    if (!env.DISCORD_WEBHOOK_URL) {
      return jsonResp({ ok: false, error: "Server notification target not configured" }, 503);
    }

    const clientHdr = request.headers.get("X-Relay-Client") || "";
    if (!clientHdr.startsWith("911-dispatch-relay/")) {
      return jsonResp({ ok: false, error: "Unrecognized client" }, 403);
    }

    const rawText = await request.text();
    if (!rawText || rawText.length > MAX_BODY_BYTES) {
      return jsonResp({ ok: false, error: "Payload too large or empty" }, 400);
    }

    let data;
    try {
      data = JSON.parse(rawText);
    } catch {
      return jsonResp({ ok: false, error: "Invalid JSON" }, 400);
    }

    if (data.website && String(data.website).trim() !== "") {
      return jsonResp({ ok: true, id: "RPT-0000" });
    }

    const version = String(data.app_version || "").trim();
    if (!/^\d+\.\d+\.\d+(-[a-z0-9.]+)?$/i.test(version)) {
      return jsonResp({ ok: false, error: "Invalid app version" }, 400);
    }

    const category = VALID_CATEGORIES.has(data.category) ? data.category : "Bug Report";
    const severity = VALID_SEVERITIES.has(data.severity) ? data.severity : "Normal";
    const message = redact(data.message || "").slice(0, 1500);
    const contact = redact(data.contact || "").replace(/\n/g, " ").slice(0, 80);
    const diagnostics = redact(data.diagnostics || "").slice(0, 1800);
    const osInfo = redact(data.os || "Unknown OS").slice(0, 64);

    if (message.length < 12) {
      return jsonResp({ ok: false, error: "Description must be at least 12 characters." }, 400);
    }
    const spamReason = isSpam(message);
    if (spamReason) {
      return jsonResp({ ok: false, error: `Rejected (${spamReason}).` }, 400);
    }

    const ip = request.headers.get("CF-Connecting-IP") || "0.0.0.0";
    const ipHash = await sha256Hex(ip + (env.RATE_SALT || "dispatch-relay"));
    const contentHash = await sha256Hex(`${category}|${message.toLowerCase()}`);

    const rl = await checkRateLimit(caches.default, ipHash, contentHash);
    if (!rl.ok) {
      return jsonResp({ ok: false, error: rl.error }, rl.status);
    }

    const reportId = "RPT-" + contentHash.slice(0, 6).toUpperCase();
    const fields = [
      { name: "Category", value: category, inline: true },
      { name: "Severity", value: severity, inline: true },
      { name: "Version", value: `v${version}`, inline: true },
      { name: "OS", value: osInfo, inline: true },
    ];
    if (contact) {
      fields.push({ name: "Contact", value: contact, inline: true });
    }
    if (diagnostics) {
      fields.push({
        name: "Diagnostics (Redacted)",
        value: "```text\n" + diagnostics.slice(0, 950) + "\n```",
        inline: false,
      });
    }

    const embed = {
      title: `[${reportId}] ${category}`,
      description: message,
      color: SEVERITY_COLORS[severity] || 0x3b82f6,
      fields,
      footer: { text: `911 Dispatch Relay Secure Gateway • IP#${ipHash.slice(0, 8)}` },
      timestamp: new Date().toISOString(),
    };

    const discordResp = await fetch(env.DISCORD_WEBHOOK_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: "Dispatch Relay Reports",
        allowed_mentions: { parse: [] },
        embeds: [embed],
      }),
    });

    if (!discordResp.ok) {
      return jsonResp({ ok: false, error: "Upstream notification failed." }, 502);
    }

    return jsonResp({ ok: true, id: reportId });
  },
};
