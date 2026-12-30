const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const simple = t => t.toLowerCase().replace(/œ/g, "oe").replace(/æ/g, "ae").replace(/ø/g, "o")
  .normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
const aujourdhui = () => { const n = new Date(); return new Date(n - n.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };

if (navigator.serviceWorker) navigator.serviceWorker.register(new URL("sw.js", document.currentScript.src)).catch(() => {});

// Menu : le plat de ce soir en premier, les soirs passés à la fin
if ($(".soirs")) {
  const jour = aujourdhui(), ul = $(".soirs"), soirs = $$(".soirs > li");
  const passes = soirs.filter(l => l.dataset.date < jour);
  if (passes.length < soirs.length) passes.forEach(l => { l.className = "passe"; ul.append(l); });
  soirs.filter(l => l.dataset.date === jour).forEach(l => {
    const i = l.querySelector("i");
    l.className = "ce-soir";
    i.textContent = ("midi" in l.dataset ? "Ce midi, " : "Ce soir, ") + i.firstChild.textContent.trim().toLowerCase();
  });
  // Une page restée ouverte jusqu'au lendemain se remet à jour
  document.addEventListener("visibilitychange", () => { if (!document.hidden && aujourdhui() !== jour) location.reload(); });
}

// Courses : les coches sont liées à la liste et au nom du produit, et gardées sur ce téléphone
if ($("#reste")) {
  const { liste, listes } = $("#reste").dataset, cases = $$("[data-cle]"), rayons = $$("#rayons [data-cle]");
  const montre = () => {
    const r = rayons.filter(c => !c.checked).length;
    $("#reste").textContent = r ? `Reste ${r} sur ${rayons.length}` : "Tout est pris";
  };
  const garde = () => {
    montre();
    try { localStorage["courses:" + liste] = JSON.stringify(cases.filter(c => c.checked).map(c => c.dataset.cle)); } catch {}
  };
  let faits = [];
  try {
    const actuelles = listes.split(" ").map(l => "courses:" + l);
    Object.keys(localStorage).filter(k => k.startsWith("courses:") && !actuelles.includes(k)).forEach(k => localStorage.removeItem(k));
    faits = JSON.parse(localStorage["courses:" + liste] || "[]");
  } catch {}
  cases.forEach(c => { c.checked = faits.includes(c.dataset.cle); c.onchange = garde; });
  $("#decocher").onclick = () => { if (confirm("Tout décocher ?")) { cases.forEach(c => c.checked = false); garde(); } };
  montre();
}

// Recettes : recherche et filtres, gardés dans l'adresse pour le bouton retour
if ($("#liste")) {
  const p = new URLSearchParams(location.search), q = $("#q"), puces = $$("#familles button"), options = $$("#vite, #preferees");
  const actif = b => b.getAttribute("aria-pressed") === "true", regle = (b, oui) => b.setAttribute("aria-pressed", oui);
  q.value = p.get("q") || "";
  puces.forEach(b => regle(b, b.dataset.famille === p.get("famille")));
  options.forEach(b => regle(b, p.has(b.id)));
  const filtre = () => {
    const mots = simple(q.value).split(" ").filter(Boolean), famille = puces.find(actif)?.dataset.famille;
    const [vite, preferees] = ["vite", "preferees"].map(id => options.some(b => b.id === id && actif(b)));
    let total = 0;
    $$("#liste section").forEach(s => {
      let n = 0;
      s.querySelectorAll("li").forEach(l => {
        const oui = (!famille || s.dataset.famille === famille) && (!vite || "vite" in l.dataset) && (!preferees || "favori" in l.dataset)
          && mots.every(m => (" " + l.dataset.mots).includes(" " + m));
        l.hidden = !oui; n += oui;
      });
      s.hidden = !n; total += n;
    });
    $("#nombre").textContent = total + (total > 1 ? " recettes" : " recette");
    $("#nombre").hidden = !total;
    $("#rien").hidden = total > 0;
    $("#rien span").textContent = q.value.trim() ? `Aucune recette avec « ${q.value.trim()} ».` : "Aucune recette.";
    const u = new URLSearchParams();
    if (q.value.trim()) u.set("q", q.value.trim());
    if (famille) u.set("famille", famille);
    options.filter(actif).forEach(b => u.set(b.id, 1));
    history.replaceState(null, "", location.pathname + (`${u}` ? "?" + u : ""));
  };
  q.oninput = filtre;
  puces.forEach(b => b.onclick = () => { const oui = !actif(b); puces.forEach(x => regle(x, x === b && oui)); filtre(); });
  options.forEach(b => b.onclick = () => { regle(b, !actif(b)); filtre(); });
  $("#effacer").onclick = () => { q.value = ""; [...puces, ...options].forEach(b => regle(b, false)); filtre(); };
  filtre();
}

// Fiche : l'écran reste allumé, et les raccourcis n'encombrent pas le bouton retour
if ($(".fiche")) {
  $$(".raccourcis a").forEach(a => a.onclick = e => { e.preventDefault(); location.replace(a.href); });
  if (navigator.wakeLock) {
    const allume = () => { if (!document.hidden) navigator.wakeLock.request("screen").catch(() => {}); };
    document.addEventListener("visibilitychange", allume);
    allume();
  }
}
