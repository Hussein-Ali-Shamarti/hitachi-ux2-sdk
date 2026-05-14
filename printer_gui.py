"""
Krav: pip install pyserial
Kjør: py printer_gui.py
"""

import sys
import json
import os
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta

sys.path.append(r"C:\Users\HusseinAl-Shamarti\OneDrive - Lexit Group Norway AS\Skrivebord\Hitatchi")

from hitachi_ux2_sdk import (
    HitachiUX2,
    PrinterError,
    PrinterOfflineError,
    PrinterTimeoutError,
    PrinterNAKError,
)

# Innstillinger 
PRINTER_IP   = "192.168.0.250"
PRINTER_PORT = 1024
LAYOUTS_FILE = os.path.join(
    r"C:\Users\HusseinAl-Shamarti\OneDrive - Lexit Group Norway AS\Skrivebord\Hitatchi",
    "layouts.json"
)


DATE_FORMATS = [
    "%d.%m.%y",
    "%d.%m.%Y",
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d/%m/%y",
    "%Y%m%d",
    "%d %b %Y",
]

FIELD_TYPES = [
    "Fast tekst",
    "Dato (+ dager fra i dag)",
    "Dato (manuell)",
    "Lotnummer",
    "Tid (HH:MM:SS)",
    "Teller",
]

BG      = "#1a1a2e"
PANEL   = "#16213e"
ACCENT  = "#0f3460"
BLUE    = "#1a6aa8"
GREEN   = "#00b894"
RED     = "#d63031"
YELLOW  = "#fdcb6e"
TEXT    = "#e8eaf6"
SUBTEXT = "#90a4ae"
DARK    = "#0d1b2a"


def resolve_field(field: dict) -> str:
    ftype = field.get("type", "Fast tekst")
    if ftype == "Fast tekst":
        return field.get("value", "")
    elif ftype == "Dato (+ dager fra i dag)":
        days = int(field.get("days", 0))
        fmt  = field.get("format", "%d.%m.%y")
        return (datetime.now() + timedelta(days=days)).strftime(fmt)
    elif ftype == "Dato (manuell)":
        ds  = field.get("value", datetime.now().strftime("%Y-%m-%d"))
        fmt = field.get("format", "%d.%m.%y")
        try:
            return datetime.strptime(ds, "%Y-%m-%d").strftime(fmt)
        except ValueError:
            return ds
    elif ftype == "Lotnummer":
        return field.get("value", "")
    elif ftype == "Tid (HH:MM:SS)":
        return datetime.now().strftime("%H:%M:%S")
    elif ftype == "Teller":
        return field.get("value", "1")
    return field.get("value", "")


