# RelayOperator.msg
# Perintah relay dari command_gateway_node ke relay_operator_node.
# Semua field boolean: true = relay MENYALA.
#
# Peta nomor relay -> nomor pin GPIO (BCM) hanya ada di
# relay_operator_node — file ini sengaja tidak menyebut pin.
# Thruster ESC tidak lewat message ini; lihat ThrusterCommand.msg.

bool relay1_brush
bool relay2_forward
bool relay3_retreat
bool relay4_left
bool relay5_right
bool relay6_light

# true = e-stop aktif; relay_operator_node wajib mematikan
# semua output tanpa kecuali.
bool estop
