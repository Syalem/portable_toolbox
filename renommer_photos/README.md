# 📸 Renommer Photos

A tool of the **Portable Toolbox**: rename the photos of a folder from the oldest to the most recent.

- **Date used**: EXIF capture date (JPEG) when available, otherwise the oldest of the file creation/modification dates.
- **Preview** before renaming: current name, date, source (EXIF / fichier) and new name for every photo.
- **Safe two-phase renaming** (no name collision) and a journal (`renommage_journal.json`) written in the folder.
- **Undo** of the last rename with one click.
- Supported extensions: jpg, jpeg, png, gif, bmp, tif, tiff, webp, heic, heif, cr2, cr3, nef, arw, dng, orf, rw2, raf.

## 🚀 Usage

1. Start the toolbox:

   ```
   python toolbox.py
   ```

2. Click the 📸 **Renommer Photos** card (or go directly to http://localhost:8080/renommer_photos/).
3. Enter a **folder path on this machine**, adjust the prefix / first number / number width, then:
   - **🔍 Aperçu** — shows the renaming plan without touching anything;
   - **✏️ Renommer** — renames the files (confirmation asked);
   - **↩️ Annuler le dernier renommage** — restores the previous names.

The folder and parameters are remembered in the browser (`localStorage`).

## ⚙️ How it works

The renaming logic lives entirely in [`renommer_photos.py`](renommer_photos.py) (Python standard library only).
The web page calls it through these endpoints served by `toolbox.py`:

| Endpoint | Body | Effect |
|---|---|---|
| `POST /renommer_photos/apercu` | `{dossier, prefixe, debut, chiffres}` | Returns the renaming plan |
| `POST /renommer_photos/renommer` | `{dossier, prefixe, debut, chiffres}` | Renames the files |
| `POST /renommer_photos/annuler` | `{dossier}` | Restores the previous names |

## 💻 Standalone usage

The script also works on its own, without the toolbox:

```
python renommer_photos/renommer_photos.py                # graphical interface (tkinter)
python renommer_photos/renommer_photos.py "C:/chemin/dossier" --prefixe Photo --debut 1 [--simuler]
python renommer_photos/renommer_photos.py "C:/chemin/dossier" --annuler
```

## 📂 File structure

```
renommer_photos/
│── index.html           # Web page of the tool (calls the endpoints above)
│── renommer_photos.py   # Renaming logic (EXIF reading, plan, two-phase rename, undo)
│── README.md
```

## 📝 Notes

- Requires the toolbox server (`python toolbox.py`): the page cannot rename files by itself, it asks the local server which runs the Python logic.
- Only files directly inside the given folder are renamed (sub-folders are ignored), and only the photo extensions listed above.
- « Chiffres » is the width of the number (e.g. 4 → `Photo_0001.jpg`); set it to 0 for automatic width (minimum 3).