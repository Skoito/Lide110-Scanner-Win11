# CanoScan LiDE 110 — Scanner untuk Windows 11

Aplikasi desktop berbahasa Indonesia untuk memindai dokumen dan foto dengan **Canon CanoScan LiDE 110** melalui **Windows Image Acquisition (WIA)**. Hasil scan dapat dirapikan, digabung menjadi PDF beberapa halaman, atau disimpan sebagai JPG dan PNG.

> Aplikasi ini membutuhkan driver scanner yang sudah berfungsi di Windows. Proyek ini bukan driver dan bukan produk resmi Canon; aplikasi tidak dapat menggantikan driver yang belum terpasang atau tidak kompatibel.

## Fitur

- Pilihan resolusi **150, 300, dan 600 DPI**.
- Ukuran kertas **A4, A5, Letter, dan Auto**.
- Scan beberapa halaman secara berurutan dengan thumbnail untuk berpindah halaman.
- Putar gambar 90° ke kiri/kanan dan hapus halaman yang tidak diperlukan.
- Bandingkan tampilan **Asli** dan **Hasil** sebelum menyimpan.
- Buka gambar PNG, JPG/JPEG, BMP, TIF/TIFF untuk diproses tanpa melakukan scan.
- Simpan semua halaman ke satu **PDF**, atau halaman yang sedang dipilih ke **JPG/PNG**.
- Tema **Terang, Gelap, dan Sistem**.

| Mode hasil | Pengolahan |
| --- | --- |
| Dokumen | Meluruskan teks yang sedikit miring, memutihkan latar, dan mempertajam teks. |
| Foto | Menyesuaikan level warna, mengurangi noise, meningkatkan saturasi, dan mempertajam gambar. |
| Hitam-Putih | Membersihkan latar dan mengubah hasil menjadi hitam-putih seperti fotokopi. |
| Asli | Melewati pengolahan gambar; pemotongan sesuai ukuran kertas saat scan tetap berlaku. |

Mode hasil berlaku untuk semua halaman saat disimpan. PDF yang dihasilkan berisi gambar; aplikasi belum menyediakan OCR atau teks yang dapat dicari.

## Persyaratan

- Komputer Windows 11.
- CanoScan LiDE 110 yang terhubung melalui USB.
- Driver yang membuat scanner terdeteksi oleh WIA di Windows.
- Python 3 dan dependensi hanya jika menjalankan dari source. Versi EXE tidak memerlukan instalasi Python terpisah.

Scanner WIA lain mungkin dapat muncul dalam daftar perangkat, tetapi kompatibilitas setiap model belum dipastikan.

## Cara cepat: jalankan versi EXE

1. Di halaman utama repo, klik **Code → Download ZIP**, lalu ekstrak seluruh isinya.
2. Buka folder `dist/Scanner`.
3. Jalankan `Scanner.exe`.
4. Hubungkan scanner, lalu klik tombol **↻** jika perangkat belum muncul.

**Pertahankan `Scanner.exe` dan folder `_internal` dalam folder yang sama.** Jangan hanya menyalin file EXE, karena aplikasi membutuhkan file pendamping di `_internal`.

## Cara menggunakan

1. Pilih scanner dari daftar **Perangkat**.
2. Pilih resolusi: **300 DPI** untuk dokumen atau **600 DPI** untuk foto.
3. Pilih ukuran kertas. Untuk A4, A5, atau Letter, letakkan kertas di pojok kaca sesuai tanda panah scanner.
4. Pilih mode hasil, lalu tekan **Scan** atau **Enter**.
5. Untuk dokumen beberapa halaman, ganti kertas dan tekan **Scan halaman berikutnya** hingga selesai.
6. Pilih thumbnail untuk meninjau halaman. Gunakan tombol putar atau **Hapus halaman** bila diperlukan.
7. Klik **Simpan…**, lalu pilih PDF untuk semua halaman atau JPG/PNG untuk halaman yang sedang dipilih.

### Ukuran Auto dan pemotongan otomatis

