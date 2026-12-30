// Capture one web page for the Reviewer-anything cluster (Web Review).
//
// Usage: node scripts/webreview_scan.mjs <url> [--out DIR] [--viewports desktop,tablet,mobile]
//
// Loads the page in headless Chromium (Playwright) at each viewport and writes:
//   scan.json        page facts as evidence items with stable ids (E1, E2...)
//                    plus screenshot slices (S-desktop-1, S-mobile-2...)
//   shots/*.png      full-page screenshots cut into slices of at most 2000 px
//   page.html        the rendered HTML (desktop), for thaidoc_extract.py -> P-ids
//   source-url.txt   the URL asked for, the final URL and the capture time
//
// Safety: http(s) only. Public hosts, or loopback (localhost, 127.0.0.1, ::1)
// for a local my-project app. Other private, link-local or .internal hosts are
// refused, both as written in the URL and as the host name resolves in DNS
// Every connection of the browser (page, sub-resource, redirect, popup,
// WebSocket, link check) goes through a small guard proxy in this script. It
// checks the host and connects to the address it checked, so a page that is not
// itself on loopback can never reach this machine or an internal host. The guard
// uses HTTPS_PROXY / HTTP_PROXY / NO_PROXY when set; that proxy resolves the
// name again, so DNS rebinding is then for it to stop. Behind a company proxy set
// them, because the system proxy setting is not read.
// Every request that is not GET or HEAD is aborted, so no form is
// submitted and no beacon is sent. No login, no cookies kept, no outbound link
// followed. Same-origin link checks use GET, at most 30 links.
//
// Exit codes: 0 ok, 2 bad or refused URL, 5 page failed to load, 6 Playwright missing.
//
// Patterns adapted from ai-marketing-claude (MIT, Zubair Trabzada), ui-audit-skill
// (MIT, Eremitia) and webdesign-agency-skills (Apache-2.0, Peter Hadorn); see
// .claude/skills/web-review/SKILL.md, section Sources.

import fs from "node:fs";
import dns from "node:dns";
import http from "node:http";
import { createRequire } from "node:module";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const VIEWPORTS = {
  desktop: { width: 1366, height: 768, isMobile: false, hasTouch: false },
  tablet: { width: 768, height: 1024, isMobile: true, hasTouch: true },
  mobile: { width: 390, height: 844, isMobile: true, hasTouch: true },
};
const SLICE = 2000;
const MAX_HEIGHT = 20000;
const LIMIT = 30;
const TIMEOUT = 45000;
const ENV_BLOCK = /ERR_TUNNEL_CONNECTION_FAILED|ERR_PROXY_CONNECTION_FAILED|ERR_PROXY|ERR_NAME_NOT_RESOLVED/;

export class ScanError extends Error {
  constructor(code, message) {
    super(message);
    this.code = code;
  }
}

function isPrivateIPv4(host) {
  const p = host.split(".").map(Number);
  return (
    p[0] === 10 || p[0] === 0 || (p[0] === 172 && p[1] >= 16 && p[1] <= 31) ||
    (p[0] === 192 && p[1] === 168) || (p[0] === 169 && p[1] === 254) ||
    (p[0] === 100 && p[1] >= 64 && p[1] <= 127) || p[0] >= 224
  );
}

// True for an address a public page must never resolve to. `loopback` is the
// loopback range itself, refused unless the URL names loopback directly.
export function isRefusedIP(ip, { loopback = true } = {}) {
  const host = String(ip).toLowerCase();
  if (net.isIPv4(host)) return isPrivateIPv4(host) || (loopback && /^127\./.test(host));
  if (!net.isIPv6(host)) return false;
  if (host === "::" || /^0*:(0*:)*0*$/.test(host)) return true; // unspecified address
  if (loopback && /^(0*:)*:?0*1$/.test(host)) return true; // ::1 in any spelling
  return /^(fc|fd|fe8|fe9|fea|feb|::ffff:)/.test(host);
}

