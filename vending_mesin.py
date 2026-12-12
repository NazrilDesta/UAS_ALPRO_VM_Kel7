"""
Vending Machine - Python (Tkinter) + MySQL (phpMyAdmin / XAMPP, localhost:3306)

Cara pakai singkat:
  1. Ketik nominal uang dengan keypad 0-9, tekan  [MASUKKAN UANG]
     (atau klik tombol pecahan uang cepat).
  2. Klik barang di etalase untuk membelinya. Setelah barang keluar, mesin
     bertanya "Apakah Anda ingin melakukan pembelian lagi?":
     - Ya    -> lanjut belanja (pakai sisa uang / tambah uang lagi)
     - Tidak -> sisa uang dikeluarkan sebagai kembalian, tampil
                "Terima kasih sudah membeli!", lalu program ditutup.
  3. Tekan [KEMBALIAN] untuk mengambil sisa uang.
  4. Tombol [ADMIN] meminta login dulu (akun: admin_vinzzz, admin_key,
     admin_zan, admin_zril; password awal admin123, wajib
     diganti), lalu membuka panel CRUD barang, saldo mesin, riwayat transaksi,
     dan ganti password.

Keyboard juga bisa dipakai: angka 0-9, Backspace, Esc (hapus),
Enter atau huruf M (= MASUKKAN UANG).
"""

import hashlib
import hmac
import secrets
import time
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

import mysql.connector
from mysql.connector import Error, errorcode

# ------------------------------------------------------------------
# Konfigurasi database (default XAMPP: user root tanpa password)
# ------------------------------------------------------------------
DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "",
    "database": "vending_db",
}

SEED_PRODUCTS = [
    (1, "Air Mineral", 4000, 10),
    (2, "Teh Botol", 5000, 10),
    (3, "Kopi Kaleng", 8000, 8),
    (4, "Minuman Soda", 7000, 8),
    (5, "Keripik Kentang", 10000, 6),
    (6, "Cokelat Batang", 12000, 6),
]

# Uang yang dimasukkan harus bilangan bulat ribuan: 1000, 2000, 3000, ... (bukan 3500)
KELIPATAN_UANG = 1000
MAX_ISI_KEMBALIAN = 1_000_000  # batas sekali isi uang kembalian oleh admin
MAX_UANG_DI_MESIN = 200_000  # batas total uang pembeli yang ditahan sekaligus

# Batasan data barang (dipakai di validasi form admin & constraint database)
KODE_MIN, KODE_MAX = 1, 99
HARGA_MIN, HARGA_MAX = 500, 100_000
STOK_MIN, STOK_MAX = 0, 50
NAMA_MAX = 30

# Login admin
ADMIN_AWAL = ("admin_vinzzz", "admin_key", "admin_zan", "admin_zril")
DEFAULT_ADMIN_PASS = "admin123"   # password awal semua akun, WAJIB diganti saat login pertama
PASSWORD_MIN = 6
MAX_GAGAL_LOGIN = 3               # salah 3x berturut-turut -> dikunci
LAMA_KUNCI_DETIK = 30

PECAHAN_CEPAT = [2000, 5000, 10000, 20000, 50000]

# Warna tema
BODY = "#b71c1c"
BODY_DARK = "#7f0000"
GLASS = "#d6eef8"
SLOT_BG = "#ffffff"
SLOT_HOVER = "#fff8e1"
PANEL = "#263238"
LCD_BG = "#0b1d0b"
LCD_FG = "#39ff14"


def rupiah(n: int) -> str:
    return "Rp " + f"{int(n):,}".replace(",", ".")


def hash_password(password: str, salt: str | None = None):
    """
    Password tidak disimpan apa adanya, tapi di-hash dengan PBKDF2-SHA256
    + salt acak. Mengembalikan (salt_hex, hash_hex).
    """
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 bytes.fromhex(salt), 100_000)
    return salt, digest.hex()


class KembalianKurang(ValueError):
    """Uang di mesin tidak cukup untuk membayar kembalian pembeli."""

    def __init__(self, kembalian: int, tersedia: int):
        self.kembalian = kembalian
        self.tersedia = tersedia
        super().__init__(f"Kembalian {rupiah(kembalian)} tidak cukup "
                         f"(uang di mesin {rupiah(tersedia)})")


