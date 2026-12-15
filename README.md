# ros2_ur — Brush Kart Underwater Robot

Program **underwater robot** Brush Kart: Raspberry Pi 4B dengan Ubuntu
Server 24.04 + ROS 2 Jazzy. Pasangannya: repo `ros2_gs` (ground
station, mini PC). Dokumentasi project lengkap ada di vault Obsidian
`ocid_second_brain` (folder "ROS 2").

## Package di workspace ini

| Package | Isi |
|---|---|
| `brushkart_sensor` | `sensor_node`, `ultrasonic_node` + driver BNO055 & MS5837-30BA |
| `brushkart_operator` | `relay_operator_node` (relay hidrolik) + `esc_operator_node` (PWM ESC) |
| `brushkart_camera` | `camera_node` — IMX290 (CSI) & kamera USB, multi-instance |
| `brushkart_network` | `network_monitor_node` — kesehatan tether |
| `brushkart_msgs` | Definisi message bersama (**harus identik** dengan salinan di `ros2_gs`) |
| `brushkart_ur_bringup` | Launch file seluruh stack robot |

## Instalasi di Raspberry Pi

```bash
sudo apt install ros-jazzy-ros-base python3-psutil pigpio python3-pigpio
pip install smbus2          # driver sensor I2C
# RPi.GPIO: gunakan paket bawaan Ubuntu (python3-rpi.gpio) bila tersedia
sudo systemctl enable --now pigpiod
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
| I2C | 2, 3 | SDA, SCL (BNO055 + MS5837-30BA) |
| Relay | 4–9 | 6 relay hidrolik (rincian di bawah) |
| ESC thruster | 10–13 | 4 sinyal PWM ESC (rincian di bawah) |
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
| 2 | Drive forward | 9 | 21 |
| 3 | Drive retreat | 8 | 24 |
| 4 | Steering left | 7 | 26 |
| 5 | Steering right | 5 | 29 |
| 6 | Light (belum dipakai) | 6 | 31 |

Beri **pull-down 10 kΩ** pada tiap input relay di PCB, terutama
GPIO 4–8 yang ber-pull-up saat boot, agar relay active-high tidak
menyala sesaat sebelum `relay_operator_node` berjalan.

### Peta ESC thruster → GPIO PWM

Sumber kebenaran ada di `esc_operator_node.py` (parameter `pin_*`).
Throttle `0.0..1.0` diterjemahkan menjadi pulsa servo PWM
**1000–2000 µs** memakai pigpio:

| ESC | GPIO (BCM) | Pin fisik | Catatan |
|---|---:|---:|---|
| Thruster 1 | 10 | 19 | Pulsa pigpio DMA |
| Thruster 2 | 11 | 23 | Pulsa pigpio DMA |
| Thruster 3 | 12 | 32 | Hardware PWM0, tetap digerakkan pigpio |
| Thruster 4 | 13 | 33 | Hardware PWM1, tetap digerakkan pigpio |

Raspberry Pi hanya punya dua channel hardware PWM, jadi pigpio
dipakai agar keempat ESC tetap independen. Output PCB hanya kabel
**sinyal** ESC: ground ESC dan Raspberry Pi wajib tersambung, daya
motor tetap dari jalur daya ESC sendiri, dan tiap jalur sinyal
diberi pull-down 10 kΩ. Periksa datasheet ESC apakah sinyal 3,3 V
diterima; bila tidak, tambahkan level shifter.

Pengaman di sisi robot: **watchdog** `relay_operator_node`
mematikan relay bila `/relay_operator` berhenti > 1 detik, watchdog
`esc_operator_node` mengembalikan throttle ke nol bila
`/thruster_command` berhenti > 0,5 detik, plus interlock relay
forward+retreat dan left+right.

## Catatan sensor tekanan

Sensor terpasang adalah **MS5837-30BA (0–30 bar absolut)** di alamat
I2C `0x76`. Driver `ms5837_driver.py` membaca PROM, memvalidasi
CRC-4, lalu memakai kompensasi orde pertama dan kedua khusus
varian 30BA. Tekanan permukaan dikalibrasi otomatis oleh
`sensor_node` dari 20 sampel pertama setelah start (robot harus
sedang di permukaan), atau diisi lewat parameter
`surface_pressure_mbar`. Kedalaman memakai densitas air laut
1029 kg/m3 secara bawaan.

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
