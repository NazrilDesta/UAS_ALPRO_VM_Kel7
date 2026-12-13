KELIPATAN_UANG = 1000
MAKS_UANG_PEMBELI = 200000
UANG_CEPAT = [2000, 5000, 10000, 20000, 50000]


def uang_bulat(jumlah):
    return jumlah > 0 and jumlah % KELIPATAN_UANG == 0


class KembalianKurang(ValueError):
    def __init__(self, kembalian, tersedia):
        super().__init__("Uang kembalian di mesin tidak cukup")
        self.kembalian = kembalian
        self.tersedia = tersedia


class Database:
    def beli_barang(self, kode, uang_masuk):
        with self.transaksi() as cursor:
            cursor.execute(
                "SELECT id, kode, nama, harga, stok FROM products "
                "WHERE kode = %s FOR UPDATE",
                (kode,))
            barang = cursor.fetchone()

            if barang is None:
                raise ValueError(f"Kode {kode} tidak ada")
            if barang["stok"] <= 0:
                raise ValueError(f"{barang['nama']} HABIS")
            if uang_masuk < barang["harga"]:
                raise ValueError(f"Uang kurang {rupiah(barang['harga'] - uang_masuk)}")

            sisa_uang = uang_masuk - barang["harga"]
            cursor.execute("SELECT saldo FROM machine WHERE id = 1 FOR UPDATE")
            saldo = cursor.fetchone()["saldo"]
            if sisa_uang > saldo:
                raise KembalianKurang(sisa_uang, saldo)

            cursor.execute(
                "UPDATE products SET stok = stok - 1 WHERE id = %s",
                (barang["id"],))
            cursor.execute(
                "UPDATE machine SET saldo = saldo + %s WHERE id = 1",
                (barang["harga"],))
            cursor.execute(
                "INSERT INTO transactions "
                "(product_id, kode, nama_barang, harga, uang_masuk, sisa_uang) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (barang["id"], barang["kode"], barang["nama"], barang["harga"],
                 uang_masuk, sisa_uang))
        return barang


