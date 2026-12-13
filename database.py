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

    def ambil_saldo(self):
        return self.ambil_satu("SELECT saldo FROM machine WHERE id = 1")["saldo"]

    def tambah_saldo(self, username, jumlah):
        with self.transaksi() as cursor:
            cursor.execute(
                "UPDATE machine SET saldo = saldo + %s WHERE id = 1", (jumlah,))
            cursor.execute(
                "INSERT INTO pengisian (admin_username, jumlah) VALUES (%s, %s)",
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
