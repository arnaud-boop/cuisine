#!/usr/bin/env python3
"""Contrôle _site/ après construire.py : rien de perdu, rien de cassé, rien de privé.

    python3 generateur/verifier.py
"""
import collections, datetime, html, html.parser, json, pathlib, re, sys

RACINE = pathlib.Path(__file__).resolve().parent.parent
S, C = RACINE / "_site", RACINE / "content"
fautes = []


class Page(html.parser.HTMLParser):
    """Relève le texte visible (numéros d'étape compris), les liens et les balises mal fermées."""

    def __init__(self, chemin):
        super().__init__()
        self.nom, self.pile, self.texte, self.liens, self.ids = str(chemin.relative_to(S)), [], [], [], []
        self.numero = []
        self.feed(chemin.read_text(encoding="utf-8"))
        if self.pile:
            fautes.append(f"{self.nom} : balises non fermées {self.pile}")

    def handle_starttag(self, balise, attributs):
        a = dict(attributs)
        self.liens += [a[k] for k in ("href", "src") if k in a]
        if "id" in a:
            self.ids.append(a["id"])
        if balise == "meta" and a.get("http-equiv") == "refresh":
            self.liens.append(a["content"].split("url=")[1])
        if balise == "ol":
            self.numero.append(int(a.get("start", 1)))
        if balise == "li" and self.pile[-1] == "ol":
            self.texte.append(f" {self.numero[-1]} ")
            self.numero[-1] += 1
        if balise not in ("a", "strong", "em", "b"):
            self.texte.append(" ")  # un mot peut être coupé par du gras, pas par un bloc
        if balise not in ("meta", "link", "input", "br"):
            self.pile.append(balise)

    def handle_endtag(self, balise):
        if not self.pile or self.pile.pop() != balise:
            fautes.append(f"{self.nom} : balise </{balise}> mal placée")
        if balise == "ol":
            self.numero.pop()

    def handle_data(self, t):
        if "main" in self.pile:
            self.texte.append(t)
        if not self.pile or self.pile[-1] not in ("ul", "ol", "table", "tr"):
            return
        if t.strip():
            fautes.append(f"{self.nom} : texte hors d'une ligne, {t.strip()[:40]}")


def mots(t):
    return collections.Counter(re.findall(r"\w+", t.lower()))


def sans_balisage(t):
    t = re.sub(r"\[\[[^|\]]*\|", "", t)
    return re.sub(r"\]\(https?://[^)]*\)", "]", t)


def titre(brut):
    return re.search(r"^title: *\"?(.*?)\"?$", brut, re.M)[1]


pages = {p.nom: p for p in map(Page, sorted(S.rglob("*.html")))}
fiches = {f.stem: f.read_text(encoding="utf-8") for f in sorted((C / "recettes").glob("*.md")) if f.stem != "index"}
brouillons = {s: t for s, t in fiches.items() if re.search(r"^draft: *true", t, re.M)}
attendues = {f"recettes/{s}.html" for s in fiches if s not in brouillons}

# 1. Toutes les fiches, et rien d'autre
publiees = {n for n in pages if n.startswith("recettes/") and n != "recettes/index.html"}
if publiees != attendues:
    fautes.append(f"fiches en trop ou absentes : {sorted(publiees ^ attendues)}")

# 2. Aucun mot perdu ni ajouté, numéros d'étape compris
RENOMMES = {"Make-ahead": "À l'avance", "Timing": "Déroulé"}
for nom in sorted(attendues & publiees):
    corps = fiches[pathlib.Path(nom).stem].split("---\n", 2)[2]
    corps = re.sub(r"^⭐ \[Mettre en favori\].*$|^\| Minute \| Action \|$", "", corps, flags=re.M)
    for avant, apres in RENOMMES.items():
        corps = re.sub(rf"^(## \W*){avant}$", rf"\1{apres}", corps, flags=re.M)
    voulu = mots(sans_balisage(corps) + " " + titre(fiches[pathlib.Path(nom).stem]) + " Ingrédients Étapes")  # le titre et les deux raccourcis
    vu = mots("".join(pages[nom].texte))
    if voulu != vu:
        fautes.append(f"{nom} : texte différent, perdu {dict(voulu - vu)}, ajouté {dict(vu - voulu)}")
