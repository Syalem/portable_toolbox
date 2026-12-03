#!/usr/bin/env python3
"""
Renommer des photos du plus ancien au plus récent.

- Autonome : uniquement la bibliothèque standard de Python 3.8+ (aucun pip install).
- Date utilisée : date de prise de vue EXIF (JPEG) si disponible,
  sinon la plus ancienne des dates de création/modification du fichier.
- Renommage sûr en deux phases (pas de collision de noms) + journal pour annuler.

Utilisation :
  Interface graphique :  python renommer_photos.py
  Ligne de commande   :  python renommer_photos.py "C:/chemin/dossier" --prefixe Photo --debut 1 [--simuler]
  Annuler             :  python renommer_photos.py "C:/chemin/dossier" --annuler
"""

import argparse
import json
import os
import sys
import uuid
from datetime import datetime

EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".heic", ".heif",
    ".cr2", ".cr3", ".nef", ".arw", ".dng", ".orf", ".rw2", ".raf",
}
JOURNAL = "renommage_journal.json"


# --------------------------------------------------------------------------- #
#  Lecture de la date EXIF (JPEG) sans dépendance externe
# --------------------------------------------------------------------------- #
def _exif_date(chemin):
    try:
        with open(chemin, "rb") as f:
            data = f.read(512 * 1024)
        if data[:2] != b"\xff\xd8":
            return None
        i = 2
        while i + 4 <= len(data) and data[i] == 0xFF:
            marqueur = data[i + 1]
            taille = int.from_bytes(data[i + 2:i + 4], "big")
            if marqueur == 0xE1 and data[i + 4:i + 10] == b"Exif\x00\x00":
                return _parse_tiff(data[i + 10:i + 2 + taille])
            if marqueur == 0xDA:  # début des données image
                break
            i += 2 + taille
    except Exception:
        pass
    return None


def _parse_tiff(t):
    bo = "little" if t[:2] == b"II" else "big"

    def u16(o):
        return int.from_bytes(t[o:o + 2], bo)

    def u32(o):
        return int.from_bytes(t[o:o + 4], bo)

    def lire_ifd(offset):
        entrees = {}
        for k in range(u16(offset)):
            e = offset + 2 + k * 12
            entrees[u16(e)] = (u16(e + 2), u32(e + 4), e + 8)
        return entrees

    def texte(entree):
        _, n, pos = entree
        debut = u32(pos) if n > 4 else pos
        return t[debut:debut + n].split(b"\x00")[0].decode("ascii", "ignore")

    def vers_date(s):
        try:
            return datetime.strptime(s.strip(), "%Y:%m:%d %H:%M:%S")
        except ValueError:
            return None

    ifd0 = lire_ifd(u32(4))
    if 0x8769 in ifd0:  # sous-IFD Exif
        exif = lire_ifd(u32(ifd0[0x8769][2]))
        for tag in (0x9003, 0x9004):  # DateTimeOriginal, DateTimeDigitized
            if tag in exif:
                d = vers_date(texte(exif[tag]))
                if d:
                    return d
    if 0x0132 in ifd0:  # DateTime
        return vers_date(texte(ifd0[0x0132]))
    return None


def date_photo(chemin):
    d = _exif_date(chemin)
    if d:
        return d, "EXIF"
    st = os.stat(chemin)
    return datetime.fromtimestamp(min(st.st_mtime, st.st_ctime)), "fichier"


# --------------------------------------------------------------------------- #
#  Logique de renommage
# --------------------------------------------------------------------------- #
def lister_photos(dossier):
    return [
        f for f in os.listdir(dossier)
        if os.path.isfile(os.path.join(dossier, f))
        and os.path.splitext(f)[1].lower() in EXTENSIONS
    ]


