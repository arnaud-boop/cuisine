#!/usr/bin/env python3
"""Fabrique le site : content/*.md vers _site/. Rien à installer : Python seul.

    python3 generateur/construire.py

Sont publiés : le menu (index.md), les pages que son paragraphe "Liens" cite, et
toutes les fiches sans "draft: true". Une anomalie arrête tout, avec un message.
"""
import datetime, hashlib, html, json, pathlib, re, shutil, sys, unicodedata, zoneinfo

ICI = pathlib.Path(__file__).resolve().parent
CONTENU, SORTIE = ICI.parent / "content", ICI.parent / "_site"
DOMAINE, SITE = "https://arnaud-boop.github.io", "/cuisine/"
FAMILLES = [  # l'ordre compte : la première qui correspond gagne
    ("poisson", "Poisson", "cabillaud saumon truite thon fiskekake jacques crevette moule lieu colin maquereau hareng sardine"),
    ("jambon", "Jambon, saucisses", "jambon saucisse lardon"),
    ("boeuf", "Bœuf, veau", "boeuf veau"),
    ("porc", "Porc", "porc"),
    ("volaille", "Volaille", "poulet dinde canard"),
    ("sans-viande", "Sans viande", "oeuf lentille pois legume fromage tofu haricot"),
]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
TITRES = {"Make-ahead": "À l'avance", "Timing": "Déroulé"}
ICONES = {  # le trait de Tavla ; "courses" est la sienne
    "menu": '<rect x="4" y="5.5" width="16" height="14.5" rx="2"/><path d="M4 10.5h16M8.5 3.5v4M15.5 3.5v4"/>',
    "courses": '<path d="M5 8.5h14l-1.3 11.5H6.3L5 8.5z"/><path d="M9 8.5V7a3 3 0 0 1 6 0v1.5"/>',
    "recettes": '<path d="M12 6.5C10 5 7 4.5 4 5v13.5c3-.5 6 0 8 1.5 2-1.5 5-2 8-1.5V5c-3-.5-6 0-8 1.5zM12 6.5V20"/>',
}
POLICES = ["polices/TIDUI-Regular.woff2", "polices/TIDUI-SemiBold.woff2"]
UNITES = re.compile(r"(\d) (?=(?:°C|h|min|minutes?|heures?|secondes?|mm|cm|kg|g|dl|cl|ml|l|%|personnes)(?!\w))")
VERSION = hashlib.sha1((ICI / "style.css").read_bytes() + (ICI / "site.js").read_bytes()).hexdigest()[:8]
ERREURS, FICHES, ADRESSES = [], {}, {}


# ---------- Lecture ----------
def simple(t):
    """Minuscules, sans accent ni ponctuation. La même règle est dans site.js."""
    t = t.lower().replace("œ", "oe").replace("æ", "ae").replace("ø", "o")
    t = unicodedata.normalize("NFD", t)
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in t if not unicodedata.combining(c))))


def sans_emoji(t):
    return re.sub(r"^\W+", "", t).strip()


def sans_images(t):
    return re.sub("[\U0001F000-\U0001FAFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200D]+ ?", "", t)


def sans_favori(corps):
    """L'ancien lien WhatsApp "Mettre en favori" n'est pas repris."""
    return re.sub(r"^⭐ \[Mettre en favori\].*$", "", corps, flags=re.M)


def lire(chemin):
    brut, nom = chemin.read_text(encoding="utf-8"), str(chemin.relative_to(CONTENU))
    m = re.match(r"---\n(.*?)\n---\n(.*)", brut, re.S)
    if not m:
        sys.exit(f"{nom} : en-tête absent")
    champs = dict(l.split(":", 1) for l in m[1].split("\n") if ":" in l)
    champs = {k.strip(): v.strip().strip('"') for k, v in champs.items()}
    if not champs.get("title"):
        ERREURS.append(f"{nom} : champ title absent")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", champs.get("date", "")):
        ERREURS.append(f"{nom} : champ date absent ou mal écrit")
    if "\u2014" in brut:
        ERREURS.append(f"{nom} : tiret cadratin")
    if re.search(r"wa\.me/\d", brut):
        ERREURS.append(f"{nom} : numéro de téléphone")
    champs.update(corps=m[2], slug=chemin.stem, nom=nom)
    return champs