menus = {t.stem: t.read_text(encoding="utf-8") for t in C.glob("*.md") if f"{t.stem}.html" in pages and not t.stem.startswith("courses")
         and "http-equiv" not in (S / f"{t.stem}.html").read_text(encoding="utf-8")}  # les menus publiés : la semaine, et les fêtes si l'accueil les cite
for source, nom, permis in (
        *((f"{m}.md", f"{m}.html", r"^3 personnes tous les soirs\.$|^## .*étiquettes[^#]*|^## Liens[^#]*|^\|.*$") for m in menus),
        (re.search(r"\[\[(courses-[\d-]+)", (C / "index.md").read_text(encoding="utf-8"))[1] + ".md", "courses.html",
         r"^# Liste de courses|^Touche la petite case.*$|^## .*placards.*$|étiquette à lire")):
    corps = (C / source).read_text(encoding="utf-8").split("---\n", 2)[2]
    if perdu := mots(sans_balisage(re.sub(permis, "", corps, flags=re.M))) - mots("".join(pages[nom].texte)):
        fautes.append(f"{nom} : texte perdu {dict(perdu)}")
liste = re.search(r"\[\[(courses-[\d-]+)", (C / "index.md").read_text(encoding="utf-8"))[1]
voulu = sum(l.count("étiquette à lire") for l in (C / f"{liste}.md").read_text(encoding="utf-8").split("\n") if l.startswith("- ["))
if voulu != (S / "courses.html").read_text(encoding="utf-8").count("<mark>"):
    fautes.append(f"courses.html : il faut {voulu} pastilles \"étiquette à lire\"")  # allergie au lait : aucune ne doit se perdre
accueil = "".join(pages["index.html"].texte)
for slug in re.findall(r"^\|.*?\[\[(?:recettes/)?([\w-]+)", (C / "index.md").read_text(encoding="utf-8"), re.M):
    if titre(fiches[slug]) not in accueil:
        fautes.append(f"index.html : le plat {slug} manque")

# 3. Aucun lien cassé, aucun identifiant en double
for p in pages.values():
    if doubles := [i for i, n in collections.Counter(p.ids).items() if n > 1]:
        fautes.append(f"{p.nom} : identifiants en double {doubles}")
    for l in p.liens:
        if l.startswith("#"):
            bon = l[1:] in p.ids
        elif l.startswith("/cuisine/"):
            r = re.split(r"[?#]", l.removeprefix("/cuisine/"))[0]
            bon = any((S / x).is_file() for x in (r or "index.html", r + ".html", r + "index.html"))
        else:
            bon = l.startswith("https://arnaud-boop.github.io/cuisine/")
        if not bon:
            fautes.append(f"{p.nom} : lien cassé ou externe, {l}")

# 4. Aucun brouillon, numéro de téléphone, tiret cadratin ni reste de Markdown dans ce qui part en ligne
for f in S.rglob("*"):
    if f.suffix not in (".html", ".js", ".css", ".json"):
        continue
    t = html.unescape(f.read_text(encoding="utf-8"))
    for s, brut in brouillons.items():
        if s in t or titre(brut) in t:
            fautes.append(f"{f.name} : brouillon visible, {s}")
    if "\u2014" in t or re.search(r"wa\.me|\+47|\+33", t):
        fautes.append(f"{f.name} : tiret cadratin ou téléphone")
    if f.suffix == ".html" and re.search(r"\*\*|\[\[|\]\]|- \[", t):
        fautes.append(f"{f.name} : Markdown non traduit")

