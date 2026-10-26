# pipeline_console.py
# The KIT pipeline console: one window that shows where every recording of a
# dataset stands (per stage, from the summaries the stages write), launches
# the stages as separate processes with their output streamed into a log,
# previews the marker pairing, and opens the report.
#
# It orchestrates the scripts and never re-implements them: every button runs
# the same command line a person would type, and every status cell is read
# from the files the stages already produce (console_state.py). A stage GUI
# that crashes takes its own process down, not the console.
#
# Run (in the MNE environment, from anywhere):
#   python pipeline/mne_pipelines/kit_general_pipelines/pipeline_console.py [-c config.yml]

from __future__ import annotations

import argparse
import sys
import traceback
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QProcess, QSettings, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QDesktopServices, QFont, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDockWidget, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QStatusBar,
    QTableWidget, QTableWidgetItem, QTabWidget, QToolBar, QVBoxLayout, QWidget,
)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import console_state as cs  # noqa: E402

STATE_COLOURS = {
    cs.DONE: QColor("#d8f0d8"),
    cs.PENDING: QColor("#fff2c2"),
    cs.WARNING: QColor("#ffe0b3"),
    cs.ERROR: QColor("#f6c6c6"),
    cs.MISSING: QColor("#eeeeee"),
    cs.NOT_APPLICABLE: QColor("#f7f7f7"),
}
STATE_TEXT = {cs.DONE: "done", cs.PENDING: "to review", cs.WARNING: "check", cs.ERROR: "error", cs.MISSING: "", cs.NOT_APPLICABLE: ""}


# ---------------------------------------------------------------------------
# Workers
# ---------------------------------------------------------------------------
class BoardWorker(QThread):
    """Builds the board off the UI thread (the dataset may live on a slow network drive)."""
    finished_board = Signal(object)
    failed = Signal(str)

    def __init__(self, config_path: str):
        super().__init__()
        self.config_path = config_path

    def run(self):
        try:
            self.finished_board.emit(cs.build_board(self.config_path))
        except Exception:
            self.failed.emit(traceback.format_exc())


