KELIPATAN_UANG = 1000
MAKS_TAMBAH_SALDO = 1000000
PERSEN_MAKS_TARIK = 50
KODE_MIN, KODE_MAX = 1, 99
HARGA_MIN, HARGA_MAX = 500, 100000
STOK_MIN, STOK_MAX = 0, 50
PANJANG_NAMA_MAX = 30


def batas_tarik_saldo(saldo):
    batas = saldo * PERSEN_MAKS_TARIK // 100
    return batas - batas % KELIPATAN_UANG


class Database:
    def tarik_saldo(self, username, jumlah):
        with self.transaksi() as cursor:
            cursor.execute("SELECT saldo FROM machine WHERE id = 1 FOR UPDATE")
            batas = batas_tarik_saldo(cursor.fetchone()["saldo"])
            if jumlah > batas:
                raise ValueError(f"Penarikan maksimal {rupiah(batas)}.")
            cursor.execute(
                "UPDATE machine SET saldo = saldo - %s WHERE id = 1", (jumlah,))
            cursor.execute(
                "INSERT INTO penarikan (admin_username, jumlah) VALUES (%s, %s)",
                (username, jumlah))


class JendelaAdmin(tk.Toplevel):
    def __init__(self, aplikasi, db, admin, memakai_password_awal):
        super().__init__(aplikasi)
        self.aplikasi = aplikasi
        self.db = db
        self.admin = admin
        self.id_barang_dipilih = None

        self.title(f"Admin - Kelola Vending Machine  [{admin['username']}]")
        self.geometry("760x600")
        self.buat_bar_atas()

        self.kumpulan_tab = ttk.Notebook(self)
        self.kumpulan_tab.pack(fill="both", expand=True, padx=8, pady=8)
        self.buat_tab_barang(self.tambah_tab("Kelola Barang"))
        self.buat_tab_transaksi(self.tambah_tab("Riwayat Transaksi"))
        self.buat_tab_saldo(self.tambah_tab("Kas Mesin & Rekap"))
        tab_akun = self.tambah_tab("Akun Admin")
        self.buat_tab_akun(tab_akun, memakai_password_awal)
        self.perbarui_semua()

        if memakai_password_awal:
            self.kumpulan_tab.select(tab_akun)
            self.after(200, self.ingatkan_ganti_password)

    def buat_bar_atas(self):
        bar = ttk.Frame(self, padding=(10, 8, 10, 0))
        bar.pack(fill="x")
        ttk.Label(
            bar, text=f"👤 Login sebagai: {self.admin['username']}",
            font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Button(bar, text="Logout", command=self.destroy).pack(side="right")

    def tambah_tab(self, judul):
        tab = ttk.Frame(self.kumpulan_tab, padding=10)
        self.kumpulan_tab.add(tab, text=judul)
        return tab

    def buat_tabel(self, induk, daftar_kolom, tinggi=10):
        tabel = ttk.Treeview(
            induk, columns=[kolom[0] for kolom in daftar_kolom],
            show="headings", height=tinggi)
        for nama, judul, lebar, posisi in daftar_kolom:
            tabel.heading(nama, text=judul)
            tabel.column(nama, width=lebar, anchor=posisi)
        tabel.pack(fill="both", expand=True, pady=(10, 0))
        return tabel

    def buat_tab_barang(self, tab):
        self.buat_bagian_saldo(tab)
        self.buat_form_barang(tab)
        self.tabel_barang = self.buat_tabel(tab, [
            ("id", "ID", 50, "center"),
            ("kode", "Kode", 70, "center"),
            ("nama", "Nama", 260, "w"),
            ("harga", "Harga", 130, "center"),
            ("stok", "Stok", 80, "center"),
        ])
        self.tabel_barang.bind("<<TreeviewSelect>>", self.pilih_barang)

    def buat_bagian_saldo(self, tab):
        bagian = ttk.LabelFrame(tab, text="Manajemen Saldo", padding=8)
        bagian.pack(fill="x", pady=(0, 8))
        self.teks_saldo = ttk.Label(bagian, font=("Segoe UI", 12, "bold"))
        self.teks_saldo.pack(side="left")
        ttk.Button(
            bagian, text="Tarik Saldo", command=self.tarik_saldo).pack(side="right")
        ttk.Button(
            bagian, text="Tambah Saldo", command=self.tambah_saldo,
        ).pack(side="right", padx=(0, 6))

    def buat_form_barang(self, tab):
        form = ttk.LabelFrame(tab, text="Data Barang", padding=8)
        form.pack(fill="x")

        self.isian_barang = {}
        daftar_isian = [
            ("kode", "Kode Slot", 10),
            ("nama", "Nama Barang", 24),
            ("harga", "Harga (Rp)", 10),
            ("stok", "Stok", 10),
        ]
        for kolom, (nama, judul, lebar) in enumerate(daftar_isian):
            ttk.Label(form, text=judul).grid(row=0, column=kolom, sticky="w", padx=4)
            self.isian_barang[nama] = tk.StringVar()
            ttk.Entry(
                form, textvariable=self.isian_barang[nama], width=lebar,
            ).grid(row=1, column=kolom, padx=4, pady=2, sticky="w")

        baris_tombol = ttk.Frame(form)
        baris_tombol.grid(row=2, column=0, columnspan=4, sticky="w", pady=(8, 0))
        daftar_tombol = [
            ("➕ Tambah", self.tambah_barang),
            ("✏ Update", self.ubah_barang),
            ("🗑 Hapus", self.hapus_barang),
            ("Bersihkan Form", self.bersihkan_form),
        ]
        for teks, aksi in daftar_tombol:
            ttk.Button(baris_tombol, text=teks, command=aksi).pack(side="left", padx=3)

        aturan = (
            f"Aturan: kode {KODE_MIN}–{KODE_MAX} • "
            f"harga {rupiah(HARGA_MIN)}–{rupiah(HARGA_MAX)} • "
            f"stok {STOK_MIN}–{STOK_MAX} • nama maks {PANJANG_NAMA_MAX} karakter • "
            "kode & nama tidak boleh sama")
        ttk.Label(
            form, text=aturan, foreground="#616161", font=("Segoe UI", 8),
        ).grid(row=3, column=0, columnspan=4, sticky="w", pady=(6, 0))

    def buat_tab_transaksi(self, tab):
        ttk.Button(
            tab, text="Muat Ulang", command=self.perbarui_transaksi).pack(anchor="e")
        self.tabel_transaksi = self.buat_tabel(tab, [
            ("id", "#", 40, "center"),
            ("waktu", "Waktu", 150, "center"),
            ("kode", "Kode", 50, "center"),
            ("nama", "Barang", 160, "center"),
            ("harga", "Harga", 100, "center"),
            ("uang_masuk", "Uang Masuk", 100, "center"),
            ("sisa_uang", "Sisa Uang", 100, "center"),
        ])
        ttk.Label(
            tab, foreground="#616161", font=("Segoe UI", 8),
            text="Sisa Uang = uang pembeli yang tersisa setelah barang itu dibeli "
                 "(bisa dipakai beli lagi atau diambil lewat KEMBALIAN).",
        ).pack(anchor="w", pady=(4, 0))

    def buat_tab_saldo(self, tab):
        bagian = ttk.LabelFrame(tab, text="Rekap Pembukuan", padding=10)
        bagian.pack(fill="x")
        self.teks_rekap = ttk.Label(bagian, font=("Consolas", 10), justify="left")
        self.teks_rekap.pack(anchor="w")
        self.teks_status = ttk.Label(bagian, font=("Segoe UI", 10, "bold"))
        self.teks_status.pack(anchor="w", pady=(6, 0))

        self.tabel_saldo = self.buat_tabel(tab, [
            ("waktu", "Waktu", 170, "center"),
            ("jenis", "Jenis", 140, "center"),
            ("admin", "Admin", 140, "center"),
            ("jumlah", "Jumlah", 150, "center"),
        ], tinggi=8)

    def perbarui_semua(self):
        self.perbarui_barang()
        self.perbarui_transaksi()
        self.perbarui_saldo()

    def perbarui_barang(self):
        self.tabel_barang.delete(*self.tabel_barang.get_children())
        for barang in self.db.daftar_barang():
            self.tabel_barang.insert("", "end", iid=barang["id"], values=(
                barang["id"], barang["kode"], barang["nama"],
                rupiah(barang["harga"]), barang["stok"]))

    def perbarui_transaksi(self):
        self.tabel_transaksi.delete(*self.tabel_transaksi.get_children())
        for transaksi in self.db.riwayat_transaksi():
            self.tabel_transaksi.insert("", "end", values=(
                transaksi["id"], transaksi["waktu"], transaksi["kode"],
                transaksi["nama_barang"], rupiah(transaksi["harga"]),
                rupiah(transaksi["uang_masuk"]), rupiah(transaksi["sisa_uang"])))

    def perbarui_saldo(self):
        self.tabel_saldo.delete(*self.tabel_saldo.get_children())
        for catatan in self.db.riwayat_saldo():
            tanda = "+" if catatan["jumlah"] > 0 else "−"
            self.tabel_saldo.insert("", "end", values=(
                catatan["waktu"], catatan["jenis"], catatan["admin_username"],
                f"{tanda} {rupiah(abs(catatan['jumlah']))}"))

        rekap = self.db.rekap_saldo()
        self.teks_saldo.config(text=f"Saldo di mesin: {rupiah(rekap['saldo'])}")
        self.teks_rekap.config(text=(
            f"Total penjualan      : {rupiah(rekap['penjualan']):>14}\n"
            f"Total tambah saldo   : {rupiah(rekap['penambahan']):>14}  (+)\n"
            f"Total tarik saldo    : {rupiah(rekap['penarikan']):>14}  (-)\n"
            f"Saldo seharusnya     : {rupiah(rekap['seharusnya']):>14}\n"
            f"Saldo di mesin       : {rupiah(rekap['saldo']):>14}"))

        selisih = abs(rekap["seharusnya"] - rekap["saldo"])
        if selisih == 0:
            self.teks_status.config(
                text="✔ Cocok: saldo sesuai pembukuan.", foreground="#2e7d32")
        else:
            self.teks_status.config(
                text=f"⚠ Selisih {rupiah(selisih)}: ada uang masuk/keluar "
                     "yang tidak tercatat.", foreground="#c62828")

    def pilih_barang(self, _kejadian):
        pilihan = self.tabel_barang.selection()
        if not pilihan:
            return
        self.id_barang_dipilih = int(pilihan[0])
        for barang in self.db.daftar_barang():
            if barang["id"] == self.id_barang_dipilih:
                for nama, isian in self.isian_barang.items():
                    isian.set(barang[nama])

    def bersihkan_form(self):
        for isian in self.isian_barang.values():
            isian.set("")
        self.id_barang_dipilih = None
        self.tabel_barang.selection_remove(*self.tabel_barang.selection())

    def baca_form_barang(self, id_dikecualikan=0):
        try:
            kode = int(self.isian_barang["kode"].get())
            harga = int(self.isian_barang["harga"].get())
            stok = int(self.isian_barang["stok"].get())
        except ValueError:
            self.pesan_gagal(
                "Input salah", "Kode, Harga, dan Stok harus berupa angka bulat.")
            return None
        nama = " ".join(self.isian_barang["nama"].get().split())

        kesalahan = []
        if not nama:
            kesalahan.append("Nama barang wajib diisi.")
        if len(nama) > PANJANG_NAMA_MAX:
            kesalahan.append(f"Nama maksimal {PANJANG_NAMA_MAX} karakter.")
        if not KODE_MIN <= kode <= KODE_MAX:
            kesalahan.append(f"Kode harus {KODE_MIN} – {KODE_MAX}.")
        if not HARGA_MIN <= harga <= HARGA_MAX:
            kesalahan.append(f"Harga harus {rupiah(HARGA_MIN)} – {rupiah(HARGA_MAX)}.")
        if not STOK_MIN <= stok <= STOK_MAX:
            kesalahan.append(f"Stok harus {STOK_MIN} – {STOK_MAX}.")
        if kesalahan:
            self.pesan_gagal("Input salah", "\n".join(kesalahan))
            return None

        pesan_kembar = self.db.cari_barang_kembar(kode, nama, id_dikecualikan)
        if pesan_kembar:
            self.pesan_gagal("Data sudah ada", pesan_kembar)
            return None
        return kode, nama, harga, stok

    def tambah_barang(self):
        data = self.baca_form_barang()
        if data is None:
            return
        try:
            self.db.tambah_barang(*data)
        except Error as kesalahan:
            self.pesan_gagal_database(kesalahan)
            return
        self.bersihkan_form()
        self.perbarui_semua()
        self.aplikasi.tampilkan_barang()
        self.pesan_berhasil(f"Barang '{data[1]}' ditambahkan.")

    def ubah_barang(self):
        if not self.sudah_memilih_barang("diupdate"):
            return
        data = self.baca_form_barang(self.id_barang_dipilih)
        if data is None:
            return
        try:
            self.db.ubah_barang(self.id_barang_dipilih, *data)
        except Error as kesalahan:
            self.pesan_gagal_database(kesalahan)
            return
        self.perbarui_semua()
        self.aplikasi.tampilkan_barang()
        self.pesan_berhasil("Data barang diperbarui.")

    def hapus_barang(self):
        if not self.sudah_memilih_barang("dihapus"):
            return
        nama = self.isian_barang["nama"].get()
        if not messagebox.askyesno(
                "Konfirmasi", f"Hapus barang '{nama}'?", parent=self):
            return
        try:
            self.db.hapus_barang(self.id_barang_dipilih)
        except Error as kesalahan:
            self.pesan_gagal_database(kesalahan)
            return
        self.bersihkan_form()
        self.perbarui_semua()
        self.aplikasi.tampilkan_barang()

    def sudah_memilih_barang(self, tujuan):
        if self.id_barang_dipilih is None:
            messagebox.showwarning(
                "Pilih barang", f"Klik barang di tabel yang ingin {tujuan}.", parent=self)
            return False
        return True

    def minta_jumlah_uang(self, judul, penjelasan, maksimal):
        while True:
            jumlah = simpledialog.askinteger(
                judul,
                f"{penjelasan}\n(kelipatan {rupiah(KELIPATAN_UANG)}, "
                f"maks {rupiah(maksimal)}):", parent=self)
            if jumlah is None:
                return None
            if uang_bulat(jumlah) and jumlah <= maksimal:
                return jumlah
            self.pesan_gagal(
                "Jumlah tidak valid",
                f"Jumlah harus kelipatan {rupiah(KELIPATAN_UANG)} dan "
                f"maksimal {rupiah(maksimal)}.\nSilakan masukkan ulang.")

    def tambah_saldo(self):
        jumlah = self.minta_jumlah_uang(
            "Tambah Saldo", "Jumlah uang yang dimasukkan ke mesin untuk kembalian",
            MAKS_TAMBAH_SALDO)
        if jumlah is None:
            return
        try:
            self.db.tambah_saldo(self.admin["username"], jumlah)
        except Error as kesalahan:
            self.pesan_gagal_database(kesalahan)
            return
        self.perbarui_saldo()
        self.pesan_berhasil(f"{rupiah(jumlah)} ditambahkan ke saldo mesin.")

    def tarik_saldo(self):
        batas = batas_tarik_saldo(self.db.ambil_saldo())
        if batas < KELIPATAN_UANG:
            messagebox.showinfo(
                "Tarik Saldo", "Saldo mesin belum cukup untuk ditarik.", parent=self)
            return
        jumlah = self.minta_jumlah_uang(
            "Tarik Saldo",
            f"Jumlah uang yang diambil, paling banyak {PERSEN_MAKS_TARIK}% dari saldo",
            batas)
        if jumlah is None:
            return
        try:
            self.db.tarik_saldo(self.admin["username"], jumlah)
        except ValueError as kesalahan:
            self.pesan_gagal("Gagal", str(kesalahan))
            return
        except Error as kesalahan:
            self.pesan_gagal_database(kesalahan)
            return
        self.perbarui_saldo()
        self.pesan_berhasil(f"{rupiah(jumlah)} ditarik dari saldo mesin.")

    def pesan_berhasil(self, pesan):
        messagebox.showinfo("Berhasil", pesan, parent=self)

    def pesan_gagal(self, judul, pesan):
        messagebox.showerror(judul, pesan, parent=self)

    def pesan_gagal_database(self, kesalahan):
        if kesalahan.errno == errorcode.ER_DUP_ENTRY:
            self.pesan_gagal("Gagal", "Kode atau nama sudah dipakai barang lain.")
        elif kesalahan.errno == KODE_ERROR_BATAS_NILAI:
            self.pesan_gagal("Gagal", "Nilai di luar batas yang diizinkan.")
        else:
            self.pesan_gagal("Error database", str(kesalahan))
