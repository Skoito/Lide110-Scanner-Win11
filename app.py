"""Aplikasi Scanner dengan UI modern. Jalankan: pythonw app.py"""
import ctypes
import os
import sys
import threading
from tkinter import filedialog, messagebox

import customtkinter as ctk
import cv2
import numpy as np
from PIL import Image

import scan as engine

MODES = {
    "Dokumen": "Kertas putih bersih, teks tegas & lurus",
    "Foto": "Warna hidup, noise berkurang",
    "Hitam-Putih": "Seperti fotokopi, ukuran kecil",
    "Asli": "Tanpa processing",
}
ACCENT = ("#2563eb", "#3b82f6")
MUTED = ("#64748b", "#94a3b8")
TEXT = ("#0f172a", "#e2e8f0")
SIDEBAR_BG = ("#f1f5f9", "#111827")
CANVAS_BG = ("#e2e8f0", "#0b0f17")
THUMB_H = 96
PAPER_HINT = {
    "Auto": "Buka tutup scanner (atau tutupi dengan kertas\ngelap) agar tepi kertas terdeteksi otomatis",
}
PAPER_HINT.update({k: "Taruh kertas di pojok tanda panah kaca" for k in engine.PAPERS if k != "Auto"})


def resource(name):
    """Path that works both from source and from the PyInstaller exe."""
    return os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), name)


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Scanner")
        self.geometry("1240x820")
        self.minsize(960, 640)
        self.after(0, lambda: self.state("zoomed"))
        try:
            self.iconbitmap(resource("scanner.ico"))
        except Exception:
            pass
        self.pages = []       # [{"raw": BGR, "out": BGR|None, "key": (mode, crop)|None}]
        self.cur = -1
        self.job = 0          # bumps on every reprocess; stale threads drop their result
        self.scanners = []
        self._resize_after = None
        self._thumbs = []

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_main()
        self._bind_keys()
        self.after(100, self.refresh_scanners)

    # ------------------------------------------------------------ layout
    def _section(self, parent, text):
        ctk.CTkLabel(parent, text=text.upper(), font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=MUTED, anchor="w").pack(fill="x", padx=20, pady=(18, 6))

    def _build_sidebar(self):
        sb = ctk.CTkFrame(self, width=300, corner_radius=0, fg_color=SIDEBAR_BG)
        sb.grid(row=0, column=0, sticky="nsw")
        sb.pack_propagate(False)

        ctk.CTkLabel(sb, text="Scanner", font=ctk.CTkFont(size=24, weight="bold"),
                     anchor="w").pack(fill="x", padx=20, pady=(22, 0))
        self.dev_status = ctk.CTkLabel(sb, text="● Mencari scanner…", text_color=MUTED, anchor="w")
        self.dev_status.pack(fill="x", padx=20)

        self._section(sb, "Perangkat")
        row = ctk.CTkFrame(sb, fg_color="transparent")
        row.pack(fill="x", padx=20)
        self.dev_menu = ctk.CTkOptionMenu(row, values=["-"], dynamic_resizing=False)
        self.dev_menu.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(row, text="↻", width=36, command=self.refresh_scanners).pack(side="left", padx=(6, 0))

        self._section(sb, "Resolusi (DPI)")
        self.dpi = ctk.CTkSegmentedButton(sb, values=["150", "300", "600"])
        self.dpi.set("300")
        self.dpi.pack(fill="x", padx=20)
        ctk.CTkLabel(sb, text="300 untuk dokumen, 600 untuk foto", text_color=MUTED,
                     font=ctk.CTkFont(size=11), anchor="w").pack(fill="x", padx=20, pady=(4, 0))

        self._section(sb, "Ukuran kertas")
        self.paper = ctk.CTkSegmentedButton(sb, values=list(engine.PAPERS), command=self._paper_changed)
        self.paper.set("A4")
        self.paper.pack(fill="x", padx=20)
        self.paper_hint = ctk.CTkLabel(sb, text=PAPER_HINT["A4"], text_color=MUTED, justify="left",
                                       font=ctk.CTkFont(size=11), anchor="w")
        self.paper_hint.pack(fill="x", padx=20, pady=(4, 0))

        self._section(sb, "Mode hasil (semua halaman)")
        self.mode = ctk.StringVar(value="Dokumen")
        for name, desc in MODES.items():
            f = ctk.CTkFrame(sb, fg_color="transparent")
            f.pack(fill="x", padx=20, pady=3)
            ctk.CTkRadioButton(f, text=name, variable=self.mode, value=name,
                               command=self.reprocess, font=ctk.CTkFont(weight="bold")).pack(anchor="w")
            ctk.CTkLabel(f, text=desc, text_color=MUTED, font=ctk.CTkFont(size=11),
                         anchor="w").pack(fill="x", padx=(28, 0))

        self._section(sb, "Opsi")
        self.crop = ctk.CTkSwitch(sb, text="Potong otomatis area kosong", command=self.reprocess)
        self.crop.select()
        self.crop.pack(fill="x", padx=20)
        ctk.CTkLabel(sb, text="Untuk kertas Auto & file yang dibuka", text_color=MUTED,
                     font=ctk.CTkFont(size=11), anchor="w").pack(fill="x", padx=(68, 20))

        # bottom actions
        bottom = ctk.CTkFrame(sb, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=20, pady=20)
        self.progress = ctk.CTkProgressBar(bottom, mode="indeterminate", height=4)
        self.scan_btn = ctk.CTkButton(bottom, text="Scan", height=48, fg_color=ACCENT,
                                      font=ctk.CTkFont(size=16, weight="bold"), command=self.do_scan)
        self.scan_btn.pack(fill="x")
        ctk.CTkLabel(bottom, text="Enter = scan  ·  Ctrl+S = simpan", text_color=MUTED,
                     font=ctk.CTkFont(size=11)).pack(pady=(6, 0))
        self.theme = ctk.CTkSegmentedButton(bottom, values=["Terang", "Gelap", "Sistem"],
                                            command=lambda v: ctk.set_appearance_mode(
                                                {"Terang": "light", "Gelap": "dark"}.get(v, "system")))
        self.theme.set("Sistem")
        self.theme.pack(fill="x", pady=(14, 0))

    def _build_main(self):
        main = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)

        bar = ctk.CTkFrame(main, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        self.view = ctk.CTkSegmentedButton(bar, values=["Hasil", "Asli"], command=lambda _: self.show())
        self.view.set("Hasil")
        self.view.pack(side="left")
        ctk.CTkButton(bar, text="⟲", width=36, command=lambda: self.rotate(cv2.ROTATE_90_COUNTERCLOCKWISE)).pack(side="left", padx=(12, 4))
        ctk.CTkButton(bar, text="⟳", width=36, command=lambda: self.rotate(cv2.ROTATE_90_CLOCKWISE)).pack(side="left")
        ctk.CTkButton(bar, text="Hapus halaman", width=120, fg_color="transparent", border_width=1,
                      text_color=("#dc2626", "#f87171"), command=self.delete_page).pack(side="left", padx=12)

        self.save_btn = ctk.CTkButton(bar, text="Simpan…", width=110, fg_color=ACCENT, command=self.do_save,
                                      state="disabled")
        self.save_btn.pack(side="right")
        ctk.CTkButton(bar, text="Buka file…", width=110, fg_color="transparent", border_width=1,
                      text_color=TEXT, command=self.do_open).pack(side="right", padx=8)
        ctk.CTkButton(bar, text="Dokumen baru", width=120, fg_color="transparent", border_width=1,
                      text_color=TEXT, command=self.new_doc).pack(side="right")

        self.canvas = ctk.CTkFrame(main, corner_radius=12, fg_color=CANVAS_BG)
        self.canvas.grid(row=1, column=0, sticky="nsew", padx=16)
        self.canvas.bind("<Configure>", self._on_resize)
        self.preview = ctk.CTkLabel(self.canvas, text="", text_color=MUTED, font=ctk.CTkFont(size=16))
        self.preview.place(relx=0.5, rely=0.5, anchor="center")

        self.strip = ctk.CTkScrollableFrame(main, orientation="horizontal", height=THUMB_H + 34,
                                            fg_color="transparent")
        self.strip.grid(row=2, column=0, sticky="ew", padx=10, pady=(8, 0))

        self.status = ctk.CTkLabel(main, text="Siap", text_color=MUTED, anchor="w")
        self.status.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 8))
        self._render_strip()

    def _bind_keys(self):
        self.bind("<Return>", lambda e: self.do_scan())
        self.bind("<Control-s>", lambda e: self.do_save())
        self.bind("<Control-o>", lambda e: self.do_open())
        self.bind("<Delete>", lambda e: self.delete_page())
        self.bind("<Left>", lambda e: self.select(self.cur - 1))
        self.bind("<Right>", lambda e: self.select(self.cur + 1))

    # ------------------------------------------------------------ pages
    @property
    def page(self):
        return self.pages[self.cur] if 0 <= self.cur < len(self.pages) else None

    def _key(self):
        return self.mode.get(), bool(self.crop.get())

    def _paper_changed(self, _):
        self.paper_hint.configure(text=PAPER_HINT[self.paper.get()])
        self.status.configure(text=f"Ukuran kertas {self.paper.get()} dipakai untuk scan berikutnya")

    def _render(self, page):
        if page["key"] != self._key():
            mode, crop = self._key()
            crop = crop and page.get("auto_crop", True)  # paper-size scans are already cut to the page
            page["out"] = page["raw"] if mode == "Asli" else engine.process(page["raw"], mode, crop)
            page["key"] = (mode, crop)
        return page["out"]

    def _render_strip(self):
        for w in self.strip.winfo_children():
            w.destroy()
        self._thumbs = []
        if not self.pages:
            ctk.CTkLabel(self.strip, text="Halaman hasil scan akan muncul di sini",
                         text_color=MUTED).pack(side="left", padx=10, pady=40)
        for i, p in enumerate(self.pages):
            src = p["out"] if p["out"] is not None else p["raw"]
            h, w = src.shape[:2]
            img = ctk.CTkImage(Image.fromarray(cv2.cvtColor(src, cv2.COLOR_BGR2RGB)),
                               size=(max(1, int(w * THUMB_H / h)), THUMB_H))
            self._thumbs.append(img)
            sel = i == self.cur
            b = ctk.CTkButton(self.strip, image=img, text=f"{i + 1}", compound="top", width=0,
                              fg_color=ACCENT if sel else "transparent", text_color=TEXT,
                              hover_color=("#cbd5e1", "#1f2937"), border_width=0 if sel else 1,
                              command=lambda i=i: self.select(i))
            b.pack(side="left", padx=4)
        n = len(self.pages)
        self.scan_btn.configure(text="Scan" if n == 0 else f"Scan halaman {n + 1}")
        self.save_btn.configure(state="normal" if n else "disabled",
                                text=f"Simpan {n} hlm…" if n > 1 else "Simpan…")
        if not n:
            self.preview.configure(image=None, text="Letakkan dokumen di kaca scanner\nlalu tekan Scan")

    def add_page(self, img, text, auto_crop=True):
        self.pages.append({"raw": img, "out": None, "key": None, "auto_crop": auto_crop})
        self.cur = len(self.pages) - 1
        self.view.set("Hasil")
        self.status.configure(text=text)
        self.reprocess()

    def select(self, i):
        if 0 <= i < len(self.pages) and i != self.cur:
            self.cur = i
            self.reprocess()

    def delete_page(self):
        if self.page is None:
            return
        del self.pages[self.cur]
        self.cur = min(self.cur, len(self.pages) - 1)
        self.reprocess() if self.pages else self._render_strip()

    def new_doc(self):
        if self.pages and not messagebox.askyesno("Dokumen baru", f"Buang {len(self.pages)} halaman yang belum disimpan?"):
            return
        self.pages, self.cur = [], -1
        self._render_strip()
        self.status.configure(text="Siap")

    def rotate(self, how):
        if self.page is not None:
            self.page["raw"] = cv2.rotate(self.page["raw"], how)
            self.page["key"] = None
            self.reprocess()

    # ------------------------------------------------------------ helpers
    def busy(self, on, text=""):
        if on:
            self.progress.pack(fill="x", pady=(0, 10), before=self.scan_btn)
            self.progress.start()
            self.scan_btn.configure(state="disabled", text="Memindai…")
        else:
            self.progress.stop()
            self.progress.pack_forget()
            self.scan_btn.configure(state="normal")
            self._render_strip()
        if text:
            self.status.configure(text=text)

    def show(self):
        p = self.page
        if p is None:
            return
        img = p["raw"] if self.view.get() == "Asli" or p["out"] is None else p["out"]
        cw, ch = self.canvas.winfo_width() - 24, self.canvas.winfo_height() - 24
        h, w = img.shape[:2]
        s = min(cw / w, ch / h)
        if s <= 0:
            return
        pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        self._img = ctk.CTkImage(pil, size=(int(w * s), int(h * s)))
        self.preview.configure(image=self._img, text="")

    def _on_resize(self, _):
        if self._resize_after:
            self.after_cancel(self._resize_after)
        self._resize_after = self.after(120, self.show)

    # ------------------------------------------------------------ actions
    def refresh_scanners(self):
        try:
            self.scanners = engine.list_scanners()
        except Exception:
            self.scanners = []
        names = [n for n, _ in self.scanners]
        if names:
            self.dev_menu.configure(values=names)
            self.dev_menu.set(next((n for n in names if "lide" in n.lower()), names[0]))
            self.dev_status.configure(text=f"● {len(names)} scanner siap", text_color=("#16a34a", "#22c55e"))
        else:
            self.dev_menu.configure(values=["Tidak ada scanner"])
            self.dev_menu.set("Tidak ada scanner")
            self.dev_status.configure(text="● Scanner tidak terdeteksi", text_color=("#dc2626", "#f87171"))

    def do_scan(self):
        if self.scan_btn.cget("state") == "disabled":
            return
        name = self.dev_menu.get()
        if name not in dict(self.scanners):
            messagebox.showwarning("Scanner", "Scanner tidak ditemukan.\nColok LiDE 110 lalu tekan ↻.")
            return
        dpi = int(self.dpi.get())
        paper = self.paper.get()
        self.busy(True, f"Memindai {paper} di {dpi} DPI… (±{dpi // 6} detik)")

        def work():
            import pythoncom
            pythoncom.CoInitialize()
            try:
                # WIA objects can't cross threads (E_FAIL) -> look the device up again in this thread
                dev = dict(engine.list_scanners()).get(name)
                if dev is None:
                    raise RuntimeError("Scanner terputus. Colok ulang lalu tekan ↻.")
                img = engine.crop_paper(engine.scan(dev, dpi), paper, dpi)
                self.after(0, lambda: (self.busy(False), self.add_page(
                    img, f"Halaman {len(self.pages) + 1} terscan", auto_crop=paper == "Auto")))
            except Exception as e:
                msg = str(e)
                self.after(0, lambda: (self.busy(False, "Scan gagal"), messagebox.showerror("Scan gagal", msg)))

        threading.Thread(target=work, daemon=True).start()

    def reprocess(self):
        p = self.page
        if p is None:
            return
        self.job += 1
        job = self.job
        if p["key"] == self._key():
            self._processed(job)
            return
        self.status.configure(text=f"Memproses mode {self.mode.get()}…")
        threading.Thread(target=lambda: (self._render(p), self.after(0, lambda: self._processed(job))),
                         daemon=True).start()

    def _processed(self, job):
        if job != self.job or self.page is None:
            return
        out = self.page["out"]
        self.status.configure(text=f"Halaman {self.cur + 1} dari {len(self.pages)}  ·  "
                                   f"Mode {self.mode.get()}  ·  {out.shape[1]} × {out.shape[0]} px")
        self._render_strip()
        self.show()

    def do_open(self):
        paths = filedialog.askopenfilenames(filetypes=[("Gambar", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff")])
        for p in paths:
            img = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)  # handles non-ASCII paths
            if img is None:
                messagebox.showerror("Buka file", f"{os.path.basename(p)} tidak bisa dibaca sebagai gambar.")
                continue
            self.add_page(img, f"Dibuka: {os.path.basename(p)}")

    def do_save(self):
        if not self.pages:
            return
        n = len(self.pages)
        p = filedialog.asksaveasfilename(
            defaultextension=".pdf", initialfile="scan",
            filetypes=[(f"PDF (semua {n} halaman)", "*.pdf"), ("JPEG (halaman ini)", "*.jpg"),
                       ("PNG (halaman ini)", "*.png")])
        if not p:
            return
        pages = self.pages if p.lower().endswith(".pdf") else [self.page]
        dpi = int(self.dpi.get())
        self.busy(True, f"Menyimpan {len(pages)} halaman…")
        self.scan_btn.configure(text="Menyimpan…")

        def work():
            try:
                engine.save([self._render(pg) for pg in pages], p, dpi)
                self.after(0, lambda: self.busy(False, f"Tersimpan: {p}"))
            except Exception as e:
                msg = str(e)
                self.after(0, lambda: (self.busy(False, "Simpan gagal"), messagebox.showerror("Simpan gagal", msg)))

        threading.Thread(target=work, daemon=True).start()


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # crisp on HiDPI laptop screens
    except Exception:
        pass
    ctk.set_appearance_mode("system")
    App().mainloop()


if __name__ == "__main__":
    main()
