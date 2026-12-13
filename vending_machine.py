import hashlib
import hmac
import secrets
import time
import tkinter as tk
from contextlib import contextmanager
from tkinter import messagebox, simpledialog, ttk

import mysql.connector
from mysql.connector import Error, errorcode


PENGATURAN_DB = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "",
    "database": "vending_db",
}

BARANG_AWAL = [
    (1, "Air Mineral", 4000, 10),
    (2, "Teh Botol", 5000, 10),
    (3, "Kopi Kaleng", 8000, 8),
    (4, "Minuman Soda", 7000, 8),
    (5, "Keripik Kentang", 10000, 6),
    (6, "Cokelat Batang", 12000, 6),
]

ADMIN_AWAL = ["admin_vinzzz", "admin_key", "admin_zan", "admin_zril"]
PASSWORD_AWAL = "admin123"
PANJANG_PASSWORD_MIN = 6
MAKS_SALAH_LOGIN = 3
LAMA_KUNCI_DETIK = 30

KELIPATAN_UANG = 1000
MAKS_UANG_PEMBELI = 200000
MAKS_TAMBAH_SALDO = 1000000
PERSEN_MAKS_TARIK = 50
UANG_CEPAT = [2000, 5000, 10000, 20000, 50000]

KODE_MIN, KODE_MAX = 1, 99
HARGA_MIN, HARGA_MAX = 500, 100000
STOK_MIN, STOK_MAX = 0, 50
PANJANG_NAMA_MAX = 30

KODE_ERROR_BATAS_NILAI = 3819

WARNA_MESIN = "#b71c1c"
WARNA_MESIN_GELAP = "#7f0000"
WARNA_KACA = "#d6eef8"
WARNA_SLOT = "#ffffff"
WARNA_SLOT_DISOROT = "#fff8e1"
WARNA_PANEL = "#263238"
WARNA_LAYAR = "#0b1d0b"
WARNA_TEKS_LAYAR = "#39ff14"

TABEL_DATABASE = [
    """
    CREATE TABLE IF NOT EXISTS products (
      id         INT AUTO_INCREMENT PRIMARY KEY,
      kode       INT NOT NULL UNIQUE,
      nama       VARCHAR(100) NOT NULL,
      harga      INT NOT NULL,
      stok       INT NOT NULL DEFAULT 0,
      updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
      CONSTRAINT uq_nama   UNIQUE (nama),
      CONSTRAINT chk_kode  CHECK (kode  BETWEEN 1   AND 99),
      CONSTRAINT chk_harga CHECK (harga BETWEEN 500 AND 100000),
      CONSTRAINT chk_stok  CHECK (stok  BETWEEN 0   AND 50)
    ) ENGINE=InnoDB
    """,
    """
    CREATE TABLE IF NOT EXISTS machine (
      id    TINYINT PRIMARY KEY,
      saldo BIGINT NOT NULL DEFAULT 0
    ) ENGINE=InnoDB
    """,
    """
    CREATE TABLE IF NOT EXISTS transactions (
      id          INT AUTO_INCREMENT PRIMARY KEY,
      product_id  INT NULL,
      kode        INT NOT NULL,
      nama_barang VARCHAR(100) NOT NULL,
      harga       INT NOT NULL,
      uang_masuk  INT NOT NULL,
      sisa_uang   INT NOT NULL,
      waktu       DATETIME DEFAULT CURRENT_TIMESTAMP,
      FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE SET NULL
    ) ENGINE=InnoDB
    """,
    """
    CREATE TABLE IF NOT EXISTS penarikan (
      id             INT AUTO_INCREMENT PRIMARY KEY,
      admin_username VARCHAR(30) NOT NULL,
      jumlah         BIGINT NOT NULL,
      waktu          DATETIME DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB
    """,
    """
    CREATE TABLE IF NOT EXISTS pengisian (
      id             INT AUTO_INCREMENT PRIMARY KEY,
      admin_username VARCHAR(30) NOT NULL,
      jumlah         BIGINT NOT NULL,
      waktu          DATETIME DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB
    """,
    """
    CREATE TABLE IF NOT EXISTS admins (
      id            INT AUTO_INCREMENT PRIMARY KEY,
      username      VARCHAR(30) NOT NULL UNIQUE,
      password_hash CHAR(64) NOT NULL,
      salt          CHAR(32) NOT NULL,
      last_login    DATETIME NULL,
      created_at    DATETIME DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB
    """,
]


