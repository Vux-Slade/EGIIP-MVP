/**
 * EGIIP API client
 */
const API_BASE = "/api/v1";

function getToken() {
  return localStorage.getItem("egiip_token");
}

function setAuth(token, user) {
  localStorage.setItem("egiip_token", token);
  localStorage.setItem("egiip_user", JSON.stringify(user));
}

function clearAuth() {
  localStorage.removeItem("egiip_token");
  localStorage.removeItem("egiip_user");
}

function getUser() {
  try {
    return JSON.parse(localStorage.getItem("egiip_user") || "null");
  } catch {
    return null;
  }
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (options.body && !(options.body instanceof FormData) && typeof options.body === "object") {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(options.body);
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401) {
    clearAuth();
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.detail || res.statusText || "Request failed");
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

async function login(email, password) {
  const body = new URLSearchParams();
  body.set("username", email);
  body.set("password", password);
  const res = await fetch(`${API_BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Login failed");
  setAuth(data.access_token, data.user);
  return data;
}

function formatDate(iso) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleDateString("en-GB", {
      year: "numeric", month: "short", day: "numeric",
    });
  } catch {
    return iso;
  }
}

function relevanceBadge(level) {
  const map = {
    direct: "badge-direct",
    indirect: "badge-indirect",
    incidental: "badge-incidental",
    none: "badge-incidental",
  };
  return `<span class="badge ${map[level] || "badge-incidental"}">${level || "n/a"}</span>`;
}

function statusBadge(status) {
  const map = {
    approved: "badge-approved",
    pending_review: "badge-pending",
    under_review: "badge-pending",
    rejected: "badge-rejected",
    archived: "badge-incidental",
    discovered: "badge-incidental",
    processing: "badge-pending",
  };
  return `<span class="badge ${map[status] || "badge-incidental"}">${(status || "").replace(/_/g, " ")}</span>`;
}

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function storyImage(article, className = "story-image") {
  const credit = article.image_attribution
    ? `<span class="image-credit">${escapeHtml(article.image_attribution)}</span>`
    : "";
  if (!article.image_url) {
    const cat = (article.categories || [])[0] || "News";
    const catColors = {
      "Sports": ["#0d6e3a", "#1a9b52"],
      "Economy and Business": ["#0d3a6e", "#1a5aa8"],
      "Politics and Governance": ["#5a0d0d", "#8c1a1a"],
      "Health": ["#5a3a0d", "#8c5a1a"],
      "Culture": ["#2e0d5a", "#4d1a8c"],
      "Technology": ["#0d4a4a", "#1a7272"],
      "Education": ["#0d3a5a", "#1a5a8c"],
      "Environment": ["#1a4d0d", "#2e7a1a"],
      "International Relations": ["#1a1a4d", "#2e2e7a"],
      "Security": ["#2e1a0d", "#4d2e1a"],
      "Youth and Opportunities": ["#0d4a2e", "#1a7a4d"],
      "Breaking & Shocking News": ["#5a0d2e", "#8c1a4d"],
    };
    const [c1, c2] = catColors[cat] || ["#1a3a5c", "#0a1628"];
    const pub = article.source_name || article.publisher_name || "EGIIP";
    return `<div class="${className} image-placeholder" role="img" aria-label="${escapeHtml(cat)}" style="background:linear-gradient(135deg,${c1} 0%,${c2} 100%);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;padding:16px;text-align:center">
      <span style="font-size:0.65rem;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:rgba(255,255,255,.55)">${escapeHtml(pub)}</span>
      <span style="font-size:1.05rem;font-weight:800;color:#fff;line-height:1.2">${escapeHtml(cat)}</span>
      <span style="font-size:0.6rem;letter-spacing:.1em;color:rgba(255,255,255,.4);text-transform:uppercase">EGIIP · SIGNAL BRIEF</span>
    </div>`;
  }
  const imagePosition = className === "article-hero-image"
    ? ' style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center"'
    : "";
  return `<div class="${className} image-frame">
    <img${imagePosition} src="${escapeHtml(article.image_url)}" alt="" loading="lazy" referrerpolicy="no-referrer"
      onerror="this.closest('.image-frame').classList.add('image-error')" />
    <div class="image-placeholder image-fallback" aria-hidden="true"><span>EGIIP <b>·</b> SIGNAL BRIEF</span></div>
    ${credit}
  </div>`;
}

function storyCard(article, featured = false, categoryOverride = "") {
  const category = categoryOverride || (article.categories || [])[0];
  const sourceName = article.source_name || "EGIIP desk";
  const articleLink = (article.id && typeof article.id === "number") ? `/article/${article.id}` : (article.url || "#");
  const targetAttr = (article.id && typeof article.id === "number") ? "" : ' target="_blank" rel="noopener noreferrer"';
  return `<article class="story-card${featured ? " story-card-featured briefing-feature" : ""}">
    <a class="story-image-link" href="${escapeHtml(articleLink)}"${targetAttr} aria-label="${escapeHtml(article.title)}">
      ${storyImage(article)}
    </a>
    <div class="story-copy">
      <div class="story-kicker">
        ${category ? `<a href="/search?category=${encodeURIComponent(category)}">${escapeHtml(category)}</a>` : "<span>Eswatini briefing</span>"}
      </div>
      <h2 class="story-headline"><a href="${escapeHtml(articleLink)}"${targetAttr}>${escapeHtml(article.title)}</a></h2>
      <p class="story-brief">${escapeHtml(article.summary || article.description || "A new signal from sources worldwide. Open the brief for context and the original source.")}</p>
      <div class="story-meta">
        <span class="publisher-tag">${escapeHtml(sourceName)}</span>
        ${article.discovered_via ? `<span>Found via ${escapeHtml(article.discovered_via)}</span>` : ""}
        <span>${formatDate(article.published_at || article.discovered_at)}</span>
        ${relevanceBadge(article.relevance_level)}
      </div>
    </div>
  </article>`;
}
