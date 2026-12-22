# Reservasi Ruang Rapat & Studio

Proyek UAS Komputasi Awan — aplikasi web fullstack berbasis kontainer dengan load balancing Nginx, uji beban k6, dan CI/CD Jenkins.

## Identitas Kelompok
| Nama | NIM | Peran |
|------|-----|-------|
| Azuma | 101012330377 | Backend & API | Frontend & Nginx | Docker Compose, Volume & Network | CI/CD Jenkins & k6 |

**Topik:** 3 — Reservasi Ruang Rapat & Studio (volume: `room-reservation-data`)

## Arsitektur
```
Browser --> :8080 [ nginx ] --/api/--> upstream backend (Round Robin) --> backend x N
              |  (frontend statis)                                          |
              +------------- network: app-net (bridge) ---------------------+
                                                                            |
                                                   volume: room-reservation-data (/data, SQLite)
```
- **nginx**: satu-satunya port publik (8080), menyajikan frontend, load balancer Round Robin, menambah header `X-Handled-By`.
- **backend** (Flask + gunicorn): tanpa port host, di-scale dengan `--scale backend=N`; semua replika berbagi satu named volume.
- **Anti double booking**: pengecekan bentrok dan penulisan dilakukan dalam transaksi SQLite `BEGIN IMMEDIATE`, sehingga aman antar-replika.

## Endpoint
| Method | Path (via Nginx) | Keterangan | Status |
|--------|------------------|------------|--------|
| GET | /api/rooms | Daftar ruangan | 200 |
| GET | /api/reservations?date=&room_id=&status= | Daftar reservasi | 200 |
| GET | /api/reservations/{id} | Detail | 200, 404 |
| POST | /api/reservations | Buat (validasi + cek bentrok) | 201, 400, 404, 409 |
| PUT | /api/reservations/{id} | Ubah jadwal/status | 200, 400, 404, 409 |
| DELETE | /api/reservations/{id} | Hapus | 200, 404 |
| GET | /health | Health check | 200 |

Status reservasi: `Booked` -> `Checked-In` -> `Selesai` / `Dibatalkan`.

## Instalasi
```bash
git clone (https://github.com/Azumarz14/reservasi-ruang-uas.git) && cd reservasi-ruang
docker compose up -d --build --scale backend=3
docker compose restart nginx        # pastikan Nginx mengenali semua replika
# buka http://localhost:8080
```

## Pengujian
```bash
# Distribusi beban (lihat X-Handled-By berganti)
for i in $(seq 1 10); do curl -si localhost:8080/api/rooms | grep -i x-handled-by; done

# Data immunity
docker rm -f $(docker ps -q -f name=backend | head -1)
curl localhost:8080/api/reservations     # data tetap ada

# k6 stress test
docker run --rm -i --network app-net -e BASE_URL=http://nginx grafana/k6 run - < tests/stress_test.js
```
Benchmark: jalankan dengan `--scale backend=1`, lalu `=3`; setiap mengubah jumlah replika jalankan `docker compose restart nginx`.

## Hasil Benchmark k6
| Skenario | RPS | p(95) | Error rate |
|----------|-----|-------|-----------|
| 1 replika | 10547 | 8.6 s | 0.00 % |
| 3 replika | 15826 | 7.18 ms | 0.00 % |

Analisis: (isi — jelaskan perubahan throughput/latensi).

## CI/CD
Push ke branch utama -> webhook GitHub -> Jenkins: Checkout SCM -> Syntax & Integrity Test -> Build & Scale Deploy -> Health Check (lihat `Jenkinsfile`).

## Struktur
```
backend/ (app.py, requirements.txt, test_app.py)  frontend/ (index.html, style.css, app.js)
nginx.conf  Dockerfile  docker-compose.yml  Jenkinsfile  tests/stress_test.js
```

