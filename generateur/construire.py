#!/usr/bin/env python3
"""Fabrique le site : content/*.md vers _site/. Rien à installer : Python seul.

    python3 generateur/construire.py

Sont publiés : le menu (index.md), les pages que son paragraphe "Liens" cite, et
toutes les fiches sans "draft: true". Une anomalie arrête tout, avec un message.
"""
import datetime, hashlib, html, json, pathlib, re, shutil, sys, unicodedata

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
TITRES = {"Astuce enfant": "Pour l'enfant", "Make-ahead": "À l'avance", "Timing": "Déroulé minute par minute"}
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
    return html.escape(t, quote=False)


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


def markdown(texte, nom):
    sortie, lignes, i = [], texte.strip().split("\n"), 0
    while i < len(lignes):
        l = lignes[i]
        if not l.strip() or l.strip() == "---":
            i += 1
        elif m := re.match(r"(#{1,4}) (.+)", l):
            n = len(m[1])
            sortie.append(f"<h{n}>{ligne(m[2], nom)}</h{n}>")
            i += 1
        elif m := re.match(r"(-|\d+\.) ", l):
            motif, points = (r"- (.+)" if m[1] == "-" else r"\d+\. (.+)"), []
            while i < len(lignes):
                if p := re.match(motif, lignes[i]):
                    points.append(p[1])
                elif lignes[i].strip() or not re.match(motif, next((s for s in lignes[i:] if s.strip()), "")):
                    break  # une ligne vide entre deux points ne coupe pas la liste
                i += 1
            depart = 1 if m[1] == "-" else int(m[1][:-1])
            reprise = f' start="{depart}" style="counter-reset:etape {depart - 1}"' if depart != 1 else ""
            sortie.append("<ul>" if m[1] == "-" else f"<ol{reprise}>")
            for p in points:
                p = re.sub(r"^<strong>(Minutes? [^<]*?)\.?</strong>\s*", r'<b class="minute">\1</b> ', ligne(p, nom))
                sortie.append(f"<li>{p}</li>")
            sortie.append("</ul>" if m[1] == "-" else "</ol>")
        elif l.startswith("|"):
            t = []
            while i < len(lignes) and lignes[i].startswith("|"):
                t.append(cellules(lignes[i]))
                i += 1
            sortie.append("<table><tr>" + "".join(f"<th>{ligne(c, nom)}</th>" for c in t[0]) + "</tr>")
            sortie += ["<tr>" + "".join(f"<td>{ligne(c, nom)}</td>" for c in r) + "</tr>" for r in t[2:]]
            sortie.append("</table>")
        else:
            p = [ligne(l, nom)]
            i += 1
            while i < len(lignes) and lignes[i].strip() and not re.match(r"(#{1,4} |- |\d+\. |\||---$)", lignes[i]):
                p.append(ligne(lignes[i], nom))
                i += 1
            sortie.append("<p>" + "<br>".join(p) + "</p>")
    return "\n".join(sortie)


