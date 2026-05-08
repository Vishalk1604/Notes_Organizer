# PDF Academic Organizer

A simple desktop utility to preview PDFs and organize them into an academic folder structure: Semester → Subject Code → Document Type.

This app helps you quickly preview PDFs and sort them into a clean directory layout, rename them consistently, and persist your chosen source/output folders and subject database between runs.

---

## Features

- Preview the first pages of PDFs (fast rendering via PyMuPDF)
- Move/rename files into structured folders: `Semester / SubjectCode / DocumentType`
- Special handling for `Syllabus` files: saved directly under `Semester/SubjectCode`
- Persistent storage of: `subjects_db.json` (subjects) and `config.json` (source/output folders)
- Quick keyboard-friendly UI built with `tkinter`

---

## Requirements

- Python 3.8+ (3.11 recommended)
- Windows / macOS / Linux desktop with Python GUI support

Python packages (install into your virtualenv):

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
# source .venv/bin/activate

pip install pymupdf pypdf pillow
```

Alternatively, install the packages directly:

```bash
pip install pymupdf pypdf pillow
```

---

## Files

- `script.py` — main application (GUI)
- `NotesOrganizer.py` — alternate/copy of the main script (may be present in your workspace)
- `subjects_db.json` — local subjects database (not committed; added to `.gitignore`)
- `config.json` — saved source/output folder paths (not committed)
- `.gitignore` — recommended ignores (virtualenv, PDF source folder, config files)

Note: `subjects_db.json` and `config.json` are intentionally kept out of version control so your personal config and PDF files remain local.

---

## Usage

1. Activate your virtual environment and install dependencies (see Requirements).
2. Run the app:

```bash
python script.py
```

3. First run:
   - Click `📂 Source Folder` and choose the folder with your PDFs.
   - Click `📁 Output Folder` and choose the destination root folder.
   - Pick semester & subject (or use `⚙ Manage Subjects` to add subjects).
   - Choose a document type and click `✅ Move & Next` to move and rename files.

4. Subsequent runs will automatically remember the last source and output folders (saved in `config.json`).

---

## Syllabus behavior

When you select `Syllabus` as the document type the app will:

- Save the file directly under the subject folder: `OutputRoot / Semester / SubjectCode /` (no `Syllabus/` subfolder)
- Rename to: `SubjectCode_Syllabus.pdf` (if that exists it will append `_1`, `_2`, etc.)

All other document types are saved in a subfolder named after the short type (e.g. `Notes`, `Assign`, `PastPaper`).

---

## Troubleshooting

- If previews do not show, ensure `pymupdf` is installed correctly:

```bash
pip install pymupdf
```

- On Windows, the included `PyMuPDF` (fitz) renderer avoids external dependencies such as Poppler.

- If the GUI looks off, try running with a system Python and check you have `tkinter` available (standard on most Python distributions).

---

## Development & Packaging

- The project intentionally ignores the `.venv` folder and the `SOURCE` folder in `.gitignore`.
- If you want a minimal `requirements.txt` for packaging, create one using:

```bash
pip freeze > requirements.txt
```

- To create a distributable executable (Windows), consider `pyinstaller` or similar tools.

---

## Contribution

Contributions and improvements are welcome. Prefer small, focused PRs that update either the UI or the preview/move logic. If you add new persistent fields, update `config.json` handling and the README.

---

## License

Include a license file if you plan to publish publicly (MIT is a common choice). This repository currently has no license file.

---

Happy organizing! If you want, I can also:

- Add a `requirements.txt` for easy install
- Add a small CLI wrapper to run the app with arguments
- Create a Windows executable via `pyinstaller`