# 5. semaine.json, lu par Tavla : les mêmes repas que les menus publiés, et des fiches entières
def textes(x):
    """Tous les textes et toutes les minutes d'un morceau de semaine.json."""
    if isinstance(x, list):
        return " ".join(map(textes, x))
    if not isinstance(x, dict):
        return ""
    minute = x.get("minute", "") if x.get("minute") is not None else x.get("moment", "")
    seul = x["texte"] if isinstance(x.get("texte"), str) else ""
    return f'{x.get("titre", "")} {minute} {seul} ' + " ".join(textes(v) for v in x.values() if isinstance(v, (dict, list)))


semaine = json.loads((S / "semaine.json").read_text(encoding="utf-8"))
repas = [r for p in semaine["periodes"] for r in p["repas"]]
rangees = [l for t in menus.values() for l in re.findall(r"^\| \*\*(.+)$", t, re.M)]
if len(repas) != len(rangees):
    fautes.append(f"semaine.json : {len(repas)} repas au lieu de {len(rangees)}")
for r in repas:
    jour = datetime.date.fromisoformat(r["date"])
    debut = f'{"Lun Mar Mer Jeu Ven Sam Dim".split()[jour.weekday()]} {jour.day}'
    if not any(re.match(rf"{debut}\b|{debut}er", l) and (not r["slug"] or r["slug"] in l) and (r["moment"] == "midi") == bool(re.search("Déjeuner|midi\\)", l.split("[[")[0])) for l in rangees):
        fautes.append(f"semaine.json : aucun menu n'a ce repas, {r['date']} {r['moment']} {r['titre']}")
    if not set(filter(None, [r["slug"], *r["autres_fiches"]])) <= set(semaine["fiches"]):
        fautes.append(f"semaine.json : il manque la fiche de {r['titre']}")
voulu = mots(" ".join(sans_balisage(re.sub(r"^\|.*$|^## Liens[^#]*", "", t.split("---\n", 2)[2], flags=re.M)) for t in menus.values()))
vu = mots(" ".join(f'{p["titre"]} {textes(p["notes"])} ' + " ".join(textes(r["a_faire"]) for r in p["repas"]) for p in semaine["periodes"]))
if voulu != vu:
    fautes.append(f"semaine.json, texte des menus : perdu {dict(voulu - vu)}, ajouté {dict(vu - voulu)}")
for slug, f in semaine["fiches"].items():
    corps = re.sub(r"^⭐ \[Mettre en favori\].*$|^\| Minute \| Action \|$|^## \W*(Ingrédients|Mise en place|Étapes|Astuce enfant|Timing)$", "", fiches[slug].split("---\n", 2)[2], flags=re.M)
    corps = re.sub(r"^\d+\. (\*\*Minutes?)?|Make-ahead", lambda m: "À l'avance" if m[0] == "Make-ahead" else "", corps, flags=re.M)
    voulu, vu = mots(sans_balisage(corps) + " " + titre(fiches[slug])), mots(textes(f))
    if voulu != vu:
        fautes.append(f"semaine.json, {slug} : perdu {dict(voulu - vu)}, ajouté {dict(vu - voulu)}")
    if re.search(r"\*|\[\[|\]\(|<\w", textes(f)):
        fautes.append(f"semaine.json, {slug} : Markdown ou HTML non traduit")
# Tant que Tavla lit encore index.md : la date de l'en-tête est le premier jour, et les colonnes sont Jour, Plat, Temps
accueil = (C / "index.md").read_text(encoding="utf-8")
if "| Jour | Plat | Temps |" not in accueil or re.search(r"^date: (.+)$", accueil, re.M)[1] not in [p["debut"] for p in semaine["periodes"]]:
    print("Attention : Tavla lira mal ce menu. Il faut les colonnes Jour, Plat, Temps, et comme date le premier jour du menu.")

# 6. Règle de la maison
for f in C.rglob("*.md"):
    if re.search(r"avec (la|leur) peau", f.read_text(encoding="utf-8"), re.I):
        fautes.append(f"{f.name} : pommes de terre avec la peau ?")

if fautes:
    sys.exit("Fautes :\n" + "\n".join(fautes))
print(f"Tout est bon : {len(publiees)} fiches, {len(brouillons)} brouillons absents, {sum(len(p.liens) for p in pages.values())} liens")