def rupiah(angka):
    return "Rp " + f"{int(angka):,}".replace(",", ".")


def uang_bulat(jumlah):
    return jumlah > 0 and jumlah % KELIPATAN_UANG == 0


def batas_tarik_saldo(saldo):
    batas = saldo * PERSEN_MAKS_TARIK // 100
    return batas - batas % KELIPATAN_UANG


def acak_password(password, salt=None):
    if salt is None:
        salt = secrets.token_hex(16)
    hasil = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), 100000)
    return salt, hasil.hex()


class KembalianKurang(ValueError):
    def __init__(self, kembalian, tersedia):
        super().__init__("Uang kembalian di mesin tidak cukup")
        self.kembalian = kembalian
        self.tersedia = tersedia


class Database:
    def __init__(self, pengaturan):
        self.pengaturan = pengaturan
        self.buat_database()
        self.buat_tabel()
        self.isi_data_awal()

    def hubungkan(self):
        return mysql.connector.connect(**self.pengaturan)

    @contextmanager
    def transaksi(self):
        koneksi = self.hubungkan()
        try:
            koneksi.start_transaction()
            cursor = koneksi.cursor(dictionary=True)
            yield cursor
            koneksi.commit()
        except Exception:
            koneksi.rollback()
            raise
        finally:
            koneksi.close()

    def ambil_semua(self, perintah, data=()):
        koneksi = self.hubungkan()
        try:
            cursor = koneksi.cursor(dictionary=True)
            cursor.execute(perintah, data)
            return cursor.fetchall()
        finally:
            koneksi.close()

    def ambil_satu(self, perintah, data=()):
        baris = self.ambil_semua(perintah, data)
        return baris[0] if baris else None

    def buat_database(self):
        pengaturan = dict(self.pengaturan)
        nama_database = pengaturan.pop("database")
        koneksi = mysql.connector.connect(**pengaturan)
        cursor = koneksi.cursor()
        cursor.execute(
            f"CREATE DATABASE IF NOT EXISTS `{nama_database}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci")
        koneksi.close()

    def buat_tabel(self):
        with self.transaksi() as cursor:
            for perintah in TABEL_DATABASE:
                cursor.execute(perintah)

    def isi_data_awal(self):
        with self.transaksi() as cursor:
            cursor.execute("INSERT IGNORE INTO machine (id, saldo) VALUES (1, 0)")

            cursor.execute("SELECT COUNT(*) AS jumlah FROM admins")
            if cursor.fetchone()["jumlah"] == 0:
                for username in ADMIN_AWAL:
                    salt, password_hash = acak_password(PASSWORD_AWAL)
                    cursor.execute(
                        "INSERT INTO admins (username, password_hash, salt) "
                        "VALUES (%s, %s, %s)",
                        (username, password_hash, salt))

            cursor.execute("SELECT COUNT(*) AS jumlah FROM products")
            if cursor.fetchone()["jumlah"] == 0:
                cursor.executemany(
                    "INSERT INTO products (kode, nama, harga, stok) "
                    "VALUES (%s, %s, %s, %s)",
                    BARANG_AWAL)

    def daftar_barang(self):
        return self.ambil_semua(
            "SELECT id, kode, nama, harga, stok FROM products ORDER BY kode")

    def cari_barang_kembar(self, kode, nama, id_dikecualikan=0):
        kembar = self.ambil_semua(
            "SELECT kode, nama FROM products "
            "WHERE (kode = %s OR LOWER(TRIM(nama)) = LOWER(%s)) AND id <> %s",
            (kode, nama, id_dikecualikan))
        for barang in kembar:
            if barang["kode"] == kode:
                return f"Kode {kode} sudah dipakai oleh '{barang['nama']}'."
        if kembar:
            return f"Nama '{kembar[0]['nama']}' sudah ada (kode {kembar[0]['kode']})."
        return None

    def tambah_barang(self, kode, nama, harga, stok):
        with self.transaksi() as cursor:
            cursor.execute(
                "INSERT INTO products (kode, nama, harga, stok) VALUES (%s, %s, %s, %s)",
                (kode, nama, harga, stok))

    def ubah_barang(self, id_barang, kode, nama, harga, stok):
        with self.transaksi() as cursor:
            cursor.execute(
                "UPDATE products SET kode = %s, nama = %s, harga = %s, stok = %s "
                "WHERE id = %s",
                (kode, nama, harga, stok, id_barang))

    def hapus_barang(self, id_barang):
        with self.transaksi() as cursor:
            cursor.execute("DELETE FROM products WHERE id = %s", (id_barang,))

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

    def ambil_saldo(self):
        return self.ambil_satu("SELECT saldo FROM machine WHERE id = 1")["saldo"]

    def tambah_saldo(self, username, jumlah):
        with self.transaksi() as cursor:
            cursor.execute(
                "UPDATE machine SET saldo = saldo + %s WHERE id = 1", (jumlah,))
            cursor.execute(
                "INSERT INTO pengisian (admin_username, jumlah) VALUES (%s, %s)",
                (username, jumlah))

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

    def riwayat_transaksi(self):
        return self.ambil_semua(
            "SELECT id, waktu, kode, nama_barang, harga, uang_masuk, sisa_uang "
            "FROM transactions ORDER BY id DESC LIMIT 200")

    def riwayat_saldo(self):
        return self.ambil_semua(
            "SELECT waktu, 'Tarik saldo' AS jenis, admin_username, -jumlah AS jumlah "
            "FROM penarikan "
            "UNION ALL "
            "SELECT waktu, 'Tambah saldo', admin_username, jumlah "
            "FROM pengisian "
            "ORDER BY waktu DESC LIMIT 200")

    def rekap_saldo(self):
        rekap = self.ambil_satu(
            "SELECT "
            "(SELECT COALESCE(SUM(harga), 0) FROM transactions) AS penjualan, "
            "(SELECT COALESCE(SUM(jumlah), 0) FROM pengisian) AS penambahan, "
            "(SELECT COALESCE(SUM(jumlah), 0) FROM penarikan) AS penarikan, "
            "(SELECT saldo FROM machine WHERE id = 1) AS saldo")
        rekap["seharusnya"] = (
            rekap["penjualan"] + rekap["penambahan"] - rekap["penarikan"])
        return rekap

    def periksa_login(self, username, password):
        admin = self.ambil_satu(
            "SELECT id, username, password_hash, salt FROM admins WHERE username = %s",
            (username,))
        if admin is None:
            return None
        _, password_hash = acak_password(password, admin["salt"])
        if not hmac.compare_digest(password_hash, admin["password_hash"]):
            return None
        with self.transaksi() as cursor:
            cursor.execute(
                "UPDATE admins SET last_login = NOW() WHERE id = %s", (admin["id"],))
        return admin

    def ganti_password(self, username, password_lama, password_baru):
        admin = self.periksa_login(username, password_lama)
        if admin is None:
            raise ValueError("Password lama salah.")
        salt, password_hash = acak_password(password_baru)
        with self.transaksi() as cursor:
            cursor.execute(
                "UPDATE admins SET password_hash = %s, salt = %s WHERE id = %s",
                (password_hash, salt, admin["id"]))


