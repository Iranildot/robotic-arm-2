import time
import tkinter as tk
from tkinter import filedialog
from typing import Any
import customtkinter as ctk
from PIL import Image

from config import (
    BTN_ACTIVE_COLOR,
    BTN_IDLE_COLOR,
    ICONS_DIR,
    INITIAL_SCALE,
    MOVE_BTN_SIZE,
    POLL_PORTS_MS,
    READ_SERIAL_MS,
    SCALE_OPTIONS,
    SEND_INTERVAL_MS,
    SERIAL_BAUDRATE,
    SERVO_SPECS,
    START_POSITION_DELAY_MS,
)
from motion_store import MotionStore
from serial_connection import SerialConnection
from sequencer_window import SequencerWindow

ctk.set_appearance_mode("dark")
ctk.set_widget_scaling(INITIAL_SCALE)


class App(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.configure(fg_color="#121417")
        self.title("Robotic arm app — Motion Controller")
        self.geometry("630x650")
        self.minsize(540, 520)
        self.resizable(True, True)

        self.serial_connection = SerialConnection()
        self.motion_store = MotionStore()
        self.arduino = None

        self.current_scale = INITIAL_SCALE
        self.active_key: str | None = None
        self.highlighted_key: str | None = None
        self.alert_dialog: ctk.CTkToplevel | None = None
        self.rename_dialog: ctk.CTkToplevel | None = None
        self.sequencer_win: SequencerWindow | None = None
        self.rx_buffer = ""
        self.last_done_tag: str | None = None

        # Limites ativos por servo (0° a 180°) e ângulos atuais
        self.servo_bounds: dict[str, list[int]] = {
            s["key"]: [s["min"], s["max"]] for s in SERVO_SPECS
        }
        self.servo_current_angles: dict[str, int] = {
            s["key"]: s["init"] for s in SERVO_SPECS
        }
        self.min_entries: dict[str, ctk.CTkEntry] = {}
        self.max_entries: dict[str, ctk.CTkEntry] = {}
        self.range_labels: dict[str, ctk.CTkLabel] = {}

        # Estado de gravação
        self.is_recording = False
        self.recorded_steps: list[dict[str, Any]] = []
        self.record_start_angles: dict[str, int] = {}
        self.last_record_ts: float | None = None

        # Estado de execução (playback)
        self.selected_seq_id: int | None = None
        self.is_playing = False
        self.play_seq: dict[str, Any] | None = None
        self.play_loop_idx = 0
        self.play_step_idx = 0
        self.play_target_loops: int | None = 1
        self.play_timer_id: str | None = None

        self.angle_value_labels: dict[str, ctk.CTkLabel] = {}
        self.angle_progress_bars: dict[str, ctk.CTkProgressBar] = {}

        self.icon_usb_off = self._load_icon("usb_off.png", (18, 18))
        self.icon_usb_on = self._load_icon("usb.png", (18, 18))
        self.icon_settings = self._load_icon("settings.png", (18, 18))
        self.icon_eef = self._load_icon("end_effector.png", (34, 34))
        self.icon_rotate = self._load_icon("rotate.png", (34, 34))
        self.icon_forward = self._load_icon("forward.png", (24, 24))
        self.icon_backward = self._load_icon("backward.png", (24, 24))
        self.icon_left = self._load_icon("left.png", (24, 24))
        self.icon_right = self._load_icon("right.png", (24, 24))

        self._build_menu_bar()
        self._build_controller_window()
        self._bind_controls()

        for spec in SERVO_SPECS:
            self.update_angle_display(spec["key"], spec["init"])

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.check_devices()
        self.after(SEND_INTERVAL_MS, self.continuous_send_loop)
        self.after(READ_SERIAL_MS, self.read_serial_loop)

    def _load_icon(self, filename: str, size: tuple[int, int]) -> ctk.CTkImage | None:
        path = ICONS_DIR / filename
        if not path.exists():
            return None
        return ctk.CTkImage(light_image=Image.open(path), size=size)

    def _make_move_button(
        self,
        parent: ctk.CTkFrame,
        text: str = "",
        icon: ctk.CTkImage | None = None,
    ) -> ctk.CTkButton:
        return ctk.CTkButton(
            parent,
            text=text,
            image=icon,
            width=MOVE_BTN_SIZE,
            height=MOVE_BTN_SIZE,
            corner_radius=10,
            font=("helvetica", 16, "bold"),
            fg_color=BTN_IDLE_COLOR,
            hover_color=BTN_ACTIVE_COLOR,
        )

    def _sequencer_open(self) -> bool:
        return self.sequencer_win is not None and self.sequencer_win.winfo_exists()

    def on_sequencer_closed(self) -> None:
        self.sequencer_win = None

    @staticmethod
    def _key_to_axis_delta(key: str, step: int) -> tuple[str | None, int]:
        mapping = {
            "W": ("up_down", +step),
            "S": ("up_down", -step),
            "A": ("open_close", -step),
            "D": ("open_close", +step),
            "UP": ("forward_backward", +step),
            "DOWN": ("forward_backward", -step),
            "LEFT": ("left_right", +step),
            "RIGHT": ("left_right", -step),
        }
        return mapping.get(key.upper(), (None, 0))

    # ------------------------------------------------------------------
    # MENU SUPERIOR (ARQUIVOS DE SEQUÊNCIA & ESCALA)
    # ------------------------------------------------------------------
    def _build_menu_bar(self) -> None:
        menubar = tk.Menu(self, tearoff=0)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="New Sequence File...", command=self.new_sequence_file)
        file_menu.add_command(label="Open Sequence File...", command=self.open_sequence_file)
        file_menu.add_command(label="Save Sequence File As...", command=self.save_sequence_file_as)
        menubar.add_cascade(label="File", menu=file_menu)

        scale_menu = tk.Menu(menubar, tearoff=0)
        for label, factor in SCALE_OPTIONS:
            scale_menu.add_command(
                label=f"Scale {label}",
                command=lambda s=factor: self.set_ui_scale(s),
            )
        menubar.add_cascade(label="Scale", menu=scale_menu)

        self.configure(menu=menubar)

    def set_ui_scale(self, scale: float) -> None:
        self.current_scale = scale
        ctk.set_widget_scaling(scale)

    def new_sequence_file(self) -> None:
        if self.is_playing:
            self.stop_playback()

        file_path = filedialog.asksaveasfilename(
            parent=self,
            title="Create New Sequence File",
            initialdir=str(self.motion_store.storage_path.parent),
            initialfile="new_sequences.json",
            defaultextension=".json",
            filetypes=[("JSON Sequence Files", "*.json"), ("All Files", "*.*")],
        )
        if not file_path:
            return

        self.motion_store.new_file(file_path)
        self.selected_seq_id = None
        if self._sequencer_open():
            self.sequencer_win.update_file_label()
            self.sequencer_win.refresh_sequence_list()

    def open_sequence_file(self) -> None:
        if self.is_playing:
            self.stop_playback()

        file_path = filedialog.askopenfilename(
            parent=self,
            title="Open Sequence File",
            initialdir=str(self.motion_store.storage_path.parent),
            filetypes=[("JSON Sequence Files", "*.json"), ("All Files", "*.*")],
        )
        if not file_path:
            return

        self.motion_store.load_file(file_path, create_if_missing=False)
        self.selected_seq_id = (
            self.motion_store.sequences[0]["id"] if self.motion_store.sequences else None
        )
        if self._sequencer_open():
            self.sequencer_win.update_file_label()
            self.sequencer_win.refresh_sequence_list()

    def save_sequence_file_as(self) -> None:
        file_path = filedialog.asksaveasfilename(
            parent=self,
            title="Save Sequence File As",
            initialdir=str(self.motion_store.storage_path.parent),
            initialfile=self.motion_store.storage_path.name,
            defaultextension=".json",
            filetypes=[("JSON Sequence Files", "*.json"), ("All Files", "*.*")],
        )
        if not file_path:
            return

        self.motion_store.save(file_path)
        if self._sequencer_open():
            self.sequencer_win.update_file_label()
            self.sequencer_win.refresh_sequence_list()

    # ------------------------------------------------------------------
    # LIMITES POR SERVOMOTOR (0° A 180°)
    # ------------------------------------------------------------------
    def apply_servo_bounds(self) -> None:
        for spec in SERVO_SPECS:
            key = spec["key"]
            min_entry = self.min_entries.get(key)
            max_entry = self.max_entries.get(key)
            if min_entry is None or max_entry is None:
                continue

            try:
                min_val = int(min_entry.get().strip())
                max_val = int(max_entry.get().strip())
            except ValueError:
                continue

            min_val = max(0, min(180, min_val))
            max_val = max(0, min(180, max_val))
            if min_val > max_val:
                min_val, max_val = max_val, min_val

            self.servo_bounds[key] = [min_val, max_val]
            min_entry.delete(0, "end")
            min_entry.insert(0, str(min_val))
            max_entry.delete(0, "end")
            max_entry.insert(0, str(max_val))

            if key in self.range_labels:
                self.range_labels[key].configure(text=f"{min_val}°–{max_val}°")

            self.update_angle_display(key, self.servo_current_angles.get(key, min_val))

        self.send_bounds_to_arduino()

    def reset_full_range_bounds(self) -> None:
        for spec in SERVO_SPECS:
            key = spec["key"]
            self.servo_bounds[key] = [0, 180]
            if key in self.min_entries:
                self.min_entries[key].delete(0, "end")
                self.min_entries[key].insert(0, "0")
            if key in self.max_entries:
                self.max_entries[key].delete(0, "end")
                self.max_entries[key].insert(0, "180")
            if key in self.range_labels:
                self.range_labels[key].configure(text="0°–180°")
            self.update_angle_display(key, self.servo_current_angles.get(key, 90))

        self.send_bounds_to_arduino()

    def send_bounds_to_arduino(self) -> None:
        if self.arduino is None or not self.arduino.is_open:
            return
        parts: list[str] = []
        for spec in SERVO_SPECS:
            min_a, max_a = self.servo_bounds[spec["key"]]
            parts.extend([str(min_a), str(max_a)])
        try:
            self.arduino.write(f"BOUNDS:{','.join(parts)}:".encode("ascii"))
        except Exception:
            self._handle_disconnect()

    # ------------------------------------------------------------------
    # JANELA PRINCIPAL: MOTION CONTROLLER
    # ------------------------------------------------------------------
    def _build_controller_window(self) -> None:
        self.columnconfigure((0, 1), weight=1)
        self.rowconfigure(0, weight=0)
        self.rowconfigure(1, weight=0)
        self.rowconfigure(2, weight=1)
        self.rowconfigure(3, weight=0)

        top_row = ctk.CTkFrame(self, fg_color="transparent")
        top_row.grid(row=0, column=0, columnspan=2, padx=10, pady=(10, 6), sticky="EW")
        top_row.columnconfigure((0, 1), weight=1)

        ard_card = ctk.CTkFrame(top_row, fg_color="#1E2229", corner_radius=10)
        ard_card.grid(row=0, column=0, padx=(0, 5), sticky="NSEW")
        ard_card.columnconfigure(1, weight=1)

        self.connected_arduino_label = ctk.CTkLabel(
            ard_card,
            text="ARDUINO CONTROLS",
            font=("helvetica", 13, "bold"),
            text_color="#F3F4F6",
            compound="right",
            image=self.icon_usb_off,
        )
        self.connected_arduino_label.grid(
            row=0, column=0, padx=10, pady=(8, 4), columnspan=2, sticky="W"
        )

        self.usb_status_dot = ctk.CTkLabel(
            ard_card,
            text="● Disconnected",
            text_color="#EF4444",
            font=("helvetica", 12, "bold"),
        )
        self.usb_status_dot.grid(row=1, column=0, padx=10, pady=(2, 10), sticky="W")

        self.arduino_board_combobox = ctk.CTkComboBox(
            ard_card,
            values=[],
            width=125,
            height=28,
            font=("helvetica", 12),
            dropdown_font=("helvetica", 12),
            state="readonly",
            command=self.connect_arduino,
        )
        self.arduino_board_combobox.grid(row=1, column=1, padx=(0, 10), pady=(2, 10), sticky="E")
        self.arduino_board_combobox.set("")

        step_card = ctk.CTkFrame(top_row, fg_color="#1E2229", corner_radius=10)
        step_card.grid(row=0, column=1, padx=(5, 0), sticky="NSEW")
        step_card.columnconfigure(1, weight=1)

        ctk.CTkLabel(
            step_card,
            text="SERVOS SETTINGS",
            font=("helvetica", 13, "bold"),
            text_color="#F3F4F6",
            compound="right",
            image=self.icon_settings,
        ).grid(row=0, column=0, padx=10, pady=(8, 4), columnspan=2, sticky="W")

        ctk.CTkLabel(
            step_card, text="Angle Step:", text_color="#D1D5DB", font=("helvetica", 12)
        ).grid(row=1, column=0, padx=10, pady=(2, 10), sticky="W")

        self.angle_step_combobox = ctk.CTkComboBox(
            step_card,
            values=["1°", "2°", "3°", "5°"],
            width=125,
            height=28,
            font=("helvetica", 12),
            dropdown_font=("helvetica", 12),
            state="readonly",
        )
        self.angle_step_combobox.grid(row=1, column=1, padx=(0, 10), pady=(2, 10), sticky="E")
        self.angle_step_combobox.set("2°")

        angles_card = ctk.CTkFrame(self, fg_color="#1E2229", corner_radius=10)
        angles_card.grid(row=1, column=0, columnspan=2, padx=10, pady=4, sticky="EW")
        angles_card.columnconfigure((0, 1), weight=1)

        angles_header = ctk.CTkFrame(angles_card, fg_color="transparent")
        angles_header.grid(row=0, column=0, columnspan=2, padx=10, pady=(8, 4), sticky="EW")
        angles_header.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            angles_header,
            text="SERVO ANGLES & LIMITS (0°–180°)",
            font=("helvetica", 12, "bold"),
            text_color="#F3F4F6",
        ).grid(row=0, column=0, sticky="W")

        ctk.CTkButton(
            angles_header,
            text="0–180° Free",
            height=24,
            width=84,
            font=("helvetica", 11, "bold"),
            fg_color="#374151",
            hover_color="#4B5563",
            command=self.reset_full_range_bounds,
        ).grid(row=0, column=1, padx=(0, 6))

        ctk.CTkButton(
            angles_header,
            text="Apply Limits",
            height=24,
            width=92,
            font=("helvetica", 11, "bold"),
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self.apply_servo_bounds,
        ).grid(row=0, column=2)

        for idx, spec in enumerate(SERVO_SPECS):
            key = spec["key"]
            min_init, max_init = self.servo_bounds[key]
            r = (idx // 2) + 1
            c = idx % 2

            item = ctk.CTkFrame(angles_card, fg_color="#262B34", corner_radius=8)
            item.grid(
                row=r,
                column=c,
                padx=(10 if c == 0 else 5, 5 if c == 0 else 10),
                pady=(0, 6),
                sticky="EW",
            )
            item.columnconfigure(0, weight=1)

            top = ctk.CTkFrame(item, fg_color="transparent")
            top.grid(row=0, column=0, padx=8, pady=(4, 1), sticky="EW")
            top.columnconfigure(0, weight=1)

            ctk.CTkLabel(
                top, text=spec["label"], font=("helvetica", 10, "bold"), text_color="#E5E7EB"
            ).grid(row=0, column=0, sticky="W")

            val_lbl = ctk.CTkLabel(
                top, text=f"{spec['init']}°", font=("helvetica", 11, "bold"), text_color="#4ADE80"
            )
            val_lbl.grid(row=0, column=1, sticky="E")
            self.angle_value_labels[key] = val_lbl

            bar = ctk.CTkProgressBar(
                item, height=7, corner_radius=4, fg_color="#14171C", progress_color="#22C55E"
            )
            bar.grid(row=1, column=0, padx=8, pady=(1, 3), sticky="EW")
            self.angle_progress_bars[key] = bar

            bounds_row = ctk.CTkFrame(item, fg_color="transparent")
            bounds_row.grid(row=2, column=0, padx=8, pady=(0, 5), sticky="EW")

            ctk.CTkLabel(
                bounds_row, text="Min:", font=("helvetica", 10), text_color="#9CA3AF"
            ).grid(row=0, column=0, padx=(0, 2))

            min_e = ctk.CTkEntry(
                bounds_row, width=40, height=22, justify="center", font=("helvetica", 10), fg_color="#1A1E25"
            )
            min_e.insert(0, str(min_init))
            min_e.grid(row=0, column=1, padx=(0, 6))
            self.min_entries[key] = min_e

            ctk.CTkLabel(
                bounds_row, text="Max:", font=("helvetica", 10), text_color="#9CA3AF"
            ).grid(row=0, column=2, padx=(0, 2))

            max_e = ctk.CTkEntry(
                bounds_row, width=42, height=22, justify="center", font=("helvetica", 10), fg_color="#1A1E25"
            )
            max_e.insert(0, str(max_init))
            max_e.grid(row=0, column=3, padx=(0, 6))
            self.max_entries[key] = max_e

            rng_lbl = ctk.CTkLabel(
                bounds_row, text=f"{min_init}°–{max_init}°", font=("helvetica", 10), text_color="#9CA3AF"
            )
            rng_lbl.grid(row=0, column=4, sticky="E")
            self.range_labels[key] = rng_lbl

        pads_row = ctk.CTkFrame(self, fg_color="transparent")
        pads_row.grid(row=2, column=0, columnspan=2, padx=10, pady=4, sticky="NSEW")
        pads_row.columnconfigure((0, 1), weight=1)
        pads_row.rowconfigure(0, weight=1)

        eef_card = ctk.CTkFrame(pads_row, fg_color="#1E2229", corner_radius=10)
        eef_card.grid(row=0, column=0, padx=(0, 5), sticky="NSEW")
        eef_card.columnconfigure(0, weight=1)
        eef_card.rowconfigure(1, weight=1)

        ctk.CTkLabel(
            eef_card,
            text="END EFFECTOR / GRIPPER",
            font=("helvetica", 12, "bold"),
            text_color="#F3F4F6",
        ).grid(row=0, column=0, padx=10, pady=(8, 2), sticky="W")

        pad1 = ctk.CTkFrame(eef_card, fg_color="transparent")
        pad1.grid(row=1, column=0, pady=4)

        self.up_button = self._make_move_button(pad1, text="W")
        self.up_button.grid(row=0, column=1, pady=3)

        self.open_button = self._make_move_button(pad1, text="A")
        self.open_button.grid(row=1, column=0, padx=4)

        ctk.CTkLabel(
            pad1, text="", image=self.icon_eef, width=MOVE_BTN_SIZE, height=MOVE_BTN_SIZE
        ).grid(row=1, column=1, padx=2)

        self.close_button = self._make_move_button(pad1, text="D")
        self.close_button.grid(row=1, column=2, padx=4)

        self.down_button = self._make_move_button(pad1, text="S")
        self.down_button.grid(row=2, column=1, pady=3)

        rot_card = ctk.CTkFrame(pads_row, fg_color="#1E2229", corner_radius=10)
        rot_card.grid(row=0, column=1, padx=(5, 0), sticky="NSEW")
        rot_card.columnconfigure(0, weight=1)
        rot_card.rowconfigure(1, weight=1)

        ctk.CTkLabel(
            rot_card,
            text="ARM ROTATION / REACH",
            font=("helvetica", 12, "bold"),
            text_color="#F3F4F6",
        ).grid(row=0, column=0, padx=10, pady=(8, 2), sticky="W")

        pad2 = ctk.CTkFrame(rot_card, fg_color="transparent")
        pad2.grid(row=1, column=0, pady=4)

        self.forward_button = self._make_move_button(pad2, icon=self.icon_forward)
        self.forward_button.grid(row=0, column=1, pady=3)

        self.left_button = self._make_move_button(pad2, icon=self.icon_left)
        self.left_button.grid(row=1, column=0, padx=4)

        ctk.CTkLabel(
            pad2, text="", image=self.icon_rotate, width=MOVE_BTN_SIZE, height=MOVE_BTN_SIZE
        ).grid(row=1, column=1, padx=2)

        self.right_button = self._make_move_button(pad2, icon=self.icon_right)
        self.right_button.grid(row=1, column=2, padx=4)

        self.backward_button = self._make_move_button(pad2, icon=self.icon_backward)
        self.backward_button.grid(row=2, column=1, pady=3)

        self.key_to_button = {
            "W": self.up_button,
            "A": self.open_button,
            "D": self.close_button,
            "S": self.down_button,
            "UP": self.forward_button,
            "LEFT": self.left_button,
            "RIGHT": self.right_button,
            "DOWN": self.backward_button,
        }

        footer = ctk.CTkFrame(self, fg_color="#1E2229", corner_radius=10)
        footer.grid(row=3, column=0, columnspan=2, padx=10, pady=(4, 10), sticky="EW")
        footer.columnconfigure(0, weight=1)

        self.active_key_badge = ctk.CTkLabel(
            footer,
            text="Active Input: —",
            font=("helvetica", 12, "bold"),
            text_color="#9CA3AF",
        )
        self.active_key_badge.grid(row=0, column=0, padx=10, pady=8, sticky="W")

        self.open_sequencer_btn = ctk.CTkButton(
            footer,
            text="● Motion Recorder & Sequencer",
            height=34,
            font=("helvetica", 12, "bold"),
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self.open_sequencer_window,
        )
        self.open_sequencer_btn.grid(row=0, column=1, padx=(6, 10), pady=8, sticky="E")

    def open_sequencer_window(self) -> None:
        if self._sequencer_open():
            self.sequencer_win.focus()
            return
        self.sequencer_win = SequencerWindow(self)

    # ------------------------------------------------------------------
    # GRAVAÇÃO, RENOMEAÇÃO, EXCLUSÃO & REPRODUÇÃO
    # ------------------------------------------------------------------
    def toggle_recording(self) -> None:
        if self.is_recording:
            self.stop_and_save_recording()
        else:
            self.start_recording()

    def start_recording(self) -> None:
        if self.is_playing:
            self.stop_playback()

        self.is_recording = True
        self.recorded_steps = []
        self.record_start_angles = dict(self.servo_current_angles)
        self.last_record_ts = time.monotonic()

        if self._sequencer_open():
            self.sequencer_win.sync_recording_state()

    def stop_and_save_recording(self) -> None:
        if not self.is_recording:
            return

        self.is_recording = False
        self.last_record_ts = None

        if not self.recorded_steps:
            self.record_start_angles = {}
            if self._sequencer_open():
                self.sequencer_win.sync_recording_state()
                self.sequencer_win.set_playback_status("No moves captured", "#9CA3AF")
            return

        custom_name = (
            self.sequencer_win.get_sequence_name_input()
            if self._sequencer_open()
            else ""
        )
        created = self.motion_store.create(
            custom_name,
            self.recorded_steps,
            start_angles=self.record_start_angles,
        )
        self.selected_seq_id = created["id"]
        self.recorded_steps = []
        self.record_start_angles = {}

        if self._sequencer_open():
            self.sequencer_win.clear_sequence_name_input()
            self.sequencer_win.sync_recording_state()
            self.sequencer_win.set_saved_message(created["name"], created["step_count"])
            self.sequencer_win.refresh_sequence_list()

    def open_rename_dialog(self, seq_id: int) -> None:
        seq = self.motion_store.get_by_id(seq_id)
        if seq is None:
            return

        if self.rename_dialog is not None and self.rename_dialog.winfo_exists():
            self.rename_dialog.destroy()

        parent = self.sequencer_win if self._sequencer_open() else self
        dlg = ctk.CTkToplevel(parent)
        dlg.title("Rename Sequence")
        dlg.geometry("350x155")
        dlg.minsize(300, 145)
        dlg.resizable(True, True)
        dlg.attributes("-topmost", True)
        dlg.configure(fg_color="#1E2229")
        dlg.columnconfigure(0, weight=1)
        self.rename_dialog = dlg

        ctk.CTkLabel(
            dlg, text="New sequence name:", font=("helvetica", 12, "bold"), text_color="#F3F4F6"
        ).grid(row=0, column=0, padx=16, pady=(14, 6), sticky="W")

        entry = ctk.CTkEntry(
            dlg, height=30, font=("helvetica", 12), fg_color="#252A34", border_color="#374151"
        )
        entry.insert(0, seq["name"])
        entry.select_range(0, "end")
        entry.focus()
        entry.grid(row=1, column=0, padx=16, pady=(0, 12), sticky="EW")

        def _confirm(_e=None) -> None:
            if self.motion_store.rename(seq_id, entry.get()) and self._sequencer_open():
                self.sequencer_win.refresh_sequence_list()
            dlg.destroy()

        entry.bind("<Return>", _confirm)

        btns = ctk.CTkFrame(dlg, fg_color="transparent")
        btns.grid(row=2, column=0, padx=16, pady=(0, 12), sticky="E")

        ctk.CTkButton(
            btns, text="Cancel", width=76, height=30, font=("helvetica", 12), fg_color="#374151", command=dlg.destroy
        ).grid(row=0, column=0, padx=(0, 6))

        ctk.CTkButton(
            btns, text="Save", width=76, height=30, font=("helvetica", 12, "bold"), fg_color="#2563EB", command=_confirm
        ).grid(row=0, column=1)

    def delete_sequence(self, seq_id: int) -> None:
        if self.is_playing and self.play_seq and self.play_seq.get("id") == seq_id:
            self.stop_playback()

        self.motion_store.delete(seq_id)
        if self.selected_seq_id == seq_id:
            self.selected_seq_id = None
            if self._sequencer_open():
                self.sequencer_win.set_playback_status("Select a sequence to run", "#9CA3AF")

        if self._sequencer_open():
            self.sequencer_win.refresh_sequence_list()

    def play_single_sequence(self, seq_id: int) -> None:
        self.selected_seq_id = seq_id
        if self._sequencer_open():
            self.sequencer_win.refresh_sequence_list()
        self._begin_playback(seq_id=seq_id, target_loops=1)

    def start_configured_playback(self) -> None:
        target_loops = (
            self.sequencer_win.get_target_loops() if self._sequencer_open() else 1
        )
        self._begin_playback(seq_id=self.selected_seq_id, target_loops=target_loops)

    def _send_target_angles(self, target_angles: dict[str, Any] | None) -> None:
        if not target_angles:
            return

        vals: list[str] = []
        for spec in SERVO_SPECS:
            key = spec["key"]
            min_a, max_a = self.servo_bounds.get(key, [0, 180])
            raw_angle = int(target_angles.get(key, self.servo_current_angles.get(key, 90)))
            clamped = max(min_a, min(max_a, raw_angle))
            vals.append(str(clamped))
            self.update_angle_display(key, clamped)

        if self.arduino is None or not self.arduino.is_open:
            return
        try:
            self.arduino.write(f"SET_ANGLES:{','.join(vals)}:".encode("ascii"))
        except Exception:
            self._handle_disconnect()

    def _begin_playback(self, seq_id: int | None, target_loops: int | None) -> None:
        if self.is_recording:
            self.stop_and_save_recording()

        seq = self.motion_store.get_by_id(seq_id or -1)
        if seq is None:
            query = self.sequencer_win.get_search_query() if self._sequencer_open() else ""
            items = self.motion_store.search(query)
            if not items:
                self.show_alert("NO RECORDED SEQUENCE AVAILABLE")
                return
            seq = items[0]
            self.selected_seq_id = seq["id"]
            if self._sequencer_open():
                self.sequencer_win.refresh_sequence_list()

        steps = seq.get("steps") or []
        if not steps:
            self.show_alert("SEQUENCE HAS NO STEPS")
            return

        self.active_key = None
        self._set_visual_key_feedback(None)

        self.is_playing = True
        self.play_seq = seq
        self.play_loop_idx = 0
        self.play_step_idx = 0
        self.play_target_loops = target_loops

        if self._sequencer_open():
            self.sequencer_win.sync_playback_state()
            self.sequencer_win.set_playback_status(
                f"Moving '{seq['name']}' to start position...",
                "#38BDF8",
            )

        self._send_target_angles(seq.get("start_angles"))
        self._schedule_next_playback_step(delay_ms=START_POSITION_DELAY_MS)

    def stop_playback(self) -> None:
        self.is_playing = False
        self.play_target_loops = None
        if self.play_timer_id is not None:
            try:
                self.after_cancel(self.play_timer_id)
            except Exception:
                pass
            self.play_timer_id = None

        self._set_visual_key_feedback(None)

        if self._sequencer_open():
            self.sequencer_win.sync_playback_state()
            self.sequencer_win.set_playback_status("Playback stopped", "#9CA3AF")

    def _schedule_next_playback_step(self, delay_ms: int) -> None:
        if not self.is_playing:
            return
        self.play_timer_id = self.after(max(10, delay_ms), self._execute_playback_step)

    def _execute_playback_step(self) -> None:
        if not self.is_playing or not self.play_seq:
            return

        steps = self.play_seq.get("steps") or []
        if not steps:
            self.stop_playback()
            return

        target_loops = self.play_target_loops

        if target_loops is not None and self.play_loop_idx >= target_loops:
            finished_name = self.play_seq["name"]
            self.stop_playback()
            if self._sequencer_open():
                self.sequencer_win.set_playback_status(
                    f"Finished '{finished_name}' ({target_loops}x)",
                    "#4ADE80",
                )
            return

        step = steps[self.play_step_idx]
        key = str(step["key"])
        angle_step = str(step["step"])
        step_delay = max(20, int(step.get("delay_ms", SEND_INTERVAL_MS)))

        self._set_visual_key_feedback(key)

        step_angles = step.get("angles")
        if isinstance(step_angles, dict) and step_angles:
            self._send_target_angles(step_angles)
        else:
            self._write_serial_command(key, angle_step)

        if self._sequencer_open():
            loop_display = (
                f"Loop {self.play_loop_idx + 1}/∞"
                if target_loops is None
                else f"Loop {self.play_loop_idx + 1}/{target_loops}"
            )
            self.sequencer_win.set_playback_status(
                f"Playing '{self.play_seq['name']}' — {loop_display} (Action {self.play_step_idx + 1}/{len(steps)})",
                "#38BDF8",
            )

        self.play_step_idx += 1

        if self.play_step_idx < len(steps):
            self._schedule_next_playback_step(delay_ms=step_delay)
            return

        self.play_step_idx = 0
        self.play_loop_idx += 1

        if target_loops is not None and self.play_loop_idx >= target_loops:
            self._schedule_next_playback_step(delay_ms=step_delay)
            return

        self._send_target_angles(self.play_seq.get("start_angles"))
        self._schedule_next_playback_step(delay_ms=max(START_POSITION_DELAY_MS, step_delay))

    # ------------------------------------------------------------------
    # FEEDBACK VISUAL, TECLADO & SERIAL
    # ------------------------------------------------------------------
    def _set_visual_key_feedback(self, key: str | None) -> None:
        if self.highlighted_key and self.highlighted_key in self.key_to_button:
            self.key_to_button[self.highlighted_key].configure(fg_color=BTN_IDLE_COLOR)

        self.highlighted_key = key

        if key and key in self.key_to_button:
            self.key_to_button[key].configure(fg_color=BTN_ACTIVE_COLOR)
            mode_tag = " [SEQ]" if self.is_playing else (" [REC]" if self.is_recording else "")
            self.active_key_badge.configure(
                text=f"Active Input: {key}{mode_tag}",
                text_color="#38BDF8" if self.is_playing else "#4ADE80",
            )
        else:
            self.active_key_badge.configure(text="Active Input: —", text_color="#9CA3AF")

    def _bind_controls(self) -> None:
        self.bind_all("<KeyPress>", self.on_key_press, add="+")
        self.bind_all("<KeyRelease>", self.on_key_release, add="+")
        self.bind("<FocusOut>", lambda _e: self._stop_hold())

        for key, btn in self.key_to_button.items():
            btn.bind("<ButtonPress-1>", lambda _e, k=key: self._start_hold(k))
            btn.bind("<ButtonRelease-1>", lambda _e: self._stop_hold())

    def _is_typing_in_entry(self) -> bool:
        focused = self.focus_get()
        if focused is None:
            return False
        return focused.winfo_class() in ("Entry", "TEntry", "Text")

    def _normalize_key(self, event) -> str:
        ch = (event.char or "").upper()
        if ch in ("W", "A", "S", "D"):
            return ch
        return str(event.keysym or "").upper()

    def _start_hold(self, key: str) -> None:
        if self.is_playing:
            return
        if self.active_key != key:
            self.active_key = key
            self._set_visual_key_feedback(key)
            self.send_to_serial(key)

    def _stop_hold(self) -> None:
        if self.is_playing:
            return
        self.active_key = None
        self._set_visual_key_feedback(None)

    def continuous_send_loop(self) -> None:
        if not self.is_playing and self.active_key is not None:
            self.send_to_serial(self.active_key)
        self.after(SEND_INTERVAL_MS, self.continuous_send_loop)

    def on_key_press(self, event) -> None:
        if self.is_playing or self._is_typing_in_entry():
            return

        key = self._normalize_key(event)
        if key in self.key_to_button:
            self._set_visual_key_feedback(key)
            if self.active_key != key:
                self.active_key = key
                self.send_to_serial(key)

    def on_key_release(self, event) -> None:
        if self.is_playing or self._is_typing_in_entry():
            return

        key = self._normalize_key(event)
        if key in self.key_to_button:
            if self.active_key == key:
                self.active_key = None
            self._set_visual_key_feedback(None)

    def _write_serial_command(self, key: str, step_angle: str) -> None:
        if self.arduino is None or not self.arduino.is_open:
            return
        try:
            self.arduino.write(f"{key}:{step_angle}:".encode("ascii"))
        except Exception:
            self._handle_disconnect()

    def send_to_serial(self, key: str) -> None:
        step_angle = self.angle_step_combobox.get().replace("°", "").strip()
        if not step_angle:
            return

        step_int = int(step_angle)
        next_angles = dict(self.servo_current_angles)
        axis_key, delta = self._key_to_axis_delta(key, step_int)
        if axis_key is not None:
            min_a, max_a = self.servo_bounds.get(axis_key, [0, 180])
            cur = next_angles.get(axis_key, 90)
            next_angles[axis_key] = max(min_a, min(max_a, cur + delta))

        if self.is_recording:
            now = time.monotonic()
            delay_ms = (
                int((now - self.last_record_ts) * 1000)
                if self.last_record_ts is not None
                else SEND_INTERVAL_MS
            )
            self.last_record_ts = now
            self.recorded_steps.append({
                "key": key,
                "step": step_int,
                "delay_ms": max(15, min(delay_ms, 3000)),
                "angles": next_angles,
            })
            if self._sequencer_open():
                self.sequencer_win.sync_recording_state()

        self._write_serial_command(key, step_angle)

    def read_serial_loop(self) -> None:
        if self.arduino is not None and self.arduino.is_open:
            try:
                waiting = self.arduino.in_waiting
                if waiting > 0:
                    chunk = self.arduino.read(waiting).decode("ascii", errors="ignore")
                    self.rx_buffer += chunk
                    while "\n" in self.rx_buffer:
                        line, self.rx_buffer = self.rx_buffer.split("\n", 1)
                        self._parse_serial_line(line.strip())
            except Exception:
                self._handle_disconnect()

        self.after(READ_SERIAL_MS, self.read_serial_loop)

    def _parse_serial_line(self, line: str) -> None:
        if line.startswith("ANGLES:"):
            raw_vals = line.removeprefix("ANGLES:").split(",")
            if len(raw_vals) != len(SERVO_SPECS):
                return
            for spec, raw_val in zip(SERVO_SPECS, raw_vals):
                try:
                    self.update_angle_display(spec["key"], int(raw_val.strip()))
                except ValueError:
                    continue
            return

        if line.startswith("DONE:"):
            self.on_arduino_command_done(line.removeprefix("DONE:").strip())

    def on_arduino_command_done(self, tag: str) -> None:
        self.last_done_tag = tag

    def update_angle_display(self, key: str, angle: int) -> None:
        min_a, max_a = self.servo_bounds.get(key, [0, 180])
        clamped = max(min_a, min(max_a, angle))
        self.servo_current_angles[key] = clamped
        ratio = (clamped - min_a) / max(1, max_a - min_a)

        self.angle_value_labels[key].configure(text=f"{clamped}°")
        self.angle_progress_bars[key].set(ratio)

        at_edge = clamped == min_a or clamped == max_a
        self.angle_value_labels[key].configure(text_color="#FBBF24" if at_edge else "#4ADE80")
        self.angle_progress_bars[key].configure(progress_color="#F59E0B" if at_edge else "#22C55E")

    def _handle_disconnect(self) -> None:
        self.stop_playback()
        self.serial_connection.end(self.arduino)
        self.arduino = None
        self.active_key = None
        self._set_visual_key_feedback(None)
        self.rx_buffer = ""
        self.connected_arduino_label.configure(image=self.icon_usb_off)
        self.usb_status_dot.configure(text="● Disconnected", text_color="#EF4444")

    def connect_arduino(self, selected_port: str) -> None:
        self._handle_disconnect()
        conn = self.serial_connection.start(selected_port, baudrate=SERIAL_BAUDRATE)
        if conn is not None:
            self.after(1500, lambda c=conn: self._finish_connection(c))
        else:
            self.arduino_board_combobox.set("")
            self.show_alert("ARDUINO CONNECTION FAILED")

    def _finish_connection(self, conn) -> None:
        if conn is not None and conn.is_open:
            self.arduino = conn
            self.connected_arduino_label.configure(image=self.icon_usb_on)
            self.usb_status_dot.configure(text="● Connected", text_color="#22C55E")
            self.send_bounds_to_arduino()

    def check_devices(self) -> None:
        ports = self.serial_connection.check_available_ports()["ports"]
        self.arduino_board_combobox.configure(values=ports)
        current_port = self.arduino_board_combobox.get()
        if current_port and current_port not in ports:
            self.arduino_board_combobox.set("")
            self._handle_disconnect()
        self.after(POLL_PORTS_MS, self.check_devices)

    def show_alert(self, message: str) -> None:
        if self.alert_dialog is not None and self.alert_dialog.winfo_exists():
            self.alert_dialog.destroy()

        parent = self.sequencer_win if self._sequencer_open() else self
        dialog = ctk.CTkToplevel(parent)
        dialog.attributes("-topmost", True)
        dialog.geometry("+220+220")
        dialog.resizable(True, True)
        dialog.title("Alert")
        self.alert_dialog = dialog

        frame = ctk.CTkFrame(dialog, fg_color="#1E2229", corner_radius=8)
        frame.grid(row=0, column=0, sticky="NSEW")
        dialog.columnconfigure(0, weight=1)
        dialog.rowconfigure(0, weight=1)

        ctk.CTkLabel(
            frame, text=message, text_color="#F3F4F6", font=("helvetica", 12, "bold")
        ).grid(row=0, column=0, padx=28, pady=(20, 8))
        ctk.CTkButton(
            frame,
            text="OK",
            font=("helvetica", 12, "bold"),
            fg_color="#16A34A",
            hover_color="#15803D",
            command=dialog.destroy,
        ).grid(row=1, column=0, padx=28, pady=(4, 18), sticky="EW")

    def on_close(self) -> None:
        self.stop_playback()
        self.is_recording = False
        self.active_key = None
        self._handle_disconnect()
        if self._sequencer_open():
            self.sequencer_win.destroy()
            self.sequencer_win = None
        self.destroy()


if __name__ == "__main__":
    app = App()
    app.mainloop()