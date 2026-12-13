# UAS ALPRO KELOMPOK 7

Aplikasi vending machine dengan Python (Tkinter) dan database MySQL.

## Cara menjalankan

1. Nyalakan MySQL di Laragon (port 3306).
2. Instal library: `pip install -r requirements.txt`
3. Jalankan: `python vending_machine.py`

Database, tabel, akun admin, dan barang awal dibuat otomatis. File `vending_db.sql` berisi struktur database yang sama dan boleh diimpor lewat phpMyAdmin.

## Isi repo

| File | Isi |
|---|---|
| `vending_machine.py` | Program lengkap, ini yang dijalankan |
| `vending_db.sql` | Struktur database |
| `database.py` | Potongan kode bagian database |
| `tampilan_pembeli_dan_transaksi.py` | Potongan kode bagian pembeli dan transaksi |
| `panel_admin.py` | Potongan kode bagian panel admin |
| `flowchart_vending_machine.drawio` | Ketiga flowchart dalam satu file draw.io |

File potongan hanya untuk dibaca per bagian, bukan untuk dijalankan.

## Flowchart

### Menu utama

![Flowchart menu utama](flowchart_menu_utama.png)

### Pembelian

![Flowchart pembelian](flowchart_vending_machine.png)

### Admin

![Flowchart admin](flowchart_admin.png)
