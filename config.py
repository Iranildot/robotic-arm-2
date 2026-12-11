from pathlib import Path

BASE_DIR = Path(__file__).parent
ICONS_DIR = BASE_DIR / "icons"
DEFAULT_MOTIONS_FILE = BASE_DIR / "motions.json"

SERIAL_BAUDRATE = 115200
SEND_INTERVAL_MS = 40
POLL_PORTS_MS = 2000
READ_SERIAL_MS = 25

# Pausa para o braço alcançar a posição inicial gravada antes de iniciar/repetir o loop
START_POSITION_DELAY_MS = 350

# Tamanho fixo e padronizado para todos os botões direcionais
MOVE_BTN_SIZE = 52
BTN_IDLE_COLOR = "#2D333F"
BTN_ACTIVE_COLOR = "#2563EB"

INITIAL_SCALE = 1.05
SCALE_OPTIONS = [
    ("90%", 0.90),
    ("100%", 1.00),
    ("115%", 1.15),
    ("130%", 1.30),
]

# Limites livres de 0° a 180° por padrão, configuráveis na interface
SERVO_SPECS = [
    {"key": "open_close",       "label": "GRIPPER (A/D)", "min": 0, "max": 180, "init": 90},
    {"key": "up_down",          "label": "UP / DOWN (W/S)", "min": 0, "max": 180, "init": 90},
    {"key": "left_right",       "label": "BASE (L/R)",      "min": 0, "max": 180, "init": 90},
    {"key": "forward_backward", "label": "REACH (UP/DN)",   "min": 0, "max": 180, "init": 90},
]