def sections(corps):
    """Le texte avant le premier titre ##, puis la liste (titre sans emoji, texte)."""
    morceaux = re.split(r"^## (.+)$", corps, flags=re.M)
    return morceaux[0], [(sans_emoji(t), c) for t, c in zip(morceaux[1::2], morceaux[2::2])]


def liens(texte):
    return [c.strip("\\").strip() for c in re.findall(r"\[\[([^|\]]+)", texte)]


# ---------- Markdown : seulement ce que nos fiches utilisent ----------
def echappe(t):
    return html.escape(UNITES.sub("\\1\u00a0", t), quote=False)  # "190 °C" ne se coupe pas en fin de ligne


def ligne(t, nom):
    t = echappe(t.replace("\\|", "|"))

    def lien(m):
        cible, _, texte = m[1].partition("|")
        cle = cible.split("/")[-1] if cible != "recettes/index" else cible
        if cle not in ADRESSES:
            ERREURS.append(f"{nom} : lien vers une page absente, {cible}")
            return texte or cible
        return f'<a href="{SITE}{ADRESSES[cle]}">{texte or echappe(FICHES[cle]["title"])}</a>'

    t = re.sub(r"\[\[(.+?)\]\]", lien, t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\"]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"\*(.+?)\*", r"<em>\1</em>", t)


def cellules(l):
    return [c.strip() for c in re.split(r"(?<!\\)\|", l.strip().strip("|"))]


def decoupe(texte):
    """Découpe un texte : ("titre", niveau, t), ("liste", None, points), ("etapes", départ, points), ("tableau", None, rangées), ("paragraphe", None, lignes)"""
    lignes, i = texte.strip().split("\n"), 0
    while i < len(lignes):
        l = lignes[i]
        if not l.strip() or l.strip() == "---":
            i += 1
        elif m := re.match(r"(#{1,4}) (.+)", l):
            yield "titre", len(m[1]), m[2]
            i += 1
        elif m := re.match(r"(-|\d+\.) ", l):
            motif, points = (r"- (.+)" if m[1] == "-" else r"\d+\. (.+)"), []
            while i < len(lignes):
                if p := re.match(motif, lignes[i]):
                    points.append(p[1])
                elif lignes[i].strip() or not re.match(motif, next((s for s in lignes[i:] if s.strip()), "")):
                    break  # une ligne vide entre deux points ne coupe pas la liste
                i += 1
            yield ("liste", None, points) if m[1] == "-" else ("etapes", int(m[1][:-1]), points)
        elif l.startswith("|"):
            t = []
            while i < len(lignes) and lignes[i].startswith("|"):
                t.append(cellules(lignes[i]))
                i += 1
            yield "tableau", None, t[:1] + t[2:]
        else:
            p = [l]
            i += 1
            while i < len(lignes) and lignes[i].strip() and not re.match(r"(#{1,4} |- |\d+\. |\||---$)", lignes[i]):
                p.append(lignes[i])
                i += 1
            yield "paragraphe", None, p


def markdown(texte, nom):
    sortie = []
    for sorte, n, c in decoupe(texte):
        if sorte == "titre":
            sortie.append(f"<h{n}>{ligne(c, nom)}</h{n}>")
        elif sorte == "tableau":
            rangees = ["<tr>" + "".join(f"<{b}>{ligne(x, nom)}</{b}>" for x in r) + "</tr>" for b, r in zip(["th"] + ["td"] * len(c), c)]
            sortie.append("<table>" + "".join(rangees) + "</table>")
        elif sorte == "paragraphe":
            sortie.append("<p>" + "<br>".join(ligne(l, nom) for l in c) + "</p>")
        else:
            points = [re.sub(r"^<strong>(Minutes? [^<]*?)\.?</strong>\s*", r'<b class="minute">\1</b> ', ligne(p, nom)) for p in c]
            balise = "ul" if sorte == "liste" else "ol"
            reprise = f' start="{n}" style="counter-reset:etape {n - 1}"' if (n or 1) != 1 else ""
            sortie.append(f"<{balise}{reprise}>" + "".join(f"<li>{p}</li>" for p in points) + f"</{balise}>")
    return "\n".join(sortie)


# ---------- semaine.json : le menu et ses fiches, pour Tavla (l'écran de cuisine) ----------
# Un champ peut s'ajouter ; en retirer un, ou changer son sens, demande un nouveau numéro de FORMAT.
FORMAT = 1


def morceaux(t, nom):
    """ "Four à **180 °C**" donne [{"texte": "Four à "}, {"texte": "180 °C", "gras": true}]. Jamais de HTML ; d'un lien, il reste le texte."""
    t = re.sub(r"\[\[([^|\]]+)(?:\|([^\]]+))?\]\]", lambda m: m[2] or FICHES.get(m[1].split("/")[-1], {}).get("title", m[1]), t.replace("\\|", "|"))
    t = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", t)
    sortie, style = [], {}
    for m in re.split(r"(\*\*|\*)", t):
        if m in ("*", "**"):
            cle = "gras" if m == "**" else "italique"
            style = {k: v for k, v in style.items() if k != cle} if cle in style else {**style, cle: True}
        elif m:
            sortie.append({"texte": m, **style})
    if style:
        ERREURS.append(f"{nom} : étoile de gras ou d'italique non fermée, {t[:50]}")
    return sortie


def en_blocs(texte, nom):
    noms = {"liste": "elements", "etapes": "elements", "tableau": "lignes"}
    sortie = []
    for sorte, _, c in decoupe(texte):
        if sorte == "tableau":
            c = [[morceaux(x, nom) for x in r] for r in c]
            sortie.append({"type": sorte, "entete": c[0], "lignes": c[1:]})
        else:
            sortie.append({"type": sorte, noms[sorte]: [morceaux(x, nom) for x in c]} if sorte in noms
                          else {"type": "paragraphe", "texte": morceaux(c if sorte == "titre" else " ".join(c), nom)})
    return sortie


def en_etapes(titre, texte, nom):
    """Des groupes {"titre", "etapes": [{"minute", "texte"}]}. Un groupe commence au titre de la partie ou à une ligne en gras."""
    groupes = [{"titre": titre, "etapes": []}]
    for sorte, _, c in decoupe(texte):
        if sorte == "paragraphe" and re.fullmatch(r"\*\*[^*]+\*\*", c[0]) and len(c) == 1:
            groupes.append({"titre": c[0].strip("*"), "etapes": []})
            continue
        for p in c if sorte == "etapes" else [" ".join(c)]:
            m = re.match(r"\*\*Minutes? (\d+)(?: ([^*]+?))?\.?\*\*\s*(.*)", p)
            texte_seul = (f"{m[2][:1].upper()}{m[2][1:]}. " if m[2] else "") + m[3] if m else p
            groupes[-1]["etapes"].append({"minute": int(m[1]) if m else None, "texte": morceaux(texte_seul, nom)})
    return [g for g in groupes if g["etapes"]]


def en_fiche(f):
    """Toute la fiche, rangée par parties. Ce qui n'a pas de place prévue va dans "autres"."""
    intro, parts = sections(sans_favori(f["corps"]))
    d = {"titre": f["title"], "temps": f["temps"], "minutes": f["minutes"], "resume": en_blocs(sans_images(intro), f["nom"]), "a_savoir": None,
         "ingredients": [], "mise_en_place": [], "etapes": [], "astuce_enfant": [], "deroule": [], "autres": []}
    simples = {"Ingrédients": "ingredients", "Mise en place": "mise_en_place", "Astuce enfant": "astuce_enfant"}
    for titre, corps in parts:
        if titre in simples:
            d[simples[titre]] = en_blocs(corps, f["nom"])
        elif titre.startswith(("À savoir", "À lire")) and not d["a_savoir"]:
            d["a_savoir"] = {"titre": titre, "blocs": en_blocs(corps, f["nom"])}
        elif titre == "Étapes" or titre.startswith(("Le matin", "Le soir")):
            d["etapes"] += en_etapes("" if titre == "Étapes" else titre, corps, f["nom"])
        elif titre == "Timing":
            d["deroule"] = [{"minute": int(m) if m.isdigit() else None, "moment": f"{m} min" if m.isdigit() else m, "texte": morceaux(a, f["nom"])}
                            for m, a in rangees_du_timing(corps, f["nom"])]
        else:
            d["autres"].append({"titre": TITRES.get(titre, titre), "blocs": en_blocs(corps, f["nom"])})
    return d


def ecrire_semaine(periodes):
    fiches = dict.fromkeys(s for p in periodes for r in p["repas"] for s in [r["slug"], *r["autres_fiches"]] if s)
    maintenant = datetime.datetime.now(zoneinfo.ZoneInfo("Europe/Oslo")).isoformat(timespec="seconds")
    d = {"format": FORMAT, "publie": maintenant, "periodes": sorted(periodes, key=lambda p: p["debut"]), "fiches": {s: en_fiche(FICHES[s]) for s in fiches}}
    (SORTIE / "semaine.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------- Pages ----------
def page(adresse, titre, contenu, actif, classe="", resume="Menu de la semaine, courses et recettes."):
    """adresse : "" pour l'accueil, "recettes/" pour un dossier, sinon le nom sans .html"""
    chemin = SORTIE / (adresse + "index.html" if adresse in ("", "recettes/") else adresse + ".html")
    chemin.parent.mkdir(parents=True, exist_ok=True)
    nav = "".join(
        f'<a href="{SITE}{u}"{" aria-current=page" if a == actif else ""}><svg viewBox="0 0 24 24" aria-hidden="true">{ICONES[a]}</svg>{n}</a>'
        for a, u, n in (("menu", "", "Menu"), ("courses", "courses", "Courses"), ("recettes", "recettes/", "Recettes")))
    polices = "".join(f'<link rel="preload" as="font" type="font/woff2" crossorigin href="{SITE}{p}">' for p in POLICES)
    titre, resume = html.escape(titre), html.escape(resume)
    chemin.write_text(f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><title>{titre} · Cuisine</title>
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark"><meta name="apple-mobile-web-app-title" content="Cuisine">
<meta name="description" content="{resume}"><meta property="og:title" content="{titre}"><meta property="og:description" content="{resume}">
<meta property="og:url" content="{DOMAINE}{SITE}{adresse}"><meta property="og:image" content="{DOMAINE}{SITE}icon.png">
<link rel="icon" href="{SITE}icon.png"><link rel="apple-touch-icon" href="{SITE}icon.png">
<meta name="theme-color" content="#f6f6f9" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#15122b" media="(prefers-color-scheme: dark)">
{polices}<link rel="stylesheet" href="{SITE}style.css?{VERSION}"><script defer src="{SITE}site.js?{VERSION}"></script></head>
<body class="{classe}"><main>{contenu}</main><nav>{nav}</nav></body></html>""", encoding="utf-8")


def renvoi(nom, vers):
    (SORTIE / f"{nom}.html").write_text(
        f'<!doctype html><meta charset="utf-8"><title>Cuisine</title><meta http-equiv="refresh" content="0; url={SITE}{vers}">'
        f'<a href="{SITE}{vers}">Continuer</a>', encoding="utf-8")


def duree(f):
    """temps: "35 min le soir (+ 1 h de levée)" donne 35, "35 min", "+ 1 h de levée", avance=True"""
    note = " ".join(re.findall(r"\((.+?)\)", f.get("temps", "")))
    avance = note.startswith("+")
    parts = re.split(r", (?![^(]*\))", f.get("temps", ""))
    veille = [p for p in parts if re.search(r"la veille(?![^(]*\))", p)]
    if veille and len(parts) > len(veille):
        parts, note, avance = [p for p in parts if p not in veille], "+ " + ", ".join(veille), True
    m = re.match(r"(?:(\d+) ?h ?(\d+)?|(\d+) min)", parts[0])
    if not m:
        ERREURS.append(f"{f['nom']} : temps non compris, {f.get('temps')}")
        return 0, "", "", False
    n = int(m[3]) if m[3] else int(m[1]) * 60 + int(m[2] or 0)
    return n, f"{n} min" if n <= 60 else f"{n // 60} h {n % 60:02d}".replace(" 00", ""), note, avance


def famille(f):
    p = simple(f.get("proteine", ""))
    for cle, _, mots in FAMILLES:
        if any(m in p for m in mots.split()):
            return cle
    ERREURS.append(f"{f['nom']} : protéine inconnue, {f.get('proteine')} (à ajouter dans FAMILLES, construire.py)")


def rangees_du_timing(corps, nom):
    tableau = next((c for sorte, _, c in decoupe(corps) if sorte == "tableau"), [[]])
    if [simple(c) for c in tableau[0]] != ["minute", "action"] or any(len(r) != 2 for r in tableau) or len(list(decoupe(corps))) != 1:
        return ERREURS.append(f"{nom} : le Timing doit être un tableau Minute | Action, et rien d'autre") or []
    return tableau[1:]


def deroule(corps, nom):
    """Le tableau "Minute | Action" devient une ligne verticale, comme sur Tavla."""
    return '<ul class="deroule">' + "".join(
        f'<li><span{" class=min" if m.isdigit() else ""}>{ligne(m, nom)}</span><span>{ligne(a, nom)}</span></li>' for m, a in rangees_du_timing(corps, nom)) + "</ul>"


def fiche(f):
    intro, parts = sections(sans_favori(f["corps"]))
    parts = [(TITRES.get(t, t), c) for t, c in parts]
    parts.sort(key=lambda p: p[0] == "Déroulé")  # le déroulé répète les étapes : à la fin, replié
    noms = [t for t, _ in parts]
    etapes = next((t for t in ("Étapes", "Le matin", "Le matin (10 minutes)", "Le soir") if t in noms), None)
    blocs = []
    for nom, corps in parts:
        if nom == "Déroulé":
            blocs.append(f"<details><summary>{nom}</summary>{deroule(corps, f['nom'])}</details>")
        else:
            c = markdown(corps, f["nom"])
            ident = "etapes" if nom == etapes else simple(nom).replace(" ", "-")
            alerte = ' class="alerte"' if nom.startswith(("À savoir", "À lire")) else ""
            blocs.append(f'<section id="{ident}"{alerte}><h2>{echappe(nom)}</h2>{c}</section>')
    if "Ingrédients" not in noms or not etapes:
        ERREURS.append(f"{f['nom']} : il manque les ingrédients ou les étapes")
    else:  # sur grand écran, les ingrédients restent à gauche de tout ce qui les suit
        blocs.insert(noms.index("Ingrédients"), '<div class="colonnes">')
        blocs.append("</div>")
    resume = re.sub(r"\*|\[\[[^|\]]*\|?|\]\]", "", sans_images(intro).strip().split("\n")[0])
    page(f"recettes/{f['slug']}", f["title"], f"""<h1>{echappe(f["title"])}</h1>
<div class="raccourcis"><a href="#ingredients">Ingrédients</a> <a href="#etapes">Étapes</a></div>
<div class="intro">{markdown(sans_images(intro), f["nom"])}</div>
""" + "\n".join(blocs), "recettes", "fiche", resume)


def recettes():
    groupes, preferees = [], 0
    for cle, nom, _ in FAMILLES:
        items = []
        for f in sorted((f for f in FICHES.values() if f["famille"] == cle),
                        key=lambda f: (not f["favori"], f["avance"], f["minutes"], simple(f["title"]))):
            ingredients = next((c for t, c in sections(f["corps"])[1] if t == "Ingrédients"), "")
            mots = simple(" ".join((f["title"], f.get("proteine", ""), f.get("feculent", ""), f.get("legume", ""), ingredients)))
            marques = (" data-vite" if f["minutes"] <= 30 and not f["avance"] else "") + (" data-favori" if f["favori"] else "")
            note = f'<small>{echappe(f["note"])}</small>' if f["note"] else ""
            items.append(f'<li data-mots="{" ".join(dict.fromkeys(mots.split()))}"{marques}><a href="{SITE}recettes/{f["slug"]}">'
                         f'<span>{"★ " if f["favori"] else ""}{echappe(f["title"])}</span><b>{f["court"]}</b>{note}</a></li>')
            preferees += f["favori"]
        if items:
            groupes.append((cle, nom, items))
    puces = "".join(f'<button data-famille="{c}" aria-pressed="false">{n}</button>' for c, n, _ in groupes)
    etoile = '<button id="preferees" aria-pressed="false">★ Préférées</button>' if preferees else ""
    listes = "".join(f'<section data-famille="{c}"><h2>{n}</h2><ul class="lignes">{"".join(i)}</ul></section>' for c, n, i in groupes)
    page("recettes/", "Recettes", f"""<h1>Recettes</h1>
<input id="q" type="search" placeholder="Chercher un plat ou un ingrédient" aria-label="Chercher un plat ou un ingrédient" autocomplete="off">
<div class="puces" id="familles">{puces}</div><div class="puces"><button id="vite" aria-pressed="false">30 min ou moins</button>{etoile}</div>
<p class="second" id="nombre" aria-live="polite">{len(FICHES)} recettes</p>
<div id="liste">{listes}</div><p id="rien" hidden><span></span> <button id="effacer">Effacer</button></p>""", "recettes", "recettes")
    return {n: len(i) for _, n, i in groupes}


def date_du_soir(jour, repere, nom):
    """ "Ven 1er" et la date du menu donnent 2027-01-01. Le jour et le numéro doivent aller ensemble."""
    m = re.match(r"([a-z]{3})[a-z]* (\d+)", simple(jour))
    proches = [repere + datetime.timedelta(n) for n in sorted(range(-15, 32), key=abs)]
    d = m and next((d for d in proches if d.day == int(m[2]) and JOURS[d.weekday()].startswith(m[1])), None)
    if not d:
        ERREURS.append(f"{nom} : jour et date ne vont pas ensemble, {jour} (attendu : Mer 30)")
    return d or repere


def menu(f, adresse):
    """Écrit la page et rend la période pour semaine.json."""
    intro, parts = sections(f["corps"])
    titre = re.search(r"^# (.+)$", intro, re.M)
    lignes = [cellules(l) for l in intro.split("\n") if l.startswith("|")]
    colonnes = [simple(c) for c in lignes[0]] if lignes else []
    if not titre or "jour" not in colonnes or "plat" not in colonnes:
        sys.exit(f"{f['nom']} : il faut un titre # et un tableau avec les colonnes Jour et Plat")
    titre, soirs = sans_emoji(titre[1]), []
    for r in lignes[2:]:
        r = dict(zip(colonnes, r))
        jour, plat = r["jour"].strip("*"), r["plat"]
        cibles = [c.split("/")[-1] for c in liens(plat)]
        for c in cibles:
            if c not in FICHES:
                ERREURS.append(f"{f['nom']} : fiche absente ou brouillon, {c}")
        cibles = [c for c in cibles if c in FICHES]
        fait = FICHES[cibles[0]] if cibles else None
        # Le titre et la durée viennent de la fiche ; un texte autour du lien est gardé
        plat = re.sub(r"\[\[([^|\]]+)(?:\|([^\]]*))?\]\]", lambda m: FICHES[m[1].strip("\\").split("/")[-1]]["title"]
                      if m[1].strip("\\").split("/")[-1] in FICHES else m[2] or m[1], plat)
        temps, note = (fait["court"], fait["note"]) if fait else (r.get("temps", ""), "")
        repas = r.get("repas", "")
        interieur = (f'<i>{echappe(jour)}{f" <span>{echappe(repas)}</span>" if repas else ""}</i><span>{ligne(plat, f["nom"])}</span>'
                     f'<b>{echappe(temps)}</b>' + (f"<small>{echappe(note)}</small>" if note else ""))
        soirs.append(dict(date=date_du_soir(jour, datetime.date.fromisoformat(f["date"]), f["nom"]), midi=bool({"dejeuner", "midi"} & set(simple(jour + " " + repas).split())),
                          plat=plat, temps=fait["temps"] if fait else temps, minutes=fait["minutes"] if fait else None, cibles=cibles, notes=[f"Avec : [[{c}]]" for c in cibles[1:]], html=f'<a href="{SITE}recettes/{fait["slug"]}">{interieur}</a>' if fait else f"<div>{interieur}</div>"))
    # Une phrase qui commence par un jour ("Jeudi, ...", "Samedi soir, ...") va sous ce repas, avec celles qui la suivent.
    # Tout le reste va après le menu et, sans exception, dans les notes de semaine.json.
    apres, hors = [], []
    for bloc in re.split(r"\n\s*\n", re.sub(r"^(#|\|).*$", "", intro, flags=re.M).strip()):
        if re.match(r"- |\d+\. ", bloc):
            apres.append(markdown(bloc, f["nom"]))
            hors.append(bloc)
            continue
        soir, reste = None, []
        for phrase in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-ÖØ-Þ*\[])", bloc):
            if (mots := simple(phrase).split()) and mots[0] in JOURS:
                du_jour = [s for s in soirs if s["date"].weekday() == JOURS.index(mots[0])]
                moment = {"soir": False, "midi": True}.get(mots[1] if len(mots) > 1 else "")
                soir = next((s for s in du_jour if s["midi"] == moment), du_jour[0] if du_jour else None)
            (soir["notes"] if soir else reste).append(phrase)
        hors.append(" ".join(reste))
        if reste and simple(" ".join(reste)) != "3 personnes tous les soirs":
            apres.append(f'<p class="second">{ligne(" ".join(reste), f["nom"])}</p>')
    # Les étiquettes sont dans la liste de courses, les liens habituels dans la barre du bas
    apres += [f"<section><h2>{echappe(t)}</h2>{markdown(c, f['nom'])}</section>" for t, c in parts
              if t != "Liens" and "etiquettes" not in simple(t)]
    autres = [l for t, c in parts if t == "Liens" for l in c.split("\n") for x in liens(l) if ADRESSES.get(x, "") not in ("", "courses", "recettes/")]
    apres += [f'<p class="autre">{ligne(l.removeprefix("- "), f["nom"])}</p>' for l in autres]
    corps = "".join(f'<li data-date="{s["date"]}"{" data-midi" if s["midi"] else ""}>{s["html"]}'
                    + (f'<p>{ligne(" ".join(s["notes"]), f["nom"])}</p>' if s["notes"] else "") + "</li>" for s in soirs)
    page(adresse, titre, f'<h1>{echappe(titre)}</h1><ul class="lignes soirs">{corps}</ul>' + "".join(apres), "menu", "menu")
    notes = [{"titre": t, "blocs": en_blocs(c, f["nom"])} for t, c in [("", "\n\n".join(hors)), *parts] if t != "Liens" and c.strip()]
    return {"titre": titre, "debut": f'{min(s["date"] for s in soirs)}', "fin": f'{max(s["date"] for s in soirs)}', "notes": notes, "repas": [
        {"date": f'{s["date"]}', "moment": "midi" if s["midi"] else "soir", "titre": "".join(m["texte"] for m in morceaux(s["plat"], f["nom"])),
         "temps": s["temps"], "minutes": s["minutes"], "slug": s["cibles"][0] if s["cibles"] else None, "autres_fiches": s["cibles"][1:],
         "a_faire": morceaux(" ".join(s["notes"][len(s["cibles"][1:]):]), f["nom"])} for s in soirs]}


def courses(f, adresse, listes):
    intro, parts = sections(f["corps"])
    titre = re.search(r"^# (.+)$", intro, re.M)
    dates = titre[1].partition(", ")[2] if titre else ""
    textes = [p.strip() for p in re.sub(r"^#.*$", "", intro, flags=re.M).split("\n") if p.strip() and not p.startswith("Touche la petite case")]
    blocs, vus, total = {"alerte": "", "placards": "", "rayons": "", "apres": ""}, {}, 0
    for nom, corps in parts:
        mots = simple(nom)
        rang = "placards" if "placards" in mots else "alerte" if "etiquettes" in mots else "rayons" if "- [ ] " in corps else "apres"
        c, suite, coches = "", [], []  # le texte ordinaire et les lignes à cocher alternent
        for l in corps.strip().split("\n") + [None]:
            m = l and re.match(r"- \[[ x]\] (.+)", l)
            if m and suite:
                c, suite = c + markdown("\n".join(suite), f["nom"]), []
            if not m:
                if coches and (l is None or l.strip()):
                    c, coches = c + f'<ul class="lignes">{"".join(coches)}</ul>', []
                suite.append(l or "")
                continue
            # Le remplaçant ("Sinon : ...") a sa propre ligne, et chacun garde sa pastille "étiquette à lire"
            (texte, pastille), (sinon, pastille2) = (
                (re.sub(r",? ?étiquette à lire", "", x).strip(" .,"), " <mark>étiquette à lire</mark>" if "étiquette à lire" in x else "")
                for x in m[1].partition("Sinon : ")[::2])
            produit, _, reste = texte.partition(" : ")
            quantite, _, note = reste.partition(". ")
            cle = simple(re.sub(r"\(.*?\)", "", produit))
            vus[cle] = vus.get(cle, 0) + 1
            if vus[cle] > 1:  # deux lignes du même nom ont chacune leur coche
                cle += f" {vus[cle]}"
            coches.append(f'<li><label><input type="checkbox" data-cle="{cle}"><span>{ligne(produit, f["nom"])}'
                          + (f" <b>{ligne(quantite, f['nom'])}</b>" if quantite else "")
                          + pastille
                          + (f"<small>{ligne(note, f['nom'])}</small>" if note else "")
                          + (f'<small class="sinon">Sinon : {ligne(sinon, f["nom"])}{pastille2}</small>' if sinon else "") + "</span></label></li>")
            total += rang == "rayons"
        c += markdown("\n".join(suite), f["nom"])
        nom = echappe(nom)
        blocs[rang] += (f"<details><summary>Avant de partir : placards</summary>{c}</details>" if rang == "placards"
                        else f'<section{" class=alerte" if rang == "alerte" else ""}><h2>{nom}</h2>{c}</section>')
    page(adresse, "Courses", f"""<h1>Courses</h1>
<p class="second">{" ".join(filter(None, [echappe(dates[:1].upper() + dates[1:]) + "." if dates else "", *(ligne(t, f["nom"]) for t in textes)]))}</p>
<p id="reste" data-liste="{f["slug"]}" data-listes="{" ".join(listes)}" aria-live="polite">{total} produits</p>
{blocs["alerte"]}{blocs["placards"]}<div id="rayons">{blocs["rayons"]}</div>{blocs["apres"]}<button id="decocher">Tout décocher</button>""", "courses", "courses")
    return total


def main():
    if SORTIE.exists():
        shutil.rmtree(SORTIE)
    SORTIE.mkdir()
    for chemin in sorted((CONTENU / "recettes").glob("*.md")):
        f = lire(chemin)
        if chemin.stem == "index" or f.get("draft") == "true":
            continue
        f["famille"], f["favori"] = famille(f), "favori" in f.get("tags", "")
        f["minutes"], f["court"], f["note"], f["avance"] = duree(f)
        FICHES[chemin.stem] = f

    # La liste en cours est celle que le menu cite ; une autre page n'est publiée que si on y arrive par un lien
    textes = {c.stem: lire(c) for c in sorted(CONTENU.glob("*.md"))}
    accueil = textes["index"]
    listes = [l for l in liens(accueil["corps"]) if l.startswith("courses-")]
    if not listes or listes[0] not in textes:
        sys.exit("index.md : il faut un lien vers la liste de courses, [[courses-AAAA-MM-JJ|...]]")
    ADRESSES.update({s: f"recettes/{s}" for s in FICHES})
    ADRESSES.update({"index": "", "recettes/index": "recettes/", "courses": "courses", listes[0]: "courses"})
    a_voir = liens(accueil["corps"])
    for nom in a_voir:
        if nom in textes and nom not in ADRESSES:
            ADRESSES[nom] = nom
            a_voir += liens(textes[nom]["corps"])

    for f in FICHES.values():
        fiche(f)
    comptes = recettes()
    publiees = [n for n in textes if n.startswith("courses-") and n in ADRESSES]
    periodes = []
    for nom, f in textes.items():
        if nom == "courses":  # page relais de l'ancien site : /courses est la liste elle-même
            continue
        if nom not in ADRESSES:
            renvoi(nom, "courses" if nom.startswith("courses-") else "")
        elif nom.startswith("courses-"):
            n = courses(f, ADRESSES[nom], publiees)
            if nom == listes[0]:
                produits = n
                renvoi(nom, "courses")
        else:
            periodes.append(menu(f, ADRESSES[nom]))
    ecrire_semaine(periodes)
    page("404", "Page introuvable", "<h1>Page introuvable</h1><p>Choisis Menu, Courses ou Recettes dans la barre.</p>", "")

    for n in ("style.css", "site.js", "icon.png"):
        shutil.copy(ICI / n, SORTIE / n)
    shutil.copytree(ICI / "polices", SORTIE / "polices")  # avec leur licence
    semaine = [c.split("/")[-1] for c in liens(accueil["corps"]) if c.split("/")[-1] in FICHES]
    hors_ligne = ["", "courses", "recettes/", f"style.css?{VERSION}", f"site.js?{VERSION}", *POLICES] + [f"recettes/{s}" for s in semaine]
    (SORTIE / "sw.js").write_text((ICI / "sw.js").read_text(encoding="utf-8").replace("[]", json.dumps(hors_ligne), 1), encoding="utf-8")

    if ERREURS:
        sys.exit("À corriger :\n" + "\n".join(sorted(set(ERREURS))))
    print(f"{len(FICHES)} fiches {comptes}, {produits} produits")
    if caches := [n for n in textes if n not in ADRESSES]:
        print("Non publiés (aucun lien depuis le menu) :", ", ".join(caches))


if __name__ == "__main__":
    main()