def construire_plan(dossier, prefixe="", debut=1, chiffres=0):
    """Retourne une liste [(ancien_nom, nouveau_nom, date, source)] triée du plus ancien au plus récent."""
    infos = []
    for nom in lister_photos(dossier):
        d, src = date_photo(os.path.join(dossier, nom))
        infos.append((d, nom.lower(), nom, src))
    infos.sort()
    largeur = max(chiffres, len(str(debut + len(infos) - 1)), 3)
    plan = []
    for k, (d, _, nom, src) in enumerate(infos):
        ext = os.path.splitext(nom)[1].lower()
        nouveau = f"{prefixe}{debut + k:0{largeur}d}{ext}"
        plan.append((nom, nouveau, d, src))
    return plan


def appliquer(dossier, paires):
    """Renomme en deux phases pour éviter toute collision. paires = [(ancien, nouveau)]."""
    paires = [(a, b) for a, b in paires if a != b]
    if not paires:
        return 0
    cibles = {b for _, b in paires}
    anciens = {a for a, _ in paires}
    for b in cibles:
        if os.path.exists(os.path.join(dossier, b)) and b not in anciens:
            raise FileExistsError(f"« {b} » existe déjà dans le dossier (et n'est pas une photo à renommer).")
    temp = []
    for a, b in paires:
        t = f"__tmp_{uuid.uuid4().hex}{os.path.splitext(a)[1]}"
        os.rename(os.path.join(dossier, a), os.path.join(dossier, t))
        temp.append((t, b))
    for t, b in temp:
        os.rename(os.path.join(dossier, t), os.path.join(dossier, b))
    return len(paires)


def renommer(dossier, prefixe="", debut=1, chiffres=0):
    plan = construire_plan(dossier, prefixe, debut, chiffres)
    paires = [(a, b) for a, b, _, _ in plan]
    n = appliquer(dossier, paires)
    with open(os.path.join(dossier, JOURNAL), "w", encoding="utf-8") as f:
        json.dump({"renommages": [[a, b] for a, b in paires if a != b]}, f, ensure_ascii=False, indent=1)
    return n


def annuler(dossier):
    chemin = os.path.join(dossier, JOURNAL)
    if not os.path.exists(chemin):
        raise FileNotFoundError("Aucun journal de renommage trouvé dans ce dossier.")
    with open(chemin, encoding="utf-8") as f:
        paires = [(b, a) for a, b in json.load(f)["renommages"]]
    n = appliquer(dossier, paires)
    os.remove(chemin)
    return n


