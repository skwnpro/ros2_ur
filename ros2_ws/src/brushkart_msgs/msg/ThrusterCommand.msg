# ThrusterCommand.msg
# Perintah throttle ESC dari command_gateway_node ke esc_operator_node.
#
# Nilai tiap thruster adalah throttle ternormalisasi satu arah:
#   0.0 = berhenti
#   1.0 = throttle penuh
# esc_operator_node menerjemahkannya menjadi pulsa servo PWM
# (bawaan 1000..2000 mikrodetik) untuk ESC.

std_msgs/Header header

float32 thruster_1
float32 thruster_2
float32 thruster_3
float32 thruster_4

# true = e-stop aktif; esc_operator_node wajib mengembalikan
# semua ESC ke throttle berhenti tanpa kecuali.
bool estop