# ==================================================================
# Lapisan database
# ==================================================================
class Database:
    def __init__(self, config: dict):
        self.config = config
        self._ensure_schema()

    def connect(self, with_db: bool = True):
        cfg = dict(self.config)
        if not with_db:
            cfg.pop("database", None)
        return mysql.connector.connect(**cfg)

    def _ensure_schema(self):
        """Buat database, tabel, dan data awal jika belum ada."""
        db_name = self.config["database"]
        conn = self.connect(with_db=False)
        cur = conn.cursor()
        cur.execute(
            f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci"
        )
        cur.close()
        conn.close()

        conn = self.connect()
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
              id INT AUTO_INCREMENT PRIMARY KEY,
              kode INT NOT NULL UNIQUE,
              nama VARCHAR(100) NOT NULL,
              harga INT NOT NULL,
              stok INT NOT NULL DEFAULT 0,
              updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                         ON UPDATE CURRENT_TIMESTAMP
            ) ENGINE=InnoDB
            """
        )
        self._ensure_constraints(cur)
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS machine (
              id TINYINT PRIMARY KEY,
              saldo BIGINT NOT NULL DEFAULT 0
            ) ENGINE=InnoDB
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
              id INT AUTO_INCREMENT PRIMARY KEY,
              product_id INT NULL,
              kode INT NOT NULL,
              nama_barang VARCHAR(100) NOT NULL,
              harga INT NOT NULL,
              uang_masuk INT NOT NULL,
              sisa_uang INT NOT NULL,
              waktu DATETIME DEFAULT CURRENT_TIMESTAMP,
              FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE SET NULL
            ) ENGINE=InnoDB
            """
        )
        # Tabel lama masih memakai nama kolom 'kembalian' -> ganti jadi 'sisa_uang'
        cur.execute(
            "SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = "
            "DATABASE() AND TABLE_NAME = 'transactions' AND COLUMN_NAME = 'kembalian'"
        )
        if cur.fetchone()[0]:
            cur.execute("ALTER TABLE transactions RENAME COLUMN kembalian TO sisa_uang")

        # Riwayat penarikan saldo oleh admin (tanpa foreign key ke admins supaya
        # cara reset password dengan TRUNCATE admins tetap bisa dipakai)
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS penarikan (
              id INT AUTO_INCREMENT PRIMARY KEY,
              admin_username VARCHAR(30) NOT NULL,
              jumlah BIGINT NOT NULL,
              waktu DATETIME DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB
            """
        )
        # Riwayat pengisian uang kembalian ke mesin oleh admin
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS pengisian (
              id INT AUTO_INCREMENT PRIMARY KEY,
              admin_username VARCHAR(30) NOT NULL,
              jumlah BIGINT NOT NULL,
              waktu DATETIME DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS admins (
              id INT AUTO_INCREMENT PRIMARY KEY,
              username VARCHAR(30) NOT NULL UNIQUE,
              password_hash CHAR(64) NOT NULL,
              salt CHAR(32) NOT NULL,
              last_login DATETIME NULL,
              created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB
            """
        )
        # Belum ada admin sama sekali -> buat akun-akun awal
        cur.execute("SELECT COUNT(*) FROM admins")
        if cur.fetchone()[0] == 0:
            for username in ADMIN_AWAL:
                salt, pw_hash = hash_password(DEFAULT_ADMIN_PASS)  # salt beda tiap akun
                cur.execute(
                    "INSERT INTO admins (username, password_hash, salt) VALUES (%s,%s,%s)",
                    (username, pw_hash, salt),
                )
        cur.execute("INSERT IGNORE INTO machine (id, saldo) VALUES (1, 0)")
        cur.execute("SELECT COUNT(*) FROM products")
        if cur.fetchone()[0] == 0:
            cur.executemany(
                "INSERT INTO products (kode, nama, harga, stok) VALUES (%s,%s,%s,%s)",
                SEED_PRODUCTS,
            )
        conn.commit()
        cur.close()
        conn.close()

    def _ensure_constraints(self, cur):
        """
        Pasang batasan di tabel products (juga untuk tabel lama yang sudah ada):
        nama unik (tidak membedakan huruf besar/kecil karena collation *_ci),
        serta rentang kode, harga, dan stok.
        """
        cur.execute(
            "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'products'"
        )
        sudah_ada = {r[0] for r in cur.fetchall()}
        batasan = {
            "uq_nama": "UNIQUE (nama)",
            "chk_kode": f"CHECK (kode BETWEEN {KODE_MIN} AND {KODE_MAX})",
            "chk_harga": f"CHECK (harga BETWEEN {HARGA_MIN} AND {HARGA_MAX})",
            "chk_stok": f"CHECK (stok BETWEEN {STOK_MIN} AND {STOK_MAX})",
        }
        for nama, aturan in batasan.items():
            if nama in sudah_ada:
                continue
            try:
                cur.execute(f"ALTER TABLE products ADD CONSTRAINT {nama} {aturan}")
            except Error as e:
                # Data lama melanggar aturan -> lewati; validasi aplikasi tetap jalan.
                print(f"[peringatan] constraint {nama} tidak dipasang: {e.msg}")

    def find_duplicate(self, kode: int, nama: str, exclude_id=None):
        """
        Cek apakah kode atau nama sudah dipakai barang lain.
        Mengembalikan pesan kesalahan, atau None jika aman.
        """
        conn = self.connect()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT kode, nama FROM products "
            "WHERE (kode = %s OR LOWER(TRIM(nama)) = LOWER(%s)) AND id <> %s",
            (kode, nama.strip(), exclude_id or 0),
        )
        rows = cur.fetchall()
        conn.close()
        for r in rows:
            if r["kode"] == kode:
                return f"Kode {kode} sudah dipakai oleh '{r['nama']}'."
        for r in rows:
            return f"Nama '{r['nama']}' sudah ada (kode {r['kode']})."
        return None

    # ---------- READ ----------
    def get_products(self):
        conn = self.connect()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT id, kode, nama, harga, stok FROM products ORDER BY kode")
        rows = cur.fetchall()
        conn.close()
        return rows

    def get_product_by_kode(self, kode: int):
        conn = self.connect()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT id, kode, nama, harga, stok FROM products WHERE kode=%s", (kode,)
        )
        row = cur.fetchone()
        conn.close()
        return row

    def get_saldo(self) -> int:
        conn = self.connect()
        cur = conn.cursor()
        cur.execute("SELECT saldo FROM machine WHERE id=1")
        row = cur.fetchone()
        conn.close()
        return int(row[0]) if row else 0

    def get_transactions(self, limit: int = 200):
        conn = self.connect()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT id, waktu, kode, nama_barang, harga, uang_masuk, sisa_uang "
            "FROM transactions ORDER BY id DESC LIMIT %s",
            (limit,),
        )
        rows = cur.fetchall()
        conn.close()
        return rows

    def get_withdrawals(self, limit: int = 200):
        conn = self.connect()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT id, waktu, admin_username, jumlah FROM penarikan "
            "ORDER BY id DESC LIMIT %s",
            (limit,),
        )
        rows = cur.fetchall()
        conn.close()
        return rows

    def get_kas(self, limit: int = 200):
        """Riwayat uang keluar-masuk oleh admin: penarikan & pengisian, terbaru dulu."""
        conn = self.connect()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT waktu, 'Tarik saldo' AS jenis, admin_username, -jumlah AS jumlah "
            "FROM penarikan UNION ALL "
            "SELECT waktu, 'Isi kembalian', admin_username, jumlah FROM pengisian "
            "ORDER BY waktu DESC LIMIT %s",
            (limit,),
        )
        rows = cur.fetchall()
        conn.close()
        return rows

    def get_rekap(self) -> dict:
        """
        Rekap pembukuan:
        total penjualan + total pengisian - total penarikan seharusnya = saldo mesin.
        """
        conn = self.connect()
        cur = conn.cursor()
        cur.execute("SELECT COALESCE(SUM(harga), 0) FROM transactions")
        penjualan = int(cur.fetchone()[0])
        cur.execute("SELECT COALESCE(SUM(jumlah), 0) FROM pengisian")
        pengisian = int(cur.fetchone()[0])
        cur.execute("SELECT COALESCE(SUM(jumlah), 0) FROM penarikan")
        penarikan = int(cur.fetchone()[0])
        cur.execute("SELECT saldo FROM machine WHERE id=1")
        saldo = int(cur.fetchone()[0])
        conn.close()
        return {"penjualan": penjualan, "pengisian": pengisian, "penarikan": penarikan,
                "saldo": saldo, "seharusnya": penjualan + pengisian - penarikan}

    def isi_saldo(self, admin_username: str, jumlah: int) -> int:
        """Admin memasukkan uang ke mesin untuk persediaan kembalian. Dicatat."""
        conn = self.connect()
        try:
            conn.start_transaction()
            cur = conn.cursor()
            cur.execute("UPDATE machine SET saldo = saldo + %s WHERE id=1", (jumlah,))
            cur.execute("INSERT INTO pengisian (admin_username, jumlah) VALUES (%s,%s)",
                        (admin_username, jumlah))
            cur.execute("SELECT saldo FROM machine WHERE id=1")
            saldo = int(cur.fetchone()[0])
            conn.commit()
            return saldo
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ---------- CREATE / UPDATE / DELETE ----------
    def add_product(self, kode, nama, harga, stok):
        conn = self.connect()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO products (kode, nama, harga, stok) VALUES (%s,%s,%s,%s)",
            (kode, nama, harga, stok),
        )
        conn.commit()
        conn.close()

    def update_product(self, product_id, kode, nama, harga, stok):
        conn = self.connect()
        cur = conn.cursor()
        cur.execute(
            "UPDATE products SET kode=%s, nama=%s, harga=%s, stok=%s WHERE id=%s",
            (kode, nama, harga, stok, product_id),
        )
        conn.commit()
        conn.close()

    def delete_product(self, product_id):
        conn = self.connect()
        cur = conn.cursor()
        cur.execute("DELETE FROM products WHERE id=%s", (product_id,))
        conn.commit()
        conn.close()

    # ---------- LOGIN ADMIN ----------
    def verify_login(self, username: str, password: str):
        """Mengembalikan dict admin jika username & password cocok, selain itu None."""
        conn = self.connect()
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT id, username, password_hash, salt FROM admins WHERE username=%s",
            (username,),
        )
        admin = cur.fetchone()
        if not admin:
            conn.close()
            return None
        _, pw_hash = hash_password(password, admin["salt"])
        if not hmac.compare_digest(pw_hash, admin["password_hash"]):
            conn.close()
            return None
        cur.execute("UPDATE admins SET last_login=NOW() WHERE id=%s", (admin["id"],))
        conn.commit()
        conn.close()
        return {"id": admin["id"], "username": admin["username"]}

    def change_password(self, admin_id: int, password_lama: str, password_baru: str):
        """Ganti password. Melempar ValueError jika password lama salah."""
        conn = self.connect()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT password_hash, salt FROM admins WHERE id=%s", (admin_id,))
        row = cur.fetchone()
        if not row or not hmac.compare_digest(
                hash_password(password_lama, row["salt"])[1], row["password_hash"]):
            conn.close()
            raise ValueError("Password lama salah.")
        salt, pw_hash = hash_password(password_baru)
        cur.execute("UPDATE admins SET password_hash=%s, salt=%s WHERE id=%s",
                    (pw_hash, salt, admin_id))
        conn.commit()
        conn.close()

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

    # ---------- PEMBAYARAN ----------
    def buy(self, kode: int, uang_masuk: int):
        """
        Proses pembelian dalam satu transaksi database:
        stok -1, saldo mesin +harga, catat riwayat.
        Mengembalikan dict barang yang dibeli. Melempar ValueError jika gagal.
        """
        conn = self.connect()
        try:
            conn.start_transaction()
            cur = conn.cursor(dictionary=True)
            cur.execute(
                "SELECT id, kode, nama, harga, stok FROM products "
                "WHERE kode=%s FOR UPDATE",
                (kode,),
            )
            p = cur.fetchone()
            if not p:
                raise ValueError(f"Kode {kode} tidak ada")
            if p["stok"] <= 0:
                raise ValueError(f"{p['nama']} HABIS")
            if uang_masuk < p["harga"]:
                raise ValueError(f"Uang kurang {rupiah(p['harga'] - uang_masuk)}")

            # Kembalian dibayar dari uang yang tersimpan di mesin (saldo).
            # Kalau tidak cukup, penjualan dibatalkan supaya pembeli tidak rugi.
            kembalian = uang_masuk - p["harga"]
            cur.execute("SELECT saldo FROM machine WHERE id=1 FOR UPDATE")
            saldo = int(cur.fetchone()["saldo"])
            if kembalian > saldo:
                raise KembalianKurang(kembalian, saldo)

            cur.execute("UPDATE products SET stok = stok - 1 WHERE id=%s", (p["id"],))
            cur.execute(
                "UPDATE machine SET saldo = saldo + %s WHERE id=1", (p["harga"],)
            )
            cur.execute(
                "INSERT INTO transactions "
                "(product_id, kode, nama_barang, harga, uang_masuk, sisa_uang) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (p["id"], p["kode"], p["nama"], p["harga"], uang_masuk,
                 uang_masuk - p["harga"]),
            )
            conn.commit()
            return p
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