class AplikasiVending(tk.Tk):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.layar_aktif = "menu"
        self.uang_pembeli = 0
        self.angka_diketik = ""
        self.menunggu_jawaban = False
        self.jendela_admin = None
        self.jumlah_salah_login = 0
        self.login_dikunci_sampai = 0

        self.configure(bg=WARNA_MESIN)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.keluar)

        self.buat_tampilan_awal()
        self.buat_tampilan_mesin()
        self.pasang_keyboard()
        self.buka_tampilan_awal()

    def buat_tampilan_awal(self):
        self.tampilan_awal = tk.Frame(self, bg=WARNA_MESIN)
        tk.Label(
            self.tampilan_awal, text="★ VENDING MACHINE ★",
            bg=WARNA_MESIN_GELAP, fg="white",
            font=("Segoe UI", 22, "bold"), pady=12, padx=60).pack(fill="x")

        isi = tk.Frame(self.tampilan_awal, bg=WARNA_MESIN, padx=60, pady=30)
        isi.pack()
        tk.Label(
            isi, text="Selamat datang! Masuk sebagai:",
            bg=WARNA_MESIN, fg="white",
            font=("Segoe UI", 13, "bold")).pack(pady=(0, 18))

        pilihan = [
            ("🛒  PEMBELI", "#1565c0", self.buka_tampilan_mesin),
            ("⚙  ADMIN", "#424242", self.buka_admin),
            ("⏻  KELUAR", "#6d4c41", self.keluar),
        ]
        for teks, warna, aksi in pilihan:
            tk.Button(
                isi, text=teks, bg=warna, fg="white", command=aksi,
                font=("Segoe UI", 14, "bold"), bd=3, relief="raised",
                width=22, pady=8, cursor="hand2").pack(pady=6)

    def buat_tampilan_mesin(self):
        self.tampilan_mesin = tk.Frame(self, bg=WARNA_MESIN)
        tk.Label(
            self.tampilan_mesin, text="★ VENDING MACHINE ★",
            bg=WARNA_MESIN_GELAP, fg="white",
            font=("Segoe UI", 20, "bold"), pady=8,
        ).grid(row=0, column=0, columnspan=2, sticky="ew")

        bagian_kiri = tk.Frame(self.tampilan_mesin, bg=WARNA_MESIN, padx=14, pady=14)
        bagian_kiri.grid(row=1, column=0, sticky="n")
        self.buat_etalase(bagian_kiri)
        self.buat_tempat_ambil(bagian_kiri)

        bagian_kanan = tk.Frame(
            self.tampilan_mesin, bg=WARNA_PANEL, padx=14, pady=14, bd=4, relief="ridge")
        bagian_kanan.grid(row=1, column=1, sticky="ns", padx=(0, 14), pady=14)
        self.buat_layar(bagian_kanan)
        self.buat_keypad(bagian_kanan)
        self.buat_tombol_uang(bagian_kanan)

    def buat_etalase(self, induk):
        self.etalase = tk.Frame(
            induk, bg=WARNA_KACA, bd=6, relief="sunken", padx=10, pady=10)
        self.etalase.pack()

    def buat_tempat_ambil(self, induk):
        kotak = tk.Frame(induk, bg="#212121", bd=4, relief="sunken", pady=6)
        kotak.pack(fill="x", pady=(14, 0))
        tk.Label(
            kotak, text="▼ AMBIL BARANG DI SINI ▼", bg="#212121", fg="#bdbdbd",
            font=("Segoe UI", 9, "bold")).pack()
        self.tempat_ambil = tk.Label(
            kotak, text="(kosong)", bg="#212121", fg="white",
            font=("Segoe UI", 12, "bold"), height=2)
        self.tempat_ambil.pack(fill="x")

    def buat_layar(self, induk):
        layar = tk.Frame(induk, bg=WARNA_LAYAR, bd=4, relief="sunken", padx=8, pady=6)
        layar.pack(fill="x")

        self.teks_judul = tk.Label(
            layar, bg=WARNA_LAYAR, fg=WARNA_TEKS_LAYAR, anchor="w", width=22,
            font=("Consolas", 13, "bold"))
        self.teks_keterangan = tk.Label(
            layar, bg=WARNA_LAYAR, fg=WARNA_TEKS_LAYAR, anchor="w",
            font=("Consolas", 10))
        self.teks_angka = tk.Label(
            layar, bg=WARNA_LAYAR, fg="#ffeb3b", anchor="e",
            font=("Consolas", 18, "bold"))
        self.teks_uang = tk.Label(
            layar, bg=WARNA_LAYAR, fg="#80deea", anchor="w",
            font=("Consolas", 11, "bold"))

        for teks in (self.teks_judul, self.teks_keterangan,
                     self.teks_angka, self.teks_uang):
            teks.pack(fill="x")

    def buat_keypad(self, induk):
        keypad = tk.Frame(induk, bg=WARNA_PANEL, pady=10)
        keypad.pack()

        daftar_tombol = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "C", "0", "⌫"]
        for urutan, teks in enumerate(daftar_tombol):
            if teks == "C":
                aksi, warna = self.hapus_semua_angka, "#ef6c00"
            elif teks == "⌫":
                aksi, warna = self.hapus_satu_angka, "#ef6c00"
            else:
                aksi, warna = lambda angka=teks: self.ketik_angka(angka), "#455a64"
            tk.Button(
                keypad, text=teks, command=aksi, width=4, height=1,
                font=("Segoe UI", 16, "bold"), bg=warna, fg="white",
                activebackground="#90a4ae", relief="raised", bd=3,
            ).grid(row=urutan // 3, column=urutan % 3, padx=4, pady=4)

    def buat_tombol_uang(self, induk):
        tombol_utama = [
            ("💵  MASUKKAN UANG", "#2e7d32", self.masukkan_uang_diketik),
            ("🪙  KEMBALIAN", "#f9a825", self.keluarkan_kembalian),
        ]
        for teks, warna, aksi in tombol_utama:
            tk.Button(
                induk, text=teks, bg=warna, fg="white", command=aksi,
                font=("Segoe UI", 11, "bold"), bd=3, relief="raised", height=1,
            ).pack(fill="x", pady=3)

        tk.Label(
            induk, text="Uang cepat:", bg=WARNA_PANEL, fg="#b0bec5",
            font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 0))
        baris_uang = tk.Frame(induk, bg=WARNA_PANEL)
        baris_uang.pack(fill="x")
        for kolom, nominal in enumerate(UANG_CEPAT):
            tk.Button(
                baris_uang, text=f"{nominal // 1000}rb", width=5,
                bg="#558b2f", fg="white", font=("Segoe UI", 9, "bold"),
                command=lambda jumlah=nominal: self.masukkan_uang(jumlah),
            ).grid(row=0, column=kolom, padx=1)

        tk.Button(
            induk, text="⏏  SELESAI / MENU AWAL", bg="#424242", fg="white",
            font=("Segoe UI", 9, "bold"), command=self.selesai_belanja,
        ).pack(fill="x", pady=(14, 0))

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

    def buka_tampilan_awal(self):
        self.layar_aktif = "menu"
        self.tampilan_mesin.grid_remove()
        self.tampilan_awal.grid(row=0, column=0)
        self.title("Vending Machine - Tampilan Awal")

    def buka_tampilan_mesin(self):
        self.layar_aktif = "mesin"
        self.tampilan_awal.grid_remove()
        self.tampilan_mesin.grid(row=0, column=0)
        self.title("Vending Machine")
        self.hapus_semua_angka()
        self.perbarui_uang()
        self.kosongkan_tempat_ambil()
        self.tampilkan_pesan("SELAMAT DATANG", "Masukkan uang dulu")
        self.tampilkan_barang()

    def buka_admin(self):
        if self.jendela_admin and self.jendela_admin.winfo_exists():
            self.jendela_admin.lift()
            return
        login = JendelaLogin(self, self.db)
        self.wait_window(login)
        if login.admin:
            self.jendela_admin = JendelaAdmin(
                self, self.db, login.admin, login.memakai_password_awal)

    def selesai_belanja(self):
        if self.uang_pembeli > 0:
            kembalian = self.keluarkan_kembalian()
            messagebox.showinfo(
                "Kembalian", f"Ambil kembalian Anda: {rupiah(kembalian)}", parent=self)
        self.buka_tampilan_awal()

    def keluar(self):
        if self.uang_pembeli > 0:
            setuju = messagebox.askyesno(
                "Masih ada uang",
                f"Masih ada uang pembeli {rupiah(self.uang_pembeli)}.\n"
                "Keluarkan sebagai kembalian lalu tutup mesin?", parent=self)
            if not setuju:
                return
            self.keluarkan_kembalian()
        self.destroy()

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


