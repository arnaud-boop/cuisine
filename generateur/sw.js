// Hors connexion : le réseau d'abord, la copie gardée si le réseau manque ou tarde plus de 3 secondes.
// construire.py remplit cette liste : menu, courses, recettes, et les fiches de la semaine.
const PAGES = [];
const cle = adresse => { const u = new URL(adresse, registration.scope); return u.origin + u.pathname; };

addEventListener("install", e => {
  skipWaiting();
  e.waitUntil(caches.open("cuisine").then(c => Promise.all(PAGES.map(p =>
    fetch(new URL(p, registration.scope), { cache: "no-cache" }).then(r => r.ok && c.put(cle(p), r)).catch(() => {})))));
});
addEventListener("activate", e => e.waitUntil(clients.claim()));
addEventListener("fetch", e => {
  if (e.request.method === "GET" && e.request.url.startsWith(registration.scope)) e.respondWith(repondre(e.request));
});

let lent = 0; // heure du dernier retard : pendant 10 secondes, les fichiers suivants n'attendent plus
async function repondre(demande) {
  const c = await caches.open("cuisine"), copie = await c.match(cle(demande.url));
  if (copie && demande.destination === "font") return copie; // les polices ne changent pas
  let recu = false;
  const reseau = fetch(demande).then(r => {
    recu = true; lent = 0;
    if (r.ok) c.put(cle(demande.url), r.clone());
    return r.status >= 500 && copie ? copie : r;
  });
  if (!copie) return reseau;
  const attente = Date.now() - lent < 10000 ? 0 : 3000;
  const retard = new Promise(fin => setTimeout(() => { if (!recu) lent = Date.now(); fin(copie); }, attente));
  return Promise.race([reseau, retard]).catch(() => copie);
}
