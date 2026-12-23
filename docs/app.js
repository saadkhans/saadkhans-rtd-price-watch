(() => {
  const $ = (id) => document.getElementById(id);
  const STOCK = "running-short";
  const SALES = "top-sellers";
  const state = { data: null, seg: null, q: "", retailer: "", sort: "rank", ssort: "risk", show: "attention", scat: "", tsort: "value" };
  const num = (n) => Math.round(n).toLocaleString("en");
  const STATUS_TEXT = { out: "Out everywhere", short: "Short", falling: "Falling", watch: "Watch", ok: "In stock" };
  const ATTENTION = ["out", "short", "falling"];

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
    node.querySelector(".ticket__rank").textContent = `#${p.rank} in store rankings`;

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

    if (p.stock) {
      const st = node.querySelector(".ticket__stock");
      st.hidden = false;
      st.dataset.status = p.stock.status;
      st.textContent = p.stock.by_retailer.map((r) => `${r.in} of ${r.total} ${r.name} stores have it`).join(", ");
    }
    if (p.sales) {
      const sl = node.querySelector(".ticket__sales");
      sl.hidden = false;
      sl.textContent = `Sells about ${num(p.sales.per_day)} a day at Tamimi, #${p.sales.rank} in this category`;
    }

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


  function facings(inStock, total) {
    // one mark per store: filled where the store has stock
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    const w = total * 4;
    svg.setAttribute("viewBox", `0 0 ${w} 16`);
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("aria-hidden", "true");
    let marks = "";
    for (let i = 0; i < total; i++) marks += `<rect x="${i * 4}" y="0" width="3" height="16" class="${i < inStock ? "f-in" : "f-out"}"/>`;
    svg.innerHTML = marks;
    return svg;
  }

  function stockRow(p, tpl) {
    const st = p.stock;
    const node = tpl.content.firstElementChild.cloneNode(true);
    node.dataset.status = st.status;
    node.style.setProperty("--seg", `var(--seg-${p.segment})`);
    if (p.own) node.classList.add("srow--own");
    node.querySelector(".srow__status").textContent = STATUS_TEXT[st.status];

    const img = node.querySelector(".srow__img img");
    const noImage = () => img.closest(".srow__img").remove();
    if (p.image) { img.src = p.image; img.onerror = noImage; } else noImage();
    node.querySelector(".srow__brand").textContent = p.own ? `${p.brand}, our product` : p.brand;
    node.querySelector(".srow__title").textContent = p.title;
    const meta = node.querySelector(".srow__meta");
    const seg = state.data.segments.find((s) => s.id === p.segment);
    const a = document.createElement("a");
    a.href = p.best.url; a.target = "_blank"; a.rel = "noopener";
    a.textContent = `SAR ${sar(p.best.price)} at ${p.best.retailer_name}`;
    meta.append(`${sizeText(p)}, ${seg ? seg.label : p.segment}. Lowest `, a);

    const stores = node.querySelector(".srow__stores");
    for (const r of st.by_retailer) {
      const row = document.createElement("div");
      row.className = "facings";
      const name = document.createElement("span");
      name.className = "facings__name"; name.textContent = r.name;
      const bar = document.createElement("span");
      bar.className = "facings__bar"; bar.append(facings(r.in, r.total));
      bar.setAttribute("role", "img");
      bar.setAttribute("aria-label", `${r.in} of ${r.total} ${r.name} stores have it`);
      const n = document.createElement("span");
      n.className = "facings__n";
      n.textContent = `${r.in} of ${r.total}` + (r.units != null ? `, ${r.units.toLocaleString("en")} units` : "");
      row.append(name, bar, n);
      stores.append(row);
    }

    node.querySelector(".srow__pct").textContent = `${Math.round((st.availability || 0) * 100)}%`;
    const days = node.querySelector(".srow__days");
    if (st.days_left != null) days.textContent = `About ${st.days_left < 10 ? st.days_left.toFixed(1) : Math.round(st.days_left)} days of Tamimi stock`;
    else if (st.change_7d != null && Math.abs(st.change_7d) >= 0.01) {
      days.textContent = `${st.change_7d < 0 ? "Down" : "Up"} ${Math.round(Math.abs(st.change_7d) * 100)} points`;
      days.className += st.change_7d < 0 ? " up" : " down";
    }
    const svg = sparkline(st.history);
    if (svg) node.querySelector(".srow__run").append(svg);

    const why = node.querySelector(".srow__why");
    for (const r of st.reasons.slice(st.by_retailer.length)) {
      const li = document.createElement("li"); li.textContent = r; why.append(li);
    }
    if (!why.children.length) why.remove();
    return node;
  }

  function renderStock() {
    const { data } = state;
    const meta = data.stock || { tracked: 0, counts: {} };
    $("segblurb").textContent = "Share of each chain's stores that have the drink right now. Danube reports in stock or not for each store; Tamimi reports units on hand. Drinks sold only at other stores aren't covered.";

    const note = $("historynote");
    if (meta.readings && meta.days < 7) {
      note.hidden = false;
      const runs = meta.readings === 1 ? "1 reading" : `${meta.readings} readings`;
      note.textContent = `Stock tracking started ${when(meta.first_reading)} (${runs} so far). Sell-down and days-left figures appear once two readings are 10 hours apart; week-on-week changes need 7 days.`;
    } else note.hidden = true;

    const q = state.q.trim().toLowerCase();
    let list = data.products.filter((p) => p.stock);
    const keep = { attention: ATTENTION, watch: [...ATTENTION, "watch"], all: null }[state.show];
    if (keep) list = list.filter((p) => keep.includes(p.stock.status));
    if (state.retailer) list = list.filter((p) => p.stock.by_retailer.some((r) => r.retailer === state.retailer));
    if (q) list = list.filter((p) => `${p.brand} ${p.title}`.toLowerCase().includes(q));
    const by = {
      risk: (a, b) => b.stock.risk - a.stock.risk,
      avail: (a, b) => a.stock.availability - b.stock.availability || b.stock.risk - a.stock.risk,
      days: (a, b) => (a.stock.days_left ?? 1e9) - (b.stock.days_left ?? 1e9) || b.stock.risk - a.stock.risk,
      drop: (a, b) => (a.stock.change_7d ?? 0) - (b.stock.change_7d ?? 0) || b.stock.risk - a.stock.risk,
    }[state.ssort];
    list = [...list].sort(by);

    const tpl = $("srow-tpl");
    $("stocklist").replaceChildren(...list.map((p) => stockRow(p, tpl)));
    const c = meta.counts || {};
    $("count").textContent = meta.tracked
      ? `${list.length} shown. Of ${meta.tracked} drinks tracked: ${c.out || 0} out everywhere, ${c.short || 0} short, ${c.falling || 0} falling, ${c.watch || 0} to watch.`
      : "";
    const empty = $("empty");
    empty.hidden = list.length > 0;
    empty.style.setProperty("--seg", "var(--ink)");
    if (!list.length) {
      const r = data.retailers.find((x) => x.id === state.retailer);
      empty.innerHTML = !meta.tracked
        ? "<h2>Stock readings start with the next run</h2><p>The scraper reads Danube and Tamimi stock twice a day, at 06:17 and 21:17 Riyadh time. The first readings show which drinks are thin on shelves now; trends follow after a week.</p>"
        : r && !["danube", "tamimi"].includes(r.id)
          ? `<h2>${r.name} doesn't publish stock</h2><p>Only Danube and Tamimi show stock store by store. Pick All retailers, Danube or Tamimi.</p>`
          : q
            ? "<h2>No matches</h2><p>Clear the search, or show everything tracked.</p>"
            : "<h2>Nothing is running short</h2><p>Every tracked drink is in stock at three quarters of stores or more. Choose Everything tracked to see them all.</p>";
    }
  }

  const MEASURE = {
    value: { get: (s) => s.sar_per_day, big: (s) => `SAR ${num(s.sar_per_day)}`, small: (s) => `a day, ${num(s.per_day)} units`, share: "of category sales value" },
    units: { get: (s) => s.per_day, big: (s) => `${num(s.per_day)} units`, small: (s) => `a day, SAR ${num(s.sar_per_day)}`, share: "of units sold in category" },
    litres: { get: (s) => s.litres_per_day || 0, big: (s) => `${s.litres_per_day == null ? "?" : num(s.litres_per_day)} L`, small: (s) => `a day, ${num(s.per_day)} units`, share: "of litres sold in category" },
  };

  function sellerRow(p, rank, share, tpl) {
    const m = MEASURE[state.tsort];
    const node = tpl.content.firstElementChild.cloneNode(true);
    node.style.setProperty("--seg", `var(--seg-${p.segment})`);
    if (p.own) node.classList.add("trow--own");
    node.querySelector(".trow__rank").textContent = rank;
    const img = node.querySelector(".trow__img img");
    const noImage = () => img.closest(".trow__img").remove();
    if (p.image) { img.src = p.image; img.onerror = noImage; } else noImage();
    node.querySelector(".trow__brand").textContent = p.own ? `${p.brand}, our product` : p.brand;
    node.querySelector(".trow__title").textContent = p.title;
    const tam = p.offers.find((o) => o.retailer === "tamimi");
    const meta = node.querySelector(".trow__meta");
    const a = document.createElement("a");
    a.href = p.best.url; a.target = "_blank"; a.rel = "noopener";
    a.textContent = `SAR ${sar(p.best.price)} at ${p.best.retailer_name}`;
    meta.append(`${sizeText(p)}. ${tam ? `SAR ${sar(tam.price)} at Tamimi, lowest ` : "Lowest "}`, a);
    if (p.stock && ATTENTION.includes(p.stock.status)) {
      const al = node.querySelector(".trow__alert");
      al.hidden = false; al.dataset.status = p.stock.status;
      const r = p.stock.by_retailer.map((x) => `${x.in} of ${x.total} ${x.name} stores have it`).join(", ");
      al.textContent = `${STATUS_TEXT[p.stock.status]}: ${r}`;
    }
    node.querySelector(".sharebar span").style.width = `${Math.max(1, share * 100).toFixed(1)}%`;
    node.querySelector(".trow__sharetext").textContent = `${(share * 100).toFixed(share < 0.1 ? 1 : 0)}% ${m.share}`;
    node.querySelector(".trow__big").textContent = m.big(p.sales);
    node.querySelector(".trow__small").textContent = m.small(p.sales);
    return node;
  }

  function renderSales() {
    const { data } = state;
    const meta = data.sales || { segments: {}, products: 0 };
    const m = MEASURE[state.tsort];
    $("segblurb").textContent = "What sells fastest in each category, from units leaving the shelves at Tamimi's 37 stores. Products Tamimi doesn't carry aren't ranked.";
    const note = $("historynote");
    note.hidden = !meta.products;
    if (meta.products) {
      const h = meta.hours >= 48 ? `${Math.round(meta.hours / 24)} days` : `${Math.round(meta.hours)} hours`;
      note.textContent = `Based on ${h} of readings. A store restocked between two readings counts nothing for that stretch, so treat these as minimums.` + (meta.hours < 72 ? " Rankings settle after a few days." : "");
    }

    const q = state.q.trim().toLowerCase();
    const wrap = $("topsellers");
    const tpl = $("trow-tpl");
    const sections = [];
    let shown = 0;
    for (const seg of data.segments) {
      if (state.scat && seg.id !== state.scat) continue;
      let list = data.products.filter((p) => p.segment === seg.id && p.sales);
      if (!list.length) continue;
      const total = list.reduce((t, p) => t + m.get(p.sales), 0);
      list.sort((a, b) => m.get(b.sales) - m.get(a.sales));
      let ranked = list.map((p, i) => ({ p, rank: i + 1, share: total ? m.get(p.sales) / total : 0 }));
      if (q) ranked = ranked.filter(({ p }) => `${p.brand} ${p.title}`.toLowerCase().includes(q));
      if (!state.scat && !q) ranked = ranked.slice(0, 10);
      if (!ranked.length) continue;
      shown += ranked.length;
      const sec = document.createElement("section");
      sec.className = "tsec";
      sec.style.setProperty("--seg", `var(--seg-${seg.id})`);
      const head = document.createElement("header");
      head.className = "tsec__head";
      const t = meta.segments[seg.id] || {};
      head.innerHTML = `<h2></h2><p></p>`;
      head.querySelector("h2").textContent = seg.label;
      head.querySelector("p").textContent = `Tamimi sells about SAR ${num(t.sar_per_day || 0)} a day of the ${list.length} drinks ranked here, ${num(t.units_per_day || 0)} units.`;
      const ol = document.createElement("ol");
      ol.className = "tlist";
      ol.append(...ranked.map(({ p, rank, share }) => sellerRow(p, rank, share, tpl)));
      sec.append(head, ol);
      sections.push(sec);
    }
    wrap.replaceChildren(...sections);
    $("count").textContent = meta.products ? `${shown} shown of ${meta.products} drinks with sales measured.` : "";
    const empty = $("empty");
    empty.hidden = shown > 0;
    empty.style.setProperty("--seg", "var(--ink)");
    if (!shown) {
      empty.innerHTML = !meta.products
        ? "<h2>Sales figures start after tonight's run</h2><p>Each run compares every Tamimi store's stock with the run before. The first comparison comes from the 21:17 Riyadh run; rankings settle after a few days of readings.</p>"
        : "<h2>No matches</h2><p>Clear the search or pick All categories.</p>";
    }
  }

  function render() {
    const { data } = state;
    const view = state.seg === STOCK ? "stock" : state.seg === SALES ? "sales" : "prices";
    document.querySelectorAll("[data-view]").forEach((el) => { el.hidden = !el.dataset.view.split(" ").includes(view); });
    $("stocklist").hidden = view !== "stock";
    $("topsellers").hidden = view !== "sales";
    $("shelf").hidden = view !== "prices";
    if (view !== "prices") {
      document.querySelectorAll(".segtab").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.seg === state.seg)));
      if (view === "stock") renderStock(); else renderSales();
      const url = new URL(location); url.hash = state.seg; history.replaceState(null, "", url);
      return;
    }
    $("historynote").hidden = true;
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
    const meta = data.stock || { counts: {} };
    const urgent = ATTENTION.reduce((n, k) => n + ((meta.counts || {})[k] || 0), 0);
    const st = document.createElement("button");
    st.className = "segtab segtab--stock"; st.type = "button"; st.role = "tab"; st.dataset.seg = STOCK;
    st.style.setProperty("--tabc", "var(--ink)");
    st.innerHTML = `Running short<span>${meta.tracked ? urgent : "new"}</span>`;
    st.addEventListener("click", () => { state.seg = STOCK; render(); });
    const sm = data.sales || {};
    const tb = document.createElement("button");
    tb.className = "segtab segtab--sales"; tb.type = "button"; tb.role = "tab"; tb.dataset.seg = SALES;
    tb.style.setProperty("--tabc", "var(--ink)");
    tb.innerHTML = `Top sellers<span>${sm.products || "new"}</span>`;
    tb.addEventListener("click", () => { state.seg = SALES; render(); });
    tabs.append(st, tb);
    for (const s of data.segments) {
      const b = document.createElement("button");
      b.className = "segtab"; b.type = "button"; b.role = "tab"; b.dataset.seg = s.id;
      b.style.setProperty("--tabc", `var(--seg-${s.id})`);
      b.innerHTML = `${s.label}<span>${s.count}</span>`;
      b.addEventListener("click", () => { state.seg = s.id; render(); });
      tabs.append(b);
    }
    const fromHash = location.hash.slice(1);
    state.seg = data.segments.some((s) => s.id === fromHash) || fromHash === SALES ? fromHash : STOCK;
    const scat = $("scat");
    for (const s of data.segments) {
      const o = document.createElement("option"); o.value = s.id; o.textContent = s.label; scat.append(o);
    }
    scat.addEventListener("change", (e) => { state.scat = e.target.value; render(); });
    $("tsort").addEventListener("change", (e) => { state.tsort = e.target.value; render(); });

    const sel = $("retailer");
    for (const r of data.retailers) {
      const o = document.createElement("option"); o.value = r.id; o.textContent = r.name; sel.append(o);
    }
    $("q").addEventListener("input", (e) => { state.q = e.target.value; render(); });
    sel.addEventListener("change", (e) => { state.retailer = e.target.value; render(); });
    $("sort").addEventListener("change", (e) => { state.sort = e.target.value; render(); });
    $("ssort").addEventListener("change", (e) => { state.ssort = e.target.value; render(); });
    $("show").addEventListener("change", (e) => { state.show = e.target.value; render(); });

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
      empty.innerHTML = "<h2>The first run hasn't finished</h2><p>The scraper runs at 06:17 and 21:17 Riyadh time and after each code change. Refresh this page a few minutes after it finishes.</p>";
    });
})();