export function checkUrl(raw) {
  let url;
  try {
    url = new URL(String(raw).trim());
  } catch {
    throw new ScanError(2, `not a URL: ${raw}`);
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new ScanError(2, `only http(s) URLs are allowed, not ${url.protocol}`);
  }
  if (url.username || url.password) throw new ScanError(2, "URLs with credentials are refused");
  const host = url.hostname.replace(/^\[|\]$/g, "").toLowerCase();
  const loopback = host === "localhost" || host === "::1" || (net.isIPv4(host) && host.startsWith("127."));
  if (loopback) return { url, local: true };
  if (host.endsWith(".local") || host.endsWith(".internal") || host.endsWith(".localhost")) {
    throw new ScanError(2, `refused internal host ${host}`);
  }
  if (isRefusedIP(host, { loopback: false })) throw new ScanError(2, `refused non-public address ${host}`);
  return { url, local: false };
}

// Resolve a public host name and refuse it when any address is not public.
// Returns the address to connect to.
export async function checkResolved(url, lookup = dns.promises.lookup) {
  const host = url.hostname.replace(/^\[|\]$/g, "").toLowerCase();
  if (net.isIP(host)) return host;
  let addresses;
  try {
    addresses = await lookup(host, { all: true });
  } catch (error) {
    throw new ScanError(5, `cannot resolve ${host}: ${error.code || error.message}`);
  }
  const bad = addresses.find((a) => isRefusedIP(a.address));
  if (bad) throw new ScanError(2, `refused ${host}: it resolves to non-public address ${bad.address}`);
  return (addresses.find((a) => a.family === 4) || addresses[0]).address;
}

// A page, sub-resource or redirect target. Loopback is allowed only when the
// review itself started on loopback: a public page may never reach it.
export async function checkTarget(raw, startedLocal, lookup) {
  const { url, local } = checkUrl(raw);
  if (local && !startedLocal) throw new ScanError(2, `refused ${url.hostname}: a public page may not lead to this machine`);
  return local ? url.hostname.replace(/^\[|\]$/g, "") : checkResolved(url, lookup);
}

// The proxy the environment asks for, or null for a direct connection.
export function upstreamProxy(host, secure, env = process.env) {
  const skip = (env.NO_PROXY || env.no_proxy || "").split(",").map((s) => s.trim().toLowerCase().replace(/^\*?\./, "")).filter(Boolean);
  if (skip.some((s) => s === "*" || host === s || host.endsWith(`.${s}`))) return null;
  const raw = secure ? env.HTTPS_PROXY || env.https_proxy : env.HTTP_PROXY || env.http_proxy;
  return raw ? new URL(raw.includes("://") ? raw : `http://${raw}`) : null;
}

const proxyAuth = (up) =>
  up.username ? { "Proxy-Authorization": `Basic ${Buffer.from(`${decodeURIComponent(up.username)}:${decodeURIComponent(up.password)}`).toString("base64")}` } : {};

