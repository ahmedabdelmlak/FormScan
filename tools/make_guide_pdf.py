"""Vendor tool: the full user guide of FormScan as a PDF (French). Everything the end user can see and what to do.
Pictures: tools/guide_shots2.py + tools/guide_shots_jaune.py (shots), tools/message_shots.py (messages),
Optimisation_ecran (first-open optimisation, page buttons), older messages folder for the few not remade.
python tools/make_guide_pdf.py <shots dir> <messages dir> <out pdf> [<optimisation dir> [<old messages dir>]]"""
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QMarginsF, QSizeF
from PySide6.QtGui import QFont, QGuiApplication, QPageLayout, QPageSize, QPdfWriter, QTextDocument

SHOTS, MSGS, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
OPT = Path(sys.argv[4]) if len(sys.argv) > 4 else OUT.parent / "Optimisation_ecran"
OLD = Path(sys.argv[5]) if len(sys.argv) > 5 else OUT.parent / "Messages_video"
TMP = OUT.parent / "_guide_img"
TMP.mkdir(parents=True, exist_ok=True)
app = QGuiApplication(sys.argv)
missing = []


def img(src: Path, width=640, crop=None):
    """A copy sized for the page (keeps the PDF small); returns an <img> tag."""
    if not src.exists():
        missing.append(src.name)
        return ""
    im = Image.open(src).convert("RGB")
    if crop:
        im = im.crop(crop)
    w = min(width, im.width)
    im = im.resize((w, int(im.height * w / im.width)), Image.LANCZOS)
    dst = TMP / (src.stem + ("_c" if crop else "") + ".png")
    im.save(dst, optimize=True)
    return f'<p align="center"><img src="{dst.as_posix()}" width="{w * 0.78:.0f}"></p>'


def box(title, text, color="#e9f3ff", border="#1b5fd1"):
    return (f'<table width="100%" cellpadding="9" style="margin-top:6px;margin-bottom:6px"><tr>'
            f'<td bgcolor="{color}" style="border-left:5px solid {border}"><b>{title}</b><br>{text}</td></tr></table>')


def warn(title, text):
    return box(title, text, "#fff6e0", "#e0a21b")


def steps(rows):
    out = '<table width="100%" cellpadding="6" cellspacing="0">'
    for n, t in rows:
        out += (f'<tr><td width="34" valign="top"><b style="color:#ffffff;background-color:#1b5fd1">&nbsp;{n}&nbsp;</b></td>'
                f'<td>{t}</td></tr>')
    return out + "</table>"


def table(head, rows, widths=None):
    out = '<table width="100%" cellpadding="7" border="1" cellspacing="0" style="border-color:#c9d7e6">'
    out += '<tr bgcolor="#1b5fd1">'
    for i, h in enumerate(head):
        wd = f' width="{widths[i]}"' if widths else ""
        out += f'<td{wd} style="color:#ffffff"><b>{h}</b></td>'
    out += "</tr>"
    for k, r in enumerate(rows):
        out += ('<tr bgcolor="#f2f6fb">' if k % 2 else "<tr>") + "".join(f'<td valign="top">{c}</td>' for c in r) + "</tr>"
    return out + "</table>"


def h1(t, new_page=True):
    return f'<h1 style="{"page-break-before:always;" if new_page else ""}color:#0e3b5c">{t}</h1>'


def h2(t):
    return f'<h2 style="color:#1b5fd1">{t}</h2>'


def yellow(t):
    return f'<span style="background-color:#fff1b8">&nbsp;{t}&nbsp;</span>'


SUPPORT = "+216 24 652 131"  # owner's number (appel et WhatsApp), same as factures_app.SUPPORT_PHONE


def m(n):
    p = MSGS / f"{n}.png"
    return p if p.exists() else OLD / f"{n}.png"


s = lambda n: SHOTS / f"{n}.png"  # noqa: E731
o = lambda n: OPT / f"{n}.png"  # noqa: E731

