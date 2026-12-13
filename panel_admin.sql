-- Tarik Saldo

def withdraw_saldo(self, admin_username: str) -> int:
        """
        Admin mengambil seluruh uang di mesin dan penarikannya dicatat.
        Mengembalikan jumlah yang diambil (0 jika saldo kosong).
        """
        conn = self.connect()
        try:
            conn.start_transaction()
            cur = conn.cursor()
            cur.execute("SELECT saldo FROM machine WHERE id=1 FOR UPDATE")
            saldo = int(cur.fetchone()[0])
            if saldo > 0:
                cur.execute("UPDATE machine SET saldo=0 WHERE id=1")
                cur.execute(
                    "INSERT INTO penarikan (admin_username, jumlah) VALUES (%s,%s)",
                    (admin_username, saldo),
                )
            conn.commit()
            return saldo
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

# ==================================================================
# Panel Admin: CRUD barang, saldo mesin, riwayat transaksi, akun
# ==================================================================
class AdminWindow(tk.Toplevel):
    def __init__(self, master, db: Database, on_change, admin: dict,
                 pakai_password_awal: bool = False):
        super().__init__(master)
        self.db = db
        self.on_change = on_change
        self.admin = admin
        self.selected_id = None
        self._mode = "add"  # "add" atau "update", dipakai saat cek duplikat

        self.title(f"Admin - Kelola Vending Machine  [{admin['username']}]")
        self.geometry("760x560")

        # Bar atas: siapa yang login + tombol logout
        bar = ttk.Frame(self, padding=(10, 8, 10, 0))
        bar.pack(fill="x")
        ttk.Label(bar, text=f"👤 Login sebagai: {admin['username']}",
                  font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Button(bar, text="Logout", command=self.logout).pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self.logout)  # tombol X = logout

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)
        tab_barang = ttk.Frame(nb, padding=10)
        tab_riwayat = ttk.Frame(nb, padding=10)
        tab_penarikan = ttk.Frame(nb, padding=10)
        tab_akun = ttk.Frame(nb, padding=10)
        nb.add(tab_barang, text="Kelola Barang")
        nb.add(tab_riwayat, text="Riwayat Transaksi")
        nb.add(tab_penarikan, text="Kas Mesin & Rekap")
        nb.add(tab_akun, text="Akun Admin")

        self._build_tab_barang(tab_barang)
        self._build_tab_riwayat(tab_riwayat)
        self._build_tab_penarikan(tab_penarikan)
        self._build_tab_akun(tab_akun, pakai_password_awal)
        self.refresh_all()

        if pakai_password_awal:
            nb.select(tab_akun)
            self.after(200, lambda: messagebox.showwarning(
                "Ganti password",
                "Kamu masih memakai password awal.\n"
                "Segera ganti password di tab 'Akun Admin'.", parent=self))

    def logout(self):
        self.destroy()

 # ---------- Tab barang ----------
    def _build_tab_barang(self, parent):
        # Saldo mesin
        saldo_frame = ttk.Frame(parent)
        saldo_frame.pack(fill="x", pady=(0, 8))
        self.saldo_lbl = ttk.Label(saldo_frame, font=("Segoe UI", 12, "bold"))
        self.saldo_lbl.pack(side="left")
        ttk.Button(saldo_frame, text="Tarik Saldo",
                   command=self.withdraw).pack(side="right")
        ttk.Button(saldo_frame, text="Isi Uang Kembalian",
                   command=self.isi_kembalian).pack(side="right", padx=(0, 6))

        # Form
        form = ttk.LabelFrame(parent, text="Data Barang", padding=8)
        form.pack(fill="x")
        self.vars = {}
        fields = [("kode", "Kode Slot"), ("nama", "Nama Barang"),
                  ("harga", "Harga (Rp)"), ("stok", "Stok")]
        for i, (key, label) in enumerate(fields):
            ttk.Label(form, text=label).grid(row=0, column=i, sticky="w", padx=4)
            var = tk.StringVar()
            width = 24 if key == "nama" else 10
            ttk.Entry(form, textvariable=var, width=width).grid(
                row=1, column=i, padx=4, pady=2, sticky="w")
            self.vars[key] = var

        btns = ttk.Frame(form)
        btns.grid(row=2, column=0, columnspan=4, sticky="w", pady=(8, 0))
        ttk.Button(btns, text="➕ Tambah", command=self.add).pack(side="left", padx=3)
        ttk.Button(btns, text="✏ Update", command=self.update).pack(side="left", padx=3)
        ttk.Button(btns, text="🗑 Hapus", command=self.delete).pack(side="left", padx=3)
        ttk.Button(btns, text="Bersihkan Form",
                   command=self.clear_form).pack(side="left", padx=3)

        aturan = (f"Aturan: kode {KODE_MIN}–{KODE_MAX} • harga {rupiah(HARGA_MIN)}–"
                  f"{rupiah(HARGA_MAX)} • stok {STOK_MIN}–{STOK_MAX} • nama maks "
                  f"{NAMA_MAX} karakter • kode & nama tidak boleh sama")
        ttk.Label(form, text=aturan, foreground="#616161",
                  font=("Segoe UI", 8)).grid(row=3, column=0, columnspan=4,
                                             sticky="w", pady=(6, 0))

        # Tabel barang
        cols = ("id", "kode", "nama", "harga", "stok")
        self.tree = ttk.Treeview(parent, columns=cols, show="headings", height=10)
        heads = {"id": ("ID", 50), "kode": ("Kode", 70), "nama": ("Nama", 260),
                 "harga": ("Harga", 130), "stok": ("Stok", 80)}
        for c in cols:
            self.tree.heading(c, text=heads[c][0])
            self.tree.column(c, width=heads[c][1],
                             anchor="w" if c == "nama" else "center")
        self.tree.pack(fill="both", expand=True, pady=(10, 0))
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

    # ---------- Tab riwayat ----------
    def _build_tab_riwayat(self, parent):
        top = ttk.Frame(parent)
        top.pack(fill="x")
        ttk.Button(top, text="Muat Ulang",
                   command=self.refresh_transactions).pack(side="right")

        cols = ("id", "waktu", "kode", "nama", "harga", "masuk", "kembali")
        self.tx_tree = ttk.Treeview(parent, columns=cols, show="headings")
        heads = {"id": ("#", 40), "waktu": ("Waktu", 150), "kode": ("Kode", 50),
                 "nama": ("Barang", 160), "harga": ("Harga", 100),
                 "masuk": ("Uang Masuk", 100), "kembali": ("Sisa Uang", 100)}
        for c in cols:
            self.tx_tree.heading(c, text=heads[c][0])
            self.tx_tree.column(c, width=heads[c][1], anchor="center")
        self.tx_tree.pack(fill="both", expand=True, pady=(8, 0))
        ttk.Label(parent, foreground="#616161", font=("Segoe UI", 8),
                  text="Sisa Uang = uang pembeli yang tersisa setelah barang itu "
                       "dibeli (bisa dipakai beli lagi atau diambil lewat KEMBALIAN)."
                  ).pack(anchor="w", pady=(4, 0))

    # ---------- Tab penarikan & rekap ----------
    def _build_tab_penarikan(self, parent):
        rekap = ttk.LabelFrame(parent, text="Rekap Pembukuan", padding=10)
        rekap.pack(fill="x")
        self.rekap_lbl = ttk.Label(rekap, font=("Consolas", 10), justify="left")
        self.rekap_lbl.pack(anchor="w")
        self.rekap_status = ttk.Label(rekap, font=("Segoe UI", 10, "bold"))
        self.rekap_status.pack(anchor="w", pady=(6, 0))

        cols = ("waktu", "jenis", "admin", "jumlah")
        self.wd_tree = ttk.Treeview(parent, columns=cols, show="headings", height=8)
        heads = {"waktu": ("Waktu", 170), "jenis": ("Jenis", 140),
                 "admin": ("Admin", 140), "jumlah": ("Jumlah", 150)}
        for c in cols:
            self.wd_tree.heading(c, text=heads[c][0])
            self.wd_tree.column(c, width=heads[c][1], anchor="center")
        self.wd_tree.pack(fill="both", expand=True, pady=(10, 0))

    def refresh_penarikan(self):
        self.wd_tree.delete(*self.wd_tree.get_children())
        for w in self.db.get_kas():
            jml = int(w["jumlah"])
            teks = ("+ " if jml > 0 else "− ") + rupiah(abs(jml))
            self.wd_tree.insert("", "end", values=(
                w["waktu"], w["jenis"], w["admin_username"], teks))
        r = self.db.get_rekap()
        self.rekap_lbl.config(text=(
            f"Total penjualan      : {rupiah(r['penjualan']):>14}\n"
            f"Total isi kembalian  : {rupiah(r['pengisian']):>14}  (+)\n"
            f"Total penarikan      : {rupiah(r['penarikan']):>14}  (-)\n"
            f"Saldo seharusnya     : {rupiah(r['seharusnya']):>14}\n"
            f"Saldo di mesin       : {rupiah(r['saldo']):>14}"))
        selisih = r["seharusnya"] - r["saldo"]
        if selisih == 0:
            self.rekap_status.config(text="✔ Cocok: saldo sesuai pembukuan.",
                                     foreground="#2e7d32")
        else:
            self.rekap_status.config(
                text=f"⚠ Selisih {rupiah(abs(selisih))}: ada uang masuk/keluar "
                     "yang tidak tercatat.", foreground="#c62828")

    # ---------- Refresh ----------
    def refresh_all(self):
        self.refresh_products()
        self.refresh_transactions()
        self.refresh_saldo()
        self.refresh_penarikan()

    def refresh_products(self):
        self.tree.delete(*self.tree.get_children())
        for p in self.db.get_products():
            self.tree.insert("", "end", iid=str(p["id"]), values=(
                p["id"], p["kode"], p["nama"], rupiah(p["harga"]), p["stok"]))

    def refresh_transactions(self):
        self.tx_tree.delete(*self.tx_tree.get_children())
        for t in self.db.get_transactions():
            self.tx_tree.insert("", "end", values=(
                t["id"], t["waktu"], t["kode"], t["nama_barang"],
                rupiah(t["harga"]), rupiah(t["uang_masuk"]), rupiah(t["sisa_uang"])))

    def refresh_saldo(self):
        self.saldo_lbl.config(text=f"Saldo di mesin: {rupiah(self.db.get_saldo())}")

    # ---------- Form helpers ----------
    def on_select(self, _event=None):
        sel = self.tree.selection()
        if not sel:
            return
        self.selected_id = int(sel[0])
        p = next((x for x in self.db.get_products() if x["id"] == self.selected_id), None)
        if p:
            self.vars["kode"].set(p["kode"])
            self.vars["nama"].set(p["nama"])
            self.vars["harga"].set(p["harga"])
            self.vars["stok"].set(p["stok"])

    def clear_form(self):
        for v in self.vars.values():
            v.set("")
        self.selected_id = None
        self.tree.selection_remove(*self.tree.selection())

    def read_form(self):
        """Validasi isi form. Mengembalikan tuple (kode, nama, harga, stok) atau None."""
        try:
            kode = int(self.vars["kode"].get())
            harga = int(self.vars["harga"].get())
            stok = int(self.vars["stok"].get())
        except ValueError:
            messagebox.showerror("Input salah",
                                 "Kode, Harga, dan Stok harus berupa angka bulat.",
                                 parent=self)
            return None
        nama = " ".join(self.vars["nama"].get().split())  # rapikan spasi ganda

        kesalahan = []
        if not nama:
            kesalahan.append("Nama barang wajib diisi.")
        elif len(nama) > NAMA_MAX:
            kesalahan.append(f"Nama maksimal {NAMA_MAX} karakter.")
        if not KODE_MIN <= kode <= KODE_MAX:
            kesalahan.append(f"Kode harus {KODE_MIN} – {KODE_MAX}.")
        if not HARGA_MIN <= harga <= HARGA_MAX:
            kesalahan.append(f"Harga harus {rupiah(HARGA_MIN)} – {rupiah(HARGA_MAX)}.")
        if not STOK_MIN <= stok <= STOK_MAX:
            kesalahan.append(f"Stok harus {STOK_MIN} – {STOK_MAX}.")
        if kesalahan:
            messagebox.showerror("Input salah", "\n".join(kesalahan), parent=self)
            return None

        # Cek duplikat kode / nama (nama tidak membedakan huruf besar-kecil)
        duplikat = self.db.find_duplicate(kode, nama, exclude_id=self.selected_id
                                          if self._mode == "update" else None)
        if duplikat:
            messagebox.showerror("Data sudah ada", duplikat, parent=self)
            return None
        return kode, nama, harga, stok

    def _after_change(self):
        self.refresh_all()
        self.on_change()

    def _db_error(self, e: Error):
        errno = getattr(e, "errno", None)
        if errno == errorcode.ER_DUP_ENTRY:
            if "uq_nama" in str(e):
                pesan = "Nama barang sudah dipakai barang lain."
            else:
                pesan = "Kode slot sudah dipakai barang lain."
            messagebox.showerror("Gagal", pesan, parent=self)
        elif errno == 3819:  # ER_CHECK_CONSTRAINT_VIOLATED
            messagebox.showerror("Gagal", "Nilai di luar batas yang diizinkan.",
                                 parent=self)
        else:
            messagebox.showerror("Error database", str(e), parent=self)

    # ---------- CRUD ----------
    def add(self):
        self._mode = "add"
        data = self.read_form()
        if not data:
            return
        try:
            self.db.add_product(*data)
        except Error as e:
            self._db_error(e)
            return
        self.clear_form()
        self._after_change()
        messagebox.showinfo("Berhasil", f"Barang '{data[1]}' ditambahkan.", parent=self)

    def update(self):
        if self.selected_id is None:
            messagebox.showwarning("Pilih barang",
                                   "Klik barang di tabel yang ingin diupdate.",
                                   parent=self)
            return
        self._mode = "update"
        data = self.read_form()
        if not data:
            return
        try:
            self.db.update_product(self.selected_id, *data)
        except Error as e:
            self._db_error(e)
            return
        self._after_change()
        messagebox.showinfo("Berhasil", "Data barang diperbarui.", parent=self)

    def delete(self):
        if self.selected_id is None:
            messagebox.showwarning("Pilih barang",
                                   "Klik barang di tabel yang ingin dihapus.",
                                   parent=self)
            return
        nama = self.vars["nama"].get()
        if not messagebox.askyesno("Konfirmasi", f"Hapus barang '{nama}'?",
                                   parent=self):
            return
        try:
            self.db.delete_product(self.selected_id)
        except Error as e:
            self._db_error(e)
            return
        self.clear_form()
        self._after_change()

    def withdraw(self):
        saldo = self.db.get_saldo()
        if saldo <= 0:
            messagebox.showinfo("Saldo", "Saldo mesin kosong.", parent=self)
            return
        if not messagebox.askyesno("Tarik Saldo",
                                   f"Ambil seluruh uang {rupiah(saldo)} dari mesin?",
                                   parent=self):
            return
        diambil = self.db.withdraw_saldo(self.admin["username"])
        self.refresh_saldo()
        self.refresh_penarikan()
        messagebox.showinfo("Berhasil", f"{rupiah(diambil)} telah diambil dan dicatat "
                            "di tab 'Kas Mesin & Rekap'.\n\nIngat: mesin butuh uang "
                            "untuk kembalian. Isi lagi lewat 'Isi Uang Kembalian'.",
                            parent=self)

    def isi_kembalian(self):
        jumlah = simpledialog.askinteger(
            "Isi Uang Kembalian",
            "Jumlah uang yang dimasukkan ke mesin untuk kembalian\n"
            f"(kelipatan {rupiah(KELIPATAN_UANG)}, maks {rupiah(MAX_ISI_KEMBALIAN)}):",
            parent=self, minvalue=1)
        if jumlah is None:
            return  # dibatalkan
        if jumlah % KELIPATAN_UANG != 0 or jumlah > MAX_ISI_KEMBALIAN:
            messagebox.showerror(
                "Gagal", f"Jumlah harus kelipatan {rupiah(KELIPATAN_UANG)} dan "
                f"maksimal {rupiah(MAX_ISI_KEMBALIAN)}.", parent=self)
            return
        saldo = self.db.isi_saldo(self.admin["username"], jumlah)
        self.refresh_saldo()
        self.refresh_penarikan()
        messagebox.showinfo("Berhasil", f"{rupiah(jumlah)} ditambahkan.\n"
                            f"Uang di mesin sekarang {rupiah(saldo)}.", parent=self)
