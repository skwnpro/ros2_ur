#!/usr/bin/env python3
"""esc_operator_node — penggerak 4 ESC thruster lewat sinyal PWM.

Membaca /thruster_command (brushkart_msgs/ThrusterCommand) dari
command_gateway_node. Nilai throttle tiap thruster berada dalam
rentang 0.0 (berhenti) sampai 1.0 (penuh), lalu diterjemahkan
menjadi pulsa servo PWM untuk ESC:

    throttle 0.0 -> pulse_min_us (bawaan 1000 mikrodetik)
    throttle 1.0 -> pulse_max_us (bawaan 2000 mikrodetik)

PETA ESC -> GPIO (BCM), satu blok berurutan GPIO 10-13:
  thruster_1 -> GPIO 10 (pin fisik 19)
  thruster_2 -> GPIO 11 (pin fisik 23)
  thruster_3 -> GPIO 12 (pin fisik 32, hardware PWM0)
  thruster_4 -> GPIO 13 (pin fisik 33, hardware PWM1)

GPIO 10 dan 11 bukan pin hardware PWM, tetapi pigpio menghasilkan
pulsa servo independen di semua GPIO memakai DMA, jadi keempat ESC
tetap bisa diatur sendiri-sendiri. Daemon pigpiod harus berjalan
sebelum node ini dinyalakan.

Pengaman:
  1. Saat start semua ESC diberi pulsa minimum (throttle berhenti),
     yang juga menjadi sinyal arming umum untuk ESC satu arah.
  2. E-stop mengembalikan semua ESC ke pulsa minimum.
  3. Watchdog mengembalikan semua ESC ke pulsa minimum bila
     /thruster_command berhenti datang.
  4. Saat node dimatikan normal, ESC dihentikan lalu sinyal PWM
     dimatikan.

CATATAN PCB: output ini hanya kabel sinyal ESC, bukan jalur daya
motor. Ground ESC dan Raspberry Pi wajib tersambung. Beri pull-down
10 kOhm pada tiap jalur sinyal agar ESC tidak menerima sinyal
mengambang saat Raspberry Pi boot.
"""

import time

import pigpio
import rclpy
from rclpy.node import Node

from brushkart_msgs.msg import ThrusterCommand


# Nama field pada ThrusterCommand.msg, urut sesuai nomor thruster.
FIELD_THRUSTER = (
    'thruster_1',
    'thruster_2',
    'thruster_3',
    'thruster_4',
)

# Pin BCM bawaan untuk tiap field di atas (urutan yang sama).
PIN_BAWAAN = (10, 11, 12, 13)


class EscOperatorNode(Node):

    def __init__(self):
        super().__init__('esc_operator_node')

        # --- Parameter ---
        self.declare_parameter('watchdog_timeout_s', 0.5)
        self.declare_parameter('pulse_min_us', 1000)
        self.declare_parameter('pulse_max_us', 2000)
        for field, pin in zip(FIELD_THRUSTER, PIN_BAWAAN):
            self.declare_parameter(f'pin_{field}', pin)

        self.watchdog_timeout = self.get_parameter(
            'watchdog_timeout_s').value
        self.pulse_min = int(self.get_parameter('pulse_min_us').value)
        self.pulse_max = int(self.get_parameter('pulse_max_us').value)
        if self.pulse_max <= self.pulse_min:
            raise ValueError(
                'pulse_max_us harus lebih besar dari pulse_min_us')

        # {nama field: nomor pin BCM}
        self.pin_esc = {
            field: self.get_parameter(f'pin_{field}').value
            for field in FIELD_THRUSTER
        }

        # --- pigpio ---
        self.pi = pigpio.pi()
        if not self.pi.connected:
            raise RuntimeError(
                'pigpiod tidak terhubung. Jalankan: '
                'sudo systemctl enable --now pigpiod')

        for pin in self.pin_esc.values():
            self.pi.set_mode(pin, pigpio.OUTPUT)
            self.pi.set_pull_up_down(pin, pigpio.PUD_DOWN)
        self.all_stop()

        # Waktu pesan terakhir diterima (None = belum pernah).
        self.last_rx_time = None
        self._watchdog_aktif = False
        self._estop_aktif = False

        self.subscription = self.create_subscription(
            ThrusterCommand, '/thruster_command',
            self.thruster_callback, 10)
        self.watchdog_timer = self.create_timer(0.1, self.watchdog_check)

        self.get_logger().info(
            'ESC Operator Node Started '
            f'(GPIO {list(self.pin_esc.values())}, '
            f'pulsa {self.pulse_min}-{self.pulse_max} us)')

    # ------------------------------------------------------------------
    # Penulisan PWM
    # ------------------------------------------------------------------

    def _pulse_dari_throttle(self, throttle):
        """Ubah throttle 0.0..1.0 menjadi lebar pulsa mikrodetik."""
        throttle = min(max(float(throttle), 0.0), 1.0)
        rentang = self.pulse_max - self.pulse_min
        return int(round(self.pulse_min + throttle * rentang))

    def esc_write(self, field, throttle):
        pin = self.pin_esc[field]
        pulse = self._pulse_dari_throttle(throttle)
        self.pi.set_servo_pulsewidth(pin, pulse)

    def all_stop(self):
        for field in FIELD_THRUSTER:
            self.esc_write(field, 0.0)

    # ------------------------------------------------------------------
    # Penerimaan perintah throttle
    # ------------------------------------------------------------------

    def thruster_callback(self, msg):
        self.last_rx_time = time.monotonic()
        self._watchdog_aktif = False

        # E-STOP — prioritas tertinggi, abaikan throttle lain.
        if msg.estop:
            self.all_stop()
            if not self._estop_aktif:
                self._estop_aktif = True
                self.get_logger().warning(
                    'EMERGENCY STOP — semua ESC berhenti')
            return

        self._estop_aktif = False
        for field in FIELD_THRUSTER:
            self.esc_write(field, getattr(msg, field))

    # ------------------------------------------------------------------
    # Watchdog heartbeat
    # ------------------------------------------------------------------

    def watchdog_check(self):
        if self.last_rx_time is None or self._watchdog_aktif:
            return
        diam = time.monotonic() - self.last_rx_time
        if diam > self.watchdog_timeout:
            self._watchdog_aktif = True
            self.all_stop()
            self.get_logger().error(
                'Watchdog: tidak ada pesan /thruster_command selama '
                f'{diam:.1f} detik — semua ESC berhenti')

    # ------------------------------------------------------------------

    def destroy_node(self):
        self.all_stop()
        # Matikan sinyal PWM setelah ESC menerima throttle berhenti.
        for pin in self.pin_esc.values():
            self.pi.set_servo_pulsewidth(pin, 0)
        self.pi.stop()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = EscOperatorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
