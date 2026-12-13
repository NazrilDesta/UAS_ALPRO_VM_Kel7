CREATE DATABASE IF NOT EXISTS vending_db
  CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;

USE vending_db;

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
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS machine (
  id    TINYINT PRIMARY KEY,
  saldo BIGINT NOT NULL DEFAULT 0
) ENGINE=InnoDB;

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
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS penarikan (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  admin_username VARCHAR(30) NOT NULL,
  jumlah         BIGINT NOT NULL,
  waktu          DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS pengisian (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  admin_username VARCHAR(30) NOT NULL,
  jumlah         BIGINT NOT NULL,
  waktu          DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS admins (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  username      VARCHAR(30) NOT NULL UNIQUE,
  password_hash CHAR(64) NOT NULL,
  salt          CHAR(32) NOT NULL,
  last_login    DATETIME NULL,
  created_at    DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

INSERT IGNORE INTO machine (id, saldo) VALUES (1, 0);

INSERT IGNORE INTO products (kode, nama, harga, stok) VALUES
  (1, 'Air Mineral',      4000, 10),
  (2, 'Teh Botol',        5000, 10),
  (3, 'Kopi Kaleng',      8000,  8),
  (4, 'Minuman Soda',     7000,  8),
  (5, 'Keripik Kentang', 10000,  6),
  (6, 'Cokelat Batang',  12000,  6);
