  # Bukti Pengujian

Perintah yang dijalankan:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Hasil aktual: **9 pengujian lulus, 0 gagal**.

## Skenario wajib

Semua skenario memakai ID `00000000-0000-4000-8000-000000000001` dan kredensial
fiktif awal Andi Pratama, NIM `DEMO-2022-001`, nilai akhir `3.72`, status awal
`aktif`. Signature dibuat menggunakan kunci RSA demo yang tersedia pada mesin tes.

| Skenario | Input | Hasil diharapkan | Hasil aktual | Status |
|---|---|---|---|---|
| Kredensial asli dan aktif | Data asli; `status=aktif` | `state=valid`, hash cocok, signature sah | `state=valid`, `hash_ok=True`, `sig_ok=True` | LULUS |
| Nama dimanipulasi | Nama diubah menjadi `Nama Diubah`, signature tetap dari data awal | `state=gagal`, hash dan signature tidak cocok | `state=gagal`, `hash_ok=False`, `sig_ok=False` | LULUS |
| Nilai akademik dimanipulasi | Nilai diubah dari `3.72` menjadi `4.00`, signature tetap dari data awal | `state=gagal`, hash dan signature tidak cocok | `state=gagal`, `hash_ok=False`, `sig_ok=False` | LULUS |
| Kredensial dicabut | Data dan signature asli; `status=revoked` | `state=revoked`, hash dan signature tetap sah | `state=revoked`, `hash_ok=True`, `sig_ok=True` | LULUS |

## Pemeriksaan pendukung

| Pemeriksaan | Hasil diharapkan | Hasil aktual | Status |
|---|---|---|---|
| Data demo | Minimal 5 data dengan NIM berbeda | Daftar seed memuat 5 record dan NIM unik; inisialisasi hanya memasukkan ID seed yang belum terdaftar | LULUS |
| Trust anchor | Cocok bila fingerprint cocok; selain itu tidak dipercaya | Fingerprint yang sama menghasilkan `True`; fingerprint berbeda menghasilkan `False` | LULUS |
| Peringatan halaman verifikasi | Tanpa trust anchor, hasil signature valid tidak boleh mengklaim identitas penerbit terverifikasi | Halaman menampilkan `SIGNATURE VALID` dan peringatan identitas kampus belum terbukti | LULUS |
| Unduhan PDF | HTTP 200, `application/pdf`, attachment dengan header PDF `%PDF-` | Semua kondisi terpenuhi pada route unduhan | LULUS |

Pengujian ini membuktikan perilaku fungsi kriptografi dan route PDF menggunakan
test client; ia tidak memerlukan MySQL. Pembuatan tabel dan penyimpanan seed di
MySQL perlu dijalankan saat demo dengan server database tersedia. Identitas
penerbit hanya dinyatakan terverifikasi jika fingerprint dibandingkan dengan
trust anchor dari kanal resmi yang independen.
