from typing import Optional
import serial
import serial.tools.list_ports


class SerialConnection:
    def __init__(self) -> None:
        self.available_ports: dict[str, list[str]] = {
            "ports": [],
            "descriptions": [],
            "IDs": [],
        }

    def check_available_ports(self) -> dict[str, list[str]]:
        ports = serial.tools.list_ports.comports()
        self.available_ports = {
            "ports": [],
            "descriptions": [],
            "IDs": [],
        }

        for port, description, hwid in sorted(ports):
            if port not in self.available_ports["ports"]:
                self.available_ports["ports"].append(port)
                self.available_ports["descriptions"].append(description)
                self.available_ports["IDs"].append(hwid)

        return self.available_ports

    def start(
        self, serial_port: str, baudrate: int = 115200, timeout: float = 0.1
    ) -> Optional[serial.Serial]:
        if not serial_port:
            return None
        try:
            return serial.Serial(serial_port, baudrate=baudrate, timeout=timeout)
        except serial.SerialException:
            return None

    def end(self, connected_device: Optional[serial.Serial]) -> None:
        if connected_device is not None and connected_device.is_open:
            connected_device.close()