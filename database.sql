# ------------------------------------------------------------------
# Konfigurasi database (default Laragon: user root tanpa password)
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
