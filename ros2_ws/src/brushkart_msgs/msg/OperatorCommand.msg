# OperatorCommand.msg
# Perintah operator dari ground station ke robot.
# Diterbitkan joystick_interface_node, dibaca command_gateway_node.
#
# KONVENSI ARAH (sumber kebenaran — jangan diubah sepihak):
#   drive    > 0 = maju        (stick kiri ke atas)
#   steering > 0 = belok kanan (stick kiri ke kanan)
# Nilai drive/steering dalam rentang -1.0 .. 1.0.

std_msgs/Header header

# Gerak utama hidrolik
float32 drive
float32 steering

# Brush — SA, switch 2 posisi (bawah = ON)
bool brush_enable

# Emergency stop — SE, switch latching. Prioritas tertinggi:
# selama true, semua output wajib mati.
bool estop

# Thruster ESC x4 — throttle analog satu arah, 0.0 = berhenti,
# 1.0 = throttle penuh. Peta stick kanan -> thruster ada di
# joystick_interface_node. thruster_assist (SF, pushbutton momentary)
# adalah tombol pengaman: ESC hanya boleh berputar selama tombol
# ini ditahan.
bool thruster_assist
float32 thruster_1
float32 thruster_2
float32 thruster_3
float32 thruster_4

# Mode operasi — SB, switch 3 posisi.
uint8 MODE_OFF=0
uint8 MODE_MANUAL=1
uint8 MODE_AUTO=2
uint8 mode