html = f"""
<html><body style="font-family:'Segoe UI';font-size:11pt;color:#1a2433">

<p align="center" style="margin-top:110px"><span style="font-size:40pt;color:#0e3b5c"><b>FormScan</b></span></p>
<p align="center"><span style="font-size:18pt;color:#1b5fd1">Guide d'utilisation complet</span></p>
<p align="center" style="font-size:13pt">Lisez vos factures et vos formulaires automatiquement,<br>
sur votre PC, sans Internet.</p>
<p align="center" style="margin-top:50px;color:#4a5568">
Version 1.00 &nbsp;·&nbsp; Tout ce que vous pouvez voir dans FormScan, et quoi faire dans chaque cas :<br>
installation, première ouverture, lecture, <b>cases jaunes</b>, pages mises de côté, enregistrement,
messages, licence.</p>
<p align="center" style="margin-top:40px;font-size:13pt;color:#0e3b5c">Besoin d'aide ? <b>{SUPPORT}</b> (appel et WhatsApp)</p>

{h1("Sommaire")}
<table cellpadding="4">
<tr><td><b>1.</b></td><td>Ce que fait FormScan</td></tr>
<tr><td><b>2.</b></td><td>Le PC qu'il faut</td></tr>
<tr><td><b>3.</b></td><td>Installer et ouvrir FormScan</td></tr>
<tr><td><b>4.</b></td><td>La première ouverture : « Optimisation »</td></tr>
<tr><td><b>5.</b></td><td>L'écran d'accueil : modèles et lecture rapide</td></tr>
<tr><td><b>6.</b></td><td>Lire vos documents, pas à pas (5 étapes)</td></tr>
<tr><td><b>7.</b></td><td>Regarder la page : zoom, déplacer, pages ‹ ›</td></tr>
<tr><td><b>8.</b></td><td><b>Les cases jaunes : ce qu'elles veulent dire et comment les corriger</b></td></tr>
<tr><td><b>9.</b></td><td>Pages mises de côté, pages manquantes, pages mal rangées</td></tr>
<tr><td><b>10.</b></td><td>Enregistrer le résultat (Excel, Word, PDF)</td></tr>
<tr><td><b>11.</b></td><td>Gérer vos modèles</td></tr>
<tr><td><b>12.</b></td><td>Pour de meilleurs résultats</td></tr>
<tr><td><b>13.</b></td><td>Tous les messages, et quoi faire</td></tr>
<tr><td><b>14.</b></td><td><b>La licence</b> : essai gratuit de 30 pages, activation, fin de licence</td></tr>
<tr><td><b>15.</b></td><td>Questions fréquentes</td></tr>
<tr><td><b>16.</b></td><td><b>Nous contacter</b> : {SUPPORT}</td></tr>
</table>

{h1("1. Ce que fait FormScan")}
<p>FormScan lit à votre place les <b>factures</b> et les <b>formulaires</b> (fiches, demandes, attestations…),
et met les valeurs dans un fichier <b>Excel, Word ou PDF</b>.</p>
{steps([
    ("1", "Vous lui montrez <b>un premier document</b>. Il le lit et vous montre ce qu'il a compris."),
    ("2", "Vous <b>vérifiez</b> et corrigez si besoin. FormScan retient cette présentation : c'est un <b>modèle</b>."),
    ("3", "Vous ajoutez <b>tous les autres documents du même genre</b> : FormScan les lit seul, avec ce modèle."),
    ("4", "Vous regardez les <b>cases jaunes</b> (les valeurs dont FormScan n'est pas sûr), puis vous <b>enregistrez</b>."),
])}
{box("Vos documents restent sur votre PC",
     "FormScan fonctionne <b>sans Internet</b>. Rien n'est envoyé à personne : la lecture se fait entièrement sur ce PC.")}
<p><b>Ce qu'il sait lire :</b></p>
<ul>
<li>des <b>factures</b> avec un tableau d'articles (même longues, sur plusieurs pages, avec plusieurs tableaux),
 et leurs totaux (HT, TVA, FODEC, timbre, TTC…) ;</li>
<li>des <b>formulaires</b> et fiches : champs à remplir, lignes pointillées, <b>cases à cocher</b>, écriture à la main ;</li>
<li>des <b>PDF</b> (même un PDF qui contient plusieurs factures), des <b>scans</b> et des <b>photos</b> de téléphone
 (même un peu penchées, même avec le filigrane d'une application de scan).</li>
</ul>
<p><b>Il vérifie les calculs</b> (quantité × prix, somme des lignes, TVA, total) et la forme des valeurs (date, téléphone,
numéro). Tout ce qui ne tombe pas juste est marqué en {yellow("jaune")} : voir la partie 8.</p>

{h1("2. Le PC qu'il faut")}
{table(["", "Ce qu'il faut"], [
    ["<b>Windows</b>", "Windows 10 ou 11, 64 bits"],
    ["<b>Mémoire (RAM)</b>", "<b>4 Go ou plus</b> (8 Go pour l'édition arabe et autres langues).<br>"
     "Si la mémoire est trop petite, FormScan le dit au démarrage et ne s'ouvre pas."],
    ["<b>Disque</b>", "environ <b>3 Go libres</b> sur le disque C:"],
    ["<b>Carte graphique</b>", "<b>pas obligatoire</b>. Une carte graphique avec <b>3 Go de mémoire ou plus</b> "
     "(4 Go conseillés), de n'importe quelle marque (NVIDIA, AMD, Intel), lit <b>beaucoup plus vite</b> : "
     "quelques secondes par page. Sans elle, le processeur lit : environ <b>30 secondes par page</b>. "
     "FormScan choisit seul le plus rapide à la première ouverture (partie 4)."],
], ["26%", "74%"])}
<p>Au démarrage, FormScan vérifie la mémoire du PC. Si elle est trop petite, vous voyez ce message :</p>
{img(m("01_ram_insuffisante_4Go"), 540)}
<p><b>Que faire ?</b> Utilisez un PC avec plus de mémoire, ou ajoutez de la mémoire à ce PC. Fermer des programmes
n'aide pas ici : c'est la mémoire totale du PC qui est trop petite.</p>

{h1("3. Installer et ouvrir FormScan")}
<p>FormScan est <b>un seul fichier</b> : <b>FormScan_F.exe</b>. Il n'y a rien à installer.</p>
{steps([
    ("1", "Téléchargez <b>FormScan_F.exe</b> avec le lien que nous vous avons envoyé (environ 1,4 Go)."),
    ("2", "<b>Double-cliquez</b> dessus. La première fois, il se prépare sur le PC (environ une minute) : attendez, "
          "sans fermer. Les fois suivantes, il s'ouvre tout de suite."),
    ("3", "FormScan vous propose de mettre un <b>raccourci sur le Bureau</b> : dites oui, c'est plus simple pour la suite."),
])}
{img(m("28_raccourci_bureau"), 520)}
{warn("Windows affiche « Windows a protégé votre ordinateur » ?",
      "C'est un avertissement normal pour un programme nouveau. Cliquez <b>« Informations complémentaires »</b>, puis "
      "<b>« Exécuter quand même »</b>. Si votre antivirus bloque le fichier, ou si un PC d'entreprise refuse de l'ouvrir, "
      f"contactez-nous au <b>{SUPPORT}</b> : nous vous aidons.")}
<p><b>Plein écran :</b> appuyez sur <b>F11</b> pour mettre FormScan en plein écran, <b>F11</b> ou <b>Échap</b> pour en sortir.
La taille de la fenêtre que vous choisissez est gardée pour la prochaine fois.</p>

{h1("4. La première ouverture : « Optimisation »")}
<p>À la <b>toute première ouverture</b>, FormScan fait un court test pour savoir ce qui lit le plus vite sur votre PC
(la carte graphique ou le processeur). Vous voyez la fenêtre <b>« Optimisation »</b>, avec une barre jusqu'à 100 %
et l'heure de fin estimée.</p>
{img(o("2_60"), 560)}
{steps([
    ("✔", "<b>Cela se fait une seule fois</b>, à la première ouverture. Les fois suivantes, FormScan s'ouvre directement."),
    ("✔", "Cela prend en général <b>moins d'une minute</b> (plus sur un PC lent). Ne fermez pas FormScan pendant ce temps."),
    ("✔", "Rien n'est à faire : à 100 %, FormScan s'ouvre tout seul."),
])}
<p><b>Sur un ordinateur portable</b>, FormScan vous demande d'abord de <b>brancher le chargeur</b> : sur batterie, Windows
ralentit le PC et le test serait faux.</p>
{img(o("0_chargeur"), 560)}
<p>Branchez le chargeur : le test démarre tout seul. Si vous n'avez pas de chargeur sous la main, cliquez
<b>« Continuer sans chargeur »</b> : cela marche aussi.</p>

{h1("5. L'écran d'accueil")}
<p>C'est ici que tout commence. Il y a deux zones :</p>
<ul>
<li><b>À gauche</b> : <b>« Nouveau modèle »</b> (un nouveau fournisseur ou un nouveau formulaire, gardé pour la prochaine fois)
 et <b>« Lecture rapide »</b> (<b>un seul document</b> à lire une fois, quel que soit son nombre de pages ; le modèle n'est
 pas gardé, sauf si vous le demandez à la fin).</li>
<li><b>À droite</b> : vos <b>modèles déjà prêts</b>. Cliquez <b>« Utiliser ce modèle »</b> : plus besoin de vérifier le
 premier document, FormScan lit directement.</li>
</ul>
{img(s("a_accueil"), 1000)}
{box("Un modèle = une présentation de document",
     "Un fournisseur qui envoie toujours le même genre de facture = <b>un seul modèle</b>. Un autre fournisseur = un autre modèle. "
     "Vous pouvez en avoir autant que vous voulez. Passez la souris sur un modèle pour voir tout ce qu'il lit.")}
<p>En haut à droite, toujours visibles : votre <b>licence</b> (<b>« Essai gratuit : 30 pages restantes sur 30 »</b>, ou la date
de fin de votre licence ; cliquez dessus pour ouvrir la fenêtre Licence) et le bouton vert <b>« Contactez-nous »</b>.</p>

{h1("6. Lire vos documents, pas à pas")}
<p>La barre du haut vous montre où vous êtes : <b>1 Modèle › 2 Documents › 3 Le premier › 4 Lecture › 5 Vérification</b>.</p>

{h2("Étape 1 &nbsp;· &nbsp;Facture ou formulaire ? Combien de pages ?")}
<p>Pour un nouveau modèle, FormScan demande d'abord le genre de document. Y a-t-il un <b>tableau de lignes</b>
(articles, quantités, prix) ? Alors c'est une <b>facture</b>. Seulement des <b>cases à remplir</b> ? C'est un <b>formulaire</b>.</p>
{img(m("18_type_facture_ou_formulaire"), 860)}
<p>Puis : <b>combien de pages a un document</b> ? « Une page » pour la plupart des factures. Si chaque document a plusieurs
pages (par exemple une facture de 3 pages), choisissez <b>« Plusieurs pages »</b> et le nombre.</p>
{img(m("19_combien_de_pages_par_facture"), 720)}

{h2("Étape 2 &nbsp;· &nbsp;Ajouter les documents")}
<p>Cliquez <b>« Choisir un dossier »</b> ou <b>« Choisir des images ou des PDF »</b>, ou <b>glissez les fichiers</b> dans la
zone en pointillés. Ajoutez les documents <b>du même genre</b> (même fournisseur, même présentation). Un PDF qui contient
plusieurs factures est découpé tout seul.</p>
{img(s("b_ajouter"), 1000)}
<p>Puis <b>« Lancer la lecture »</b>. Le premier document de la liste sert à créer le modèle.</p>

{h2("Étape 3 &nbsp;· &nbsp;Vérifier le premier document")}
<p>FormScan vous montre <b>ce qu'il a compris</b>. À gauche, la page avec des zones de couleur (<b>En-tête</b>,
<b>Articles</b>, <b>Totaux</b>). À droite, ce qu'il a trouvé et si <b>tout est cohérent</b>.</p>
{img(s("c_verifier_haut"), 1000)}
{steps([
    ("1", "<b>Le nom du modèle</b> : donnez un nom simple (le nom du fournisseur, par exemple)."),
    ("2", "<b>Les informations</b> (nom, numéro, date, client…) : décochez ce que vous ne voulez pas garder ; "
          "<b>double-cliquez</b> une valeur pour la corriger. « Sans libellé » = une valeur écrite sans titre devant "
          "(souvent le nom du fournisseur) : vous pouvez lui donner un nom."),
    ("3", "<b>« ✚ Sur la page »</b> : une information que FormScan n'a pas prise ? Cliquez ce bouton, puis "
          "<b>dessinez un cadre</b> autour d'elle sur la page à gauche. <b>« − Supprimer »</b> enlève la ligne choisie."),
    ("4", "<b>Les articles</b> : les lignes du tableau (désignation, quantité, prix, montant)."),
    ("5", "<b>Les totaux</b> : HT, TVA, timbre, total à payer… tels qu'ils sont écrits sur la page."),
    ("6", "<b>Les autres tableaux</b>, s'il y en a (emballages, retours…) : un onglet par tableau."),
])}
{img(s("d_verifier_bas"), 1000)}
<p><b>Les lignes de couleur sur la page</b> (« Début des articles », « Fin des articles », « Fin des totaux ») montrent où
commence et finit chaque zone. Si une ligne est mal placée, <b>tirez-la</b> avec la souris au bon endroit, puis cliquez
<b>« Relire »</b>.</p>
{box("Options avancées (facultatif)",
     "Vous n'en avez presque jamais besoin. Elles permettent de changer le type, de relire, de modifier les colonnes, "
     "et le bouton <b>« Vérifier toute la page avec l'IA »</b> : l'IA regarde toute la page et vous dit si elle voit "
     "encore quelque chose que FormScan n'a pas pris (cela prend 1 à 3 minutes).", "#f4f7fb", "#8aa0b8")}
<p>Quand tout est bon, cliquez <b>« C'est bon, continuer »</b> (ou « voir le résultat »). FormScan retient ce modèle et lit
tous les autres documents.</p>
{img(m("29_premiere_facture_illisible"), 600)}
<p>Si vous voyez <b>« La première facture n'a pas pu être lue »</b> : la page est peut-être vide, trop floue ou à
l'envers. Mettez un document plus net <b>en premier</b> dans la liste, puis recommencez.</p>

{h2("Étape 4 &nbsp;· &nbsp;La lecture")}
<p>FormScan lit les autres documents <b>tout seul</b>. Vous voyez la progression et le temps restant. Vous pouvez faire autre
chose sur le PC, mais évitez d'ouvrir de gros programmes. <b>« Arrêter »</b> arrête la lecture : les documents déjà lus
sont gardés.</p>

{h2("Étape 5 &nbsp;· &nbsp;Vérifier le résultat")}
<p>À gauche la liste des documents lus (<b>✔</b> = cohérent, {yellow("⚠ jaune")} = à vérifier), au milieu la page, à droite
les valeurs en onglets : <b>Informations, Articles, Totaux</b>. Un onglet qui contient du jaune porte un ⚠ et le nombre de
cases à voir. Cliquez un document, <b>regardez les cases jaunes</b> (partie 8), puis enregistrez (partie 10).</p>
{img(s("g_jaune_onglet0"), 1000)}

{h1("7. Regarder la page : zoom, déplacer, pages ‹ ›")}
<p>Sur l'écran de vérification et sur l'écran du résultat, la page se manipule avec la souris :</p>
{table(["Pour…", "Faites…"], [
    ["<b>Zoomer</b>", "Tournez la <b>molette</b> de la souris. Le zoom se fait <b>là où est la souris</b> : mettez la souris "
     "sur la valeur à lire, puis tournez."],
    ["<b>Déplacer la page</b>", "<b>Cliquez et gardez le bouton appuyé</b>, puis bougez la souris : la page suit la main."],
    ["<b>Revoir toute la page</b>", "<b>Double-cliquez</b> sur la page."],
    ["<b>Voir où est une valeur</b>", "Passez la souris sur une valeur (ou cliquez-la) dans les listes de droite : sa place "
     "s'allume sur la page."],
    ["<b>Dessiner un cadre</b> (« ✚ Sur la page »)", "Cliquez et tirez avec le bouton <b>gauche</b>. Pendant ce temps, la "
     "<b>molette</b> zoome toujours, et le <b>bouton droit</b> maintenu déplace la page."],
], ["34%", "66%"])}
{h2("Un document de plusieurs pages : les boutons ‹ et ›")}
<p>Quand le premier document a <b>plus d'une page</b>, deux petits boutons <b>‹</b> et <b>›</b> apparaissent au-dessus de la
page, avec <b>« Page 1 / 3 »</b>. Cliquez-les pour voir les autres pages.</p>
{img(o("pages_boutons"), 900, crop=(20, 215, 560, 330))}
<ul>
<li>La <b>page 1</b> est celle des réglages : les zones de couleur, les lignes, les cadres dessinés.</li>
<li>Les pages 2, 3… sont là <b>pour les regarder</b> (zoom, déplacer) : « vue seulement ».</li>
<li>Si vous cliquez une valeur dans les listes, ou « ✚ Sur la page », FormScan revient tout seul à la page 1.</li>
</ul>

{h1("8. Les cases jaunes")}
<p>Une case {yellow("jaune")} veut dire : <b>FormScan n'est pas sûr de cette valeur, regardez-la</b>. Ce n'est pas
forcément une erreur : c'est un endroit à vérifier avec vos yeux. Une case blanche est une valeur qui respecte toutes les
règles.</p>
{h2("Comment les corriger, pas à pas")}
{steps([
    ("1", "Dans la liste de gauche, cliquez un document marqué <b>⚠</b> (« 3 à vérifier » = 3 cases jaunes)."),
    ("2", "Ouvrez l'onglet qui porte un <b>⚠</b> (par exemple « Articles ⚠ 3 »)."),
    ("3", "<b>Cliquez la case jaune</b> : la raison s'affiche en haut, dans le bandeau jaune "
          "(par exemple « 6 × 24,000 = 144,000, pas 154,000 »), et sa place s'allume sur la page."),
    ("4", "<b>Comparez avec la page</b> au milieu (zoomez avec la molette si besoin)."),
    ("5", "Si la valeur est fausse : <b>double-cliquez la case</b>, écrivez la bonne valeur, appuyez sur <b>Entrée</b>. "
          "FormScan refait tous les calculs : si tout tombe juste, le jaune disparaît."),
    ("6", "Si la valeur est <b>juste comme elle est écrite sur la page</b> (par exemple une erreur de calcul faite par le "
          "fournisseur lui-même), laissez-la : le jaune restera, pour vous rappeler que la facture n'est pas cohérente."),
])}
{img(s("g_jaune_pourquoi"), 800, crop=(735, 175, 1475, 520))}
<p>Dans l'exemple ci-dessus, la ligne « Stylo bille » dit 6 × 24,000 = 154,000 : le calcul ne tombe pas juste.
Regardez la page : soit la quantité est mal lue, soit le montant. Corrigez la case fausse.</p>
{h2("Toutes les raisons possibles, et quoi faire")}
{table(["Ce que dit le bandeau", "Ce que cela veut dire", "Quoi faire"], [
    ["« 6 × 24,000 = 144,000, pas 154,000 »", "Quantité × prix ne donne pas le montant de la ligne.",
     "Regardez les 3 cases sur la page et corrigez celle qui est mal lue."],
    ["« La somme des lignes fait … »", "Le total HT n'est pas la somme des montants des articles.",
     "Une ligne manque ou est mal lue, ou le total est mal lu. Comparez avec la page ; ajoutez la ligne qui manque "
     "(« + Ajouter une ligne »)."],
    ["« 19 % de … = … »", "La TVA ne correspond pas au taux écrit.", "Vérifiez la TVA et le total HT sur la page."],
    ["« 1 % de … = … »", "Le FODEC n'est pas 1 % du total HT.", "Vérifiez le FODEC et le total HT."],
    ["« La somme fait … »", "HT + TVA + timbre ne donne pas le total TTC.", "Vérifiez chaque total sur la page."],
    ["« … − … ≠ … » (remise)", "La remise d'une ligne ne tombe pas juste.", "Vérifiez le prix brut, la remise et le prix net."],
    ["« Nombre illisible » / « Montant illisible »", "Des lettres ou des signes dans une case qui doit être un nombre.",
     "Écrivez le nombre tel qu'il est sur la page."],
    ["« Ligne mal lue (colonnes) »", "Les valeurs d'une ligne sont peut-être dans les mauvaises colonnes.",
     "Corrigez la ligne, ou supprimez-la et ajoutez-la de nouveau."],
    ["« Aucun article lu »", "Le tableau des articles est vide.", "Le tableau est peut-être sur une autre page ou trop flou. "
     "Vérifiez le document ; au besoin, corrigez le modèle (« Modifier »)."],
    ["« Total non trouvé »", "Le modèle a ce total, mais il n'a pas été trouvé.", "Le total est peut-être sur une autre page "
     "(une page manque ?). Écrivez-le si vous le voyez."],
    ["« Valeur non trouvée »", "Une information obligatoire est vide.", "Écrivez-la si elle est sur la page."],
    ["« Vide, mais quelque chose est écrit à sa place »", "La case est vide alors que la page a de l'écriture à cet endroit.",
     "Lisez la page et écrivez la valeur."],
    ["« Date incomplète ou impossible »", "La date n'a pas la forme jj/mm/aaaa ou n'existe pas.", "Corrigez la date."],
    ["« Numéro de téléphone incomplet »", "Le téléphone n'a pas 8 chiffres.", "Corrigez le numéro."],
    ["« Ne ressemble pas à … du modèle »", "La valeur n'a pas la forme habituelle (par exemple un numéro de facture "
     "avec une lettre de trop).", "Comparez avec la page et corrigez."],
    ["« Même valeur que … »", "Deux informations ont la même valeur : l'une des deux est sûrement fausse.",
     "Corrigez celle qui est fausse."],
    ["« Un tampon ou une signature couvre cette valeur »", "Un cachet ou une signature est par-dessus le texte.",
     "Lisez la page attentivement ; une fois la case corrigée ou retapée, le jaune disparaît."],
], ["30%", "36%", "34%"])}
{box("Bon à savoir sur le jaune",
     "• Une case <b>vide</b> n'est pas jaune quand rien n'est écrit à sa place sur la page.<br>"
     "• Les cases jaunes que vous laissez restent <b>en jaune dans le fichier Excel, Word ou PDF</b>, pour les retrouver.<br>"
     "• En haut, « 5 factures lues · ✔ 2 cohérentes · ⚠ 3 à vérifier » vous dit combien de documents il reste à voir.")}

{h1("9. Pages mises de côté, pages manquantes, pages mal rangées")}
{h2("Pages mises de côté")}
<p>Pendant la lecture, FormScan regarde chaque page avant de la lire. Une page <b>vide</b>, ou une page qui <b>ne ressemble
pas au modèle</b> (un autre document glissé par erreur, un bon de livraison au milieu des factures…), est
<b>mise de côté</b> : elle apparaît en gris dans la liste avec « ⏭ Page 4 mise de côté : page vide ».</p>
<p>À la fin, une fenêtre <b>« Pages mises de côté »</b> donne la liste et la raison de chaque page :</p>
<ul>
<li><b>« OK, les laisser de côté »</b> : elles ne sont pas lues, pas dans le fichier, et <b>pas comptées</b> dans l'essai gratuit ;</li>
<li><b>« Lire quand même ces pages »</b> : si une de ces pages est bien un document à lire, FormScan la lit et l'ajoute au résultat.</li>
</ul>
<p>Le bouton « ⏭ N pages mises de côté (voir) » reste sur l'écran du résultat pour rouvrir cette liste.</p>
{h2("Pages manquantes ou mal rangées")}
<p>Pour des documents de <b>plusieurs pages</b>, FormScan vérifie que chaque document a bien toutes ses pages, dans l'ordre.</p>
{img(m("16_pages_manquantes"), 640)}
{img(m("17_pages_mal_rangees"), 640)}
<p><b>Que faire ?</b> Vérifiez vos fichiers : une page qui manque, un scan en double, ou des fichiers mal triés. Les
documents concernés sont marqués en jaune. Vous pouvez enregistrer quand même, ou corriger les fichiers et relire.</p>

{h1("10. Enregistrer le résultat")}
<p>Cliquez <b>« Enregistrer le résultat »</b>. FormScan demande d'abord <b>comment ranger plusieurs documents</b>, puis le <b>format</b> :</p>
{img(m("20_enregistrer_un_ou_plusieurs_fichiers"), 860)}
{table(["Choix", "Ce que vous obtenez"], [
    ["<b>Tout dans un seul fichier</b>", "Tous les documents dans le <b>même fichier</b>. En Excel : une feuille « Factures » "
     "(une ligne par document), une feuille par facture avec ses articles, et une feuille « Lignes » avec tous les "
     "articles. Pratique pour trier, additionner, comparer."],
    ["<b>Un fichier pour chaque document</b>", "FormScan crée <b>un nouveau dossier</b> et y met un fichier par document, avec "
     "le <b>nom du document d'origine</b> (<i>facture12.pdf</i> donne <i>facture12.xlsx</i>). Rien n'est écrasé."],
], ["36%", "64%"])}
<ul>
<li><b>Excel</b> : un tableau à copier, trier, calculer.</li>
<li><b>Word</b> : un fichier modifiable, une page par document.</li>
<li><b>PDF</b> : un rapport prêt à imprimer ou à envoyer, une page par document.</li>
</ul>
<p>Quand c'est fini, FormScan propose <b>« Ouvrir le fichier »</b> ou <b>« Ouvrir le dossier »</b> :</p>
{img(m("21_fichier_pret"), 560)}
{img(m("23_fichier_ouvert_ailleurs"), 560)}
<p><b>« Ce fichier est ouvert dans un autre programme »</b> : fermez-le (par exemple dans Excel), puis recommencez, ou
choisissez un autre nom.</p>
{warn("Pensez à enregistrer avant de partir",
      "<b>« Nouvelle lecture »</b> et <b>« Quitter »</b> demandent confirmation, car le résultat non enregistré sera effacé. "
      "Enregistrez d'abord.")}
{img(m("24_nouvelle_lecture"), 520)}

{h1("11. Gérer vos modèles")}
<p>Sur l'écran d'accueil, chaque modèle prêt a trois boutons :</p>
{table(["Bouton", "Ce qu'il fait"], [
    ["<b>Utiliser ce modèle</b>", "Lit directement de nouveaux documents de ce genre, sans revérifier le premier."],
    ["<b>Modifier</b>", "Rouvre le modèle pour changer ce qui est lu (ajouter ou enlever une information, une colonne…)."],
    ["<b>Supprimer</b>", "Enlève le modèle (FormScan demande confirmation). Vos fichiers déjà enregistrés ne sont pas touchés."],
], ["30%", "70%"])}
{img(m("26_supprimer_modele"), 520)}
<p>Après une <b>Lecture rapide</b>, FormScan peut quand même garder le modèle si vous le demandez :</p>
{img(m("27_modele_garde"), 520)}
<p>Avec beaucoup de modèles, utilisez la <b>recherche</b> au-dessus de la liste pour retrouver un modèle par son nom.</p>

{h1("12. Pour de meilleurs résultats")}
{steps([
    ("✔", "<b>Scans nets</b> : 200 à 300 points par pouce (dpi), page bien droite. Un PDF d'origine (non scanné) est le meilleur cas."),
    ("✔", "<b>Photos de téléphone</b> : à plat, bien éclairées, sans ombre, la page entière dans l'image."),
    ("✔", "<b>Un modèle par présentation</b> : ne mélangez pas deux fournisseurs différents dans le même modèle."),
    ("✔", "<b>Les copies du même genre ensemble</b> : plus vous en ajoutez d'un coup, moins vous avez de travail."),
    ("✔", "<b>Un premier document bien net</b> : c'est lui qui crée le modèle."),
    ("✔", "<b>Formulaires à cases</b> : FormScan écrit seulement les options <b>cochées</b> (✓, X, point, trait de stylo)."),
    ("✔", "<b>Écriture à la main</b> : FormScan la lit, mais <b>relisez toujours</b> les noms et les numéros écrits à la main."),
    ("✔", "<b>Regardez toujours le jaune</b> : c'est là que FormScan n'est pas sûr."),
])}
{warn("FormScan aide, il ne remplace pas votre regard",
      "Vérifiez les noms, les numéros et les montants importants avant de les utiliser en comptabilité.")}
<p><b>Combien de temps ?</b> Le <b>premier</b> document prend un peu plus de temps (il crée le modèle). Avec une carte graphique :
<b>quelques secondes</b> par page. Sans carte graphique : environ <b>30 secondes</b> par page. Vous pouvez lire
<b>des centaines de documents d'un coup</b> : lancez la lecture et revenez plus tard.</p>

{h1("13. Tous les messages, et quoi faire")}
{table(["Message", "Quoi faire"], [
    ["<b>« Mémoire insuffisante »</b> (au démarrage)", "Le PC a moins de mémoire que nécessaire : utilisez un PC avec plus de mémoire (partie 2)."],
    ["<b>« Libérez de la mémoire pour lire »</b>", "Fermez les programmes de la liste (enregistrez votre travail avant), puis "
     "<b>Réessayer</b>. FormScan ne ferme aucun programme lui-même. <b>« Modèle plus léger »</b>, s'il est proposé, lit avec "
     "moins de mémoire (un peu moins précis)."],
    ["<b>« Pages manquantes » / « mal rangées »</b>", "Vérifiez vos fichiers (partie 9)."],
    ["<b>« Pages mises de côté »</b>", "Laissez-les de côté, ou « Lire quand même ces pages » (partie 9)."],
    ["<b>« La première facture n'a pas pu être lue »</b>", "Mettez un document plus net en premier."],
    ["<b>« Ce fichier est ouvert dans un autre programme »</b>", "Fermez le fichier dans Excel ou Word, puis réessayez."],
    ["<b>« La vérification n'a pas pu se faire »</b>", "Fermez les gros programmes et réessayez."],
    ["<b>« Le moteur de lecture n'a pas pu démarrer »</b>", "Fermez FormScan, rouvrez-le, fermez les gros programmes. "
     f"Si cela continue : contactez-nous ({SUPPORT}) et envoyez le fichier journal indiqué dans le message."],
    ["<b>« Une erreur inattendue »</b>", "Fermez et rouvrez FormScan. Si elle revient, contactez-nous avec le fichier journal."],
    ["<b>« Essai gratuit : il vous reste N pages »</b>", "Votre choix a plus de pages que l'essai n'en laisse : « OK » lit les "
     "premiers documents ; « Entrer un code » pour tout lire (partie 14)."],
    ["<b>« Les pages gratuites de l'essai sont épuisées »</b>", "Ce qui est déjà lu est gardé : enregistrez-le, puis activez "
     "une licence (partie 14)."],
    ["<b>« Accès bloqué »</b>", "L'essai ou la licence est fini : partie 14."],
], ["40%", "60%"])}
<p><b>« Libérez de la mémoire pour lire »</b> :</p>
{img(m("03_memoire_libre_insuffisante"), 680)}
<p><b>Le moteur de lecture n'a pas pu démarrer</b> :</p>
{img(m("32_moteur_impossible_a_demarrer"), 640)}
<p><b>Quitter pendant une lecture</b> : FormScan demande confirmation.</p>
{img(m("25_quitter_pendant_la_lecture"), 520)}
<p><b>« Vérifier toute la page avec l'IA »</b> (options avancées) peut répondre :</p>
{img(m("30_verification_ia_rien_de_plus"), 520)}

{h1("14. La licence et le code d'activation")}
<p>FormScan se vend avec une <b>licence</b>. Elle fonctionne <b>sans Internet</b> : vous recevez un <b>code</b> et vous le
collez dans le programme.</p>

{h2("L'essai gratuit : 30 pages")}
<p>Au début, vous pouvez lire <b>30 pages gratuitement</b>, sans code. Le nombre qui reste est toujours affiché en haut à
droite : <b>« Essai gratuit : 30 pages restantes sur 30 »</b>. <b>Chaque page lue compte 1.</b></p>
{table(["Cas", "Ce qui est compté"], [
    ["Une facture d'une page", "<b>1</b>"],
    ["Une facture de 3 pages", "<b>3</b>"],
    ["Un PDF qui contient 10 factures d'une page", "<b>10</b>"],
    ["Une page vide ou mise de côté", "<b>0</b> (pas comptée)"],
    ["Une lecture impossible (erreur)", "<b>0</b> (pas comptée)"],
], ["60%", "40%"])}
<p>Avant de lire, FormScan vérifie ce qui reste. Si votre choix a plus de pages, il vous le dit : <b>« OK »</b> lit les
premiers documents qui tiennent dans l'essai (une facture n'est jamais coupée en deux), <b>« Entrer un code »</b> ouvre
l'activation, <b>« Annuler »</b> ne lit rien.</p>
{img(m("13_essai_gratuit_dossier_trop_grand"), 600)}

{h2("Activer votre licence en 4 étapes")}
{steps([
    ("1", "<b>Ouvrez la fenêtre Licence</b> : cliquez sur l'étiquette de licence, en haut à droite du programme."),
    ("2", "<b>Envoyez-nous le code de votre PC</b> (de la forme <b>A1B2-C3D4-E5F6-0718</b>) : le plus simple est le bouton vert "
          "<b>« Écrire sur WhatsApp »</b>, le code est déjà dans le message. Vous pouvez aussi le copier (« Copier ») et "
          f"l'envoyer, ou nous appeler au <b>{SUPPORT}</b>."),
    ("3", "Nous vous renvoyons votre <b>code de licence</b> (il commence par <b>SF-</b>)."),
    ("4", "<b>Collez ce code</b> dans la grande case, puis cliquez <b>« Activer »</b>. Un message vert confirme : ✔ « Licence activée »."),
])}
{img(m("05_licence_essai_gratuit"), 440)}
{img(m("08_licence_activee"), 440)}
{warn("Le code de licence est fait pour UN seul PC",
      "Le code est lié au <b>code de ce PC</b>. Il ne marche pas sur un autre ordinateur : « Ce code a été fait pour un autre "
      "PC ». <b>Ne partagez pas votre code.</b> Si vous changez de PC, envoyez-nous le code du nouveau PC.")}

{h2("Ce que contient une licence")}
{table(["Licence", "Durée", "Pages lues"], [
    ["6 mois", "environ 6 mois", "<b>sans limite</b>"],
    ["1 an", "1 an", "<b>sans limite</b>"],
])}
<p>Avec une licence, <b>vous lisez autant que vous voulez</b> jusqu'à la date de fin, affichée en haut à droite
(<i>« 1 an — valable jusqu'au 18/11/2027 »</i>).</p>

{h2("Quand l'essai ou la licence est fini")}
<p>FormScan s'ouvre, mais une fenêtre <b>« accès bloqué »</b> empêche de lire tant qu'un code n'est pas collé. Elle dit
pourquoi (<b>« L'essai gratuit est terminé »</b> ou <b>« Votre licence a pris fin le … »</b>), montre le <b>code de votre
PC</b>, notre numéro et le bouton vert <b>« Écrire sur WhatsApp »</b>.</p>
{img(m("41_blocage_licence_finie"), 540)}
<p>Envoyez-nous le code du PC, collez le code reçu, puis <b>« Activer »</b> : FormScan se débloque. <b>« Quitter FormScan »</b>
ferme le programme : vos modèles et vos fichiers restent sur le PC, rien n'est perdu. Si l'essai finit au milieu d'une
lecture, les documents déjà lus restent et peuvent être enregistrés.</p>

{h2("Messages de licence : que faire ?")}
{table(["Message", "Quoi faire"], [
    ["<b>« L'essai gratuit est terminé »</b>", "Faites l'activation décrite ci-dessus."],
    ["<b>« Ce code n'est pas valide »</b>", "Le code est mal copié. Recopiez-le en entier (avec le début <b>SF-</b>)."],
    ["<b>« Ce code a été fait pour un autre PC »</b>", "Envoyez-nous le code <b>de ce PC</b>, affiché dans la fenêtre Licence."],
    ["<b>« Votre licence a pris fin »</b>", f"Contactez-nous pour renouveler : {SUPPORT}."],
    ["<b>« L'horloge du PC a été reculée »</b>", "Remettez la bonne date et la bonne heure sur le PC : la lecture revient."],
], ["42%", "58%"])}
{img(m("07_licence_code_autre_pc"), 440)}
<ul>
<li>Vous pouvez <b>réinstaller</b> FormScan : la licence et le compteur restent liés à ce PC.</li>
<li><b>Gardez votre code</b> (message, e-mail) : vous pouvez avoir à le coller de nouveau.</li>
</ul>

{h1("15. Questions fréquentes")}
{table(["Question", "Réponse"], [
    ["Mes documents partent-ils sur Internet ?", "<b>Non.</b> Tout se fait sur votre PC, même sans connexion."],
    ["La lecture est lente.", "Sans carte graphique, comptez environ 30 secondes par page. Branchez le chargeur d'un "
     "portable, fermez les gros programmes, et lancez de grandes séries : FormScan lit seul pendant que vous travaillez."],
    ["Puis-je fermer FormScan pendant une lecture ?", "Oui, après confirmation. Enregistrez d'abord ce qui est déjà lu."],
    ["Un fournisseur a changé sa facture.", "Créez un <b>nouveau modèle</b> pour la nouvelle présentation."],
    ["Une information manque dans le résultat.", "« Modifier » le modèle, puis « ✚ Sur la page » et dessinez un cadre autour."],
    ["Mes documents sont en arabe.", "Contactez-nous : il existe une édition de FormScan pour l'arabe et d'autres langues."],
    ["Je change de PC.", "Installez FormScan sur le nouveau PC et envoyez-nous son code pour un nouveau code de licence."],
    ["La fenêtre est trop petite ou trop grande.", "Changez sa taille : elle est gardée. <b>F11</b> = plein écran."],
], ["38%", "62%"])}

{h1("16. Nous contacter")}
<p>Une question, une licence à acheter ou à renouveler, un document mal lu ? Cliquez le bouton vert <b>« Contactez-nous »</b>,
en haut à droite du programme : il est toujours là.</p>
<p align="center" style="font-size:20pt;color:#0e3b5c"><b>{SUPPORT}</b></p>
<p align="center">appel et WhatsApp</p>
{img(m("40_contactez_nous"), 600)}
<p>Le bouton <b>« Écrire sur WhatsApp »</b> ouvre WhatsApp avec un message prêt, qui contient déjà le <b>code de votre PC</b>.</p>
<p align="center" style="margin-top:30px;color:#4a5568">FormScan 1.00 — merci de votre confiance.</p>
</body></html>
"""

doc = QTextDocument()
doc.setDefaultFont(QFont("Segoe UI", 11))
w = QPdfWriter(str(OUT))
w.setResolution(120)
w.setPageSize(QPageSize(QPageSize.A4))
w.setPageMargins(QMarginsF(16, 14, 16, 14), QPageLayout.Millimeter)
w.setTitle("FormScan - Guide d'utilisation")
doc.setPageSize(QSizeF(w.width(), w.height()))
doc.setHtml(html)
doc.print_(w)
print("ok", OUT, round(OUT.stat().st_size / 1e6, 1), "MB", doc.pageCount(), "pages")
if missing:
    print("IMAGES MANQUANTES :", missing)
