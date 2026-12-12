-- ============================================================
--  Database Vending Machine
--  Import lewat phpMyAdmin (tab "Import") atau jalankan di tab "SQL".
--  Catatan: aplikasi Python juga otomatis membuat database ini
--  jika belum ada, jadi import manual bersifat opsional.
--  Butuh MySQL 8.0.16+ agar CHECK constraint ditegakkan.
-- ============================================================

CREATE DATABASE IF NOT EXISTS vending_db
  CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE vending_db;

-- Daftar barang di dalam mesin
CREATE TABLE IF NOT EXISTS products (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  kode       INT NOT NULL UNIQUE,          -- nomor slot yang diketik di keypad
  nama       VARCHAR(100) NOT NULL,
  harga      INT NOT NULL,
  stok       INT NOT NULL DEFAULT 0,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

  -- Batasan data
  CONSTRAINT uq_nama   UNIQUE (nama),                          -- nama tidak boleh sama (huruf besar/kecil dianggap sama)
  CONSTRAINT chk_kode  CHECK (kode  BETWEEN 1   AND 99),        -- kode slot 1-99
  CONSTRAINT chk_harga CHECK (harga BETWEEN 500 AND 100000),    -- harga Rp 500 - Rp 100.000
  CONSTRAINT chk_stok  CHECK (stok  BETWEEN 0   AND 50)         -- stok 0-50 per slot
) ENGINE=InnoDB;

-- Saldo uang yang terkumpul di mesin (hanya 1 baris, id = 1)
CREATE TABLE IF NOT EXISTS machine (
  id    TINYINT PRIMARY KEY,
  saldo BIGINT NOT NULL DEFAULT 0
) ENGINE=InnoDB;

-- Riwayat pembelian
CREATE TABLE IF NOT EXISTS transactions (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  product_id  INT NULL,
  kode        INT NOT NULL,
  nama_barang VARCHAR(100) NOT NULL,
  harga       INT NOT NULL,
  uang_masuk  INT NOT NULL,                 -- uang pembeli saat barang ini dibeli
  sisa_uang   INT NOT NULL,                 -- uang pembeli yang tersisa setelah membeli
  waktu       DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- Riwayat penarikan saldo (Tarik Saldo) oleh admin.
CREATE TABLE IF NOT EXISTS penarikan (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  admin_username VARCHAR(30) NOT NULL,
  jumlah         BIGINT NOT NULL,
  waktu          DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Riwayat pengisian uang kembalian (Isi Uang Kembalian) oleh admin.
-- Rekap: SUM(transactions.harga) + SUM(pengisian.jumlah) - SUM(penarikan.jumlah) = machine.saldo
CREATE TABLE IF NOT EXISTS pengisian (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  admin_username VARCHAR(30) NOT NULL,
  jumlah         BIGINT NOT NULL,
  waktu          DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Akun admin untuk login panel Admin.
-- Password TIDAK disimpan apa adanya: yang disimpan hasil hash PBKDF2-SHA256 + salt.
-- Akun awal (admin_vinzzz, admin_key, admin_zan, admin_zril; password awal admin123)
-- dibuat otomatis oleh aplikasi Python saat tabel ini
-- masih kosong, karena hash-nya dihitung di Python.
-- Lupa password? Kosongkan tabel ini (TRUNCATE admins), lalu jalankan ulang
-- aplikasi -> akun awal dibuat lagi.
CREATE TABLE IF NOT EXISTS admins (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  username      VARCHAR(30) NOT NULL UNIQUE,
  password_hash CHAR(64) NOT NULL,
  salt          CHAR(32) NOT NULL,
  last_login    DATETIME NULL,
  created_at    DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

INSERT IGNORE INTO machine (id, saldo) VALUES (1, 0);

-- 6 barang awal
INSERT IGNORE INTO products (kode, nama, harga, stok) VALUES
  (1, 'Air Mineral',      4000, 10),
  (2, 'Teh Botol',        5000, 10),
  (3, 'Kopi Kaleng',      8000,  8),
  (4, 'Minuman Soda',     7000,  8),
  (5, 'Keripik Kentang', 10000,  6),
  (6, 'Cokelat Batang',  12000,  6);

