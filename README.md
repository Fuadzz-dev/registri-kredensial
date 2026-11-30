# Registri Kredensial (Kelompok 8)

Aplikasi demo penerbitan dan verifikasi kredensial akademik dengan Flask,
SQLite, SHA-256, RSA-PSS, dan QR. Seluruh data demo mahasiswa adalah fiktif.

## Menjalankan aplikasi

Perlu Python 3.10+. Tidak memerlukan server database terpisah — SQLite sudah
bawaan Python.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Database `registri_kredensial.db` dan tabelnya dibuat otomatis di folder proyek.
Variabel opsional: `SQLITE_DB` (nama file database, default
`registri_kredensial.db`). Akun petugas awal adalah `petugas` / `petugas123`;
atur `PETUGAS_PASSWORD` sebelum basis data dibuat untuk mengganti kata sandi
awal.

Saat inisialisasi, aplikasi memastikan ada lima kredensial dummy dengan NIM
`DEMO-2022-001` sampai `DEMO-2022-005`. Data tersebut hanya ditambahkan jika
ID seed masing-masing belum ada dan ditandatangani dengan kunci penerbit demo.
Petugas dapat menerbitkan dan mencabut kredensial tambahan dari halaman petugas.

## Kunci dan verifikasi identitas penerbit

Pasangan kunci RSA 3072-bit dibuat di `~/.registri-kredensial/` (ubah dengan
`KEY_DIR`); kunci privat tidak disimpan di folder proyek. Signature
membuktikan integritas data terhadap kunci publik, bukan identitas kampus dengan
sendirinya.

Halaman hasil selalu menampilkan sidik jari SHA-256 kunci publik dan menandai
identitas penerbit sebagai belum terverifikasi jika trust anchor belum
dikonfigurasi. Untuk mengaktifkannya, verifikasi sidik jari melalui kanal resmi
kampus yang independen, lalu konfigurasi nilai yang diumumkan kampus:

```powershell
$env:TRUSTED_ISSUER_FINGERPRINT = "64-digit-fingerprint-dari-kanal-resmi"
.\.venv\Scripts\python.exe app.py
```

Nilai tersebut harus 64 digit heksadesimal SHA-256 dan cocok dengan fingerprint
kunci publik yang digunakan aplikasi. Jangan menetapkan trust hanya dengan
menyalin fingerprint dari halaman aplikasi yang sama tanpa konfirmasi independen.

## Dokumen yang dibagikan

Halaman detail menyediakan QR verifikasi dan tautan **Unduh kredensial PDF**.
PDF memuat data kredensial, ID, hash, fingerprint penerbit, status saat dibuat,
dan QR yang menuju status registri terkini. QR merupakan tautan verifikasi;
verifikator tetap perlu memeriksa hasil registri dan trust anchor.

## Pengujian

Jalankan skenario verifikasi otomatis tanpa koneksi database:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Input, hasil yang diharapkan, dan hasil aktual dari skenario valid, manipulasi
nama/nilai, pencabutan, serta pembuatan PDF tercatat di
[`docs/bukti-pengujian.md`](docs/bukti-pengujian.md).

Untuk demo manual, login sebagai petugas, periksa lima data seed, unduh salah
satu PDF, pindai QR, lalu cabut kredensial dan pindai ulang. Kredensial yang
dicabut tetap menampilkan `DICABUT` walaupun hash dan signature matematisnya sah.
