(() => {
  const $ = (id) => document.getElementById(id);
  const state = { data: null, seg: null, q: "", retailer: "", sort: "rank" };

  const sar = (n) => (n == null ? "" : Number(n).toFixed(2));
  const when = (iso) => {
    if (!iso) return "";
    const d = new Date(iso);
    return d.toLocaleString("en-GB", { timeZone: "Asia/Riyadh", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  };
  const sizeText = (p) => {
    if (!p.unit_ml) return p.pack > 1 ? `Pack of ${p.pack}` : "Size not listed";
    const v = p.unit_ml >= 1000 ? `${+(p.unit_ml / 1000).toFixed(2)} L` : `${Math.round(p.unit_ml)} ml`;
    const parts = [p.pack > 1 ? `${p.pack} × ${v}` : v];
    if (p.protein_g) parts.push(`${p.protein_g} g protein`);
    return parts.join(", ");
  };

  function sparkline(history) {
    if (!history || history.length < 2) return null;
    const w = 110, h = 30, pad = 3;
    const ys = history.map((x) => x[1]);
    const lo = Math.min(...ys), hi = Math.max(...ys), span = hi - lo || 1;
    const pts = history.map(([, y], i) => {
      const x = pad + (i / (history.length - 1)) * (w - pad * 2);
      return `${x.toFixed(1)},${(h - pad - ((y - lo) / span) * (h - pad * 2)).toFixed(1)}`;
    });
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", w); svg.setAttribute("height", h); svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    svg.setAttribute("aria-hidden", "true");
    svg.innerHTML = `<polyline fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" points="${pts.join(" ")}"/>` +
      `<circle cx="${pts[pts.length - 1].split(",")[0]}" cy="${pts[pts.length - 1].split(",")[1]}" r="2.4" fill="currentColor"/>`;
    return svg;
  }

  function ticket(p, tpl) {
    const node = tpl.content.firstElementChild.cloneNode(true);
    node.style.setProperty("--seg", `var(--seg-${p.segment})`);
    if (p.own) node.classList.add("ticket--own");
    node.querySelector(".ticket__rank").textContent = `#${p.rank} best seller`;

    const flags = node.querySelector(".ticket__flags");
    const flag = (text, cls) => { const s = document.createElement("span"); s.className = `flag ${cls || ""}`; s.textContent = text; flags.append(s); };
    if (p.own) flag("Our product", "flag--own");
    if (p.best.was_price) flag(`${Math.round((1 - p.best.price / p.best.was_price) * 100)}% off`, "flag--offer");
    if (p.bestseller_badge) flag("Store best seller");

    const img = node.querySelector(".ticket__img img");
    const noImage = () => { img.closest(".ticket__img").remove(); node.classList.add("ticket--noimg"); };
    if (p.image) { img.src = p.image; img.onerror = noImage; } else noImage();
    node.querySelector(".ticket__brand").textContent = p.brand;
    node.querySelector(".ticket__title").textContent = p.title;
    node.querySelector(".ticket__size").textContent = sizeText(p);

    const [int, dec] = sar(p.best.price).split(".");
    node.querySelector(".price__int").textContent = int;
    node.querySelector(".price__dec").textContent = `.${dec}`;
    node.querySelector(".price__was").textContent = p.best.was_price ? `SAR ${sar(p.best.was_price)}` : "";

    const where = node.querySelector(".ticket__where");
    const a = document.createElement("a");
    a.href = p.best.url; a.target = "_blank"; a.rel = "noopener";
    a.textContent = `at ${p.best.retailer_name}`;
    where.append(p.best.in_stock ? "Lowest price " : "Out of stock everywhere, last seen ", a);
    if (p.best.seller && p.best.retailer === "noon" && !/noon/i.test(p.best.seller)) where.append(`, sold by ${p.best.seller}`);

    const unit = [];
    if (p.best.per_100ml) unit.push(`SAR ${sar(p.best.per_100ml)} per 100 ml`);
    if (p.pack > 1) unit.push(`SAR ${sar(p.best.price / p.pack)} per unit`);
    node.querySelector(".ticket__unit").textContent = unit.join(", ");

    const trend = node.querySelector(".ticket__trend");
    const svg = sparkline(p.history);
    if (svg) {
      trend.append(svg);
      const note = document.createElement("span");
      if (p.change_7d) {
        note.className = p.change_7d > 0 ? "up" : "down";
        note.textContent = `${p.change_7d > 0 ? "Up" : "Down"} SAR ${sar(Math.abs(p.change_7d))} in 7 days`;
      } else note.textContent = `${p.history.length} days tracked`;
      trend.append(note);
    } else trend.textContent = "Price history starts today";

    const details = node.querySelector(".ticket__offers");
    const n = p.offers.length;
    details.querySelector("summary").textContent = n > 1
      ? `Compare ${n} listings${p.spread ? `, SAR ${sar(p.spread)} apart` : ""}`
      : `Only listed at ${p.best.retailer_name}`;
    const ul = details.querySelector("ul");
    for (const o of p.offers) {
      const li = document.createElement("li");
      const link = document.createElement("a");
      link.href = o.url; link.target = "_blank"; link.rel = "noopener";
      link.textContent = o.retailer_name + (o.seller && o.retailer === "noon" ? `, ${o.seller}` : "");
      const price = document.createElement("span");
      price.className = "o-price";
      price.textContent = `SAR ${sar(o.price)}`;
      const name = document.createElement("span");
      name.className = "o-name";
      name.textContent = o.name + (o.in_stock ? "" : " (out of stock)") + (o.stale ? ` (checked ${when(o.scraped_at)})` : "");
      if (!o.in_stock) name.classList.add("o-oos");
      li.append(link, price, name);
      ul.append(li);
    }
    return node;
  }

  function render() {
    const { data } = state;
    const tpl = $("ticket-tpl");
    const seg = data.segments.find((s) => s.id === state.seg);
    $("segblurb").textContent = seg ? seg.blurb : "";
    document.querySelectorAll(".segtab").forEach((b) => {
      const on = b.dataset.seg === state.seg;
      b.setAttribute("aria-selected", String(on));
      if (on) b.scrollIntoView({ block: "nearest", inline: "nearest" });
    });

    const q = state.q.trim().toLowerCase();
    let list = data.products.filter((p) => p.segment === state.seg);
    if (state.retailer) list = list.filter((p) => p.offers.some((o) => o.retailer === state.retailer));
    if (q) list = list.filter((p) => `${p.brand} ${p.title} ${p.offers.map((o) => o.name).join(" ")}`.toLowerCase().includes(q));
    const by = {
      rank: (a, b) => a.rank - b.rank,
      price: (a, b) => a.best.price - b.best.price,
      per100: (a, b) => (a.best.per_100ml ?? 1e9) - (b.best.per_100ml ?? 1e9),
      spread: (a, b) => b.spread - a.spread || a.rank - b.rank,
    }[state.sort];
    list = [...list].sort(by);

    const shelf = $("shelf");
    shelf.replaceChildren(...list.map((p) => ticket(p, tpl)));
    $("count").textContent = `${list.length} product${list.length === 1 ? "" : "s"}`;
    const empty = $("empty");
    empty.hidden = list.length > 0;
    if (!list.length) {
      empty.style.setProperty("--seg", `var(--seg-${state.seg})`);
      empty.innerHTML = q || state.retailer
        ? "<h2>No matches</h2><p>Clear the search or pick All retailers to see every product in this segment.</p>"
        : "<h2>Nothing tracked here yet</h2><p>No retailer returned a product in this segment on the last run.</p>";
    }
    const url = new URL(location);
    url.hash = state.seg;
    history.replaceState(null, "", url);
  }

  function setup(data) {
    state.data = data;
    const tabs = $("segtabs");
    for (const s of data.segments) {
      const b = document.createElement("button");
      b.className = "segtab"; b.type = "button"; b.role = "tab"; b.dataset.seg = s.id;
      b.style.setProperty("--tabc", `var(--seg-${s.id})`);
      b.innerHTML = `${s.label}<span>${s.count}</span>`;
      b.addEventListener("click", () => { state.seg = s.id; render(); });
      tabs.append(b);
    }
    const fromHash = location.hash.slice(1);
    state.seg = data.segments.some((s) => s.id === fromHash) ? fromHash : (data.segments.find((s) => s.count) || data.segments[0]).id;

    const sel = $("retailer");
    for (const r of data.retailers) {
      const o = document.createElement("option"); o.value = r.id; o.textContent = r.name; sel.append(o);
    }
    $("q").addEventListener("input", (e) => { state.q = e.target.value; render(); });
    sel.addEventListener("change", (e) => { state.retailer = e.target.value; render(); });
    $("sort").addEventListener("change", (e) => { state.sort = e.target.value; render(); });

    const runbox = $("runbox");
    runbox.innerHTML = "";
    const line = document.createElement("div");
    line.innerHTML = `Updated <strong>${when(data.run.finished_at || data.generated_at)}</strong> Riyadh time`;
    const ul = document.createElement("ul");
    for (const r of data.retailers) {
      const li = document.createElement("li");
      li.className = "chip"; li.dataset.status = r.status;
      li.textContent = r.name;
      li.title = r.status === "ok" ? `${r.listings} listings` : `Last run: ${r.status}`;
      ul.append(li);
    }
    runbox.append(line, ul);
    render();
  }

  fetch("data.json", { cache: "no-cache" })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(setup)
    .catch(() => {
      $("runbox").textContent = "No price run yet";
      const empty = $("empty");
      empty.hidden = false;
      empty.innerHTML = "<h2>The first price run hasn't finished</h2><p>The scraper runs every morning at 06:17 Riyadh time and after each code change. Refresh this page a few minutes after it finishes.</p>";
    });
})();