# ==================================================================
# Tampilan utama vending machine
# ==================================================================
class VendingApp(tk.Tk):
    def __init__(self, db: Database):
        super().__init__()
        self.db = db
        self.credit = 0          # uang yang sedang dimasukkan pembeli
        self.input_buf = ""      # angka yang sedang diketik di keypad
        self.admin_win = None
        self.login_gagal = 0     # jumlah salah login berturut-turut
        self.kunci_sampai = 0.0  # waktu (time.time) sampai login dibuka lagi

        self.title("Vending Machine")
        self.configure(bg=BODY)
        self.resizable(False, False)

        self.mode = "menu"       # "menu" (tampilan awal) atau "pembeli"
        self._build_ui()
        self._bind_keys()
        self.refresh_products()
        self.show("SELAMAT DATANG", "Masukkan uang dulu")
        self.protocol("WM_DELETE_WINDOW", self.tutup)
        self.show_menu()

    def tutup(self):
        """Jangan sampai uang pembeli hilang saat jendela ditutup."""
        if self.credit > 0:
            if not messagebox.askyesno(
                    "Masih ada uang",
                    f"Masih ada uang pembeli {rupiah(self.credit)}.\n"
                    "Keluarkan sebagai kembalian lalu tutup mesin?", parent=self):
                return
            self.refund()
        self.destroy()

    # ---------------- UI ----------------
    def _build_ui(self):
        self._build_menu_awal()

        # Semua tampilan mesin ada di dalam frame ini (disembunyikan saat di menu awal)
        self.machine = tk.Frame(self, bg=BODY)
        header = tk.Label(
            self.machine, text="★ VENDING MACHINE ★", bg=BODY_DARK, fg="white",
            font=("Segoe UI", 20, "bold"), pady=8,
        )
        header.grid(row=0, column=0, columnspan=2, sticky="ew")

        # ---- Kiri: etalase kaca ----
        left = tk.Frame(self.machine, bg=BODY, padx=14, pady=14)
        left.grid(row=1, column=0, sticky="n")

        self.glass = tk.Frame(left, bg=GLASS, bd=6, relief="sunken", padx=10, pady=10)
        self.glass.pack()

        tray_frame = tk.Frame(left, bg="#212121", bd=4, relief="sunken", pady=6)
        tray_frame.pack(fill="x", pady=(14, 0))
        tk.Label(tray_frame, text="▼ AMBIL BARANG DI SINI ▼", bg="#212121",
                 fg="#bdbdbd", font=("Segoe UI", 9, "bold")).pack()
        self.tray = tk.Label(tray_frame, text="(kosong)", bg="#212121", fg="white",
                             font=("Segoe UI", 12, "bold"), height=2)
        self.tray.pack(fill="x")

        # ---- Kanan: panel kontrol ----
        right = tk.Frame(self.machine, bg=PANEL, padx=14, pady=14, bd=4, relief="ridge")
        right.grid(row=1, column=1, sticky="ns", padx=(0, 14), pady=14)

        lcd = tk.Frame(right, bg=LCD_BG, bd=4, relief="sunken", padx=8, pady=6)
        lcd.pack(fill="x")
        self.lcd_msg = tk.Label(lcd, bg=LCD_BG, fg=LCD_FG, anchor="w", width=22,
                                font=("Consolas", 13, "bold"))
        self.lcd_msg.pack(fill="x")
        self.lcd_sub = tk.Label(lcd, bg=LCD_BG, fg=LCD_FG, anchor="w",
                                font=("Consolas", 10))
        self.lcd_sub.pack(fill="x")
        self.lcd_input = tk.Label(lcd, bg=LCD_BG, fg="#ffeb3b", anchor="e",
                                  font=("Consolas", 18, "bold"), text="_")
        self.lcd_input.pack(fill="x")
        self.lcd_credit = tk.Label(lcd, bg=LCD_BG, fg="#80deea", anchor="w",
                                   font=("Consolas", 11, "bold"))
        self.lcd_credit.pack(fill="x")
        self._update_credit()

        # Keypad 0-9
        keypad = tk.Frame(right, bg=PANEL, pady=10)
        keypad.pack()
        keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "C", "0", "⌫"]
        for i, k in enumerate(keys):
            if k == "C":
                cmd, color = self.clear_input, "#ef6c00"
            elif k == "⌫":
                cmd, color = self.backspace, "#ef6c00"
            else:
                cmd, color = (lambda d=k: self.press_digit(d)), "#455a64"
            tk.Button(
                keypad, text=k, command=cmd, width=4, height=1,
                font=("Segoe UI", 16, "bold"), bg=color, fg="white",
                activebackground="#90a4ae", relief="raised", bd=3,
            ).grid(row=i // 3, column=i % 3, padx=4, pady=4)

        btn_style = {"font": ("Segoe UI", 11, "bold"), "fg": "white", "bd": 3,
                     "relief": "raised", "height": 1}
        tk.Button(right, text="💵  MASUKKAN UANG", bg="#2e7d32",
                  command=self.insert_money, **btn_style).pack(fill="x", pady=3)
        tk.Button(right, text="🪙  KEMBALIAN", bg="#f9a825",
                  command=self.refund, **btn_style).pack(fill="x", pady=3)

        # Pecahan uang cepat
        tk.Label(right, text="Uang cepat:", bg=PANEL, fg="#b0bec5",
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 0))
        quick = tk.Frame(right, bg=PANEL)
        quick.pack(fill="x")
        for i, nominal in enumerate(PECAHAN_CEPAT):
            tk.Button(
                quick, text=f"{nominal // 1000}rb", width=5,
                bg="#558b2f", fg="white", font=("Segoe UI", 9, "bold"),
                command=lambda n=nominal: self.insert_money(n),
            ).grid(row=0, column=i, padx=1)

        tk.Button(right, text="⏏  SELESAI / MENU AWAL", bg="#424242", fg="white",
                  font=("Segoe UI", 9, "bold"),
                  command=self.selesai_belanja).pack(fill="x", pady=(14, 0))

    def _build_menu_awal(self):
        """Tampilan awal: pilih masuk sebagai Pembeli, Admin, atau Keluar."""
        self.menu = tk.Frame(self, bg=BODY)
        tk.Label(self.menu, text="★ VENDING MACHINE ★", bg=BODY_DARK, fg="white",
                 font=("Segoe UI", 22, "bold"), pady=12, padx=60).pack(fill="x")
        isi = tk.Frame(self.menu, bg=BODY, padx=60, pady=30)
        isi.pack()
        tk.Label(isi, text="Selamat datang! Masuk sebagai:", bg=BODY, fg="white",
                 font=("Segoe UI", 13, "bold")).pack(pady=(0, 18))
        gaya = {"font": ("Segoe UI", 14, "bold"), "fg": "white", "bd": 3,
                "relief": "raised", "width": 22, "pady": 8, "cursor": "hand2"}
        tk.Button(isi, text="🛒  PEMBELI", bg="#1565c0",
                  command=self.show_machine, **gaya).pack(pady=6)
        tk.Button(isi, text="⚙  ADMIN", bg="#424242",
                  command=self.open_admin, **gaya).pack(pady=6)
        tk.Button(isi, text="⏻  KELUAR", bg="#6d4c41",
                  command=self.tutup, **gaya).pack(pady=6)

    def show_menu(self):
        """Kembali ke tampilan awal (dipakai setelah pembeli selesai / admin logout)."""
        self.mode = "menu"
        self.machine.grid_remove()
        self.menu.grid(row=0, column=0)
        self.title("Vending Machine - Tampilan Awal")

    def show_machine(self):
        """Masuk sebagai pembeli."""
        self.mode = "pembeli"
        self.menu.grid_remove()
        self.machine.grid(row=0, column=0)
        self.title("Vending Machine")
        self.clear_input()
        self.tray.config(text="(kosong)", fg="white")
        self.refresh_products()
        self.show("SELAMAT DATANG", "Masukkan uang dulu")

    def selesai_belanja(self):
        """Tombol SELESAI: keluarkan sisa uang (kalau ada), lalu kembali ke menu awal."""
        if self.credit > 0:
            kembali = self.credit
            self.refund()
            messagebox.showinfo("Kembalian", f"Ambil kembalian Anda: {rupiah(kembali)}",
                                parent=self)
        self.show_menu()

    def _bind_keys(self):
        def saat_beli(fungsi):
            # keyboard hanya aktif di layar pembeli, bukan di menu awal
            return lambda e: fungsi() if self.mode == "pembeli" else None
        for d in "0123456789":
            self.bind(d, saat_beli(lambda d=d: self.press_digit(d)))
        self.bind("<BackSpace>", saat_beli(self.backspace))
        self.bind("<Escape>", saat_beli(self.clear_input))
        self.bind("<Return>", saat_beli(self.insert_money))
        self.bind("m", saat_beli(self.insert_money))
        self.bind("M", saat_beli(self.insert_money))

    def refresh_products(self):
        """Gambar ulang slot barang dari database."""
        for w in self.glass.winfo_children():
            w.destroy()
        try:
            products = self.db.get_products()
        except Error as e:
            self.show("ERROR DATABASE", str(e)[:40])
            return

        if not products:
            tk.Label(self.glass, text="Mesin kosong.\nTambah barang lewat ADMIN.",
                     bg=GLASS, font=("Segoe UI", 12), padx=40, pady=60).grid()
            return

        for i, p in enumerate(products):
            habis = p["stok"] <= 0
            slot = tk.Frame(self.glass, bg=SLOT_BG, bd=3, relief="raised",
                            width=150, height=140)
            slot.grid(row=i // 3, column=i % 3, padx=6, pady=6)
            slot.grid_propagate(False)
            slot.pack_propagate(False)

            tk.Label(slot, text=f"{p['kode']}", bg=BODY_DARK, fg="white",
                     font=("Segoe UI", 12, "bold"), width=4).pack(anchor="nw")
            tk.Label(slot, text=p["nama"], bg=SLOT_BG, wraplength=135,
                     font=("Segoe UI", 11, "bold"),
                     fg="#9e9e9e" if habis else "#212121").pack(pady=(6, 2))
            tk.Label(slot, text=rupiah(p["harga"]), bg=SLOT_BG, fg="#1565c0",
                     font=("Segoe UI", 11, "bold")).pack()
            tk.Label(slot, text="HABIS" if habis else f"Stok: {p['stok']}",
                     bg=SLOT_BG, fg="#d32f2f" if habis else "#2e7d32",
                     font=("Segoe UI", 9, "bold")).pack(side="bottom", pady=4)

            self._make_slot_clickable(slot, p["kode"], habis)

    def _make_slot_clickable(self, slot: tk.Frame, kode: int, habis: bool):
        """Klik di mana saja pada slot = beli barang itu. Efek hover saat kursor di atasnya."""
        bagian = [slot] + [w for w in slot.winfo_children() if w["bg"] == SLOT_BG]

        def hover(aktif: bool):
            warna = SLOT_HOVER if aktif and not habis else SLOT_BG
            for w in bagian:
                w.config(bg=warna)
            slot.config(relief="sunken" if aktif and not habis else "raised")

        for w in [slot] + list(slot.winfo_children()):
            w.config(cursor="X_cursor" if habis else "hand2")
            w.bind("<Button-1>", lambda e, k=kode: self.buy(k))
            w.bind("<Enter>", lambda e: hover(True))
            w.bind("<Leave>", lambda e: hover(False))

    # ---------------- LCD helpers ----------------
    def show(self, msg: str, sub: str = ""):
        self.lcd_msg.config(text=msg)
        self.lcd_sub.config(text=sub)

    def _update_input(self):
        self.lcd_input.config(text=self.input_buf or "_")

    def _update_credit(self):
        self.lcd_credit.config(text=f"Uang: {rupiah(self.credit)}")

    # ---------------- Aksi keypad ----------------
    def press_digit(self, d: str):
        if len(self.input_buf) >= 7:
            return
        if self.input_buf == "0":
            self.input_buf = ""
        self.input_buf += d
        self._update_input()

    def backspace(self):
        self.input_buf = self.input_buf[:-1]
        self._update_input()

    def clear_input(self):
        self.input_buf = ""
        self._update_input()

    # ---------------- Aksi transaksi ----------------
    def insert_money(self, amount: int | None = None):
        if amount is None:
            if not self.input_buf:
                self.show("KETIK NOMINAL", "lalu tekan MASUKKAN UANG")
                return
            amount = int(self.input_buf)
            self.clear_input()

        # Nominal bebas, asal ribuan bulat (1000, 2000, 3000, ...); 3500 / 4500 ditolak
        if amount <= 0 or amount % KELIPATAN_UANG != 0:
            self.show("UANG DITOLAK", f"Harus kelipatan {rupiah(KELIPATAN_UANG)}")
            self.tray.config(text=f"↩ {rupiah(amount)} dikembalikan", fg="#ff8a80")
            self.after(3000, lambda: self.tray.config(text="(kosong)", fg="white"))
            return
        if self.credit + amount > MAX_UANG_DI_MESIN:
            self.show("UANG DITOLAK", f"Maks {rupiah(MAX_UANG_DI_MESIN)}")
            return

        self.credit += amount
        self._update_credit()
        self.show(f"+ {rupiah(amount)}", "Klik barang yang mau dibeli")

    def buy(self, kode: int):
        """Beli barang dengan kode slot tertentu (dipanggil saat slot barang diklik)."""
        if self.credit <= 0:
            self.show("MASUKKAN UANG", "terlebih dahulu")
            return

        try:
            p = self.db.buy(kode, self.credit)
        except KembalianKurang as e:
            self.show("KEMBALIAN KURANG", f"Di mesin cuma {rupiah(e.tersedia)}")
            messagebox.showwarning(
                "Uang kembalian tidak cukup",
                f"Maaf, mesin harus mengeluarkan kembalian {rupiah(e.kembalian)},\n"
                f"tetapi uang di mesin hanya {rupiah(e.tersedia)}.\n\n"
                "Silakan ambil uang Anda (tombol KEMBALIAN) lalu bayar dengan\n"
                "uang pas / nominal lebih kecil, atau pilih barang lain.", parent=self)
            return
        except ValueError as e:
            self.show("GAGAL", str(e))
            return
        except Error as e:
            self.show("ERROR DATABASE", str(e)[:40])
            return

        self.credit -= p["harga"]
        self._update_credit()
        self.tray.config(text=f"🥤 {p['nama']}", fg="#ffeb3b")
        self.after(4000, lambda: self.tray.config(text="(kosong)", fg="white"))
        self.show("BARANG KELUAR", f"Sisa uang {rupiah(self.credit)}")
        self.refresh_products()
        if self.admin_win and self.admin_win.winfo_exists():
            self.admin_win.refresh_all()
        # beri jeda sebentar supaya barang terlihat keluar dulu sebelum ditanya
        self.after(400, self.tanya_beli_lagi)

    def tanya_beli_lagi(self):
        """Setelah transaksi selesai: lanjut belanja, atau ambil kembalian lalu keluar."""
        lagi = messagebox.askyesno(
            "Pembelian selesai",
            "Apakah Anda ingin melakukan pembelian lagi?\n\n"
            f"Sisa uang Anda: {rupiah(self.credit)}", parent=self)
        if lagi:
            if self.credit > 0:
                self.show("SILAKAN PILIH", "Klik barang / tambah uang")
            else:
                self.show("MASUKKAN UANG", "lalu klik barang")
            return

        pesan = "Terima kasih sudah membeli!"
        if self.credit > 0:
            kembali = self.credit
            self.refund()
            pesan += f"\n\nJangan lupa ambil kembalian Anda: {rupiah(kembali)}"
        self.show("TERIMA KASIH!", "Sampai jumpa lagi")
        messagebox.showinfo("Terima kasih", pesan, parent=self)
        self.show_menu()  # kembali ke tampilan awal untuk pembeli berikutnya

    def refund(self):
        if self.credit <= 0:
            self.show("TIDAK ADA UANG", "untuk dikembalikan")
            return
        kembali = self.credit
        self.credit = 0
        self._update_credit()
        self.tray.config(text=f"🪙 Kembalian {rupiah(kembali)}", fg="#ffd54f")
        self.after(4000, lambda: self.tray.config(text="(kosong)", fg="white"))
        self.show("AMBIL KEMBALIAN", rupiah(kembali))

    # ---------------- Admin ----------------
    def open_admin(self):
        if self.admin_win and self.admin_win.winfo_exists():
            self.admin_win.lift()
            return
        dialog = LoginDialog(self, self.db)
        self.wait_window(dialog)
        if dialog.admin is None:
            return  # login dibatalkan / gagal
        self.admin_win = AdminWindow(self, self.db, on_change=self.refresh_products,
                                     admin=dialog.admin,
                                     pakai_password_awal=dialog.pakai_password_awal)


# ==================================================================
# Dialog login admin
# ==================================================================
class LoginDialog(tk.Toplevel):
    def __init__(self, master: "VendingApp", db: Database):
        super().__init__(master)
        self.app = master
        self.db = db
        self.admin = None
        self.pakai_password_awal = False

        self.title("Login Admin")
        self.resizable(False, False)
        self.transient(master)

        frame = ttk.Frame(self, padding=20)
        frame.pack()
        ttk.Label(frame, text="🔒 Login Admin",
                  font=("Segoe UI", 14, "bold")).grid(row=0, column=0, columnspan=2,
                                                      pady=(0, 12))
        ttk.Label(frame, text="Username").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Label(frame, text="Password").grid(row=2, column=0, sticky="w", pady=4)
        self.user_var = tk.StringVar()
        self.pass_var = tk.StringVar()
        self.user_entry = ttk.Entry(frame, textvariable=self.user_var, width=24)
        self.user_entry.grid(row=1, column=1, pady=4, padx=(8, 0))
        ttk.Entry(frame, textvariable=self.pass_var, width=24, show="•").grid(
            row=2, column=1, pady=4, padx=(8, 0))

        self.info = ttk.Label(frame, text="", foreground="#c62828")
        self.info.grid(row=3, column=0, columnspan=2, pady=(6, 0))

        btns = ttk.Frame(frame)
        btns.grid(row=4, column=0, columnspan=2, pady=(12, 0))
        ttk.Button(btns, text="Masuk", command=self.login).pack(side="left", padx=4)
        ttk.Button(btns, text="Batal", command=self.destroy).pack(side="left", padx=4)

        self.bind("<Return>", lambda e: self.login())
        self.bind("<Escape>", lambda e: self.destroy())
        self.user_entry.focus_set()
        self.grab_set()  # jendela utama tidak bisa diklik selama login

    def login(self):
        sisa = int(self.app.kunci_sampai - time.time())
        if sisa > 0:
            self.info.config(text=f"Terlalu banyak percobaan. Tunggu {sisa} detik.")
            return

        username = self.user_var.get().strip()
        password = self.pass_var.get()
        if not username or not password:
            self.info.config(text="Username dan password wajib diisi.")
            return

        try:
            admin = self.db.verify_login(username, password)
        except Error as e:
            self.info.config(text=f"Error database: {e.msg}")
            return

        if admin is None:
            self.app.login_gagal += 1
            self.pass_var.set("")
            if self.app.login_gagal >= MAX_GAGAL_LOGIN:
                self.app.login_gagal = 0
                self.app.kunci_sampai = time.time() + LAMA_KUNCI_DETIK
                self.info.config(
                    text=f"Salah {MAX_GAGAL_LOGIN}x. Login dikunci {LAMA_KUNCI_DETIK} detik.")
            else:
                sisa_coba = MAX_GAGAL_LOGIN - self.app.login_gagal
                self.info.config(
                    text=f"Username / password salah. Sisa percobaan: {sisa_coba}")
            return

        self.app.login_gagal = 0
        self.admin = admin
        self.pakai_password_awal = (password == DEFAULT_ADMIN_PASS)
        self.destroy()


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

    # ---------- Tab akun ----------
    def _build_tab_akun(self, parent, pakai_password_awal: bool):
        if pakai_password_awal:
            ttk.Label(parent, foreground="#c62828",
                      text="⚠ Password masih password awal. Segera ganti!").pack(
                anchor="w", pady=(0, 8))

        form = ttk.LabelFrame(parent, text="Ganti Password", padding=10)
        form.pack(anchor="w")
        self.pw_vars = {}
        for i, (key, label) in enumerate([("lama", "Password lama"),
                                          ("baru", "Password baru"),
                                          ("ulang", "Ulangi password baru")]):
            ttk.Label(form, text=label).grid(row=i, column=0, sticky="w", pady=4)
            var = tk.StringVar()
            ttk.Entry(form, textvariable=var, show="•", width=26).grid(
                row=i, column=1, padx=(8, 0), pady=4)
            self.pw_vars[key] = var
        ttk.Label(form, text=f"Minimal {PASSWORD_MIN} karakter.", foreground="#616161",
                  font=("Segoe UI", 8)).grid(row=3, column=1, sticky="w", padx=(8, 0))
        ttk.Button(form, text="Simpan Password", command=self.ganti_password).grid(
            row=4, column=1, sticky="e", pady=(8, 0))

    def ganti_password(self):
        lama = self.pw_vars["lama"].get()
        baru = self.pw_vars["baru"].get()
        ulang = self.pw_vars["ulang"].get()
        if len(baru) < PASSWORD_MIN:
            pesan = f"Password baru minimal {PASSWORD_MIN} karakter."
        elif baru != ulang:
            pesan = "Ulangi password baru tidak sama."
        elif baru == lama:
            pesan = "Password baru harus berbeda dari password lama."
        elif baru == DEFAULT_ADMIN_PASS:
            pesan = "Jangan pakai password awal."
        else:
            pesan = None
        if pesan:
            messagebox.showerror("Gagal", pesan, parent=self)
            return
        try:
            self.db.change_password(self.admin["id"], lama, baru)
        except ValueError as e:
            messagebox.showerror("Gagal", str(e), parent=self)
            return
        except Error as e:
            messagebox.showerror("Error database", str(e), parent=self)
            return
        for v in self.pw_vars.values():
            v.set("")
        messagebox.showinfo("Berhasil", "Password berhasil diganti.", parent=self)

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


# ==================================================================
def main():
    try:
        db = Database(DB_CONFIG)
    except Error as e:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "Tidak bisa konek ke MySQL",
            "Pastikan MySQL di XAMPP sudah di-Start (port 3306) dan "
            "user/password di DB_CONFIG benar.\n\n" + str(e),
        )
        root.destroy()
        return
    VendingApp(db).mainloop()


if __name__ == "__main__":
    main()

