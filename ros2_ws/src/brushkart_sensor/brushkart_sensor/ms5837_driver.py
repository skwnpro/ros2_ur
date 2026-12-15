"""Driver MS5837-30BA (I2C 0x76) — tekanan, suhu, dan kedalaman.

Sensor ini adalah varian 0..30 bar absolut untuk pengukuran
kedalaman air. Rumus kompensasi orde pertama dan kedua mengikuti
datasheet TE Connectivity MS5837-30BA. Jangan memakai rumus ini
untuk MS5837-02BA atau keluarga MS5803 karena skala tekanannya
berbeda.

Kedalaman dihitung dari selisih tekanan absolut terhadap tekanan
permukaan. `sensor_node` mengkalibrasi tekanan permukaan dari
sampel awal, atau mengisinya dari parameter.
"""

import time

from smbus2 import SMBus


class MS5837Driver:
    """Baca MS5837-30BA melalui I2C bus 1."""

    ADDRESS = 0x76

    CMD_RESET = 0x1E
    CMD_CONVERT_D1_OSR_4096 = 0x48
    CMD_CONVERT_D2_OSR_4096 = 0x58
    CMD_ADC_READ = 0x00
    CMD_PROM_READ = 0xA0

    # Datasheet: konversi OSR 4096 selesai maksimum 10,05 ms.
    # Tunggu 20 ms agar ada margin terhadap variasi clock I2C.
    CONVERSION_WAIT_S = 0.02

    def __init__(self):
        self.bus = SMBus(1)

        # Nilai awal adalah tekanan atmosfer standar. sensor_node
        # menimpanya dengan kalibrasi permukaan atau parameter.
        self.surface_pressure_mbar = 1013.25

        # Air laut rata-rata. Untuk air tawar gunakan sekitar
        # 997 kg/m3 bila kedalaman perlu lebih akurat.
        self.fluid_density_kg_m3 = 1029.0

        try:
            self.bus.write_byte(self.ADDRESS, self.CMD_RESET)
            time.sleep(0.1)
            self.coefficients = self._read_prom()
        except Exception:
            self.bus.close()
            raise

    # ------------------------------------------------------------------
    # PROM dan CRC
    # ------------------------------------------------------------------

    def _read_prom(self):
        """Baca W0..W6, validasi CRC-4, lalu kembalikan C1..C6."""
        prom = []

        for index in range(7):
            command = self.CMD_PROM_READ + (index * 2)
            data = self.bus.read_i2c_block_data(
                self.ADDRESS,
                command,
                2,
            )
            prom.append((data[0] << 8) | data[1])

        crc_from_prom = prom[0] >> 12
        crc_calculated = self._crc4(prom)

        if crc_calculated != crc_from_prom:
            raise IOError(
                'CRC PROM MS5837-30BA tidak cocok: '
                f'PROM={crc_from_prom}, hitungan={crc_calculated}'
            )

        return prom[1:]

    @staticmethod
    def _crc4(prom):
        """Hitung CRC-4 PROM sesuai contoh datasheet."""
        words = list(prom) + [0]
        words[0] &= 0x0FFF

        remainder = 0
        for byte_index in range(16):
            word = words[byte_index // 2]

            if byte_index % 2 == 1:
                remainder ^= word & 0x00FF
            else:
                remainder ^= word >> 8

            for _ in range(8):
                if remainder & 0x8000:
                    remainder = ((remainder << 1) ^ 0x3000) & 0xFFFF
                else:
                    remainder = (remainder << 1) & 0xFFFF

        return (remainder >> 12) & 0x000F

    # ------------------------------------------------------------------
    # Konversi ADC
    # ------------------------------------------------------------------

    def _read_adc(self, convert_command):
        """Mulai konversi D1/D2 lalu baca hasil ADC 24 bit."""
        self.bus.write_byte(self.ADDRESS, convert_command)
        time.sleep(self.CONVERSION_WAIT_S)

        data = self.bus.read_i2c_block_data(
            self.ADDRESS,
            self.CMD_ADC_READ,
            3,
        )

        return (data[0] << 16) | (data[1] << 8) | data[2]

    def read_d1(self):
        """Baca D1: nilai digital tekanan mentah."""
        return self._read_adc(self.CMD_CONVERT_D1_OSR_4096)

    def read_d2(self):
        """Baca D2: nilai digital suhu mentah."""
        return self._read_adc(self.CMD_CONVERT_D2_OSR_4096)

    # ------------------------------------------------------------------
    # Kompensasi datasheet
    # ------------------------------------------------------------------

    @staticmethod
    def calculate(d1, d2, coefficients):
        """Ubah D1/D2 dan C1..C6 menjadi tekanan mbar dan suhu C."""
        c1, c2, c3, c4, c5, c6 = coefficients

        dt = d2 - (c5 * 256)
        temp = 2000 + (dt * c6 / 8388608)

        offset = (c2 * 65536) + ((c4 * dt) / 128)
        sensitivity = (c1 * 32768) + ((c3 * dt) / 256)

        # Kompensasi orde kedua MS5837-30BA.
        if temp < 2000:
            temp_correction = 3 * dt * dt / 8589934592
            offset_correction = 3 * (temp - 2000) ** 2 / 2
            sensitivity_correction = 5 * (temp - 2000) ** 2 / 8

            if temp < -1500:
                offset_correction += 7 * (temp + 1500) ** 2
                sensitivity_correction += 4 * (temp + 1500) ** 2
        else:
            temp_correction = 2 * dt * dt / 137438953472
            offset_correction = (temp - 2000) ** 2 / 16
            sensitivity_correction = 0

        temp -= temp_correction
        offset -= offset_correction
        sensitivity -= sensitivity_correction

        # Hasil sebelum dibagi 10 adalah tekanan dalam 0,1 mbar.
        pressure_mbar = (
            ((d1 * sensitivity / 2097152) - offset) / 8192
        ) / 10
        temperature_c = temp / 100

        return pressure_mbar, temperature_c

    # ------------------------------------------------------------------
    # Data siap pakai untuk sensor_node
    # ------------------------------------------------------------------

    def get_data(self):
        """Baca sensor dan kembalikan tekanan, suhu, serta kedalaman."""
        d1 = self.read_d1()
        d2 = self.read_d2()

        if d1 == 0 or d2 == 0:
            raise IOError(
                f'Hasil ADC MS5837-30BA kosong: D1={d1}, D2={d2}'
            )

        pressure_mbar, temperature_c = self.calculate(
            d1,
            d2,
            self.coefficients,
        )

        if not 0 <= pressure_mbar <= 30000:
            raise IOError(
                'Tekanan MS5837-30BA di luar range 0..30 bar: '
                f'{pressure_mbar:.1f} mbar'
            )

        if not -20 <= temperature_c <= 85:
            raise IOError(
                'Suhu MS5837-30BA di luar range -20..85 C: '
                f'{temperature_c:.2f} C'
            )

        pressure_delta_pa = (
            pressure_mbar - self.surface_pressure_mbar
        ) * 100
        depth_m = pressure_delta_pa / (
            self.fluid_density_kg_m3 * 9.80665
        )

        return {
            'pressure_mbar': pressure_mbar,
            'temperature_c': temperature_c,
            'depth_m': depth_m,
            'pressure_ok': True,
        }

    def close(self):
        """Tutup bus I2C."""
        self.bus.close()