class AplikasiVending(tk.Tk):
    def pasang_keyboard(self):
        for angka in "0123456789":
            self.pasang_tombol(angka, lambda dipilih=angka: self.ketik_angka(dipilih))
        self.pasang_tombol("<BackSpace>", self.hapus_satu_angka)
        self.pasang_tombol("<Escape>", self.hapus_semua_angka)
        for tombol in ("<Return>", "m", "M"):
            self.pasang_tombol(tombol, self.masukkan_uang_diketik)

    def pasang_tombol(self, tombol, aksi):
        def jalankan(_kejadian):
            if self.layar_aktif == "mesin":
                aksi()
        self.bind(tombol, jalankan)

    def tampilkan_barang(self):
        for slot_lama in self.etalase.winfo_children():
            slot_lama.destroy()

        try:
            daftar = self.db.daftar_barang()
        except Error as kesalahan:
            self.tampilkan_pesan("ERROR DATABASE", str(kesalahan)[:40])
            return

        if not daftar:
            tk.Label(
                self.etalase, text="Mesin kosong.\nTambah barang lewat ADMIN.",
                bg=WARNA_KACA, font=("Segoe UI", 12), padx=40, pady=60).grid()
            return

        for urutan, barang in enumerate(daftar):
            slot = self.buat_slot(barang)
            slot.grid(row=urutan // 3, column=urutan % 3, padx=6, pady=6)

    def buat_slot(self, barang):
        habis = barang["stok"] <= 0
        slot = tk.Frame(
            self.etalase, bg=WARNA_SLOT, bd=3, relief="raised", width=150, height=140)
        slot.pack_propagate(False)

        teks_kode = tk.Label(
            slot, text=barang["kode"], bg=WARNA_MESIN_GELAP, fg="white",
            font=("Segoe UI", 12, "bold"), width=4)
        teks_nama = tk.Label(
            slot, text=barang["nama"], bg=WARNA_SLOT, wraplength=135,
            fg="#9e9e9e" if habis else "#212121", font=("Segoe UI", 11, "bold"))
        teks_harga = tk.Label(
            slot, text=rupiah(barang["harga"]), bg=WARNA_SLOT, fg="#1565c0",
            font=("Segoe UI", 11, "bold"))
        teks_stok = tk.Label(
            slot, text="HABIS" if habis else f"Stok: {barang['stok']}", bg=WARNA_SLOT,
            fg="#d32f2f" if habis else "#2e7d32", font=("Segoe UI", 9, "bold"))

        teks_kode.pack(anchor="nw")
        teks_nama.pack(pady=(6, 2))
        teks_harga.pack()
        teks_stok.pack(side="bottom", pady=4)

        def sorot(aktif):
            menyala = aktif and not habis
            warna = WARNA_SLOT_DISOROT if menyala else WARNA_SLOT
            for bagian in (slot, teks_nama, teks_harga, teks_stok):
                bagian.config(bg=warna)
            slot.config(relief="sunken" if menyala else "raised")

        for bagian in (slot, teks_kode, teks_nama, teks_harga, teks_stok):
            bagian.config(cursor="X_cursor" if habis else "hand2")
            bagian.bind("<Button-1>", lambda _kejadian: self.beli(barang["kode"]))
            bagian.bind("<Enter>", lambda _kejadian: sorot(True))
            bagian.bind("<Leave>", lambda _kejadian: sorot(False))
        return slot

    def tampilkan_pesan(self, judul, keterangan=""):
        self.teks_judul.config(text=judul)
        self.teks_keterangan.config(text=keterangan)

    def perbarui_uang(self):
        self.teks_uang.config(text=f"Uang: {rupiah(self.uang_pembeli)}")

    def perbarui_angka(self):
        self.teks_angka.config(text=self.angka_diketik or "_")

    def isi_tempat_ambil(self, teks, warna):
        self.tempat_ambil.config(text=teks, fg=warna)
        self.after(4000, self.kosongkan_tempat_ambil)

    def kosongkan_tempat_ambil(self):
        self.tempat_ambil.config(text="(kosong)", fg="white")

    def ketik_angka(self, angka):
        if len(self.angka_diketik) >= 7:
            return
        if self.angka_diketik == "0":
            self.angka_diketik = ""
        self.angka_diketik += angka
        self.perbarui_angka()

    def hapus_satu_angka(self):
        self.angka_diketik = self.angka_diketik[:-1]
        self.perbarui_angka()

    def hapus_semua_angka(self):
        self.angka_diketik = ""
        self.perbarui_angka()

    def masukkan_uang_diketik(self):
        if not self.angka_diketik:
            self.tampilkan_pesan("KETIK NOMINAL", "lalu tekan MASUKKAN UANG")
            return
        jumlah = int(self.angka_diketik)
        self.hapus_semua_angka()
        self.masukkan_uang(jumlah)

    def masukkan_uang(self, jumlah):
        if not uang_bulat(jumlah):
            self.tampilkan_pesan("UANG DITOLAK", f"Harus kelipatan {rupiah(KELIPATAN_UANG)}")
            self.isi_tempat_ambil(f"↩ {rupiah(jumlah)} dikembalikan", "#ff8a80")
            return
        if self.uang_pembeli + jumlah > MAKS_UANG_PEMBELI:
            self.tampilkan_pesan("UANG DITOLAK", f"Maks {rupiah(MAKS_UANG_PEMBELI)}")
            return
        self.uang_pembeli += jumlah
        self.perbarui_uang()
        self.tampilkan_pesan(f"+ {rupiah(jumlah)}", "Klik barang yang mau dibeli")

    def beli(self, kode):
        if self.menunggu_jawaban:
            return
        if self.uang_pembeli <= 0:
            self.tampilkan_pesan("MASUKKAN UANG", "terlebih dahulu")
            return

        try:
            barang = self.db.beli_barang(kode, self.uang_pembeli)
        except KembalianKurang as kesalahan:
            self.beri_tahu_kembalian_kurang(kesalahan)
            return
        except ValueError as kesalahan:
            self.tampilkan_pesan("GAGAL", str(kesalahan))
            return
        except Error as kesalahan:
            self.tampilkan_pesan("ERROR DATABASE", str(kesalahan)[:40])
            return

        self.uang_pembeli -= barang["harga"]
        self.perbarui_uang()
        self.isi_tempat_ambil(f"🥤 {barang['nama']}", "#ffeb3b")
        self.tampilkan_pesan("BARANG KELUAR", f"Sisa uang {rupiah(self.uang_pembeli)}")
        self.tampilkan_barang()
        if self.jendela_admin and self.jendela_admin.winfo_exists():
            self.jendela_admin.perbarui_semua()
        self.menunggu_jawaban = True
        self.after(400, self.tanya_beli_lagi)

    def beri_tahu_kembalian_kurang(self, kesalahan):
        self.tampilkan_pesan(
            "KEMBALIAN KURANG", f"Di mesin cuma {rupiah(kesalahan.tersedia)}")
        messagebox.showwarning(
            "Uang kembalian tidak cukup",
            f"Maaf, mesin harus mengeluarkan kembalian {rupiah(kesalahan.kembalian)},\n"
            f"tetapi uang di mesin hanya {rupiah(kesalahan.tersedia)}.\n\n"
            "Silakan ambil uang Anda (tombol KEMBALIAN) lalu bayar dengan\n"
            "uang pas / nominal lebih kecil, atau pilih barang lain.", parent=self)

    def tanya_beli_lagi(self):
        self.menunggu_jawaban = False
        if self.layar_aktif != "mesin":
            return
        beli_lagi = messagebox.askyesno(
            "Pembelian selesai",
            "Apakah Anda ingin melakukan pembelian lagi?\n\n"
            f"Sisa uang Anda: {rupiah(self.uang_pembeli)}", parent=self)

        if beli_lagi and self.uang_pembeli > 0:
            self.tampilkan_pesan("SILAKAN PILIH", "Klik barang / tambah uang")
        elif beli_lagi:
            self.tampilkan_pesan("MASUKKAN UANG", "lalu klik barang")
        else:
            self.akhiri_pembelian()

    def akhiri_pembelian(self):
        pesan = "Terima kasih sudah membeli!"
        if self.uang_pembeli > 0:
            kembalian = self.keluarkan_kembalian()
            pesan += f"\n\nJangan lupa ambil kembalian Anda: {rupiah(kembalian)}"
        self.tampilkan_pesan("TERIMA KASIH!", "Sampai jumpa lagi")
        messagebox.showinfo("Terima kasih", pesan, parent=self)
        self.buka_tampilan_awal()

    def keluarkan_kembalian(self):
        if self.uang_pembeli <= 0:
            self.tampilkan_pesan("TIDAK ADA UANG", "untuk dikembalikan")
            return 0
        kembalian = self.uang_pembeli
        self.uang_pembeli = 0
        self.perbarui_uang()
        self.isi_tempat_ambil(f"🪙 Kembalian {rupiah(kembalian)}", "#ffd54f")
        self.tampilkan_pesan("AMBIL KEMBALIAN", rupiah(kembalian))
        return kembalian