def load_layouts() -> dict:
    if os.path.exists(LAYOUTS_FILE):
        with open(LAYOUTS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_layouts(layouts: dict):
    with open(LAYOUTS_FILE, "w", encoding="utf-8") as f:
        json.dump(layouts, f, ensure_ascii=False, indent=2)


class FieldEditor(tk.Toplevel):
    def __init__(self, parent, field: dict = None):
        super().__init__(parent)
        self.title("Rediger felt")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.grab_set()
        self.result = None
        field = field or {"type": "Fast tekst", "value": "", "days": 0, "format": "%d.%m.%y"}

        tk.Label(self, text="Felttype:", font=("Courier New", 10), fg=TEXT, bg=BG).grid(
            row=0, column=0, padx=16, pady=8, sticky="w")
        self.type_var = tk.StringVar(value=field.get("type", "Fast tekst"))
        type_cb = ttk.Combobox(self, textvariable=self.type_var,
                                values=FIELD_TYPES, width=24,
                                font=("Courier New", 10), state="readonly")
        type_cb.grid(row=0, column=1, padx=10, pady=8)
        type_cb.bind("<<ComboboxSelected>>", self._on_type)

        self.val_lbl = tk.Label(self, text="Verdi:", font=("Courier New", 10), fg=TEXT, bg=BG)
        self.val_lbl.grid(row=1, column=0, padx=16, pady=6, sticky="w")
        self.val_var = tk.StringVar(value=field.get("value", ""))
        self.val_ent = tk.Entry(self, textvariable=self.val_var,
                                font=("Courier New", 11), bg=DARK, fg=YELLOW,
                                insertbackground=YELLOW, relief="flat", width=26)
        self.val_ent.grid(row=1, column=1, padx=10, pady=6)

        self.days_lbl = tk.Label(self, text="Antall dager:", font=("Courier New", 10), fg=TEXT, bg=BG)
        self.days_var = tk.StringVar(value=str(field.get("days", 0)))
        self.days_sp  = tk.Spinbox(self, textvariable=self.days_var, from_=0, to=9999,
                                    font=("Courier New", 11), bg=DARK, fg=YELLOW,
                                    insertbackground=YELLOW, relief="flat", width=10,
                                    buttonbackground=ACCENT)

        self.fmt_lbl = tk.Label(self, text="Datoformat:", font=("Courier New", 10), fg=TEXT, bg=BG)
        self.fmt_var = tk.StringVar(value=field.get("format", "%d.%m.%y"))
        self.fmt_cb  = ttk.Combobox(self, textvariable=self.fmt_var,
                                     values=DATE_FORMATS, width=16,
                                     font=("Courier New", 10), state="readonly")

        btn_f = tk.Frame(self, bg=BG)
        btn_f.grid(row=10, column=0, columnspan=2, pady=14)
        tk.Button(btn_f, text="  OK  ", font=("Courier New", 10, "bold"),
                  bg=GREEN, fg=BG, relief="flat", padx=14, pady=6,
                  cursor="hand2", command=self._ok).pack(side="left", padx=8)
        tk.Button(btn_f, text="Avbryt", font=("Courier New", 10),
                  bg=ACCENT, fg=TEXT, relief="flat", padx=14, pady=6,
                  cursor="hand2", command=self.destroy).pack(side="left", padx=8)

        self._on_type()

    def _on_type(self, *_):
        ft = self.type_var.get()
        self.days_lbl.grid_remove(); self.days_sp.grid_remove()
        self.fmt_lbl.grid_remove();  self.fmt_cb.grid_remove()
        self.val_lbl.grid_remove();  self.val_ent.grid_remove()

        if ft == "Fast tekst":
            self.val_lbl.config(text="Tekst:")
            self.val_lbl.grid(row=1, column=0, padx=16, pady=6, sticky="w")
            self.val_ent.grid(row=1, column=1, padx=10, pady=6)
        elif ft == "Dato (+ dager fra i dag)":
            self.days_lbl.grid(row=1, column=0, padx=16, pady=6, sticky="w")
            self.days_sp.grid(row=1, column=1, padx=10, pady=6, sticky="w")
            self.fmt_lbl.grid(row=2, column=0, padx=16, pady=6, sticky="w")
            self.fmt_cb.grid(row=2, column=1, padx=10, pady=6, sticky="w")
        elif ft == "Dato (manuell)":
            self.val_lbl.config(text="Dato (YYYY-MM-DD):")
            self.val_lbl.grid(row=1, column=0, padx=16, pady=6, sticky="w")
            self.val_ent.grid(row=1, column=1, padx=10, pady=6)
            self.fmt_lbl.grid(row=2, column=0, padx=16, pady=6, sticky="w")
            self.fmt_cb.grid(row=2, column=1, padx=10, pady=6, sticky="w")
        elif ft in ("Lotnummer", "Teller"):
            self.val_lbl.config(text="Verdi:")
            self.val_lbl.grid(row=1, column=0, padx=16, pady=6, sticky="w")
            self.val_ent.grid(row=1, column=1, padx=10, pady=6)

    def _ok(self):
        self.result = {
            "type":   self.type_var.get(),
            "value":  self.val_var.get(),
            "days":   int(self.days_var.get() or 0),
            "format": self.fmt_var.get(),
        }
        self.destroy()


class PrinterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Hitachi UX2-D160W - Print Kontroll")
        self.root.geometry("680x860")
        self.root.minsize(620, 720)
        self.root.configure(bg=BG)
        self.printer        = None
        self.connected      = False
        self.layouts        = load_layouts()
        self.current_fields = []
        self._build_ui()

    def _build_ui(self):
        # Header
        hdr = tk.Frame(self.root, bg=ACCENT, pady=14)
        hdr.pack(fill="x")
        tk.Label(hdr, text="HITACHI UX2-D160W",
                 font=("Courier New", 18, "bold"), fg=YELLOW, bg=ACCENT).pack()
        tk.Label(hdr, text="Print Kontrollpanel",
                 font=("Courier New", 10), fg=SUBTEXT, bg=ACCENT).pack()

        # Status
        sb = tk.Frame(self.root, bg=PANEL, pady=8, padx=16)
        sb.pack(fill="x")
        tk.Label(sb, text="STATUS:", font=("Courier New", 9, "bold"),
                 fg=SUBTEXT, bg=PANEL).pack(side="left")
        self.status_lbl = tk.Label(sb, text="  ● Ikke tilkoblet",
                                   font=("Courier New", 10, "bold"), fg=RED, bg=PANEL)
        self.status_lbl.pack(side="left", padx=6)
        self.conn_btn = tk.Button(sb, text="KOBLE TIL",
                                  font=("Courier New", 9, "bold"),
                                  bg=BLUE, fg=TEXT, relief="flat",
                                  padx=14, pady=4, cursor="hand2",
                                  command=self.toggle_connection)
        self.conn_btn.pack(side="right")

        tk.Frame(self.root, bg=ACCENT, height=2).pack(fill="x")

        # Send-knapp (alltid synlig)
        sf = tk.Frame(self.root, bg=BG, pady=10)
        sf.pack(fill="x", padx=20)
        self.send_btn = tk.Button(sf, text="⬆  SEND TIL SKRIVER",
                                   font=("Courier New", 13, "bold"),
                                   bg=GREEN, fg=BG, relief="flat",
                                   padx=30, pady=10, cursor="hand2",
                                   command=self.send_to_printer, state="disabled")
        self.send_btn.pack(fill="x")

        tk.Frame(self.root, bg=ACCENT, height=2).pack(fill="x")

        # Tabs
        style = ttk.Style()
        style.theme_use("default")
        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure("TNotebook.Tab", background=ACCENT, foreground=TEXT,
                        font=("Courier New", 10, "bold"), padding=[16, 6])
        style.map("TNotebook.Tab", background=[("selected", BLUE)])

        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill="both", expand=True)
        self.nb.bind("<<NotebookTabChanged>>", self._on_tab)

        self.tab1 = tk.Frame(self.nb, bg=BG)
        self.nb.add(self.tab1, text="  Send til layout  ")
        self._build_tab1()

        self.tab2 = tk.Frame(self.nb, bg=BG)
        self.nb.add(self.tab2, text="  Bygg ny layout  ")
        self._build_tab2()

        # Log
        tk.Frame(self.root, bg=ACCENT, height=1).pack(fill="x")
        lf = tk.Frame(self.root, bg=PANEL, pady=4, padx=10)
        lf.pack(fill="x")
        self.log_txt = tk.Text(lf, height=3, font=("Courier New", 8),
                               bg=DARK, fg=SUBTEXT, relief="flat", state="disabled")
        self.log_txt.pack(fill="x")

    #  Tab 1

    def _build_tab1(self):
        canvas = tk.Canvas(self.tab1, bg=BG, highlightthickness=0)
        vsb    = ttk.Scrollbar(self.tab1, orient="vertical", command=canvas.yview)
        inner  = tk.Frame(canvas, bg=BG)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=vsb.set)
        canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        pad = dict(padx=20, pady=4)

        # Job
        self._hdr(inner, "JOB / LAYOUT")
        jf = tk.Frame(inner, bg=PANEL, pady=10, padx=16)
        jf.pack(fill="x", **pad)
        tk.Label(jf, text="Job-nummer (1–2000):",
                 font=("Courier New", 10), fg=TEXT, bg=PANEL).grid(row=0, column=0, sticky="w")
        self.job_var = tk.StringVar(value="1")
        tk.Entry(jf, textvariable=self.job_var, font=("Courier New", 12, "bold"),
                 bg=DARK, fg=YELLOW, insertbackground=YELLOW,
                 relief="flat", width=8).grid(row=0, column=1, padx=10)
        tk.Button(jf, text="Last inn job →",
                  font=("Courier New", 9, "bold"),
                  bg=BLUE, fg=TEXT, relief="flat", padx=12, pady=4,
                  cursor="hand2", command=self.recall_job).grid(row=0, column=2, padx=6)

        # Dato 1
        self._hdr(inner, "DATO 1")
        self._date_block(inner, "d1", "2", "0", False)

        # Dato 2
        self._hdr(inner, "DATO 2  (valgfritt)")
        self._date_block(inner, "d2", "", "0", True)

        # Ekstra tekst
        self._hdr(inner, "EKSTRA TEKST-FELT  (valgfritt)")
        ef = tk.Frame(inner, bg=PANEL, pady=10, padx=16)
        ef.pack(fill="x", **pad)
        self.extra_fields = []
        for i in range(3):
            rf = tk.Frame(ef, bg=PANEL)
            rf.pack(fill="x", pady=3)
            tk.Label(rf, text="Item:", font=("Courier New", 9), fg=SUBTEXT, bg=PANEL).pack(side="left")
            iv = tk.StringVar(value=str(i + 3))
            tk.Entry(rf, textvariable=iv, font=("Courier New", 10),
                     bg=DARK, fg=YELLOW, insertbackground=YELLOW,
                     relief="flat", width=4).pack(side="left", padx=4)
            tk.Label(rf, text="Tekst:", font=("Courier New", 9),
                     fg=SUBTEXT, bg=PANEL).pack(side="left", padx=(10, 0))
            tv = tk.StringVar()
            tk.Entry(rf, textvariable=tv, font=("Courier New", 10),
                     bg=DARK, fg=TEXT, insertbackground=TEXT,
                     relief="flat", width=22).pack(side="left", padx=4)
            self.extra_fields.append((iv, tv))

    def _date_block(self, parent, px, item_def, days_def, optional):
        pad = dict(padx=20, pady=4)
        df  = tk.Frame(parent, bg=PANEL, pady=10, padx=16)
        df.pack(fill="x", **pad)

        ena = tk.BooleanVar(value=not optional)
        setattr(self, f"{px}_ena", ena)

        if optional:
            tk.Checkbutton(df, text="Aktiver dato 2",
                           variable=ena, font=("Courier New", 10),
                           fg=TEXT, bg=PANEL, selectcolor=ACCENT,
                           activebackground=PANEL).grid(
                row=0, column=0, columnspan=3, sticky="w", pady=4)

        tk.Label(df, text="Print item nr:",
                 font=("Courier New", 10), fg=TEXT, bg=PANEL).grid(row=1, column=0, sticky="w", pady=3)
        iv = tk.StringVar(value=item_def)
        tk.Entry(df, textvariable=iv, font=("Courier New", 12, "bold"),
                 bg=DARK, fg=YELLOW, insertbackground=YELLOW,
                 relief="flat", width=6).grid(row=1, column=1, padx=10, sticky="w")
        setattr(self, f"{px}_item", iv)

        tk.Label(df, text="Datoformat:",
                 font=("Courier New", 10), fg=TEXT, bg=PANEL).grid(row=2, column=0, sticky="w", pady=3)
        fv = tk.StringVar(value=DATE_FORMATS[0])
        fc = ttk.Combobox(df, textvariable=fv, values=DATE_FORMATS,
                           width=16, font=("Courier New", 10), state="readonly")
        fc.grid(row=2, column=1, padx=10, sticky="w", columnspan=2)
        fc.bind("<<ComboboxSelected>>", lambda e, p=px: self._upd(p))
        setattr(self, f"{px}_fmt", fv)

        tk.Label(df, text="Modus:",
                 font=("Courier New", 10), fg=TEXT, bg=PANEL).grid(row=3, column=0, sticky="w")
        mv = tk.StringVar(value="days")
        setattr(self, f"{px}_mode", mv)
        tk.Radiobutton(df, text="Legg til dager fra i dag",
                       variable=mv, value="days",
                       font=("Courier New", 10), fg=TEXT, bg=PANEL,
                       selectcolor=ACCENT, activebackground=PANEL,
                       command=lambda p=px: self._tog(p)).grid(row=3, column=1, sticky="w", columnspan=2)
        tk.Radiobutton(df, text="Manuell dato",
                       variable=mv, value="manual",
                       font=("Courier New", 10), fg=TEXT, bg=PANEL,
                       selectcolor=ACCENT, activebackground=PANEL,
                       command=lambda p=px: self._tog(p)).grid(row=4, column=1, sticky="w", columnspan=2)

        daf = tk.Frame(df, bg=PANEL)
        daf.grid(row=5, column=0, columnspan=3, sticky="w", pady=4)
        tk.Label(daf, text="Antall dager:", font=("Courier New", 10), fg=TEXT, bg=PANEL).pack(side="left")
        dv = tk.StringVar(value=days_def)
        ds = tk.Spinbox(daf, textvariable=dv, from_=0, to=9999,
                        font=("Courier New", 12, "bold"),
                        bg=DARK, fg=YELLOW, insertbackground=YELLOW,
                        buttonbackground=ACCENT, relief="flat", width=8,
                        command=lambda p=px: self._upd(p))
        ds.pack(side="left", padx=10)
        ds.bind("<KeyRelease>", lambda e, p=px: self._upd(p))
        setattr(self, f"{px}_days", dv)
        setattr(self, f"{px}_daf", daf)

        maf = tk.Frame(df, bg=PANEL)
        maf.grid(row=6, column=0, columnspan=3, sticky="w", pady=4)
        tk.Label(maf, text="Dato (YYYY-MM-DD):", font=("Courier New", 10), fg=TEXT, bg=PANEL).pack(side="left")
        manv = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))
        mane = tk.Entry(maf, textvariable=manv, font=("Courier New", 12, "bold"),
                        bg=DARK, fg=YELLOW, insertbackground=YELLOW,
                        relief="flat", width=14)
        mane.pack(side="left", padx=10)
        mane.bind("<KeyRelease>", lambda e, p=px: self._upd(p))
        setattr(self, f"{px}_manv", manv)
        setattr(self, f"{px}_maf", maf)
        maf.grid_remove()

        pf = tk.Frame(df, bg=DARK, pady=6, padx=10)
        pf.grid(row=7, column=0, columnspan=3, sticky="ew", pady=6)
        tk.Label(pf, text="Forhåndsvisning:", font=("Courier New", 8), fg=SUBTEXT, bg=DARK).pack(anchor="w")
        pl = tk.Label(pf, text="", font=("Courier New", 15, "bold"), fg=GREEN, bg=DARK)
        pl.pack(anchor="w")
        setattr(self, f"{px}_prev", pl)
        self._upd(px)

    def _tog(self, px):
        mode = getattr(self, f"{px}_mode").get()
        if mode == "days":
            getattr(self, f"{px}_daf").grid()
            getattr(self, f"{px}_maf").grid_remove()
        else:
            getattr(self, f"{px}_daf").grid_remove()
            getattr(self, f"{px}_maf").grid()
        self._upd(px)

    def _upd(self, px):
        try:
            fmt  = getattr(self, f"{px}_fmt").get()
            mode = getattr(self, f"{px}_mode").get()
            if mode == "days":
                d = datetime.now() + timedelta(days=int(getattr(self, f"{px}_days").get() or 0))
            else:
                d = datetime.strptime(getattr(self, f"{px}_manv").get().strip(), "%Y-%m-%d")
            getattr(self, f"{px}_prev").config(text=d.strftime(fmt), fg=GREEN)
        except Exception:
            getattr(self, f"{px}_prev").config(text="Ugyldig dato!", fg=RED)

    def _date_str(self, px) -> str:
        fmt  = getattr(self, f"{px}_fmt").get()
        mode = getattr(self, f"{px}_mode").get()
        if mode == "days":
            return (datetime.now() + timedelta(
                days=int(getattr(self, f"{px}_days").get() or 0))).strftime(fmt)
        else:
            return datetime.strptime(
                getattr(self, f"{px}_manv").get().strip(), "%Y-%m-%d").strftime(fmt)

    #  Tab 2

    def _build_tab2(self):
        f = self.tab2

        top = tk.Frame(f, bg=BG, pady=10, padx=20)
        top.pack(fill="x")

        tk.Label(top, text="Layout-navn:", font=("Courier New", 10), fg=TEXT, bg=BG).grid(
            row=0, column=0, sticky="w")
        self.lname_var = tk.StringVar(value="Min layout")
        tk.Entry(top, textvariable=self.lname_var, font=("Courier New", 11),
                 bg=DARK, fg=YELLOW, insertbackground=YELLOW,
                 relief="flat", width=22).grid(row=0, column=1, padx=10)
        tk.Button(top, text="💾 Lagre",
                  font=("Courier New", 9, "bold"),
                  bg=BLUE, fg=TEXT, relief="flat", padx=10, pady=4,
                  cursor="hand2", command=self.save_layout).grid(row=0, column=2, padx=6)

        tk.Label(top, text="Last inn:", font=("Courier New", 10), fg=TEXT, bg=BG).grid(
            row=1, column=0, sticky="w", pady=6)
        self.load_var = tk.StringVar()
        self.load_cb  = ttk.Combobox(top, textvariable=self.load_var,
                                      values=list(self.layouts.keys()),
                                      width=20, font=("Courier New", 10), state="readonly")
        self.load_cb.grid(row=1, column=1, padx=10)
        tk.Button(top, text="Last inn →",
                  font=("Courier New", 9, "bold"),
                  bg=ACCENT, fg=TEXT, relief="flat", padx=10, pady=4,
                  cursor="hand2", command=self.load_layout).grid(row=1, column=2, padx=6)

        tk.Frame(f, bg=ACCENT, height=1).pack(fill="x", pady=4)
        self._hdr(f, "FELT I LAYOUTEN")

        lf = tk.Frame(f, bg=PANEL, pady=8, padx=10)
        lf.pack(fill="both", expand=True, padx=20, pady=4)

        self.fc = tk.Canvas(lf, bg=PANEL, highlightthickness=0, height=300)
        fsb = ttk.Scrollbar(lf, orient="vertical", command=self.fc.yview)
        self.fi = tk.Frame(self.fc, bg=PANEL)
        self.fi.bind("<Configure>", lambda e: self.fc.configure(scrollregion=self.fc.bbox("all")))
        self.fc.create_window((0, 0), window=self.fi, anchor="nw")
        self.fc.configure(yscrollcommand=fsb.set)
        self.fc.pack(side="left", fill="both", expand=True)
        fsb.pack(side="right", fill="y")

        br = tk.Frame(f, bg=BG, pady=8)
        br.pack(fill="x", padx=20)
        tk.Button(br, text="➕ Legg til felt",
                  font=("Courier New", 10, "bold"),
                  bg=BLUE, fg=TEXT, relief="flat", padx=14, pady=6,
                  cursor="hand2", command=self.add_field).pack(side="left", padx=4)
        tk.Button(br, text="🗑 Tøm alle",
                  font=("Courier New", 10),
                  bg=RED, fg=TEXT, relief="flat", padx=14, pady=6,
                  cursor="hand2", command=self.clear_fields).pack(side="left", padx=4)

        self._refresh_fields()

    def _refresh_fields(self):
        for w in self.fi.winfo_children():
            w.destroy()
        if not self.current_fields:
            tk.Label(self.fi, text="Ingen felt ennå — trykk 'Legg til felt'",
                     font=("Courier New", 10), fg=SUBTEXT, bg=PANEL).pack(pady=20)
            return
        for i, field in enumerate(self.current_fields):
            row = tk.Frame(self.fi, bg=ACCENT if i % 2 == 0 else PANEL, pady=6, padx=10)
            row.pack(fill="x", pady=1)
            tk.Label(row, text=f"Item {i+1}:", font=("Courier New", 9, "bold"),
                     fg=YELLOW, bg=row["bg"], width=8).pack(side="left")
            tk.Label(row, text=field["type"], font=("Courier New", 9),
                     fg=SUBTEXT, bg=row["bg"], width=22, anchor="w").pack(side="left")
            tk.Label(row, text=f"→ {resolve_field(field)}", font=("Courier New", 10, "bold"),
                     fg=GREEN, bg=row["bg"]).pack(side="left", padx=8)
            tk.Button(row, text="✏", font=("Courier New", 9), bg=BLUE, fg=TEXT,
                      relief="flat", padx=6, pady=2, cursor="hand2",
                      command=lambda idx=i: self.edit_field(idx)).pack(side="right", padx=2)
            tk.Button(row, text="🗑", font=("Courier New", 9), bg=RED, fg=TEXT,
                      relief="flat", padx=6, pady=2, cursor="hand2",
                      command=lambda idx=i: self.del_field(idx)).pack(side="right", padx=2)
            if i < len(self.current_fields) - 1:
                tk.Button(row, text="▼", font=("Courier New", 9), bg=ACCENT, fg=TEXT,
                          relief="flat", padx=6, pady=2, cursor="hand2",
                          command=lambda idx=i: self.move_field(idx, 1)).pack(side="right", padx=2)
            if i > 0:
                tk.Button(row, text="▲", font=("Courier New", 9), bg=ACCENT, fg=TEXT,
                          relief="flat", padx=6, pady=2, cursor="hand2",
                          command=lambda idx=i: self.move_field(idx, -1)).pack(side="right", padx=2)

    def add_field(self):
        dlg = FieldEditor(self.root)
        self.root.wait_window(dlg)
        if dlg.result:
            self.current_fields.append(dlg.result)
            self._refresh_fields()

    def edit_field(self, idx):
        dlg = FieldEditor(self.root, self.current_fields[idx])
        self.root.wait_window(dlg)
        if dlg.result:
            self.current_fields[idx] = dlg.result
            self._refresh_fields()

    def del_field(self, idx):
        self.current_fields.pop(idx)
        self._refresh_fields()

    def move_field(self, idx, d):
        ni = idx + d
        self.current_fields[idx], self.current_fields[ni] = self.current_fields[ni], self.current_fields[idx]
        self._refresh_fields()

    def clear_fields(self):
        if messagebox.askyesno("Tøm", "Fjerne alle felt?"):
            self.current_fields = []
            self._refresh_fields()

    def save_layout(self):
        name = self.lname_var.get().strip()
        if not name:
            messagebox.showwarning("Mangler navn", "Skriv inn layout-navn!")
            return
        self.layouts[name] = self.current_fields
        save_layouts(self.layouts)
        self.load_cb["values"] = list(self.layouts.keys())
        self._log(f"Layout '{name}' lagret")
        messagebox.showinfo("Lagret!", f"Layout '{name}' lagret.")

    def load_layout(self):
        name = self.load_var.get()
        if name in self.layouts:
            self.current_fields = list(self.layouts[name])
            self.lname_var.set(name)
            self._refresh_fields()
            self._log(f"Layout '{name}' lastet inn")

    #  Tilkobling 

    def toggle_connection(self):
        if self.connected:
            self.disconnect()
        else:
            self.connect()

    def connect(self):
        try:
            self.printer = HitachiUX2(mode="ethernet", host=PRINTER_IP,
                                       port=PRINTER_PORT, use_enq=False)
            self.printer.connect()
            self.connected = True
            self.status_lbl.config(text=f"  ● Tilkoblet ({PRINTER_IP})", fg=GREEN)
            self.conn_btn.config(text="KOBLE FRA", bg=RED)
            self.send_btn.config(state="normal")
            self._log(f"Tilkoblet {PRINTER_IP}:{PRINTER_PORT}")
        except Exception as e:
            messagebox.showerror("Tilkoblingsfeil", str(e))
            self._log(f"FEIL: {e}")

    def disconnect(self):
        if self.printer:
            self.printer.disconnect()
            self.printer = None
        self.connected = False
        self.status_lbl.config(text="  ● Ikke tilkoblet", fg=RED)
        self.conn_btn.config(text="KOBLE TIL", bg=BLUE)
        self.send_btn.config(state="disabled")
        self._log("Frakoblet")

    def recall_job(self):
        if not self.connected:
            messagebox.showwarning("Ikke tilkoblet", "Koble til først!")
            return
        try:
            self.printer.recall_print_data(int(self.job_var.get()))
            self._log(f"Job #{self.job_var.get()} lastet")
            messagebox.showinfo("OK", f"Job #{self.job_var.get()} lastet!")
        except Exception as e:
            self._log(f"FEIL: {e}")
            messagebox.showerror("Feil", str(e))

    #  Send 

    def send_to_printer(self):
        if not self.connected:
            messagebox.showwarning("Ikke tilkoblet", "Koble til først!")
            return
        try:
            tab = self.nb.index(self.nb.select())
            items = {}

            if tab == 0:
                # Tab 1: dato + ekstra felt
                item1 = self.d1_item.get().strip()
                if item1:
                    items[int(item1)] = self._date_str("d1")
                if self.d2_ena.get():
                    item2 = self.d2_item.get().strip()
                    if item2:
                        items[int(item2)] = self._date_str("d2")
                for iv, tv in self.extra_fields:
                    txt = tv.get().strip()
                    if txt and iv.get().strip():
                        items[int(iv.get())] = txt
            else:
                # Tab 2: layout-bygger
                if not self.current_fields:
                    messagebox.showwarning("Tomt", "Legg til felt først!")
                    return
                for i, field in enumerate(self.current_fields, start=1):
                    items[i] = resolve_field(field)

            if not items:
                messagebox.showwarning("Tomt", "Ingen felt å sende!")
                return

            self.printer.send_print_content(items)
            self._log(f"Sendt: {items}")
            messagebox.showinfo("✅ Sendt!",
                                "Skriveren ble oppdatert:\n\n" +
                                "\n".join(f"Item {k}: {v}" for k, v in sorted(items.items())))

        except ValueError as e:
            messagebox.showerror("Ugyldig dato", str(e))
            self._log(f"FEIL: {e}")
        except PrinterNAKError as e:
            messagebox.showerror("Skriverfeil (NAK)", str(e))
            self._log(f"NAK: {e}")
        except Exception as e:
            messagebox.showerror("Feil", str(e))
            self._log(f"FEIL: {e}")

    #  Hjelp

    def _on_tab(self, *_):
        tab = self.nb.index(self.nb.select())
        self.send_btn.config(
            text="⬆  SEND TIL SKRIVER" if tab == 0 else "⬆  SEND NY LAYOUT TIL SKRIVER"
        )

    def _hdr(self, parent, title):
        tk.Label(parent, text=f"  {title}",
                 font=("Courier New", 9, "bold"),
                 fg=SUBTEXT, bg=ACCENT, pady=4).pack(fill="x", padx=20, pady=(8, 2))

    def _log(self, msg):
        self.log_txt.configure(state="normal")
        self.log_txt.insert("end", f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")
        self.log_txt.see("end")
        self.log_txt.configure(state="disabled")


if __name__ == "__main__":
    root = tk.Tk()
    app  = PrinterApp(root)
    root.mainloop()
