# ros2_ur — Brush Kart Underwater Robot

Program **underwater robot** Brush Kart: Raspberry Pi 4B dengan Ubuntu
Server 24.04 + ROS 2 Jazzy. Pasangannya: repo `ros2_gs` (ground
station, mini PC). Dokumentasi project lengkap ada di vault Obsidian
`ocid_second_brain` (folder "ROS 2").

## Package di workspace ini

| Package | Isi |
|---|---|
| `brushkart_sensor` | `sensor_node` + driver BNO055 & MS5803 |
| `brushkart_operator` | `relay_operator_node` — satu-satunya node yang menyentuh GPIO |
| `brushkart_camera` | `camera_node` — IMX290 (CSI) & kamera USB, multi-instance |
| `brushkart_network` | `network_monitor_node` — kesehatan tether |
| `brushkart_msgs` | Definisi message bersama (**harus identik** dengan salinan di `ros2_gs`) |
| `brushkart_ur_bringup` | Launch file seluruh stack robot |

## Instalasi di Raspberry Pi

```bash
sudo apt install ros-jazzy-ros-base python3-psutil
pip install smbus2          # driver sensor I2C
# RPi.GPIO: gunakan paket bawaan Ubuntu (python3-rpi.gpio) bila tersedia
```

### Kamera IMX290 — WAJIB dibaca

Kamera utama (Arducam IMX290, CSI) hanya bekerja lewat **libcamerify**
(emulasi V4L2 di atas libcamera) di Ubuntu Server — lihat catatan
troubleshooting 26–28 September 2026 di vault. Launch file sudah
membungkus instance kamera utama dengan `prefix='libcamerify'`;
kamera USB **tidak** dibungkus.

Overlay IMX290 tidak ter-load otomatis. Jadikan permanen agar kamera
langsung siap setiap boot — tambahkan baris berikut ke
`/boot/firmware/config.txt` lalu reboot:

```
dtoverlay=imx290
```

## Menjalankan

```bash
cd ros2_ws
colcon build --symlink-install
source install/setup.bash
ros2 launch brushkart_ur_bringup ur.launch.py
```

Dengan dua kamera USB tambahan:

```bash
ros2 launch brushkart_ur_bringup ur.launch.py \
  enable_usb_cameras:=true \
  usb1_path:=/dev/v4l/by-id/<id-kamera-1> \
  usb2_path:=/dev/v4l/by-id/<id-kamera-2>
```

## Pinout PCB (GPIO BCM berurutan per blok)

Alokasi pin dibuat per blok agar layout PCB tidak melompat-lompat.
Pengecualian hanya pin khusus Raspi: I2C GPIO 2/3 dan UART GPIO 14/15.

| Blok | GPIO (BCM) | Fungsi |
|---|---|---|
| I2C | 2, 3 | SDA, SCL (BNO055 + MS5803) |
| Relay | 4–13 | 10 relay (rincian di bawah) |
| UART | 14, 15 | TX, RX (dicadangkan) |
| Ultrasonik | 16–19 | JSN-SR04T depan & belakang |
| Cadangan Fase 2 | 20–23 | Encoder GPIO 20/21, limit switch GPIO 22/23 |
| Spare | 24–27 | Belum dipakai |
| Jangan dipakai | 0, 1 | ID EEPROM HAT |

### Peta relay → GPIO

Sumber kebenaran ada di `relay_operator_node.py` (parameter `pin_*`).
Fungsi diurutkan mengikuti posisi pin fisik header:

| Relay | Fungsi | GPIO (BCM) | Pin fisik |
|---|---|---:|---:|
| 1 | Brush | 4 | 7 |
| 2 | Drive forward | 10 | 19 |
| 3 | Drive retreat | 9 | 21 |
| 4 | Steering left | 11 | 23 |
| 5 | Steering right | 8 | 24 |
| 6 | Light (belum dipakai) | 7 | 26 |
| 7 | Thruster DC 1 | 5 | 29 |
| 8 | Thruster DC 2 | 6 | 31 |
| 9 | Thruster DC 3 | 12 | 32 |
| 10 | Thruster DC 4 | 13 | 33 |

Beri **pull-down 10 kΩ** pada tiap input relay di PCB, terutama
GPIO 4–8 yang ber-pull-up saat boot, agar relay active-high tidak
menyala sesaat sebelum `relay_operator_node` berjalan. Blok relay ini
memakai pin yang juga bisa berfungsi SPI (GPIO 7–11); SPI tidak dipakai
di robot ini.

Pengaman di sisi robot: **watchdog** di `relay_operator_node`
mematikan semua relay bila `/relay_operator` berhenti datang
> 1 detik (tether putus / ground station mati), plus interlock
forward+retreat dan left+right.

## Catatan sensor tekanan

Sensor terpasang saat ini **MS5803-01BA (0–1 bar absolut)** — jenuh
di sekitar permukaan air, sehingga `depth_m` **tidak valid** di bawah
air sampai sensor diganti varian yang sesuai (mis. MS5837-30BA).
Tekanan permukaan dikalibrasi otomatis oleh `sensor_node` dari
20 sampel pertama setelah start (robot harus sedang di permukaan),
atau diisi lewat parameter `surface_pressure_mbar`.

## Sensor ultrasonik JSN-SR04T (depan & belakang)

Dua modul **JSN-SR04T-V3.3** (waterproof) mendeteksi ujung kapal:
sensor depan/belakang menghadap arah gerak; selama ada lambung di
depan, jarak terbaca kecil — begitu pantulan hilang, robot tahu dia
sudah di ujung.

| Sensor | Trig GPIO (pin fisik) | Echo GPIO (pin fisik) | Topic |
|---|---|---|---|
| Depan | 17 (11) | 18 (12) | `/range_front` (`sensor_msgs/Range`) |
| Belakang | 19 (35) | 16 (36) | `/range_back` (`sensor_msgs/Range`) |

Aturan yang dipegang `ultrasonic_node`:
- **Kecepatan suara 1480 m/s (air)**, bukan 343 m/s (udara) — parameter
  `sound_speed_m_s`, bisa dikalibrasi (air laut ~1500–1530 m/s).
- **`range = -1.0` berarti tidak ada pantulan** — kondisi valid
  ("ujung ketemu"), bukan fault sensor.
- Board PCB **tidak** waterproof — hanya transducer-nya. Board tetap
  di dalam housing kering.
- Dua sensor dibaca **berurutan**, bukan bersamaan (anti-crosstalk),
  5 Hz.

Jalankan sendiri (tanpa launch): `ros2 run brushkart_sensor ultrasonic_node`