# ---------- Pages ----------
def page(adresse, titre, contenu, actif, classe="", resume="Menu de la semaine, courses et recettes."):
    """adresse : "" pour l'accueil, "recettes/" pour un dossier, sinon le nom sans .html"""
    chemin = SORTIE / (adresse + "index.html" if adresse in ("", "recettes/") else adresse + ".html")
    chemin.parent.mkdir(parents=True, exist_ok=True)
    nav = "".join(
        f'<a href="{SITE}{u}"{" aria-current=page" if a == actif else ""}>{n}</a>'
        for a, u, n in (("menu", "", "Menu"), ("courses", "courses", "Courses"), ("recettes", "recettes/", "Recettes")))
    titre, resume = html.escape(titre), html.escape(resume)
    chemin.write_text(f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><title>{titre} · Cuisine</title>
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark"><meta name="apple-mobile-web-app-title" content="Cuisine">
<meta name="description" content="{resume}"><meta property="og:title" content="{titre}"><meta property="og:description" content="{resume}">
<meta property="og:url" content="{DOMAINE}{SITE}{adresse}"><meta property="og:image" content="{DOMAINE}{SITE}icon.png">
<link rel="icon" href="{SITE}icon.png"><link rel="apple-touch-icon" href="{SITE}icon.png">
<link rel="stylesheet" href="{SITE}style.css?{VERSION}"><script defer src="{SITE}site.js?{VERSION}"></script></head>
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


def fiche(f):
    intro, parts = sections(re.sub(r"^⭐ \[Mettre en favori\].*$", "", f["corps"], flags=re.M))
    parts = [(TITRES.get(t, t), c) for t, c in parts]
    parts.sort(key=lambda p: p[0].startswith("Déroulé"))  # le déroulé répète les étapes : à la fin, replié
    noms = [t for t, _ in parts]
    etapes = next((t for t in ("Étapes", "Le matin", "Le matin (10 minutes)", "Le soir") if t in noms), None)
    blocs = []
    for nom, corps in parts:
        c = markdown(corps, f["nom"])
        if nom.startswith("Déroulé"):
            blocs.append(f"<details><summary>{nom}</summary>{c}</details>")
        else:
            ident = "etapes" if nom == etapes else simple(nom).replace(" ", "-")
            alerte = ' class="alerte"' if nom.startswith(("À savoir", "À lire")) else ""
            blocs.append(f'<section id="{ident}"{alerte}><h2>{echappe(nom)}</h2>{c}</section>')
    if "Ingrédients" not in noms or not etapes:
        ERREURS.append(f"{f['nom']} : il manque les ingrédients ou les étapes")
    resume = re.sub(r"\*|\[\[[^|\]]*\|?|\]\]", "", intro.strip().split("\n")[0])
    page(f"recettes/{f['slug']}", f["title"], f"""<h1>{echappe(f["title"])}</h1>
<div class="raccourcis"><a href="#ingredients">Ingrédients</a> <a href="#etapes">Étapes</a></div>
<div class="intro">{markdown(intro, f["nom"])}</div>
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
    intro, parts = sections(f["corps"])
    titre = re.search(r"^# (.+)$", intro, re.M)
    lignes = [cellules(l) for l in intro.split("\n") if l.startswith("|")]
    colonnes = [simple(c) for c in lignes[0]] if lignes else []
    if not titre or "jour" not in colonnes or "plat" not in colonnes:
        return ERREURS.append(f"{f['nom']} : il faut un titre # et un tableau avec les colonnes Jour et Plat")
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
        soirs.append(dict(date=date_du_soir(jour, datetime.date.fromisoformat(f["date"]), f["nom"]), midi=simple(repas) == "dejeuner",
                          notes=[f"Avec : [[{c}]]" for c in cibles[1:]], html=f'<a href="{SITE}recettes/{fait["slug"]}">{interieur}</a>' if fait else f"<div>{interieur}</div>"))
    # Une phrase qui commence par un jour ("Jeudi, ...") va sous ce jour, avec celles qui la suivent
    apres = []
    for bloc in re.split(r"\n\s*\n", re.sub(r"^(#|\|).*$", "", intro, flags=re.M).strip()):
        if re.match(r"- |\d+\. ", bloc):
            apres.append(markdown(bloc, f["nom"]))
            continue
        soir, reste = None, []
        for phrase in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-ÖØ-Þ*\[])", bloc):
            if (mots := simple(phrase).split()) and mots[0] in JOURS:
                soir = next((s for s in soirs if s["date"].weekday() == JOURS.index(mots[0])), None)
            (soir["notes"] if soir else reste).append(phrase)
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
            texte = re.sub(r",? ?étiquette à lire", "", m[1])
            produit, _, reste = texte.partition(" : ")
            quantite, _, note = reste.partition(". ")
            cle = simple(re.sub(r"\(.*?\)", "", produit))
            vus[cle] = vus.get(cle, 0) + 1
            if vus[cle] > 1:  # deux lignes du même nom ont chacune leur coche
                cle += f" {vus[cle]}"
            coches.append(f'<li><label><input type="checkbox" data-cle="{cle}"><span>{ligne(produit, f["nom"])}'
                          + (f" <b>{ligne(quantite, f['nom'])}</b>" if quantite else "")
                          + (" <mark>étiquette à lire</mark>" if texte != m[1] else "")
                          + (f"<small>{ligne(note, f['nom'])}</small>" if note else "") + "</span></label></li>")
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
            menu(f, ADRESSES[nom])
    page("404", "Page introuvable", "<h1>Page introuvable</h1><p>Choisis Menu, Courses ou Recettes dans la barre.</p>", "")

    for n in ("style.css", "site.js", "icon.png"):
        shutil.copy(ICI / n, SORTIE / n)
    semaine = [c.split("/")[-1] for c in liens(accueil["corps"]) if c.split("/")[-1] in FICHES]
    hors_ligne = ["", "courses", "recettes/", f"style.css?{VERSION}", f"site.js?{VERSION}"] + [f"recettes/{s}" for s in semaine]
    (SORTIE / "sw.js").write_text((ICI / "sw.js").read_text(encoding="utf-8").replace("[]", json.dumps(hors_ligne), 1), encoding="utf-8")

    if ERREURS:
        sys.exit("À corriger :\n" + "\n".join(sorted(set(ERREURS))))
    print(f"{len(FICHES)} fiches {comptes}, {produits} produits")
    if caches := [n for n in textes if n not in ADRESSES]:
        print("Non publiés (aucun lien depuis le menu) :", ", ".join(caches))


if __name__ == "__main__":
    main()