# --------------------------------------------------------------------------- #
#  Interface graphique
# --------------------------------------------------------------------------- #
def lancer_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    racine = tk.Tk()
    racine.title("Renommer des photos par date")
    racine.geometry("820x520")

    dossier_v = tk.StringVar()
    prefixe_v = tk.StringVar(value="Photo_")
    debut_v = tk.StringVar(value="1")
    chiffres_v = tk.StringVar(value="4")

    cadre = ttk.Frame(racine, padding=10)
    cadre.pack(fill="both", expand=True)

    ligne1 = ttk.Frame(cadre)
    ligne1.pack(fill="x")
    ttk.Label(ligne1, text="Dossier :").pack(side="left")
    ttk.Entry(ligne1, textvariable=dossier_v).pack(side="left", fill="x", expand=True, padx=6)

    def parcourir():
        d = filedialog.askdirectory()
        if d:
            dossier_v.set(d)
            apercu()

    ttk.Button(ligne1, text="Parcourir…", command=parcourir).pack(side="left")

    ligne2 = ttk.Frame(cadre)
    ligne2.pack(fill="x", pady=8)
    ttk.Label(ligne2, text="Préfixe :").pack(side="left")
    ttk.Entry(ligne2, textvariable=prefixe_v, width=14).pack(side="left", padx=(4, 14))
    ttk.Label(ligne2, text="Premier numéro :").pack(side="left")
    ttk.Entry(ligne2, textvariable=debut_v, width=6).pack(side="left", padx=(4, 14))
    ttk.Label(ligne2, text="Chiffres :").pack(side="left")
    ttk.Entry(ligne2, textvariable=chiffres_v, width=4).pack(side="left", padx=4)

    colonnes = ("ancien", "date", "source", "nouveau")
    arbre = ttk.Treeview(cadre, columns=colonnes, show="headings")
    for c, t, w in (("ancien", "Nom actuel", 240), ("date", "Date", 150),
                    ("source", "Source", 70), ("nouveau", "Nouveau nom", 240)):
        arbre.heading(c, text=t)
        arbre.column(c, width=w)
    arbre.pack(fill="both", expand=True)

    statut = tk.StringVar(value="Choisissez un dossier.")
    ttk.Label(cadre, textvariable=statut).pack(anchor="w", pady=(6, 0))

    def params():
        d = dossier_v.get().strip()
        if not os.path.isdir(d):
            raise ValueError("Dossier invalide.")
        return d, prefixe_v.get(), int(debut_v.get()), int(chiffres_v.get() or 0)

    def apercu():
        try:
            d, p, s, c = params()
            plan = construire_plan(d, p, s, c)
        except Exception as e:
            statut.set(f"Erreur : {e}")
            return
        arbre.delete(*arbre.get_children())
        for a, b, dt, src in plan:
            arbre.insert("", "end", values=(a, dt.strftime("%Y-%m-%d %H:%M:%S"), src, b))
        statut.set(f"{len(plan)} photo(s) trouvée(s).")

    def go():
        try:
            d, p, s, c = params()
            n_prev = len(lister_photos(d))
            if n_prev == 0:
                messagebox.showinfo("Rien à faire", "Aucune photo dans ce dossier.")
                return
            if not messagebox.askyesno("Confirmer", f"Renommer {n_prev} photo(s) ?\n(Annulation possible ensuite.)"):
                return
            n = renommer(d, p, s, c)
            apercu()
            statut.set(f"{n} fichier(s) renommé(s).")
        except Exception as e:
            messagebox.showerror("Erreur", str(e))

    def undo():
        try:
            d = dossier_v.get().strip()
            n = annuler(d)
            apercu()
            statut.set(f"Annulé : {n} fichier(s) restauré(s).")
        except Exception as e:
            messagebox.showerror("Erreur", str(e))

    boutons = ttk.Frame(cadre)
    boutons.pack(fill="x", pady=(8, 0))
    ttk.Button(boutons, text="Aperçu", command=apercu).pack(side="left")
    ttk.Button(boutons, text="Renommer", command=go).pack(side="left", padx=6)
    ttk.Button(boutons, text="Annuler le dernier renommage", command=undo).pack(side="left")

    racine.mainloop()


# --------------------------------------------------------------------------- #
#  Ligne de commande
# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description="Renomme les photos d'un dossier du plus ancien au plus récent.")
    ap.add_argument("dossier", nargs="?", help="Dossier contenant les photos (sans argument : interface graphique)")
    ap.add_argument("--prefixe", default="Photo_")
    ap.add_argument("--debut", type=int, default=1)
    ap.add_argument("--chiffres", type=int, default=4)
    ap.add_argument("--simuler", action="store_true", help="Affiche le plan sans rien renommer")
    ap.add_argument("--annuler", action="store_true", help="Annule le dernier renommage du dossier")
    a = ap.parse_args()

    if not a.dossier:
        try:
            lancer_gui()
        except ImportError:
            print("tkinter indisponible : utilisez la ligne de commande (voir --help).")
        return

    if not os.path.isdir(a.dossier):
        sys.exit("Dossier introuvable.")
    if a.annuler:
        print(f"{annuler(a.dossier)} fichier(s) restauré(s).")
        return
    if a.simuler:
        for ancien, nouveau, d, src in construire_plan(a.dossier, a.prefixe, a.debut, a.chiffres):
            print(f"{d:%Y-%m-%d %H:%M:%S} [{src}]  {ancien}  ->  {nouveau}")
        return
    print(f"{renommer(a.dossier, a.prefixe, a.debut, a.chiffres)} fichier(s) renommé(s).")


if __name__ == "__main__":
    main()