// The guard proxy. `refused` collects the hosts it did not connect to.
export async function startGuard(startedLocal, lookup) {
  const refused = new Set();
  const sockets = new Set();
  const allow = async (host) => {
    try {
      return await checkTarget(`http://${net.isIPv6(host) ? `[${host}]` : host}/`, startedLocal, lookup);
    } catch (error) {
      if (error.code === 2) refused.add(host);
      throw error;
    }
  };
  const server = http.createServer(async (req, res) => {
    try {
      const url = new URL(req.url);
      const host = url.hostname.replace(/^\[|\]$/g, "");
      const address = await allow(host);
      const isLocal = checkUrl(url.href).local;
      const up = isLocal ? null : upstreamProxy(host, false);
      const headers = { ...req.headers, ...(up ? proxyAuth(up) : {}) };
      delete headers["proxy-connection"];
      const out = http.request(
        up
          ? { host: up.hostname, port: up.port || 80, method: req.method, path: url.href, headers }
          : { host: address, port: url.port || 80, method: req.method, path: url.pathname + url.search, headers },
        (answer) => {
          answer.on("error", () => res.destroy());
          try {
            res.writeHead(answer.statusCode, answer.rawHeaders);
            answer.pipe(res);
          } catch {
            out.destroy(); // a status or header Node will not send on
            res.destroy();
          }
        },
      );
      out.on("error", () => res.destroy());
      res.on("close", () => out.destroy());
      req.pipe(out);
    } catch (error) {
      if (error.code === 2) res.writeHead(403).end();
      else res.destroy();
    }
  });
  server.on("connect", async (req, client, head) => {
    client.on("error", () => {});
    try {
      const [, rawHost, port] = /^(.+):(\d+)$/.exec(req.url);
      const host = rawHost.replace(/^\[|\]$/g, "");
      const address = await allow(host);
      const isLocal = checkUrl(`http://${rawHost}/`).local;
      const up = isLocal ? null : upstreamProxy(host, true);
      const join = (socket, first) => {
        sockets.add(socket);
        socket.on("close", () => sockets.delete(socket) && client.destroy());
        client.on("close", () => socket.destroy());
        client.write("HTTP/1.1 200 Connection established\r\n\r\n");
        if (first?.length) client.write(first);
        if (head.length) socket.write(head);
        socket.pipe(client).pipe(socket);
      };
      if (up) {
        const ask = http.request({ host: up.hostname, port: up.port || 80, method: "CONNECT", path: req.url, headers: { Host: req.url, ...proxyAuth(up) } });
        ask.on("connect", (answer, socket, first) => {
          socket.on("error", () => client.destroy());
          if (answer.statusCode === 200) return join(socket, first);
          client.end(`HTTP/1.1 ${answer.statusCode} Refused\r\n\r\n`);
          return socket.destroy();
        });
        ask.on("error", () => client.destroy());
        ask.end();
      } else {
        const socket = net.connect(Number(port), address);
        socket.on("error", () => client.end("HTTP/1.1 502 Bad Gateway\r\n\r\n"));
        socket.once("connect", () => join(socket));
      }
    } catch (error) {
      client.end(`HTTP/1.1 ${error.code === 2 ? 403 : 502} Refused\r\n\r\n`);
    }
  });
  server.on("connection", (socket) => {
    sockets.add(socket);
    socket.on("close", () => sockets.delete(socket));
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return {
    server: `http://127.0.0.1:${server.address().port}`,
    refused,
    close: () => {
      server.close();
      sockets.forEach((socket) => socket.destroy());
    },
  };
}

export function folderName(url) {
  const slug = `${url.hostname}-${url.port}-${url.pathname}`.replace(/[^A-Za-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  return slug.slice(0, 80) || "page";
}

// Runs inside the page. Returns raw facts; ids are added in Node.
function collectFacts(limit) {
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none" && s.opacity !== "0";
  };
  const selectorOf = (el) => {
    if (el.id) return `#${CSS.escape(el.id)}`;
    const parts = [];
    let node = el;
    while (node && node.nodeType === 1 && parts.length < 4) {
      let part = node.tagName.toLowerCase();
      const parent = node.parentElement;
      if (parent) {
        const same = [...parent.children].filter((c) => c.tagName === node.tagName);
        if (same.length > 1) part += `:nth-of-type(${same.indexOf(node) + 1})`;
      }
      parts.unshift(part);
      node = parent;
    }
    return parts.join(" > ");
  };
  const box = (el) => {
    const r = el.getBoundingClientRect();
    return { x: Math.round(r.x + scrollX), y: Math.round(r.y + scrollY), w: Math.round(r.width), h: Math.round(r.height) };
  };
  const text = (el, n = 120) => (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim().slice(0, n);
  const rgb = (c) => {
    const m = c.match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    const v = m[1].split(/[ ,/]+/).filter(Boolean).map(Number);
    return { r: v[0], g: v[1], b: v[2], a: v.length > 3 ? v[3] : 1 };
  };
  const lum = ({ r, g, b }) => {
    const f = (x) => {
      x /= 255;
      return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
    };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const background = (el) => {
    let node = el;
    while (node && node.nodeType === 1) {
      const s = getComputedStyle(node);
      if (s.backgroundImage && s.backgroundImage !== "none") return null; // image behind text: unknown
      const c = rgb(s.backgroundColor);
      if (c && c.a >= 0.99) return c;
      node = node.parentElement;
    }
    return { r: 255, g: 255, b: 255, a: 1 };
  };
  const meta = (name) => {
    const el = document.querySelector(`meta[name="${name}"], meta[property="${name}"]`);
    return el ? el.getAttribute("content") || "" : null;
  };

  const facts = [];
  const push = (kind, detail, el) => {
    const item = { kind, ...detail };
    if (el) {
      item.selector = selectorOf(el);
      item.box = box(el);
    }
    facts.push(item);
  };

  const headings = [...document.querySelectorAll("h1,h2,h3,h4,h5,h6")].filter(visible);
  push("page", {
    title: document.title || null,
    lang: document.documentElement.getAttribute("lang"),
    description: meta("description"),
    viewport_meta: meta("viewport"),
    robots: meta("robots"),
    canonical: document.querySelector('link[rel="canonical"]')?.href || null,
    og_title: meta("og:title"),
    og_image: meta("og:image"),
    h1: headings.filter((h) => h.tagName === "H1").map((h) => text(h)),
    landmarks: ["header", "nav", "main", "footer"].filter((t) => document.querySelector(`${t}, [role="${t === "header" ? "banner" : t === "footer" ? "contentinfo" : t === "nav" ? "navigation" : "main"}"]`)),
    forms: document.forms.length,
    images: document.images.length,
    structured_data: document.querySelectorAll('script[type="application/ld+json"]').length,
    tel_links: document.querySelectorAll('a[href^="tel:"]').length,
    mailto_links: document.querySelectorAll('a[href^="mailto:"]').length,
  });

  let previous = 0;
  for (const h of headings) {
    const level = Number(h.tagName[1]);
    if (previous && level > previous + 1) push("heading_skip", { from: `h${previous}`, to: `h${level}`, text: text(h) }, h);
    previous = level;
  }

  [...document.images].filter((img) => visible(img) && !img.hasAttribute("alt")).slice(0, limit)
    .forEach((img) => push("img_no_alt", { src: (img.currentSrc || img.src || "").slice(0, 200) }, img));

  const fields = [...document.querySelectorAll("input, select, textarea")].filter(
    (f) => visible(f) && !["hidden", "submit", "button", "reset", "image"].includes(f.type),
  );
  fields.filter((f) => !(f.labels && f.labels.length) && !f.getAttribute("aria-label") && !f.getAttribute("aria-labelledby") && !f.title)
    .slice(0, limit)
    .forEach((f) => push("input_no_label", { type: f.type || f.tagName.toLowerCase(), placeholder: f.placeholder || null }, f));

  const controls = [...document.querySelectorAll('a[href], button, [role="button"], input[type="submit"], input[type="button"]')].filter(visible);
  controls.filter((c) => !text(c) && !c.getAttribute("aria-label") && !c.getAttribute("title") && !c.querySelector("img[alt]:not([alt=''])"))
    .slice(0, limit)
    .forEach((c) => push("control_no_name", { tag: c.tagName.toLowerCase() }, c));

  let contrast = 0;
  const seen = new Set();
  for (const el of document.querySelectorAll("body *")) {
    if (contrast >= limit) break;
    if (!visible(el) || ![...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
    const s = getComputedStyle(el);
    const fg = rgb(s.color);
    const bg = background(el);
    if (!fg || !bg || fg.a < 0.99) continue;
    const [a, b] = [lum(fg), lum(bg)].sort((x, y) => y - x);
    const ratio = (a + 0.05) / (b + 0.05);
    const size = parseFloat(s.fontSize);
    const large = size >= 24 || (size >= 18.66 && Number(s.fontWeight) >= 700);
    const need = large ? 3 : 4.5;
    const key = `${s.color}|${bg.r},${bg.g},${bg.b}|${need}`;
    if (ratio < need && !seen.has(key)) {
      seen.add(key);
      contrast += 1;
      push("low_contrast", { ratio: Math.round(ratio * 100) / 100, need, color: s.color, background: `rgb(${bg.r}, ${bg.g}, ${bg.b})`, font_px: size, text: text(el, 80) }, el);
    }
  }

  const doc = document.documentElement;
  push("layout", { page_height: doc.scrollHeight, page_width: doc.scrollWidth, viewport_width: doc.clientWidth });
  // Not innerWidth: a mobile browser grows it to fit an overflowing page, which hides the overflow.
  if (doc.scrollWidth > doc.clientWidth + 1) push("horizontal_overflow", { page_width: doc.scrollWidth, viewport_width: doc.clientWidth });

  if (matchMedia("(pointer: coarse)").matches || innerWidth < 800) {
    controls.filter((c) => {
      const r = c.getBoundingClientRect();
      return (r.width < 24 || r.height < 24) && getComputedStyle(c).display !== "inline";
    }).slice(0, limit)
      .forEach((c) => {
        const r = c.getBoundingClientRect();
        push("small_target", { w: Math.round(r.width), h: Math.round(r.height), text: text(c, 60) }, c);
      });
  }

  const ctas = controls.filter((c) => c.tagName === "BUTTON" || /btn|button|cta/i.test(c.className || "") || c.getAttribute("role") === "button")
    .slice(0, limit)
    .map((c) => ({ text: text(c, 60), y: box(c).y }));
  push("ctas", { items: ctas });

  const links = [...document.querySelectorAll("a[href]")].map((a) => a.href).filter((h) => /^https?:/.test(h));
  push("links", {
    total: links.length,
    same_origin: [...new Set(links.filter((h) => new URL(h).origin === location.origin).map((h) => h.split("#")[0]))],
    external: new Set(links.filter((h) => new URL(h).origin !== location.origin).map((h) => new URL(h).hostname)).size,
  });
  return facts;
}

async function loadPlaywright() {
  try {
    return (await import("playwright")).chromium;
  } catch {
    // A global install is found through NODE_PATH, which only require() reads.
  }
  try {
    return createRequire(import.meta.url)("playwright").chromium;
  } catch {
    throw new ScanError(6, "Playwright is not installed; run `npm install playwright` and `npx playwright install chromium`");
  }
}

export async function scan(rawUrl, { out, viewports = ["desktop", "tablet", "mobile"] } = {}) {
  const { url, local } = checkUrl(rawUrl);
  if (!local) await checkResolved(url);
  const unknown = viewports.filter((v) => !VIEWPORTS[v]);
  if (unknown.length) throw new ScanError(2, `unknown viewport ${unknown.join(", ")}`);
  const chromium = await loadPlaywright();
  out = out || path.join(ROOT, "runs", "webreview", folderName(url));
  fs.mkdirSync(path.join(out, "shots"), { recursive: true });

  const guard = await startGuard(local);
  // <-loopback>: send loopback requests through the guard too.
  const browser = await chromium
    .launch({ proxy: { server: guard.server, bypass: "<-loopback>" }, args: ["--force-webrtc-ip-handling-policy=disable_non_proxied_udp"] })
    .catch((error) => {
      guard.close();
      throw error;
    });
  const evidence = [];
  const shots = [];
  let counter = 0;
  const add = (item) => {
    counter += 1;
    const entry = { id: `E${counter}`, ...item };
    evidence.push(entry);
    return entry;
  };
  let finalUrl = url.href;
  try {
    for (const name of viewports) {
      const vp = VIEWPORTS[name];
      const context = await browser.newContext({
        viewport: { width: vp.width, height: vp.height },
        isMobile: vp.isMobile,
        hasTouch: vp.hasTouch,
        deviceScaleFactor: 1,
        acceptDownloads: false,
        serviceWorkers: "block",
      });
      // On the context, so popups are covered too.
      await context.route("**/*", (route) => {
        const method = route.request().method();
        return method === "GET" || method === "HEAD" ? route.continue() : route.abort("blockedbyclient");
      });
      const page = await context.newPage();
      const consoleErrors = [];
      const failed = [];
      page.on("console", (m) => m.type() === "error" && consoleErrors.length < 200 && consoleErrors.push(m.text().slice(0, 300)));
      page.on("pageerror", (e) => consoleErrors.length < LIMIT && consoleErrors.push(`pageerror: ${String(e.message).slice(0, 300)}`));
      page.on("requestfailed", (r) => failed.length < 200 && !/ERR_ABORTED|blocked/.test(r.failure()?.errorText || "") && failed.push({ url: r.url().slice(0, 200), error: r.failure()?.errorText || "" }));
      page.on("response", (r) => r.status() >= 400 && failed.length < 200 && failed.push({ url: r.url().slice(0, 200), status: r.status() }));
      let target = url.href;
      page.on("request", (r) => {
        if (r.isNavigationRequest() && r.frame() === page.mainFrame()) target = r.url();
      });

      const started = Date.now();
      let response;
      try {
        response = await page.goto(url.href, { waitUntil: "load", timeout: TIMEOUT });
        await page.waitForLoadState("networkidle", { timeout: 8000 }).catch(() => {});
      } catch (error) {
        await checkTarget(target, local); // a refused redirect says so
        throw new ScanError(5, `cannot load ${url.href}: ${String(error.message).split("\n")[0]} (host may not be on the network allowlist)`);
      }
      if (!response) throw new ScanError(5, `no response from ${url.href}`);
      finalUrl = page.url();
      // a redirect may not lead to an internal host
      await checkTarget(finalUrl, local);
      if (response.status() >= 400) throw new ScanError(5, `HTTP ${response.status()} for ${url.href}`);

      const timing = await page.evaluate(() => {
        const n = performance.getEntriesByType("navigation")[0];
        const res = performance.getEntriesByType("resource");
        return {
          dom_content_loaded_ms: n ? Math.round(n.domContentLoadedEventEnd) : null,
          load_ms: n ? Math.round(n.loadEventEnd) : null,
          requests: res.length + 1,
          transfer_kb: Math.round((res.reduce((s, r) => s + (r.transferSize || 0), 0) + (n ? n.transferSize : 0)) / 1024),
        };
      });
      add({ kind: "timing", viewport: name, wall_ms: Date.now() - started, status: response.status(), ...timing });

      const facts = await page.evaluate(collectFacts, LIMIT);
      for (const fact of facts) {
        if (name !== "desktop" && ["page", "heading_skip", "img_no_alt", "input_no_label", "control_no_name", "links", "ctas"].includes(fact.kind)) continue;
        if (fact.kind === "links") {
          const checked = [];
          for (const href of fact.same_origin.slice(0, LIMIT)) {
            try {
              const r = await context.request.get(href, { timeout: 15000, maxRedirects: 5, failOnStatusCode: false });
              checked.push({ url: href, status: r.status() });
            } catch (error) {
              checked.push({ url: href, status: 0, error: String(error.message).split("\n")[0].slice(0, 120) });
            }
          }
          add({ kind: "links", viewport: name, total: fact.total, external_hosts: fact.external, checked: checked.length, same_origin_total: fact.same_origin.length });
          checked.filter((c) => c.status === 0 || c.status >= 400).forEach((c) => add({ kind: "broken_link", viewport: name, ...c }));
          continue;
        }
        add({ viewport: name, ...fact });
      }
      // Requests the sandbox proxy refused are not the site's fault: one summary item, no per-request noise.
      const env = failed.filter((f) => ENV_BLOCK.test(f.error || "") && !guard.refused.has(new URL(f.url).hostname));
      if (env.length) {
        add({ kind: "blocked_by_environment", viewport: name, requests: env.length, hosts: [...new Set(env.map((f) => new URL(f.url).hostname))] });
      }
      const counts = new Map();
      consoleErrors.filter((t) => !ENV_BLOCK.test(t)).forEach((t) => counts.set(t, (counts.get(t) || 0) + 1));
      counts.forEach((count, text) => add({ kind: "console_error", viewport: name, text, count }));
      failed.filter((f) => !ENV_BLOCK.test(f.error || "")).slice(0, LIMIT).forEach((f) => add({ kind: "failed_request", viewport: name, ...f }));

      const height = Math.min(await page.evaluate(() => document.documentElement.scrollHeight), MAX_HEIGHT);
      if (height === MAX_HEIGHT) add({ kind: "capture_limit", viewport: name, captured_px: MAX_HEIGHT });
      // A page without a viewport meta, or one that overflows, is wider than the device: keep all of it.
      const width = Math.min(Math.max(vp.width, await page.evaluate(() => document.documentElement.scrollWidth)), SLICE);
      for (let y = 0, index = 1; y < height; y += SLICE, index += 1) {
        const file = `shots/${name}-${index}.png`;
        const h = Math.min(SLICE, height - y);
        await page.screenshot({ path: path.join(out, file), fullPage: true, clip: { x: 0, y, width, height: h } });
        shots.push({ id: `S-${name}-${index}`, viewport: name, file, y_from: y, y_to: y + h });
      }
      if (name === viewports[0]) fs.writeFileSync(path.join(out, "page.html"), await page.content(), "utf8");
      await context.close();
    }
  } finally {
    await browser.close();
    guard.close();
  }
  if (guard.refused.size) add({ kind: "refused_hosts", hosts: [...guard.refused].slice(0, LIMIT), note: "the page tried to reach this machine or an internal host" });

  const scanData = { url: url.href, final_url: finalUrl, captured: new Date().toISOString(), viewports: Object.fromEntries(viewports.map((v) => [v, VIEWPORTS[v]])), evidence, shots };
  fs.writeFileSync(path.join(out, "scan.json"), JSON.stringify(scanData, null, 1) + "\n", "utf8");
  fs.writeFileSync(path.join(out, "source-url.txt"), `${url.href}\nfinal: ${finalUrl}\nfetched: ${scanData.captured}\n`, "utf8");
  return { OUT: out, EVIDENCE: evidence.length, SHOTS: shots.length, NEXT: `python scripts/thaidoc_extract.py ${path.join(out, "page.html")} --out ${out}` };
}

async function main(argv) {
  const args = { viewports: ["desktop", "tablet", "mobile"] };
  const rest = [];
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === "--out") args.out = argv[++i];
    else if (argv[i] === "--viewports") args.viewports = argv[++i].split(",").map((s) => s.trim()).filter(Boolean);
    else rest.push(argv[i]);
  }
  if (rest.length !== 1) {
    console.log("ERROR=usage: node scripts/webreview_scan.mjs <url> [--out DIR] [--viewports desktop,tablet,mobile]");
    return 2;
  }
  try {
    const summary = await scan(rest[0], args);
    for (const [key, value] of Object.entries(summary)) console.log(`${key}=${value}`);
    return 0;
  } catch (error) {
    if (error instanceof ScanError) {
      console.log(`ERROR=${error.message}`);
      return error.code;
    }
    throw error;
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main(process.argv.slice(2)).then((code) => process.exit(code));
}