class PairingWorker(QThread):
    """Marker pairing preview (and optional scans.tsv draft) of one subject, through the stage's own functions."""
    done = Signal(object, list)
    failed = Signal(str)

    def __init__(self, bids_root: Path, deriv_root: Path, subject: str, write_draft: bool, stage2_folder: str):
        super().__init__()
        self.bids_root, self.deriv_root, self.subject = bids_root, deriv_root, subject
        self.write_draft, self.stage2_folder = write_draft, stage2_folder

    def run(self):
        try:
            from mne_bids import find_matching_paths
            import utilities as u
            root = str(self.bids_root)
            cons = find_matching_paths(root, datatypes="meg", subjects=self.subject, extensions=(".con",)) or []
            mrks = find_matching_paths(root, datatypes="meg", subjects=self.subject, extensions=(".mrk",)) or []
            sessions = {m.entities.get("session") for m in cons}
            scans = {ses: u.read_scans_marker_pairs(root, self.subject, ses) for ses in sessions}
            records = u.pair_mrks_per_con(cons, mrks, u.BidsSelection.from_config({}), scans)
            drafts = []
            if self.write_draft:
                drafts = u.write_scans_drafts_for_subject(self.deriv_root / self.stage2_folder, self.subject, root,
                                                          cons, mrks, scans)
            rows = [{"recording": Path(r["con"].fpath).name, "markers": [Path(m).name for m in r["mrks"]],
                     "pairing": r["pairing"], "note": r["error"] or r["warning"]} for r in records]
            self.done.emit(rows, [str(d) for d in drafts])
        except Exception:
            self.failed.emit(traceback.format_exc())


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------
class RowsDialog(QDialog):
    """Every summary row behind one cell, as key/value tables."""

    def __init__(self, title: str, rows: list, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(760, 520)
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        for index, row in enumerate(rows, start=1):
            table = QTableWidget(len(row), 2)
            table.setHorizontalHeaderLabels(["column", "value"])
            table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
            table.verticalHeader().setVisible(False)
            for r, (key, value) in enumerate(row.items()):
                table.setItem(r, 0, QTableWidgetItem(str(key)))
                table.setItem(r, 1, QTableWidgetItem(str(value)))
            table.setEditTriggers(QTableWidget.NoEditTriggers)
            label = str(row.get("condition") or row.get("ev_code") or row.get("status") or index)
            tabs.addTab(table, f"row {index}: {label}"[:40])
        layout.addWidget(tabs)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        layout.addWidget(close, alignment=Qt.AlignRight)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------
class ConsoleWindow(QMainWindow):
    def __init__(self, config_path: str | None):
        super().__init__()
        self.setWindowTitle("KIT pipeline console")
        self.resize(1480, 900)
        self.settings = QSettings("NeuroWaves", "KitPipelineConsole")
        self.board: cs.Board | None = None
        self.process: QProcess | None = None
        self.worker: BoardWorker | None = None
        self.pairing_worker: PairingWorker | None = None
        self.running_stage: cs.StageSpec | None = None
        self._build_ui()
        config = config_path or self.settings.value("config_path", "")
        if config:
            self.config_edit.setText(str(config))
            self.reload_board()

    # ---- layout
    def _build_ui(self):
        toolbar = QToolBar("Dataset")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        toolbar.addWidget(QLabel(" Config: "))
        self.config_edit = QLineEdit()
        self.config_edit.setMinimumWidth(520)
        self.config_edit.returnPressed.connect(self.reload_board)
        toolbar.addWidget(self.config_edit)
        browse = QAction("Browse...", self)
        browse.triggered.connect(self.browse_config)
        toolbar.addAction(browse)
        reload = QAction("Reload", self)
        reload.triggered.connect(self.reload_board)
        toolbar.addAction(reload)
        toolbar.addSeparator()
        open_cfg = QAction("Edit config", self)
        open_cfg.triggered.connect(lambda: self._open(self.config_edit.text()))
        toolbar.addAction(open_cfg)
        open_deriv = QAction("Open derivatives", self)
        open_deriv.triggered.connect(lambda: self.board and self._open(self.board.deriv_root))
        toolbar.addAction(open_deriv)
        open_report = QAction("Open report", self)
        open_report.triggered.connect(self.open_report)
        toolbar.addAction(open_report)

        self.header_label = QLabel("No dataset loaded.")
        self.header_label.setWordWrap(True)

        self.tabs = QTabWidget()
        self.recordings_table = self._make_table()
        self.subjects_table = self._make_table()
        self.group_table = self._make_table()
        self.tabs.addTab(self.recordings_table, "Recordings")
        self.tabs.addTab(self.subjects_table, "Subjects")
        self.tabs.addTab(self.group_table, "Group")
        self.tabs.addTab(self._build_markers_tab(), "Markers")
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(20000)
        self.log.setFont(QFont("Consolas" if sys.platform.startswith("win") else "Monospace", 9))
        self.tabs.addTab(self.log, "Log")
        self.recordings_table.cellDoubleClicked.connect(lambda r, c: self._show_rows(self.recordings_table, r, c))
        self.subjects_table.cellDoubleClicked.connect(lambda r, c: self._show_rows(self.subjects_table, r, c))

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addWidget(self.header_label)
        layout.addWidget(self.tabs)
        self.setCentralWidget(central)

        self.addDockWidget(Qt.RightDockWidgetArea, self._build_run_dock())
        self.setStatusBar(QStatusBar())

    def _make_table(self) -> QTableWidget:
        table = QTableWidget()
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setAlternatingRowColors(False)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setStretchLastSection(True)
        return table

    def _build_run_dock(self) -> QDockWidget:
        dock = QDockWidget("Run a stage", self)
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable)
        panel = QWidget()
        layout = QVBoxLayout(panel)
        form = QFormLayout()
        self.stage_combo = QComboBox()
        for stage in cs.STAGES:
            self.stage_combo.addItem(f"{stage.key}  {stage.title}", stage.key)
        self.stage_combo.currentIndexChanged.connect(self._stage_selected)
        form.addRow("Stage", self.stage_combo)
        self.stage_help = QLabel()
        self.stage_help.setWordWrap(True)
        form.addRow(self.stage_help)
        layout.addLayout(form)
        self.flags_box = QGroupBox("Options")
        self.flags_layout = QVBoxLayout(self.flags_box)
        layout.addWidget(self.flags_box)
        extra_form = QFormLayout()
        self.extra_edit = QLineEdit()
        self.extra_edit.setPlaceholderText("extra arguments, e.g. --desc sti014")
        extra_form.addRow("Extra", self.extra_edit)
        self.interpreter_edit = QLineEdit(self.settings.value("interpreter", sys.executable))
        extra_form.addRow("Python", self.interpreter_edit)
        layout.addLayout(extra_form)
        self.command_label = QPlainTextEdit()
        self.command_label.setReadOnly(True)
        self.command_label.setFixedHeight(76)
        self.command_label.setStyleSheet("color: #555; font-family: Consolas, monospace; font-size: 9pt;")
        self.command_label.setToolTip("The exact command the Run button executes (copy it to run the stage by hand)")
        layout.addWidget(self.command_label)
        buttons = QHBoxLayout()
        self.run_button = QPushButton("Run")
        self.run_button.clicked.connect(self.run_stage)
        self.stop_button = QPushButton("Stop")
        self.stop_button.setEnabled(False)
        self.stop_button.clicked.connect(self.stop_stage)
        buttons.addWidget(self.run_button)
        buttons.addWidget(self.stop_button)
        layout.addLayout(buttons)
        self.run_state = QLabel("idle")
        layout.addWidget(self.run_state)
        layout.addStretch(1)
        legend = QLabel("Cells: green = done, yellow = a person must review, orange = check the warning, "
                        "red = error, grey = nothing yet. Double-click a cell for the summary rows behind it.")
        legend.setWordWrap(True)
        legend.setStyleSheet("color: #555;")
        layout.addWidget(legend)
        dock.setWidget(panel)
        self.flag_boxes: list[QCheckBox] = []
        self._stage_selected(0)
        self.extra_edit.textChanged.connect(self._update_command)
        self.interpreter_edit.textChanged.connect(self._update_command)
        return dock

    def _build_markers_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        intro = QLabel("Marker pairing as stage 2 will apply it (scans.tsv first, otherwise the chronological chain). "
                       "Pick a subject, preview, and write a draft scans.tsv under the stage-2 derivatives to review "
                       "and copy next to the data when a measurement is shared by several recordings.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        controls = QHBoxLayout()
        self.subject_combo = QComboBox()
        controls.addWidget(QLabel("Subject"))
        controls.addWidget(self.subject_combo)
        preview = QPushButton("Preview pairing")
        preview.clicked.connect(lambda: self.preview_pairing(False))
        controls.addWidget(preview)
        draft = QPushButton("Write scans.tsv draft")
        draft.clicked.connect(lambda: self.preview_pairing(True))
        controls.addWidget(draft)
        open_sub = QPushButton("Open subject folder")
        open_sub.clicked.connect(self.open_subject_folder)
        controls.addWidget(open_sub)
        controls.addStretch(1)
        layout.addLayout(controls)
        self.pairing_table = self._make_table()
        self.pairing_table.setColumnCount(4)
        self.pairing_table.setHorizontalHeaderLabels(["recording", "marker files", "pairing", "warning / error"])
        layout.addWidget(self.pairing_table)
        self.pairing_note = QLabel("")
        self.pairing_note.setWordWrap(True)
        layout.addWidget(self.pairing_note)
        return widget

    # ---- dataset
    def browse_config(self):
        start = str(Path(self.config_edit.text()).parent) if self.config_edit.text() else str(cs.HERE / "pipeline_config_files")
        path, _ = QFileDialog.getOpenFileName(self, "Pipeline config", start, "YAML (*.yml *.yaml)")
        if path:
            self.config_edit.setText(path)
            self.reload_board()

    def reload_board(self):
        config = self.config_edit.text().strip()
        if not config:
            return
        if not Path(config).is_file():
            self.header_label.setText(f"Config not found: {config}")
            return
        self.settings.setValue("config_path", config)
        worker = getattr(self, "worker", None)
        if worker is not None and worker.isRunning():
            # A reload is already reading the dataset (slow network drive); ask it
            # to run once more when done rather than dropping a running QThread.
            self._reload_pending = True
            self.statusBar().showMessage("Reading the dataset (a reload is queued)...")
            return
        self._reload_pending = False
        self.statusBar().showMessage("Reading the dataset...")
        self.worker = BoardWorker(config)
        self.worker.finished_board.connect(self._board_ready)
        self.worker.failed.connect(self._board_failed)
        self.worker.finished.connect(self._worker_done)
        self.worker.start()

    def _worker_done(self):
        if getattr(self, "_reload_pending", False):
            self._reload_pending = False
            self.reload_board()

    def _board_failed(self, text: str):
        self.statusBar().showMessage("Could not read the dataset")
        self.header_label.setText("Could not read the dataset:\n" + text.strip().splitlines()[-1])
        self._append_log(text)

    def _board_ready(self, board: cs.Board):
        self.board = board
        project = (board.cfg.get("project") or {}).get("name", "?")
        counts = {stage.key: cs.board_counts(board, stage) for stage in cs.RECORDING_STAGES}
        pending = sum(c[cs.PENDING] for c in counts.values()) + sum(
            cs.board_counts(board, s)[cs.PENDING] for s in cs.SUBJECT_STAGES)
        lines = [f"<b>{project}</b>  |  {board.bids_root}  |  {len(board.subjects)} subjects, "
                 f"{len(board.recordings)} recordings  |  human reviews pending "
                 f"(5, 6, 11, 12): {pending}"]
        if board.report_html.is_file():
            stamp = datetime.fromtimestamp(board.report_html.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            lines.append(f"Report rendered {stamp}.")
        else:
            lines.append("No report rendered yet.")
        for problem in board.problems:
            lines.append(f"<span style='color:#a00'>{problem}</span>")
        self.header_label.setText("<br>".join(lines))
        self._fill_recordings()
        self._fill_subjects()
        self._fill_group()
        self.subject_combo.clear()
        self.subject_combo.addItems(board.subjects)
        self.statusBar().showMessage(f"Dataset read at {datetime.now().strftime('%H:%M:%S')}", 5000)
        self._update_command()

    def _fill_recordings(self):
        board = self.board
        table = self.recordings_table
        stages = cs.RECORDING_STAGES
        table.clear()
        table.setRowCount(len(board.recordings))
        table.setColumnCount(1 + len(stages))
        headers = ["recording"] + [f"{s.key}" for s in stages]
        table.setHorizontalHeaderLabels(headers)
        for column, stage in enumerate(stages, start=1):
            counts = cs.board_counts(board, stage)
            item = table.horizontalHeaderItem(column)
            item.setToolTip(f"{stage.title}\n{stage.description}\n\ndone {counts[cs.DONE]}, to review {counts[cs.PENDING]}, "
                            f"check {counts[cs.WARNING]}, error {counts[cs.ERROR]}, missing {counts[cs.MISSING]}")
        for row, rec in enumerate(board.recordings):
            name = QTableWidgetItem(cs.recording_label(rec.key))
            name.setToolTip(str(rec.con_path))
            table.setItem(row, 0, name)
            for column, stage in enumerate(stages, start=1):
                cell = board.recording_cells[(stage.key, rec.key)]
                table.setItem(row, column, self._cell_item(cell))
        table.resizeColumnsToContents()
        table.horizontalHeader().setStretchLastSection(False)

    def _fill_subjects(self):
        board = self.board
        table = self.subjects_table
        stages = cs.SUBJECT_STAGES
        table.clear()
        table.setRowCount(len(board.subjects))
        table.setColumnCount(2 + len(stages))
        table.setHorizontalHeaderLabels(["subject", "recordings"] + [s.key for s in stages])
        for column, stage in enumerate(stages, start=2):
            table.horizontalHeaderItem(column).setToolTip(f"{stage.title}\n{stage.description}")
        for row, sub in enumerate(board.subjects):
            table.setItem(row, 0, QTableWidgetItem(f"sub-{sub}"))
            n = sum(1 for r in board.recordings if r.key[0] == sub)
            table.setItem(row, 1, QTableWidgetItem(str(n)))
            for column, stage in enumerate(stages, start=2):
                table.setItem(row, column, self._cell_item(board.subject_cells[(stage.key, sub)]))
        table.resizeColumnsToContents()
        table.horizontalHeader().setStretchLastSection(False)

    def _fill_group(self):
        board = self.board
        table = self.group_table
        rows = []
        for stage in cs.GROUP_STAGES:
            for row in board.group_rows.get(stage.key, []):
                name = row.get("name") or row.get("contrast") or ""
                kind = row.get("kind") or row.get("level") or row.get("analysis") or ""
                who = row.get("subject") or row.get("subjects") or ""
                rows.append((stage.key, kind, name, who, row.get("status", ""), row.get("message", ""), row))
        table.clear()
        table.setRowCount(len(rows))
        table.setColumnCount(6)
        table.setHorizontalHeaderLabels(["stage", "kind", "name", "subject(s)", "status", "message"])
        for r, values in enumerate(rows):
            for c, value in enumerate(values[:6]):
                item = QTableWidgetItem(str(value))
                if c == 4:
                    state = cs.DONE if str(value) in ("created", "success", "ok", "skipped_existing_output") else (
                        cs.ERROR if str(value) in ("error", "failed") else cs.WARNING)
                    item.setBackground(QBrush(STATE_COLOURS[state]))
                table.setItem(r, c, item)
            table.item(r, 0).setData(Qt.UserRole, values[6])
        table.resizeColumnsToContents()
        table.horizontalHeader().setStretchLastSection(True)

    def _cell_item(self, cell: cs.Cell) -> QTableWidgetItem:
        text = cell.label or STATE_TEXT.get(cell.state, "")
        item = QTableWidgetItem(text)
        item.setBackground(QBrush(STATE_COLOURS.get(cell.state, STATE_COLOURS[cs.MISSING])))
        tip = f"{STATE_TEXT.get(cell.state, cell.state)}"
        if cell.detail:
            tip += f"\n{cell.detail}"
        item.setToolTip(tip)
        item.setData(Qt.UserRole, cell.rows)
        return item

    def _show_rows(self, table: QTableWidget, row: int, column: int):
        item = table.item(row, column)
        rows = item.data(Qt.UserRole) if item else None
        if not rows:
            return
        header = table.horizontalHeaderItem(column).text()
        RowsDialog(f"{table.item(row, 0).text()}  |  stage {header}", rows, self).exec()

    # ---- running
    def _current_stage(self) -> cs.StageSpec:
        return cs.STAGE_BY_KEY[self.stage_combo.currentData()]

    def _stage_selected(self, _index):
        stage = self._current_stage()
        self.stage_help.setText(stage.description + ("  Opens windows you must handle." if stage.gui else ""))
        for box in self.flag_boxes:
            self.flags_layout.removeWidget(box)
            box.deleteLater()
        self.flag_boxes = []
        for flag in stage.flags:
            box = QCheckBox(flag.name)
            box.setToolTip(flag.help)
            box.setChecked(flag.default)
            box.stateChanged.connect(self._update_command)
            self.flags_layout.addWidget(box)
            self.flag_boxes.append(box)
        if not stage.flags:
            self.flags_layout.addWidget(QLabel("no options"))
            self.flag_boxes.append(self.flags_layout.itemAt(self.flags_layout.count() - 1).widget())
        self._update_command()

    def _selected_flags(self) -> list[str]:
        return [box.text() for box in self.flag_boxes if isinstance(box, QCheckBox) and box.isChecked()]

    def _command(self) -> list[str]:
        return cs.stage_command(self._current_stage(), self.config_edit.text().strip(), self._selected_flags(),
                                self.extra_edit.text(), self.interpreter_edit.text().strip() or None)

    def _update_command(self, *_):
        try:
            self.command_label.setPlainText(" ".join(f'"{p}"' if " " in p else p for p in self._command()))
        except Exception:
            self.command_label.setPlainText("")

    def run_stage(self):
        if self.process is not None:
            QMessageBox.information(self, "Busy", "A stage is still running. Stop it or wait for it to finish.")
            return
        config = self.config_edit.text().strip()
        if not Path(config).is_file():
            QMessageBox.warning(self, "No config", "Choose a pipeline config first.")
            return
        stage = self._current_stage()
        command = self._command()
        self.settings.setValue("interpreter", self.interpreter_edit.text().strip())
        self.process = QProcess(self)
        self.process.setWorkingDirectory(str(cs.REPO_ROOT))
        env = cs.stage_environment()
        from PySide6.QtCore import QProcessEnvironment
        qenv = QProcessEnvironment()
        for key, value in env.items():
            qenv.insert(key, value)
        self.process.setProcessEnvironment(qenv)
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read_process)
        self.process.finished.connect(self._process_finished)
        self.process.errorOccurred.connect(self._process_error)
        self.running_stage = stage
        self._append_log(f"\n===== {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  stage {stage.key}: {stage.title}\n"
                         f"$ {' '.join(command)}\n")
        self.tabs.setCurrentWidget(self.log)
        self.run_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.run_state.setText(f"running stage {stage.key}...")
        self.process.start(command[0], command[1:])

    def _read_process(self):
        if self.process is None:
            return
        data = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
        self._append_log(data, newline=False)

    def _process_error(self, error):
        self._append_log(f"[console] process error: {error}\n")

    def _process_finished(self, code: int, status):
        stage = self.running_stage
        self._append_log(f"===== stage {stage.key if stage else '?'} finished with exit code {code}\n")
        self.run_state.setText(f"stage {stage.key if stage else '?'} finished with exit code {code}")
        self.process = None
        self.running_stage = None
        self.run_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.reload_board()

    def stop_stage(self):
        if self.process is None:
            return
        self._append_log("[console] stopping the stage...\n")
        self.process.terminate()
        if not self.process.waitForFinished(5000):
            self.process.kill()

    def _append_log(self, text: str, newline: bool = True):
        self.log.moveCursor(QTextCursor.End)
        self.log.insertPlainText(text + ("\n" if newline and not text.endswith("\n") else ""))
        self.log.moveCursor(QTextCursor.End)

    # ---- markers
    def preview_pairing(self, write_draft: bool):
        if self.board is None or not self.subject_combo.currentText():
            return
        if self.pairing_worker is not None and self.pairing_worker.isRunning():
            return
        stage2 = cs.stage_output_folder(self.board.cfg, cs.STAGE_BY_KEY["2"])
        self.pairing_note.setText("Reading the subject's files...")
        self.pairing_worker = PairingWorker(self.board.bids_root, self.board.deriv_root,
                                            self.subject_combo.currentText(), write_draft, stage2)
        self.pairing_worker.done.connect(self._pairing_ready)
        self.pairing_worker.failed.connect(lambda text: (self.pairing_note.setText("Pairing failed; see the log."),
                                                         self._append_log(text)))
        self.pairing_worker.start()

    def _pairing_ready(self, rows: list, drafts: list):
        table = self.pairing_table
        table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            table.setItem(r, 0, QTableWidgetItem(row["recording"]))
            table.setItem(r, 1, QTableWidgetItem("\n".join(row["markers"]) or "none"))
            table.setItem(r, 2, QTableWidgetItem(row["pairing"]))
            note = QTableWidgetItem(row["note"])
            if row["note"]:
                note.setBackground(QBrush(STATE_COLOURS[cs.ERROR if "scans_tsv" in row["note"] or "no_mrk" in row["note"] else cs.WARNING]))
            table.setItem(r, 3, note)
        table.resizeColumnsToContents()
        table.resizeRowsToContents()
        if drafts:
            self.pairing_note.setText("Draft written: " + "; ".join(drafts) + "  (review it, then copy the .tsv and .json next to the data)")
        else:
            self.pairing_note.setText(f"{len(rows)} recordings; nothing was written.")

    def open_subject_folder(self):
        if self.board is None or not self.subject_combo.currentText():
            return
        self._open(self.board.bids_root / f"sub-{self.subject_combo.currentText()}")

    # ---- misc
    def open_report(self):
        if self.board is None:
            return
        if self.board.report_html.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.board.report_html)))
        else:
            QMessageBox.information(self, "No report", "The report has not been rendered yet. Run the 'report' stage.")

    def _open(self, path):
        if path and Path(str(path)).exists():
            cs.open_path(path)

    def closeEvent(self, event):
        if self.process is not None:
            answer = QMessageBox.question(self, "Stage running", "A stage is still running. Stop it and close?")
            if answer != QMessageBox.Yes:
                event.ignore()
                return
            self.stop_stage()
        event.accept()


def main(argv=None):
    parser = argparse.ArgumentParser(description="KIT pipeline console")
    parser.add_argument("--config", "-c", default=None, help="pipeline YAML config to open")
    args = parser.parse_args(argv)
    app = QApplication(sys.argv[:1])
    window = ConsoleWindow(args.config)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
