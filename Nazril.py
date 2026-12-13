# Tampilan pembeli dan transaksi

PECAHAN_CEPAT = [2000, 5000, 10000, 20000, 50000]


class KembalianKurang(ValueError):
    """Uang di mesin tidak cukup untuk membayar kembalian pembeli."""

    def __init__(self, kembalian: int, tersedia: int):
        self.kembalian = kembalian
        self.tersedia = tersedia
        super().__init__(f"Kembalian {rupiah(kembalian)} tidak cukup "
                         f"(uang di mesin {rupiah(tersedia)})")

  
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
