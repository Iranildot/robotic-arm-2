from typing import TYPE_CHECKING
import customtkinter as ctk

if TYPE_CHECKING:
    from robotic_arm import App


class SequencerWindow(ctk.CTkToplevel):
    def __init__(self, app: "App") -> None:
        super().__init__(app)
        self.app = app
        self.sequence_row_widgets: list[ctk.CTkFrame] = []

        self.title("Robotic arm app — Motion Recorder & Sequencer")
        self.geometry("510x600")
        self.minsize(420, 460)
        self.resizable(True, True)
        self.configure(fg_color="#121417")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.protocol("WM_DELETE_WINDOW", self.close_window)

        self._build_ui()
        self.sync_recording_state()
        self.sync_playback_state()
        self.update_file_label()
        self.refresh_sequence_list()

    def _build_ui(self) -> None:
        # 1. RECORDING CONTROLS
        rec_box = ctk.CTkFrame(self, fg_color="#1E2229", corner_radius=10)
        rec_box.grid(row=0, column=0, padx=10, pady=(10, 6), sticky="EW")
        rec_box.columnconfigure(2, weight=1)

        ctk.CTkLabel(
            rec_box,
            text="RECORDING CONTROLS",
            font=("helvetica", 12, "bold"),
            text_color="#F3F4F6",
        ).grid(row=0, column=0, columnspan=4, padx=10, pady=(8, 4), sticky="W")

        self.rec_indicator_btn = ctk.CTkButton(
            rec_box,
            text="● REC",
            width=64,
            height=46,
            corner_radius=23,
            font=("helvetica", 12, "bold"),
            fg_color="#DC2626",
            hover_color="#B91C1C",
            command=self.app.toggle_recording,
        )
        self.rec_indicator_btn.grid(row=1, column=0, rowspan=2, padx=(10, 8), pady=(2, 10))

        ctk.CTkLabel(
            rec_box, text="Sequence Name:", font=("helvetica", 12), text_color="#E5E7EB"
        ).grid(row=1, column=1, padx=(0, 6), pady=3, sticky="W")

        self.seq_name_entry = ctk.CTkEntry(
            rec_box,
            placeholder_text="e.g. Pick up object_01",
            height=30,
            font=("helvetica", 12),
            fg_color="#252A34",
            border_color="#374151",
        )
        self.seq_name_entry.grid(row=1, column=2, padx=(0, 6), pady=3, sticky="EW")

        self.record_btn = ctk.CTkButton(
            rec_box,
            text="Record",
            width=74,
            height=30,
            font=("helvetica", 12, "bold"),
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self.app.start_recording,
        )
        self.record_btn.grid(row=1, column=3, padx=(0, 10), pady=3)

        self.rec_status_label = ctk.CTkLabel(
            rec_box,
            text="○ Idle (0 steps)",
            font=("helvetica", 11, "bold"),
            text_color="#9CA3AF",
        )
        self.rec_status_label.grid(row=2, column=1, columnspan=2, padx=(0, 6), pady=(2, 10), sticky="W")

        self.stop_save_btn = ctk.CTkButton(
            rec_box,
            text="Stop/Save",
            width=82,
            height=30,
            font=("helvetica", 11, "bold"),
            fg_color="#374151",
            hover_color="#4B5563",
            state="disabled",
            command=self.app.stop_and_save_recording,
        )
        self.stop_save_btn.grid(row=2, column=3, padx=(0, 10), pady=(2, 10))

        # 2. SEARCH & MANAGEMENT
        mgmt_box = ctk.CTkFrame(self, fg_color="#1E2229", corner_radius=10)
        mgmt_box.grid(row=1, column=0, padx=10, pady=4, sticky="NSEW")
        mgmt_box.columnconfigure(0, weight=1)
        mgmt_box.rowconfigure(3, weight=1)

        header_row = ctk.CTkFrame(mgmt_box, fg_color="transparent")
        header_row.grid(row=0, column=0, padx=10, pady=(8, 4), sticky="EW")
        header_row.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header_row,
            text="SEARCH & MANAGEMENT",
            font=("helvetica", 12, "bold"),
            text_color="#F3F4F6",
        ).grid(row=0, column=0, sticky="W")

        self.active_file_label = ctk.CTkLabel(
            header_row,
            text="",
            font=("helvetica", 11),
            text_color="#9CA3AF",
        )
        self.active_file_label.grid(row=0, column=1, sticky="E")

        file_bar = ctk.CTkFrame(mgmt_box, fg_color="transparent")
        file_bar.grid(row=1, column=0, padx=10, pady=(0, 6), sticky="EW")

        ctk.CTkButton(
            file_bar,
            text="New File",
            height=26,
            font=("helvetica", 11, "bold"),
            fg_color="#374151",
            hover_color="#4B5563",
            command=self.app.new_sequence_file,
        ).grid(row=0, column=0, padx=(0, 6))

        ctk.CTkButton(
            file_bar,
            text="Open File...",
            height=26,
            font=("helvetica", 11, "bold"),
            fg_color="#374151",
            hover_color="#4B5563",
            command=self.app.open_sequence_file,
        ).grid(row=0, column=1, padx=(0, 6))

        ctk.CTkButton(
            file_bar,
            text="Save As...",
            height=26,
            font=("helvetica", 11, "bold"),
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            command=self.app.save_sequence_file_as,
        ).grid(row=0, column=2)

        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_args: self.refresh_sequence_list())

        self.search_entry = ctk.CTkEntry(
            mgmt_box,
            textvariable=self.search_var,
            placeholder_text="🔍 Search recorded sequences...",
            height=30,
            font=("helvetica", 12),
            fg_color="#252A34",
            border_color="#374151",
        )
        self.search_entry.grid(row=2, column=0, padx=10, pady=(0, 6), sticky="EW")

        self.sequences_scroll = ctk.CTkScrollableFrame(
            mgmt_box, fg_color="#16191E", corner_radius=8
        )
        self.sequences_scroll.grid(row=3, column=0, padx=10, pady=(0, 10), sticky="NSEW")
        self.sequences_scroll.columnconfigure(0, weight=1)

        # 3. PLAYBACK CONFIGURATION
        play_box = ctk.CTkFrame(self, fg_color="#1E2229", corner_radius=10)
        play_box.grid(row=2, column=0, padx=10, pady=(4, 10), sticky="EW")
        play_box.columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(
            play_box,
            text="PLAYBACK CONFIGURATION",
            font=("helvetica", 12, "bold"),
            text_color="#F3F4F6",
        ).grid(row=0, column=0, columnspan=2, padx=10, pady=(8, 4), sticky="W")

        self.loop_mode_var = ctk.StringVar(value="fixed")

        fixed_row = ctk.CTkFrame(play_box, fg_color="transparent")
        fixed_row.grid(row=1, column=0, padx=(10, 4), pady=2, sticky="W")

        ctk.CTkRadioButton(
            fixed_row,
            text="Fixed loops:",
            variable=self.loop_mode_var,
            value="fixed",
            font=("helvetica", 12),
            text_color="#E5E7EB",
        ).grid(row=0, column=0)

        self.loops_count_entry = ctk.CTkEntry(
            fixed_row,
            width=46,
            height=26,
            justify="center",
            font=("helvetica", 12),
            fg_color="#252A34",
        )
        self.loops_count_entry.insert(0, "3")
        self.loops_count_entry.grid(row=0, column=1, padx=4)

        ctk.CTkLabel(
            fixed_row, text="times", font=("helvetica", 12), text_color="#9CA3AF"
        ).grid(row=0, column=2)

        ctk.CTkRadioButton(
            play_box,
            text="Continuous loop (until stop)",
            variable=self.loop_mode_var,
            value="infinite",
            font=("helvetica", 12),
            text_color="#E5E7EB",
        ).grid(row=1, column=1, padx=(4, 10), pady=2, sticky="E")

        self.run_btn = ctk.CTkButton(
            play_box,
            text="▶ RUN SEQUENCE",
            height=34,
            font=("helvetica", 12, "bold"),
            fg_color="#16A34A",
            hover_color="#15803D",
            command=self.app.start_configured_playback,
        )
        self.run_btn.grid(row=2, column=0, padx=(10, 5), pady=(6, 4), sticky="EW")

        self.stop_play_btn = ctk.CTkButton(
            play_box,
            text="■ STOP PLAYBACK",
            height=34,
            font=("helvetica", 12, "bold"),
            fg_color="#DC2626",
            hover_color="#B91C1C",
            state="disabled",
            command=self.app.stop_playback,
        )
        self.stop_play_btn.grid(row=2, column=1, padx=(5, 10), pady=(6, 4), sticky="EW")

        self.playback_status_label = ctk.CTkLabel(
            play_box,
            text="Select a sequence to run",
            font=("helvetica", 11),
            text_color="#9CA3AF",
        )
        self.playback_status_label.grid(
            row=3, column=0, columnspan=2, padx=10, pady=(2, 8), sticky="W"
        )

    def get_sequence_name_input(self) -> str:
        return self.seq_name_entry.get().strip()

    def clear_sequence_name_input(self) -> None:
        self.seq_name_entry.delete(0, "end")

    def get_search_query(self) -> str:
        return self.search_var.get()

    def get_target_loops(self) -> int | None:
        if self.loop_mode_var.get() == "infinite":
            return None
        try:
            return max(1, int(self.loops_count_entry.get().strip()))
        except ValueError:
            return 1

    def update_file_label(self) -> None:
        self.active_file_label.configure(
            text=f"File: {self.app.motion_store.storage_path.name}"
        )

    def sync_recording_state(self) -> None:
        if self.app.is_recording:
            self.record_btn.configure(state="disabled")
            self.stop_save_btn.configure(state="normal")
            self.rec_indicator_btn.configure(text="■ REC", fg_color="#991B1B")
            self.rec_status_label.configure(
                text=f"● Recording... ({len(self.app.recorded_steps)} steps)",
                text_color="#F87171",
            )
        else:
            self.record_btn.configure(state="normal")
            self.stop_save_btn.configure(state="disabled")
            self.rec_indicator_btn.configure(text="● REC", fg_color="#DC2626")
            self.rec_status_label.configure(
                text="○ Idle (0 steps)", text_color="#9CA3AF"
            )

    def set_saved_message(self, name: str, step_count: int) -> None:
        self.rec_status_label.configure(
            text=f"✓ Saved '{name}' ({step_count} steps)",
            text_color="#4ADE80",
        )

    def sync_playback_state(self) -> None:
        if self.app.is_playing:
            self.run_btn.configure(state="disabled")
            self.stop_play_btn.configure(state="normal")
        else:
            self.run_btn.configure(state="normal")
            self.stop_play_btn.configure(state="disabled")

    def set_playback_status(self, text: str, color: str = "#9CA3AF") -> None:
        self.playback_status_label.configure(text=text, text_color=color)

    def refresh_sequence_list(self) -> None:
        for widget in self.sequence_row_widgets:
            widget.destroy()
        self.sequence_row_widgets.clear()

        items = self.app.motion_store.search(self.get_search_query())
        if not items:
            empty_lbl = ctk.CTkLabel(
                self.sequences_scroll,
                text="No sequences found.",
                font=("helvetica", 12),
                text_color="#9CA3AF",
            )
            empty_lbl.grid(row=0, column=0, pady=16)
            self.sequence_row_widgets.append(empty_lbl)
            return

        for row_idx, seq in enumerate(items):
            seq_id = seq["id"]
            is_selected = seq_id == self.app.selected_seq_id

            row = ctk.CTkFrame(
                self.sequences_scroll,
                fg_color="#2A313D" if is_selected else "#232832",
                border_width=1,
                border_color="#3B82F6" if is_selected else "#2E3542",
                corner_radius=8,
            )
            row.grid(row=row_idx, column=0, pady=(0, 6), sticky="EW")
            row.columnconfigure(0, weight=1)

            info = ctk.CTkFrame(row, fg_color="transparent")
            info.grid(row=0, column=0, padx=8, pady=6, sticky="EW")
            info.columnconfigure(0, weight=1)

            ctk.CTkLabel(
                info,
                text=seq["name"],
                font=("helvetica", 12, "bold"),
                text_color="#F9FAFB",
                anchor="w",
            ).grid(row=0, column=0, sticky="W")

            ctk.CTkLabel(
                info,
                text=f"{seq['step_count']} steps • {seq['duration_s']}s • {seq['created_at']}",
                font=("helvetica", 10),
                text_color="#9CA3AF",
                anchor="w",
            ).grid(row=1, column=0, sticky="W")

            ctk.CTkButton(
                row,
                text="▶",
                width=34,
                height=30,
                font=("helvetica", 12, "bold"),
                fg_color="#16A34A",
                hover_color="#15803D",
                command=lambda sid=seq_id: self.app.play_single_sequence(sid),
            ).grid(row=0, column=1, padx=(2, 3))

            ctk.CTkButton(
                row,
                text="✎",
                width=32,
                height=30,
                font=("helvetica", 12, "bold"),
                fg_color="#374151",
                hover_color="#4B5563",
                command=lambda sid=seq_id: self.app.open_rename_dialog(sid),
            ).grid(row=0, column=2, padx=(0, 3))

            ctk.CTkButton(
                row,
                text="🗑",
                width=32,
                height=30,
                font=("helvetica", 12),
                fg_color="#7F1D1D",
                hover_color="#991B1B",
                command=lambda sid=seq_id: self.app.delete_sequence(sid),
            ).grid(row=0, column=3, padx=(0, 8))

            self.sequence_row_widgets.append(row)

    def close_window(self) -> None:
        if self.winfo_exists():
            self.destroy()
        self.app.on_sequencer_closed()