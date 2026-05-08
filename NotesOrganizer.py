#!/usr/bin/env python3
"""
PDF Academic Organizer
======================
Preview PDFs from a source folder and sort them into a structured
academic directory: Semester → Subject Code → Document Type.

Requirements:
    pip install pymupdf pypdf pillow
"""

import os
import sys
import shutil
import json
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from pathlib import Path

try:
    import fitz  # PyMuPDF
    from PIL import Image, ImageTk
    PYMUPDF_OK = True
except ImportError:
    PYMUPDF_OK = False

try:
    from pypdf import PdfReader
    PYPDF_OK = True
except ImportError:
    PYPDF_OK = False

# ─────────────────────────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────────────────────────

DOC_TYPES = [
    "Syllabus",
    "Past Paper",
    "Notes",
    "Assignment",
    "Tutorial",
    "Module",
    "Other",
]

TYPE_SHORT = {
    "Syllabus":       "Syllabus",
    "Past Paper": "PastPaper",
    "Notes":          "Notes",
    "Assignment":     "Assign",
    "Tutorial":       "Tutorial",
    "Module":         "Module",
    "Other":          "Other",
}

SUBJECTS_FILE = "subjects_db.json"   # saved next to this script
CONFIG_FILE = "config.json"          # saved next to this script

COLORS = {
    "bg":        "#1e1e2e",
    "panel":     "#2a2a3e",
    "accent":    "#7c6af7",
    "accent2":   "#56cfb2",
    "warn":      "#f7a35c",
    "text":      "#e0e0f0",
    "subtext":   "#9090b0",
    "entry_bg":  "#33334a",
    "border":    "#44445a",
    "skip":      "#555570",
    "success":   "#4caf80",
    "danger":    "#e05070",
}

# ─────────────────────────────────────────────────────────────────────────────
# Subjects database  (JSON: { semester: { code: full_name } })
# ─────────────────────────────────────────────────────────────────────────────

class SubjectsDB:
    def __init__(self, path: Path):
        self.path = path
        self.data: dict[str, dict[str, str]] = {}
        self._load()

    def _load(self):
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text())
            except Exception:
                self.data = {}

    def save(self):
        self.path.write_text(json.dumps(self.data, indent=2))

    def semesters(self) -> list[str]:
        return sorted(self.data.keys(), key=lambda s: int(s.split()[-1]) if s.split()[-1].isdigit() else 99)

    def subjects(self, semester: str) -> dict[str, str]:
        return self.data.get(semester, {})

    def add_semester(self, semester: str):
        if semester not in self.data:
            self.data[semester] = {}
            self.save()

    def add_subject(self, semester: str, code: str, name: str):
        self.data.setdefault(semester, {})[code.upper()] = name
        self.save()


# ─────────────────────────────────────────────────────────────────────────────
# Configuration database (JSON: { source_dir, output_dir })
# ─────────────────────────────────────────────────────────────────────────────

class ConfigDB:
    def __init__(self, path: Path):
        self.path = path
        self.data: dict[str, str] = {}
        self._load()

    def _load(self):
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text())
            except Exception:
                self.data = {}

    def save(self):
        self.path.write_text(json.dumps(self.data, indent=2))

    def get_source_dir(self) -> Path | None:
        path_str = self.data.get("source_dir")
        return Path(path_str) if path_str else None

    def get_output_dir(self) -> Path | None:
        path_str = self.data.get("output_dir")
        return Path(path_str) if path_str else None

    def set_source_dir(self, path: Path):
        self.data["source_dir"] = str(path)
        self.save()

    def set_output_dir(self, path: Path):
        self.data["output_dir"] = str(path)
        self.save()


# ─────────────────────────────────────────────────────────────────────────────
# PDF preview helper
# ─────────────────────────────────────────────────────────────────────────────