Pilihan **Auto** menggunakan area scan penuh dan dapat mendeteksi area dokumen saat opsi **Potong otomatis area kosong** aktif. Sesuai petunjuk aplikasi, buka tutup scanner atau gunakan latar gelap agar tepi kertas lebih mudah terdeteksi.

Pemotongan otomatis berlaku untuk scan berukuran Auto dan gambar yang dibuka dari file, pada mode selain Asli. Jika tepi dokumen ikut terpotong, nonaktifkan opsi tersebut atau pilih ukuran kertas yang sesuai sebelum scan berikutnya.

### Pintasan keyboard

| Tombol | Fungsi |
| --- | --- |
| Enter | Mulai scan. |
| Ctrl+S | Simpan hasil. |
| Ctrl+O | Buka gambar dari file. |
| Delete | Hapus halaman yang sedang dipilih. |
| Panah kiri / kanan | Pindah halaman. |

## Menjalankan dari source

Buka terminal di Windows, lalu jalankan:

```powershell
git clone https://github.com/Skoito/Lide110-Scanner-Win11.git
cd Lide110-Scanner-Win11
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install customtkinter opencv-python numpy Pillow pywin32
.\.venv\Scripts\python.exe app.py
```

Jika perintah `py` tidak tersedia, gunakan `python -m venv .venv` pada langkah pembuatan virtual environment.

### Pemeriksaan pengolahan gambar

```powershell
.\.venv\Scripts\python.exe scan.py --selftest
```

Self-test menggunakan gambar sintetis untuk memeriksa pengolahan gambar dan ekspor PDF beberapa halaman, tanpa scanner fisik. Jika berhasil, terminal menampilkan `selftest OK`. Pemeriksaan ini tidak menguji driver atau koneksi perangkat.

## Build menjadi EXE

Setelah dependensi source terpasang, jalankan dari folder utama proyek:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller Scanner.spec
```

Hasil build berada di `dist/Scanner/`. Bagikan seluruh folder tersebut, termasuk `_internal`.

## Struktur proyek

```text
Lide110-Scanner-Win11/
├── app.py            # Antarmuka desktop dan pengelolaan halaman
├── scan.py           # Integrasi WIA, pemrosesan gambar, dan ekspor
├── Scanner.spec      # Konfigurasi build PyInstaller
├── scanner.ico       # Ikon aplikasi
└── dist/Scanner/
    ├── Scanner.exe   # Aplikasi Windows
    └── _internal/    # Dependensi dan resource aplikasi
```

## Troubleshooting

| Masalah | Langkah yang dapat dicoba |
| --- | --- |
| Scanner tidak terdeteksi | Periksa koneksi USB dan driver, lalu klik ↻. Pastikan perangkat terdeteksi oleh WIA di Windows. |
| Scan gagal atau perangkat terputus | Hubungkan ulang USB, tutup aplikasi lain yang mungkin memakai scanner, lalu segarkan daftar perangkat. |
| Tepi dokumen terpotong | Pilih ukuran kertas yang sesuai dan posisikan kertas pada tanda panah; untuk Auto atau file gambar, coba matikan pemotongan otomatis. |
| Warna foto berubah terlalu banyak | Bandingkan dengan tampilan Asli atau pilih mode Asli sebelum menyimpan. |
| EXE gagal dibuka karena file pendamping hilang | Ekstrak ulang seluruh paket dan pastikan folder _internal tetap di samping Scanner.exe. |
| ModuleNotFoundError saat menjalankan source | Pasang dependensi dengan interpreter .venv yang sama seperti pada perintah menjalankan aplikasi. |

## Laporan masalah dan kontribusi

Laporkan bug atau usulkan fitur melalui [GitHub Issues](https://github.com/Skoito/Lide110-Scanner-Win11/issues). Sertakan versi Windows, model scanner, cara menjalankan aplikasi (EXE atau source), langkah untuk mengulang masalah, dan pesan error yang muncul.

Pull request untuk perbaikan aplikasi maupun dokumentasi juga dipersilakan.