class JendelaLogin(tk.Toplevel):
    def __init__(self, aplikasi, db):
        super().__init__(aplikasi)
        self.aplikasi = aplikasi
        self.db = db
        self.admin = None
        self.memakai_password_awal = False

        self.title("Login Admin")
        self.resizable(False, False)
        self.transient(aplikasi)
        self.buat_form()
        self.bind("<Return>", lambda _kejadian: self.login())
        self.bind("<Escape>", lambda _kejadian: self.destroy())
        self.grab_set()

    def buat_form(self):
        form = ttk.Frame(self, padding=20)
        form.pack()
        ttk.Label(
            form, text="🔒 Login Admin", font=("Segoe UI", 14, "bold"),
        ).grid(row=0, column=0, columnspan=2, pady=(0, 12))

        ttk.Label(form, text="Username").grid(row=1, column=0, sticky="w", pady=4)
        self.isian_username = ttk.Entry(form, width=24)
        self.isian_username.grid(row=1, column=1, pady=4, padx=(8, 0))
        self.isian_username.focus_set()

        ttk.Label(form, text="Password").grid(row=2, column=0, sticky="w", pady=4)
        self.isian_password = ttk.Entry(form, width=24, show="•")
        self.isian_password.grid(row=2, column=1, pady=4, padx=(8, 0))

        self.teks_info = ttk.Label(form, foreground="#c62828")
        self.teks_info.grid(row=3, column=0, columnspan=2, pady=(6, 0))

        tombol = ttk.Frame(form)
        tombol.grid(row=4, column=0, columnspan=2, pady=(12, 0))
        ttk.Button(tombol, text="Masuk", command=self.login).pack(side="left", padx=4)
        ttk.Button(tombol, text="Batal", command=self.destroy).pack(side="left", padx=4)

    def login(self):
        sisa_kunci = int(self.aplikasi.login_dikunci_sampai - time.time())
        if sisa_kunci > 0:
            self.teks_info.config(
                text=f"Terlalu banyak percobaan. Tunggu {sisa_kunci} detik.")
            return

        username = self.isian_username.get().strip()
        password = self.isian_password.get()
        if not username or not password:
            self.teks_info.config(text="Username dan password wajib diisi.")
            return

        try:
            admin = self.db.periksa_login(username, password)
        except Error as kesalahan:
            self.teks_info.config(text=f"Error database: {kesalahan.msg}")
            return

        if admin is None:
            self.catat_login_gagal()
            return

        self.aplikasi.jumlah_salah_login = 0
        self.admin = admin
        self.memakai_password_awal = password == PASSWORD_AWAL
        self.destroy()

    def catat_login_gagal(self):
        self.isian_password.delete(0, "end")
        self.aplikasi.jumlah_salah_login += 1
        sisa_percobaan = MAKS_SALAH_LOGIN - self.aplikasi.jumlah_salah_login
        if sisa_percobaan > 0:
            self.teks_info.config(
                text=f"Username / password salah. Sisa percobaan: {sisa_percobaan}")
        else:
            self.aplikasi.jumlah_salah_login = 0
            self.aplikasi.login_dikunci_sampai = time.time() + LAMA_KUNCI_DETIK
            self.teks_info.config(
                text=f"Salah {MAKS_SALAH_LOGIN}x. Login dikunci {LAMA_KUNCI_DETIK} detik.")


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

    def buat_tab_akun(self, tab, memakai_password_awal):
        if memakai_password_awal:
            ttk.Label(
                tab, foreground="#c62828",
                text="⚠ Password masih password awal. Segera ganti!",
            ).pack(anchor="w", pady=(0, 8))

        form = ttk.LabelFrame(tab, text="Ganti Password", padding=10)
        form.pack(anchor="w")
        self.isian_password = {}
        daftar_isian = [
            ("lama", "Password lama"),
            ("baru", "Password baru"),
            ("ulang", "Ulangi password baru"),
        ]
        for baris, (nama, judul) in enumerate(daftar_isian):
            ttk.Label(form, text=judul).grid(row=baris, column=0, sticky="w", pady=4)
            self.isian_password[nama] = tk.StringVar()
            ttk.Entry(
                form, textvariable=self.isian_password[nama], show="•", width=26,
            ).grid(row=baris, column=1, padx=(8, 0), pady=4)

        ttk.Label(
            form, text=f"Minimal {PANJANG_PASSWORD_MIN} karakter.",
            foreground="#616161", font=("Segoe UI", 8),
        ).grid(row=3, column=1, sticky="w", padx=(8, 0))
        ttk.Button(
            form, text="Simpan Password", command=self.ganti_password,
        ).grid(row=4, column=1, sticky="e", pady=(8, 0))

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

    def ingatkan_ganti_password(self):
        messagebox.showwarning(
            "Ganti password",
            "Kamu masih memakai password awal.\n"
            "Segera ganti password di tab 'Akun Admin'.", parent=self)

    def ganti_password(self):
        lama = self.isian_password["lama"].get()
        baru = self.isian_password["baru"].get()
        ulang = self.isian_password["ulang"].get()

        if len(baru) < PANJANG_PASSWORD_MIN:
            self.pesan_gagal(
                "Gagal", f"Password baru minimal {PANJANG_PASSWORD_MIN} karakter.")
            return
        if baru != ulang:
            self.pesan_gagal("Gagal", "Ulangi password baru tidak sama.")
            return
        if baru == lama:
            self.pesan_gagal("Gagal", "Password baru harus berbeda dari password lama.")
            return
        if baru == PASSWORD_AWAL:
            self.pesan_gagal("Gagal", "Jangan pakai password awal.")
            return

        try:
            self.db.ganti_password(self.admin["username"], lama, baru)
        except ValueError as kesalahan:
            self.pesan_gagal("Gagal", str(kesalahan))
            return
        except Error as kesalahan:
            self.pesan_gagal_database(kesalahan)
            return
        for isian in self.isian_password.values():
            isian.set("")
        self.pesan_berhasil("Password berhasil diganti.")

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


def main():
    try:
        db = Database(PENGATURAN_DB)
    except Error as kesalahan:
        jendela = tk.Tk()
        jendela.withdraw()
        messagebox.showerror(
            "Tidak bisa konek ke MySQL",
            "Pastikan MySQL di Laragon sudah di-Start (port 3306) dan "
            f"user/password di PENGATURAN_DB benar.\n\n{kesalahan}")
        jendela.destroy()
        return
    AplikasiVending(db).mainloop()


if __name__ == "__main__":
    main()