class PDFPreviewer:
    """Renders PDF pages as PIL images (uses PyMuPDF for rendering)."""

    def __init__(self):
        self.pages: list[Image.Image] = []
        self.path: Path | None = None
        self.doc = None

    def load(self, path: Path) -> str:
        """Load a PDF. Returns '' on success or an error message."""
        self.pages = []
        self.path = path
        if not PYMUPDF_OK:
            return "PyMuPDF not installed – install it with: pip install pymupdf"
        try:
            self.doc = fitz.open(str(path))
            max_pages = min(self.doc.page_count, 8)
            for page_num in range(max_pages):
                page = self.doc[page_num]
                pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                self.pages.append(img)
            return ""
        except Exception as exc:
            return f"Preview error: {exc}"

    @property
    def page_count(self) -> int:
        return len(self.pages)

    def get_page(self, idx: int, max_w: int, max_h: int) -> ImageTk.PhotoImage | None:
        if not self.pages or idx >= len(self.pages):
            return None
        img = self.pages[idx].copy()
        img.thumbnail((max_w, max_h), Image.LANCZOS)
        return ImageTk.PhotoImage(img)


# ─────────────────────────────────────────────────────────────────────────────
# File rename / move logic
# ─────────────────────────────────────────────────────────────────────────────

def build_dest(output_root: Path, semester: str, code: str, doc_type: str) -> Path:
    if doc_type == "Syllabus":
        return output_root / semester / code
    short = TYPE_SHORT.get(doc_type, "Other")
    return output_root / semester / code / short


def unique_filename(dest_dir: Path, code: str, doc_type: str) -> str:
    if doc_type == "Syllabus":
        # For Syllabus, use code_Syllabus.pdf without index
        name = f"{code}_Syllabus.pdf"
        if not (dest_dir / name).exists():
            return name
        # If it exists, add index
        idx = 1
        while True:
            name = f"{code}_Syllabus_{idx}.pdf"
            if not (dest_dir / name).exists():
                return name
            idx += 1
    
    short = TYPE_SHORT.get(doc_type, "Other")
    base  = f"{code}_{short}"
    idx   = 1
    while True:
        name = f"{base}_{idx}.pdf"
        if not (dest_dir / name).exists():
            return name
        idx += 1


def move_file(src: Path, dest_dir: Path, new_name: str) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / new_name
    shutil.move(str(src), str(dest))
    return dest


# ─────────────────────────────────────────────────────────────────────────────
# Main Application
# ─────────────────────────────────────────────────────────────────────────────

class PDFOrganizerApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("📚 PDF Academic Organizer")
        self.configure(bg=COLORS["bg"])
        self.geometry("1180x750")
        self.minsize(900, 600)
        self.resizable(True, True)

        # ── state ──
        self.source_dir:  Path | None = None
        self.output_dir:  Path | None = None
        self.pdf_files:   list[Path] = []
        self.current_idx: int = 0
        self.page_idx:    int = 0
        self.previewer    = PDFPreviewer()
        self.db           = SubjectsDB(Path(__file__).parent / SUBJECTS_FILE)
        self.config       = ConfigDB(Path(__file__).parent / CONFIG_FILE)
        self._photo: ImageTk.PhotoImage | None = None   # keep ref
        self._loading = False

        self._build_ui()
        self._load_saved_paths()
        self._refresh_semester_list()

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TCombobox",
                        fieldbackground=COLORS["entry_bg"],
                        background=COLORS["entry_bg"],
                        foreground=COLORS["text"],
                        selectbackground=COLORS["accent"],
                        bordercolor=COLORS["border"])
        style.map("TCombobox", fieldbackground=[("readonly", COLORS["entry_bg"])])

        # ── top toolbar ──
        toolbar = tk.Frame(self, bg=COLORS["panel"], pady=6)
        toolbar.pack(fill="x")

        self._btn(toolbar, "📂 Source Folder", self._pick_source, COLORS["accent"]).pack(side="left", padx=8)
        self._btn(toolbar, "📁 Output Folder", self._pick_output, COLORS["accent2"]).pack(side="left", padx=4)

        self.lbl_progress = tk.Label(toolbar, text="No folder loaded",
                                     bg=COLORS["panel"], fg=COLORS["subtext"], font=("Segoe UI", 10))
        self.lbl_progress.pack(side="left", padx=20)

        self._btn(toolbar, "⚙ Manage Subjects", self._manage_subjects, COLORS["warn"]).pack(side="right", padx=8)

        # ── main area ──
        main = tk.Frame(self, bg=COLORS["bg"])
        main.pack(fill="both", expand=True, padx=0, pady=0)

        # left – preview
        left = tk.Frame(main, bg=COLORS["panel"], width=620)
        left.pack(side="left", fill="both", expand=True)
        left.pack_propagate(False)

        self.canvas_preview = tk.Canvas(left, bg="#111118", highlightthickness=0, cursor="hand2")
        self.canvas_preview.pack(fill="both", expand=True, padx=10, pady=(10, 4))

        # ── file navigation ──
        file_nav = tk.Frame(left, bg=COLORS["panel"])
        file_nav.pack(fill="x", padx=10, pady=(0, 4))
        self._btn(file_nav, "◀◀ Prev File", self._prev_file, COLORS["accent2"]).pack(side="left")
        self._btn(file_nav, "Next File ▶▶", self._next_file, COLORS["accent2"]).pack(side="left", padx=(4, 0))

        # ── page navigation ──
        nav = tk.Frame(left, bg=COLORS["panel"])
        nav.pack(fill="x", padx=10, pady=(0, 8))
        self._btn(nav, "◀ Prev Page", self._prev_page, COLORS["skip"]).pack(side="left")
        self.lbl_page = tk.Label(nav, text="Page – / –",
                                 bg=COLORS["panel"], fg=COLORS["subtext"], font=("Segoe UI", 9))
        self.lbl_page.pack(side="left", padx=10)
        self._btn(nav, "Next Page ▶", self._next_page, COLORS["skip"]).pack(side="left")

        self.lbl_filename = tk.Label(left, text="", bg=COLORS["panel"], fg=COLORS["text"],
                                     font=("Segoe UI", 9, "bold"), wraplength=580, justify="left")
        self.lbl_filename.pack(fill="x", padx=12, pady=(0, 10))

        # right – classification
        right = tk.Frame(main, bg=COLORS["bg"], width=400)
        right.pack(side="right", fill="y", padx=0)
        right.pack_propagate(False)

        self._build_right_panel(right)

    def _build_right_panel(self, parent):
        pad = dict(padx=18, pady=6)

        tk.Label(parent, text="Classify Document",
                 bg=COLORS["bg"], fg=COLORS["accent"],
                 font=("Segoe UI", 14, "bold")).pack(anchor="w", **pad)

        # ── Semester ──
        tk.Label(parent, text="Semester", bg=COLORS["bg"], fg=COLORS["subtext"],
                 font=("Segoe UI", 9)).pack(anchor="w", padx=18, pady=(10, 0))

        sem_frame = tk.Frame(parent, bg=COLORS["bg"])
        sem_frame.pack(fill="x", padx=18, pady=(2, 0))

        self.sem_var = tk.StringVar()
        self.cb_semester = ttk.Combobox(sem_frame, textvariable=self.sem_var,
                                        state="readonly", font=("Segoe UI", 10))
        self.cb_semester.pack(side="left", fill="x", expand=True)
        self.cb_semester.bind("<<ComboboxSelected>>", lambda _: self._refresh_subject_list())

        self._btn(sem_frame, "+ New", self._add_semester, COLORS["accent"], pad=4).pack(side="left", padx=(6, 0))

        # ── Subject ──
        tk.Label(parent, text="Subject", bg=COLORS["bg"], fg=COLORS["subtext"],
                 font=("Segoe UI", 9)).pack(anchor="w", padx=18, pady=(10, 0))

        subj_frame = tk.Frame(parent, bg=COLORS["bg"])
        subj_frame.pack(fill="x", padx=18, pady=(2, 0))

        self.subj_var = tk.StringVar()
        self.cb_subject = ttk.Combobox(subj_frame, textvariable=self.subj_var,
                                       state="readonly", font=("Segoe UI", 10))
        self.cb_subject.pack(side="left", fill="x", expand=True)

        self._btn(subj_frame, "+ New", self._add_subject, COLORS["accent"], pad=4).pack(side="left", padx=(6, 0))

        # ── Document Type ──
        tk.Label(parent, text="Document Type", bg=COLORS["bg"], fg=COLORS["subtext"],
                 font=("Segoe UI", 9)).pack(anchor="w", padx=18, pady=(10, 0))

        self.type_var = tk.StringVar(value=DOC_TYPES[0])
        self.cb_type = ttk.Combobox(parent, textvariable=self.type_var,
                                    values=DOC_TYPES, state="readonly", font=("Segoe UI", 10))
        self.cb_type.pack(fill="x", padx=18, pady=(2, 0))

        # ── Preview new name ──
        tk.Label(parent, text="New Filename Preview", bg=COLORS["bg"], fg=COLORS["subtext"],
                 font=("Segoe UI", 9)).pack(anchor="w", padx=18, pady=(16, 0))

        self.lbl_newname = tk.Label(parent, text="—",
                                    bg=COLORS["entry_bg"], fg=COLORS["accent2"],
                                    font=("Courier", 9), wraplength=340, justify="left",
                                    anchor="w", padx=8, pady=6)
        self.lbl_newname.pack(fill="x", padx=18, pady=(2, 0))

        for var in (self.sem_var, self.subj_var, self.type_var):
            var.trace_add("write", lambda *_: self._update_name_preview())

        # ── action buttons ──
        btn_frame = tk.Frame(parent, bg=COLORS["bg"])
        btn_frame.pack(fill="x", padx=18, pady=20)

        self._btn(btn_frame, "✅  Move & Next", self._move_file, COLORS["success"],
                  font_size=11).pack(fill="x", ipady=8, pady=(0, 6))
        self._btn(btn_frame, "⏭  Skip (keep original)", self._skip_file, COLORS["skip"],
                  font_size=10).pack(fill="x", ipady=5, pady=(0, 6))
        self._btn(btn_frame, "🗑  Skip All Remaining", self._done, COLORS["danger"],
                  font_size=9).pack(fill="x", ipady=4)

        # ── log ──
        tk.Label(parent, text="Activity Log", bg=COLORS["bg"], fg=COLORS["subtext"],
                 font=("Segoe UI", 9)).pack(anchor="w", padx=18, pady=(14, 0))

        log_frame = tk.Frame(parent, bg=COLORS["bg"])
        log_frame.pack(fill="both", expand=True, padx=18, pady=(2, 14))

        self.txt_log = tk.Text(log_frame, bg=COLORS["entry_bg"], fg=COLORS["text"],
                               font=("Courier", 8), wrap="word", state="disabled",
                               relief="flat", height=8)
        scroll = tk.Scrollbar(log_frame, command=self.txt_log.yview, bg=COLORS["panel"])
        self.txt_log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.txt_log.pack(side="left", fill="both", expand=True)

    # ── helpers ──────────────────────────────────────────────────────────────

    def _btn(self, parent, text, cmd, color, pad=6, font_size=10):
        return tk.Button(parent, text=text, command=cmd,
                         bg=color, fg="white", activebackground=color,
                         font=("Segoe UI", font_size, "bold"),
                         relief="flat", padx=pad, cursor="hand2",
                         bd=0, highlightthickness=0)

    def _log(self, msg: str, color: str = COLORS["text"]):
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", msg + "\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _update_progress(self):
        total = len(self.pdf_files)
        if total == 0:
            self.lbl_progress.configure(text="No PDFs found")
            return
        self.lbl_progress.configure(
            text=f"File {min(self.current_idx + 1, total)} of {total}"
        )

    def _update_name_preview(self):
        sem   = self.sem_var.get()
        subj  = self.subj_var.get().split(" – ")[0] if self.subj_var.get() else ""
        dtype = self.type_var.get()
        if sem and subj and dtype:
            short = TYPE_SHORT.get(dtype, "Other")
            self.lbl_newname.configure(text=f"{subj}_{short}_N.pdf  (N = auto index)")
        else:
            self.lbl_newname.configure(text="—")

    # ── folder pickers ───────────────────────────────────────────────────────

    def _load_saved_paths(self):
        """Load source and output directories from config on startup."""
        self.source_dir = self.config.get_source_dir()
        self.output_dir = self.config.get_output_dir()
        
        if self.source_dir and self.source_dir.exists():
            self.pdf_files = sorted(self.source_dir.glob("*.pdf"))
            if self.pdf_files:
                self.current_idx = 0
                self._update_progress()
                self._load_current()

    def _pick_source(self):
        d = filedialog.askdirectory(title="Select source folder (containing PDFs)")
        if not d:
            return
        self.source_dir = Path(d)
        self.config.set_source_dir(self.source_dir)
        self.pdf_files  = sorted(self.source_dir.glob("*.pdf"))
        if not self.pdf_files:
            messagebox.showinfo("No PDFs", "No PDF files found in the selected folder.")
            return
        self.current_idx = 0
        self._update_progress()
        self._load_current()

    def _pick_output(self):
        d = filedialog.askdirectory(title="Select output/destination root folder")
        if d:
            self.output_dir = Path(d)
            self.config.set_output_dir(self.output_dir)
            self._log(f"Output root: {self.output_dir}")

    # ── semester / subject management ────────────────────────────────────────

    def _refresh_semester_list(self):
        sems = self.db.semesters()
        self.cb_semester.configure(values=sems)
        if sems and not self.sem_var.get():
            self.cb_semester.current(0)
        self._refresh_subject_list()

    def _refresh_subject_list(self):
        sem  = self.sem_var.get()
        subs = self.db.subjects(sem)
        vals = [f"{code} – {name}" for code, name in sorted(subs.items())]
        self.cb_subject.configure(values=vals)
        if vals:
            self.cb_subject.current(0)
        else:
            self.subj_var.set("")

    def _add_semester(self):
        ans = simpledialog.askstring("New Semester",
                                     "Enter semester name (e.g.  Semester 1):",
                                     parent=self)
        if ans and ans.strip():
            self.db.add_semester(ans.strip())
            self._refresh_semester_list()
            self.sem_var.set(ans.strip())
            self._log(f"Added semester: {ans.strip()}")

    def _add_subject(self):
        sem = self.sem_var.get()
        if not sem:
            messagebox.showwarning("No Semester", "Please select a semester first.")
            return
        code = simpledialog.askstring("Subject Code", "Enter subject code (e.g.  CS101):", parent=self)
        if not code or not code.strip():
            return
        name = simpledialog.askstring("Subject Name", f"Enter full name for {code.upper()}:", parent=self)
        if not name:
            name = code.strip()
        self.db.add_subject(sem, code.strip(), name.strip())
        self._refresh_subject_list()
        # auto-select the new subject
        needle = f"{code.upper()} – {name.strip()}"
        vals = self.cb_subject["values"]
        if needle in vals:
            self.cb_subject.current(vals.index(needle))
        self._log(f"Added subject: {code.upper()} ({name}) in {sem}")

    def _manage_subjects(self):
        win = tk.Toplevel(self)
        win.title("Manage Subjects")
        win.configure(bg=COLORS["bg"])
        win.geometry("520x440")
        win.grab_set()

        tk.Label(win, text="Subjects Database", bg=COLORS["bg"], fg=COLORS["accent"],
                 font=("Segoe UI", 13, "bold")).pack(pady=10)

        tree = ttk.Treeview(win, columns=("Semester", "Code", "Name"), show="headings")
        for col, w in [("Semester", 120), ("Code", 90), ("Name", 260)]:
            tree.heading(col, text=col)
            tree.column(col, width=w)
        tree.pack(fill="both", expand=True, padx=12, pady=6)

        def refresh_tree():
            tree.delete(*tree.get_children())
            for sem in self.db.semesters():
                for code, name in sorted(self.db.subjects(sem).items()):
                    tree.insert("", "end", values=(sem, code, name))

        refresh_tree()

        def delete_selected():
            sel = tree.selection()
            if not sel:
                return
            item = tree.item(sel[0])["values"]
            sem, code = item[0], item[1]
            if messagebox.askyesno("Delete", f"Remove {code} from {sem}?"):
                self.db.data[sem].pop(code, None)
                self.db.save()
                refresh_tree()
                self._refresh_subject_list()

        tk.Button(win, text="🗑 Delete Selected", command=delete_selected,
                  bg=COLORS["danger"], fg="white", relief="flat", padx=8,
                  font=("Segoe UI", 9, "bold")).pack(pady=8)

    # ── PDF loading & preview ─────────────────────────────────────────────────

    def _load_current(self):
        if self.current_idx >= len(self.pdf_files):
            self._done()
            return
        self.page_idx = 0
        pdf = self.pdf_files[self.current_idx]
        self.lbl_filename.configure(text=f"📄 {pdf.name}")
        self._update_progress()
        self._update_name_preview()

        self.canvas_preview.delete("all")
        self.canvas_preview.create_text(
            self.canvas_preview.winfo_reqwidth() // 2 or 300, 200,
            text="Loading preview…", fill=COLORS["subtext"], font=("Segoe UI", 12))

        def load_thread():
            err = self.previewer.load(pdf)
            self.after(0, lambda: self._show_page(0, err))

        threading.Thread(target=load_thread, daemon=True).start()

    def _show_page(self, idx: int, err: str = ""):
        self.canvas_preview.delete("all")
        if err:
            self.canvas_preview.create_text(300, 200, text=err,
                                            fill=COLORS["warn"], font=("Segoe UI", 10), width=500)
            self.lbl_page.configure(text="Page — / —")
            return

        w = self.canvas_preview.winfo_width()  or 580
        h = self.canvas_preview.winfo_height() or 640

        photo = self.previewer.get_page(idx, w - 10, h - 10)
        if photo:
            self._photo = photo
            self.canvas_preview.create_image(w // 2, h // 2, anchor="center", image=self._photo)

        total = self.previewer.page_count
        shown = min(total, 8)
        suffix = f"(showing first {shown})" if total > 8 else ""
        self.lbl_page.configure(text=f"Page {idx + 1} / {shown} {suffix}")

    def _prev_page(self):
        if self.page_idx > 0:
            self.page_idx -= 1
            self._show_page(self.page_idx)

    def _next_page(self):
        if self.page_idx < self.previewer.page_count - 1:
            self.page_idx += 1
            self._show_page(self.page_idx)

    def _prev_file(self):
        if self.current_idx > 0:
            self.current_idx -= 1
            self._load_current()

    def _next_file(self):
        self._advance()

    # ── file actions ──────────────────────────────────────────────────────────

    def _validate_selection(self) -> tuple[str, str, str] | None:
        sem  = self.sem_var.get().strip()
        subj = self.subj_var.get().strip()
        dtype = self.type_var.get().strip()

        if not sem:
            messagebox.showwarning("Missing", "Please select a semester.")
            return None
        if not subj:
            messagebox.showwarning("Missing", "Please select a subject.")
            return None
        if not dtype:
            messagebox.showwarning("Missing", "Please select a document type.")
            return None

        code = subj.split(" – ")[0]
        return sem, code, dtype

    def _move_file(self):
        if not self.output_dir:
            messagebox.showwarning("No Output", "Please set the output folder first.")
            return
        sel = self._validate_selection()
        if not sel:
            return
        sem, code, dtype = sel

        src  = self.pdf_files[self.current_idx]
        dest_dir = build_dest(self.output_dir, sem, code, dtype)
        new_name = unique_filename(dest_dir, code, dtype)

        try:
            dest = move_file(src, dest_dir, new_name)
            self._log(f"✅ {src.name}  →  {dest.relative_to(self.output_dir)}")
        except Exception as exc:
            messagebox.showerror("Error", str(exc))
            return

        self._advance()

    def _skip_file(self):
        src = self.pdf_files[self.current_idx]
        self._log(f"⏭ Skipped: {src.name}")
        self._advance()

    def _advance(self):
        self.current_idx += 1
        if self.current_idx >= len(self.pdf_files):
            self._done()
        else:
            self._load_current()

    def _done(self):
        remaining = len(self.pdf_files) - self.current_idx
        if remaining > 0:
            msg = f"Stopped with {remaining} file(s) remaining."
        else:
            msg = "🎉 All files processed!"
        self._log(f"\n{'─'*40}\n{msg}")
        self.lbl_progress.configure(text=msg)
        self.canvas_preview.delete("all")
        self.canvas_preview.create_text(300, 200, text=msg,
                                        fill=COLORS["success"], font=("Segoe UI", 14, "bold"))
        self.lbl_filename.configure(text="")
        messagebox.showinfo("Done", msg)


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if not PYMUPDF_OK:
        print("WARNING: PyMuPDF not installed. "
              "Run: pip install pymupdf pillow")
    app = PDFOrganizerApp()
    app.mainloop()