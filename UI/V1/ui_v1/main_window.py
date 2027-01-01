"""drp-Toolkit V1 desktop interface with a unified workspace and localization."""
from __future__ import annotations

from .i18n import set_language, tr as T, available_languages, language_name

import copy
import json
import os
import shutil
import traceback
from pathlib import Path

from PySide6.QtCore import Qt, QSettings, QThreadPool, Signal, QObject, QRunnable
from PySide6.QtGui import QAction, QKeySequence, QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QTreeWidget, QTreeWidgetItem, QTabWidget, QTableWidget, QTableWidgetItem,
    QHeaderView, QPlainTextEdit, QLabel, QPushButton, QToolBar, QFileDialog,
    QMessageBox, QStatusBar, QProgressBar, QLineEdit, QComboBox, QCheckBox,
    QDialog, QDialogButtonBox, QFormLayout, QSpinBox, QGroupBox, QMenu,
    QAbstractItemView, QInputDialog, QSlider, QTableView, QScrollArea, QToolButton,
)

from drp_toolkit.archive import DRPArchive
from drp_toolkit.extraction import decompress_subfile
from drp_toolkit.structures import DRPEntry
from drp_toolkit.analysis import analyze_subfiles, summarize_filetypes, summarize_subfiles
from drp_toolkit.compression import compress_data, decompress_data, get_compressed_size, verify_compression
from drp_toolkit.detection import FormatDetector
from drp_toolkit.detection.registry import FormatRegistry
from drp_toolkit.subfile import build_subfile, serialize_subfile
from drp_toolkit.profiles import read_profile, save_profile
from drp_toolkit.reporting import save_report_json, report_to_dict
from drp_toolkit.scanner import DRPScanner
from drp_toolkit.selection import extract_selected
from drp_toolkit.validation import validate_archive


class WorkerSignals(QObject):
    result = Signal(object)
    error = Signal(str)
    finished = Signal()


class Worker(QRunnable):
    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.signals = WorkerSignals()

    def run(self):
        try:
            self.signals.result.emit(self.fn(*self.args, **self.kwargs))
        except Exception:
            self.signals.error.emit(traceback.format_exc())
        finally:
            self.signals.finished.emit()


class V1BaseWindow(QMainWindow):
    def __init__(self, root: Path):
        super().__init__()
        self.root = root.resolve()
        self.registry = FormatRegistry(self.root / "formats")
        self.settings = QSettings("DRP Toolkit", "drp-Toolkit-UI-V1")
        set_language(self.settings.value("language", "en"))
        self.archive = self.report = self.validation = self.archive_path = None
        self.dirty = False
        self.format_selection = {"disable": [], "add": [], "only": None}
        self.profile_path: Path | None = None
        self.pool = QThreadPool.globalInstance()
        self._build()
        self.resize(1540, 960)
        self.setMinimumSize(980, 640)
        self._refresh_title()

    def _build(self):
        bar = QToolBar(T("Workspace"), self)
        bar.setMovable(False)
        self.addToolBar(bar)
        commands = [
            (T("Open"), self.open_archive), (T("Scan"), self.scan_again),
            (T("Extract"), self.extract_dialog), (T("Rebuild / Save As"), self.save_dialog),
        ]
        for label, callback in commands:
            action = QAction(label, self)
            action.triggered.connect(callback)
            bar.addAction(action)
        bar.addSeparator()
        for label, callback in [
            (T("Add Entry"), self.add_entry), (T("Replace Entry"), self.replace_entry), (T("Add Subfile"), self.add_subfile),
            (T("Replace"), self.replace_subfile), (T("Remove"), self.remove_selected),
            (T("Discard / Reload"), self.discard),
        ]:
            action = QAction(label, self)
            action.triggered.connect(callback)
            bar.addAction(action)
        bar.addSeparator()
        settings = QMenu(T("Definitions / Profiles"), self)
        for label, callback in [
            (T("Format Manager…"), self.format_manager),
            (T("Load Profile…"), self.load_profile),
            (T("Save Profile As…"), self.save_profile_as),
            (T("Compression Lab…"), self.compression_lab),
        ]:
            a = settings.addAction(label)
            a.triggered.connect(callback)
        tools_button = QToolButton(self)
        tools_button.setText(T("Tools"))
        tools_button.setMenu(settings)
        tools_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        bar.addWidget(tools_button)

        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(5, 5, 5, 5)
        split = QSplitter(Qt.Orientation.Horizontal)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        self.tree_filter = QLineEdit()
        self.tree_filter.setPlaceholderText(T("Filter Entries / Subfiles…"))
        self.tree_filter.textChanged.connect(self.filter_tree)
        ll.addWidget(self.tree_filter)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([T("Archive Explorer")])
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.itemSelectionChanged.connect(self.selection_changed)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.tree_menu)
        ll.addWidget(self.tree)
        split.addWidget(left)

        self.tabs = QTabWidget()
        self.analysis_page = QWidget()
        al = QVBoxLayout(self.analysis_page)
        self.summary = QLabel(T("Open a DRP archive to view analysis."))
        self.summary.setWordWrap(True)
        al.addWidget(self.summary)
        self.filetype_table = self._table([T("Dimension"), T("Value"), T("Entry count")])
        al.addWidget(QLabel(T("Filetype distribution")))
        al.addWidget(self.filetype_table)
        self.stats_table = self._table([T("Entry"), T("Subfiles"), T("Compressed"), T("Expanded"), T("Stored"), T("Ratio")])
        al.addWidget(QLabel(T("Entry size analysis")))
        al.addWidget(self.stats_table)
        self.tabs.addTab(self.analysis_page, T("Analysis"))

        self.scan_table = self._table([
            T("Entry"), T("Subfile"), T("Entry name"), T("Format"), T("Extension"), T("Confidence"),
            T("Compressed"), T("Expanded"), T("Stored"), T("Ratio"), T("First 16 bytes"),
        ])
        scan_page = QWidget()
        sl = QVBoxLayout(scan_page)
        scan_tools = QHBoxLayout()
        self.scan_filter = QLineEdit()
        self.scan_filter.setPlaceholderText(T("Search scan results…"))
        self.scan_filter.textChanged.connect(self.filter_scan)
        self.scan_kind = QComboBox()
        self.scan_kind.addItems([T("All"), T("Known only"), T("Unknown only")])
        self.scan_kind.currentIndexChanged.connect(self.filter_scan)
        self.scan_confidence = QComboBox()
        self.scan_confidence.addItems(["Any confidence", "high", "medium", "low", "none"])
        self.scan_confidence.currentIndexChanged.connect(self.filter_scan)
        save_report = QPushButton(T("Save JSON report"))
        save_report.clicked.connect(self.save_report)
        extract_filtered = QPushButton(T("Extract filtered results"))
        extract_filtered.clicked.connect(self.extract_filtered)
        for w in (self.scan_filter, self.scan_kind, self.scan_confidence, save_report, extract_filtered):
            scan_tools.addWidget(w)
        sl.addLayout(scan_tools)
        sl.addWidget(self.scan_table)
        self.tabs.addTab(scan_page, T("Scan Report"))

        self.validation_table = self._table([T("Severity"), T("Code"), T("Entry"), T("Subfile"), T("Message")])
        validation_page = QWidget()
        vl = QVBoxLayout(validation_page)
        self.validation_summary = QLabel(T("Validation has not run."))
        vl.addWidget(self.validation_summary)
        vl.addWidget(self.validation_table)
        self.tabs.addTab(validation_page, T("Validation"))
        self.validation_table.cellDoubleClicked.connect(self.focus_validation_row)
        self.scan_table.cellDoubleClicked.connect(self.focus_scan_row)
        split.addWidget(self.tabs)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.inspector_title = QLabel(T("Inspector"))
        self.inspector_title.setStyleSheet("font-weight:600;font-size:15px")
        rl.addWidget(self.inspector_title)
        self.properties = self._table([T("Property"), T("Value")])
        rl.addWidget(self.properties, 2)
        rl.addWidget(QLabel(T("Read-only Hex View")))
        self.hex_view = QPlainTextEdit()
        self.hex_view.setReadOnly(True)
        self.hex_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        rl.addWidget(self.hex_view, 3)
        self.raw_header = QPlainTextEdit()
        self.raw_header.setReadOnly(True)
        self.raw_header.setMaximumHeight(100)
        self.raw_header.setPlaceholderText(T("Raw header / unknown fields"))
        rl.addWidget(self.raw_header)
        split.addWidget(right)
        split.setSizes([300, 850, 360])
        layout.addWidget(split)
        self.setCentralWidget(root)

        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status_text = QLabel(T("Ready"))
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(180)
        self.progress.setRange(0, 0)
        self.progress.hide()
        self.status.addWidget(self.status_text, 1)
        self.status.addPermanentWidget(self.progress)

        self.tabs.currentChanged.connect(self._tab_changed)

    @staticmethod
    def _table(headers):
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setAlternatingRowColors(True)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setStretchLastSection(True)
        return table

    def _refresh_title(self):
        name = self.archive_path.name if self.archive_path else T("No archive")
        self.setWindowTitle(f"drp-Toolkit V1 — {name}{' *' if self.dirty else ''}")

    def _busy(self, label):
        self.status_text.setText(label)
        self.progress.show()

    def _run(self, fn, callback, label, *args):
        self._busy(label)
        worker = Worker(fn, *args)
        worker.signals.result.connect(callback)
        worker.signals.error.connect(self._worker_error)
        worker.signals.finished.connect(self.progress.hide)
        self.pool.start(worker)

    def _worker_error(self, detail):
        self.progress.hide()
        QMessageBox.critical(self, T("Operation failed"), detail)

    def open_archive(self):
        path, _ = QFileDialog.getOpenFileName(self, T("Open DRP"), str(self.root), T("DRP archives (*.drp);;All files (*)"))
        if not path:
            return
        if self.dirty and QMessageBox.question(self, T("Discard changes?"), T("Discard current unsaved edits?")) != QMessageBox.StandardButton.Yes:
            return
        self._run(self._load_archive, self._loaded, T("Loading, scanning and validating…"), Path(path))

    def _load_archive(self, path):
        archive = DRPArchive.from_file(path)
        definitions = self.registry.load(**self.format_selection)
        report = DRPScanner(FormatDetector(definitions)).scan(archive)
        validation = validate_archive(archive.header, archive.entries)
        return path, archive, report, validation

    def _loaded(self, result):
        self.archive_path, self.archive, self.report, self.validation = result
        self.dirty = False
        self._refresh_all()
        self.status_text.setText(f"Loaded {self.archive_path.name}")
        self._refresh_title()

    def scan_again(self):
        if self.archive is None:
            self.open_archive()
            return
        self._run(self._scan_current, self._scanned, T("Scanning and validating…"))

    def _scan_current(self):
        defs = self.registry.load(**self.format_selection)
        report = DRPScanner(FormatDetector(defs)).scan(self.archive)
        return report, validate_archive(self.archive.header, self.archive.entries)

    def _scanned(self, result):
        self.report, self.validation = result
        self._refresh_all()
        self.status_text.setText(T("Scan and validation complete"))

    def _refresh_all(self):
        self.populate_tree()
        self.populate_analysis()
        self.populate_scan()
        self.populate_validation()
        self.show_archive_inspector()

    def populate_tree(self):
        self.tree.clear()
        if not self.archive:
            return
        bad = {(i.entry_index, i.subfile_index) for i in self.validation.errors} if self.validation else set()
        for ei, entry in enumerate(self.archive.entries):
            name = self._entry_name(entry)
            node = QTreeWidgetItem([f"{ei:04d}  {name or '(unnamed)'}"])
            node.setData(0, Qt.ItemDataRole.UserRole, ("entry", ei, None))
            if any(e == ei for e, _ in bad):
                node.setText(0, "⚠ " + node.text(0))
            self.tree.addTopLevelItem(node)
            for si, _ in enumerate(entry.subfiles):
                child = QTreeWidgetItem([f"Subfile {si:02d}"])
                child.setData(0, Qt.ItemDataRole.UserRole, ("subfile", ei, si))
                if (ei, si) in bad:
                    child.setText(0, "⚠ " + child.text(0))
                node.addChild(child)
            node.setExpanded(True)
        self.filter_tree(self.tree_filter.text())

    @staticmethod
    def _entry_name(entry):
        return entry.name_raw.split(b"\x00", 1)[0].decode("utf-8", errors="replace")

    def filter_tree(self, text):
        needle = text.casefold()
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            own = needle in item.text(0).casefold()
            visible_child = False
            for j in range(item.childCount()):
                child = item.child(j)
                visible = not needle or own or needle in child.text(0).casefold()
                child.setHidden(not visible)
                visible_child |= visible
            item.setHidden(bool(needle) and not own and not visible_child)

    def populate_analysis(self):
        if not self.archive:
            return
        types = summarize_filetypes(self.archive.entries)
        stats = summarize_subfiles(self.archive.entries)
        self.summary.setText(
            f"Entries: {len(self.archive.entries):,}    Subfiles: {stats['subfile_count']:,}    "
            f"Expanded: {stats['total_decompressed_size']:,} bytes    "
            f"Compressed: {stats['total_compressed_size']:,} bytes    "
            f"Compression ratio: {stats['compression_ratio']:.1f}%"
        )
        self.filetype_table.setRowCount(0)
        for label, mapping in ((T("Filetype A"), types["filetype_a"]), (T("Filetype B"), types["filetype_b"])):
            for key, count in mapping.items():
                self._append(self.filetype_table, [label, f"0x{key:X}", count])
        self.stats_table.setRowCount(0)
        for item in stats["entries"]:
            self._append(self.stats_table, [
                f"{item['index']:04d} {item['name']}", item["subfile_count"],
                item["compressed_size"], item["decompressed_size"], item["stored_size"],
                f"{item['compression_ratio']:.1f}%",
            ])

    def populate_scan(self):
        if not self.report:
            return
        stats = {(x["entry_index"], x["subfile_index"]): x for x in analyze_subfiles(self.archive.entries)}
        self.scan_table.setRowCount(0)
        for item in self.report.subfiles:
            stat = stats.get((item.entry_index, item.subfile_index), {})
            self._append(self.scan_table, [
                item.entry_index, item.subfile_index, item.entry_name, item.format_name,
                item.extension, item.confidence, item.compressed_size, item.decompressed_size,
                stat.get("stored_size", 0), f"{stat.get('compression_ratio', 0):.1f}%",
                item.first_bytes.hex(" "),
            ], (item.entry_index, item.subfile_index))
        self.filter_scan()

    def filter_scan(self, *_):
        query = self.scan_filter.text().casefold()
        kind = self.scan_kind.currentIndex()
        confidence = self.scan_confidence.currentText()
        for row in range(self.scan_table.rowCount()):
            values = [self.scan_table.item(row, c).text() for c in range(self.scan_table.columnCount())]
            known = values[3] != "Unknown"
            visible = (not query or query in " ".join(values).casefold())
            visible &= kind == 0 or (kind == 1 and known) or (kind == 2 and not known)
            visible &= confidence == "Any confidence" or values[5] == confidence
            self.scan_table.setRowHidden(row, not visible)

    def populate_validation(self):
        if not self.validation:
            return
        self.validation_table.setRowCount(0)
        for issue in self.validation.issues:
            self._append(self.validation_table, [
                issue.severity, issue.code,
                "" if issue.entry_index is None else issue.entry_index,
                "" if issue.subfile_index is None else issue.subfile_index,
                issue.message,
            ])
        if self.validation.is_valid:
            self.validation_summary.setText(T("VALID — no structural errors"))
            self.status_text.setText(T("Valid"))
        else:
            self.validation_summary.setText(f"ERROR — {len(self.validation.errors)} error(s)")
            self.status_text.setText(f"Invalid — {len(self.validation.errors)} error(s)")

    @staticmethod
    def _append(table, values, data=None):
        row = table.rowCount()
        table.insertRow(row)
        for col, value in enumerate(values):
            cell = QTableWidgetItem(str(value))
            if data is not None:
                cell.setData(Qt.ItemDataRole.UserRole, data)
            table.setItem(row, col, cell)

    def selection_changed(self):
        selected = self.tree.selectedItems()
        if not selected:
            self.show_archive_inspector()
        elif len(selected) == 1:
            node = selected[0].data(0, Qt.ItemDataRole.UserRole)
            if node:
                self.show_node_inspector(node)
        else:
            self.inspector_title.setText(f"{len(selected)} items selected")
            self._set_properties([("Selection count", len(selected))])
            self.hex_view.clear()
            self.raw_header.clear()

    def _set_properties(self, pairs):
        self.properties.setRowCount(0)
        for key, value in pairs:
            self._append(self.properties, [key, value])

    def show_archive_inspector(self):
        if not self.archive:
            self.inspector_title.setText(T("Inspector"))
            self._set_properties([])
            self.hex_view.clear()
            self.raw_header.clear()
            return
        stats = summarize_subfiles(self.archive.entries)
        self.inspector_title.setText(T("Archive Inspector"))
        self._set_properties([
            (T("Path"), self.archive_path), (T("Global header"), "0x60 bytes"),
            (T("Entry count"), len(self.archive.entries)), (T("Subfile count"), stats["subfile_count"]),
            (T("Expanded bytes"), stats["total_decompressed_size"]),
            (T("Compressed bytes"), stats["total_compressed_size"]),
            (T("Stored bytes"), stats["total_stored_size"]),
            (T("Compression ratio"), f"{stats['compression_ratio']:.1f}%"),
            (T("Validation"), T("Valid") if self.validation and self.validation.is_valid else T("Errors")),
        ])
        self.hex_view.setPlainText(self._hex_dump(self.archive.header.raw))
        self.raw_header.setPlainText(self.archive.header.raw.hex(" "))

    def show_node_inspector(self, node):
        kind, ei, si = node
        entry = self.archive.get_entry(ei)
        name = self._entry_name(entry)
        if kind == "entry":
            self.inspector_title.setText(f"Entry {ei:04d} — {name}")
            pairs = [
                (T("Name (UTF-8)"), name), (T("Name bytes"), entry.name_raw.hex(" ")),
                (T("Filetype A"), f"0x{entry.filetype_a:X}"), (T("Filetype B"), f"0x{entry.filetype_b:X}"),
                (T("Entry size"), entry.entry_size), (T("Subfile count"), entry.subfile_count),
                ("Unknown field 0x48", f"0x{entry.unknown_48:X}"),
                (T("Padding field"), f"0x{entry.padding_field:X}"), (T("End offsets"), entry.file_end_offsets),
            ]
            raw = entry.raw_header
            self.hex_view.setPlainText(self._hex_dump(raw))
            self.raw_header.setPlainText(raw.hex(" "))
        else:
            sf = self.archive.get_subfile(ei, si)
            data = self.archive.get_subfile_data(ei, si)
            scan = next((x for x in self.report.subfiles if (x.entry_index, x.subfile_index) == (ei, si)), None)
            self.inspector_title.setText(f"Entry {ei:04d} / Subfile {si:02d}")
            pairs = [
                (T("Entry name"), name), (T("Format"), scan.format_name if scan else "Unknown"),
                (T("Extension"), scan.extension if scan else ".bin"),
                (T("Confidence"), scan.confidence if scan else "none"),
                (T("Compressed size"), len(sf.compressed_data)), (T("Expanded size"), sf.decompressed_size),
                ("Stored size", len(sf.raw_data)), (T("Padding"), len(sf.padding)),
                (T("First 16 bytes"), data[:16].hex(" ")),
            ]
            self.hex_view.setPlainText(self._hex_dump(data[:4096]))
            self.raw_header.setPlainText(sf.raw_data[:64].hex(" "))
        self._set_properties(pairs)

    @staticmethod
    def _hex_dump(data):
        return "\n".join(
            f"{offset:08X}  {data[offset:offset+16].hex(' '):47}  "
            + "".join(chr(b) if 32 <= b < 127 else "." for b in data[offset:offset+16])
            for offset in range(0, len(data), 16)
        )

    def tree_menu(self, point):
        menu = QMenu(self)
        for label, callback in [
            (T("Add Entry…"), self.add_entry), (T("Add Subfile…"), self.add_subfile),
            (T("Replace Subfile…"), self.replace_subfile), (T("Remove selected"), self.remove_selected),
            (T("Move selected…"), self.move_selected),
        ]:
            action = menu.addAction(label)
            action.triggered.connect(callback)
        menu.exec(self.tree.viewport().mapToGlobal(point))

    def _nodes(self):
        return [item.data(0, Qt.ItemDataRole.UserRole) for item in self.tree.selectedItems()
                if item.data(0, Qt.ItemDataRole.UserRole)]

    def _single_node(self):
        nodes = self._nodes()
        return nodes[0] if len(nodes) == 1 else (None, None, None)

    def _edit_done(self):
        self.dirty = True
        self._refresh_title()
        self._run(self._scan_current, self._edited_scanned, T("Refreshing scan and validation…"))

    def _edited_scanned(self, result):
        self.report, self.validation = result
        self._refresh_all()
        self._refresh_title()
        self.status_text.setText(T("Modified — not saved"))

    def _focus_tree_node(self, entry_index, subfile_index=None):
        self.tree.clearSelection()
        for i in range(self.tree.topLevelItemCount()):
            entry = self.tree.topLevelItem(i)
            data = entry.data(0, Qt.ItemDataRole.UserRole)
            if data and data[1] == entry_index:
                target = entry if subfile_index is None else entry.child(subfile_index)
                if target is not None:
                    target.setSelected(True)
                    self.tree.scrollToItem(target)
                return

    def focus_validation_row(self, row, column):
        entry_item = self.validation_table.item(row, 2)
        subfile_item = self.validation_table.item(row, 3)
        if entry_item and entry_item.text().strip():
            ei = int(entry_item.text())
            si = int(subfile_item.text()) if subfile_item and subfile_item.text().strip() else None
            self._focus_tree_node(ei, si)

    def focus_scan_row(self, row, column):
        item = self.scan_table.item(row, 0)
        if item:
            data = item.data(Qt.ItemDataRole.UserRole)
            if data:
                self._focus_tree_node(data[0], data[1])

    def replace_entry(self):
        node = self._single_node()
        if not self.archive or node[1] is None:
            QMessageBox.information(self, T("Replace Entry"), T("Select an Entry first."))
            return
        path, _ = QFileDialog.getOpenFileName(self, T("Import replacement Entry from DRP"), "", T("DRP (*.drp)"))
        if not path:
            return
        try:
            source = DRPArchive.from_file(path)
            if not source.entries:
                raise ValueError(T("Source archive contains no Entries."))
            names = [f"{i}: {self._entry_name(e)}" for i, e in enumerate(source.entries)]
            value, ok = QInputDialog.getItem(self, T("Select Entry"), T("Replacement Entry"), names, 0, False)
            if ok:
                self.archive.replace_entry(node[1], source.entries[names.index(value)])
                self._edit_done()
        except Exception as exc:
            QMessageBox.critical(self, T("Replace Entry failed"), str(exc))

    def add_subfile(self):
        if not self.archive:
            return
        node = self._single_node()
        ei = node[1] if node[1] is not None else None
        if node[0] == "subfile":
            ei = node[1]
        if ei is None:
            QMessageBox.information(self, T("Add Subfile"), T("Select an Entry first."))
            return
        if len(self.archive.entries[ei].subfiles) >= 4:
            QMessageBox.warning(self, T("Limit reached"), T("An Entry supports at most 4 Subfiles."))
            return
        path, _ = QFileDialog.getOpenFileName(self, T("Choose Subfile payload"))
        if not path:
            return
        level, ok = QInputDialog.getInt(self, T("Compression"), T("Zlib level (0–9)"), 6, 0, 9)
        if not ok:
            return
        try:
            self.archive.add_subfile(ei, Path(path).read_bytes(), level=level)
            self._edit_done()
        except Exception as exc:
            QMessageBox.critical(self, T("Add failed"), str(exc))

    def replace_subfile(self):
        node = self._single_node()
        if not self.archive or node[0] != "subfile":
            QMessageBox.information(self, "Replace Subfile", T("Select one Subfile."))
            return
        path, _ = QFileDialog.getOpenFileName(self, T("Choose replacement payload"))
        if not path:
            return
        level, ok = QInputDialog.getInt(self, T("Compression"), T("Zlib level (0–9)"), 6, 0, 9)
        if not ok:
            return
        try:
            self.archive.replace_subfile(node[1], node[2], Path(path).read_bytes(), level=level)
            self._edit_done()
        except Exception as exc:
            QMessageBox.critical(self, T("Replace failed"), str(exc))

    def add_entry(self):
        if not self.archive:
            return
        path, _ = QFileDialog.getOpenFileName(self, T("Import Entry from DRP"), "", T("DRP (*.drp)"))
        if not path:
            return
        try:
            source = DRPArchive.from_file(path)
            if not source.entries:
                raise ValueError(T("Source archive contains no Entries."))
            names = [f"{i}: {self._entry_name(e)}" for i, e in enumerate(source.entries)]
            value, ok = QInputDialog.getItem(self, T("Select Entry"), T("Entry to import"), names, 0, False)
            if ok:
                self.archive.add_entry(source.entries[names.index(value)])
                self._edit_done()
        except Exception as exc:
            QMessageBox.critical(self, T("Import failed"), str(exc))

    def remove_selected(self):
        nodes = self._nodes()
        if not self.archive or not nodes:
            return
        if QMessageBox.question(self, T("Remove"), f"Remove {len(nodes)} selected item(s)?") != QMessageBox.StandardButton.Yes:
            return
        try:
            for kind, ei, si in sorted(nodes, key=lambda n: (n[1], n[2] if n[2] is not None else -1), reverse=True):
                if kind == "entry":
                    self.archive.remove_entry(ei)
                else:
                    self.archive.remove_subfile(ei, si)
            self._edit_done()
        except Exception as exc:
            QMessageBox.critical(self, T("Remove failed"), str(exc))

    def move_selected(self):
        kind, ei, si = self._single_node()
        if not self.archive or kind is None:
            return
        count = len(self.archive.entries) if kind == "entry" else len(self.archive.entries[ei].subfiles)
        current = ei if kind == "entry" else si
        target, ok = QInputDialog.getInt(self, T("Move"), T("New zero-based index"), current, 0, max(0, count - 1))
        if not ok or target == current:
            return
        try:
            if kind == "entry":
                self.archive.move_entry(current, target)
            else:
                self.archive.move_subfile(ei, current, target)
            self._edit_done()
        except Exception as exc:
            QMessageBox.critical(self, T("Move failed"), str(exc))

    def extract_dialog(self):
        if not self.archive:
            QMessageBox.information(self, T("Extract"), T("Open an archive first."))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(T("Extract"))
        form = QFormLayout(dialog)
        target = QComboBox()
        target.addItems([T("Selected Subfiles"), T("Selected Entry(ies)"), T("Entire archive"), T("Unknown formats only")])
        folder = QLineEdit(str(self.root / "extracted"))
        browse = QPushButton(T("Browse…"))
        row = QHBoxLayout()
        row.addWidget(folder)
        row.addWidget(browse)
        browse.clicked.connect(lambda: folder.setText(QFileDialog.getExistingDirectory(dialog, T("Output folder"), folder.text()) or folder.text()))
        all_bin = QCheckBox(T("Save every extracted payload as .bin"))
        all_bin.setChecked(False)
        metadata = QCheckBox(T("Write extraction_metadata.json"))
        metadata.setChecked(True)
        form.addRow(T("Target"), target)
        form.addRow(T("Output folder"), row)
        form.addRow("", all_bin)
        form.addRow("", metadata)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._extract(target.currentIndex(), Path(folder.text()), all_bin.isChecked(), metadata.isChecked())

    def _extract(self, mode, output, all_bin, write_meta=True, filtered=None):
        nodes = self._nodes()
        selectors = []
        unknown = mode == 3
        if mode == 0:
            for kind, ei, si in nodes:
                if kind == "subfile":
                    selectors.append(f"{ei}:{si}")
                else:
                    selectors.extend(f"{ei}:{i}" for i in range(len(self.archive.entries[ei].subfiles)))
        elif mode == 1:
            for kind, ei, si in nodes:
                if kind == "entry":
                    selectors.extend(f"{ei}:{i}" for i in range(len(self.archive.entries[ei].subfiles)))
        elif mode == 2:
            selectors = [f"{x.entry_index}:{x.subfile_index}" for x in self.report.subfiles]
        if filtered is not None:
            selectors = [f"{x.entry_index}:{x.subfile_index}" for x in filtered]
            unknown = False
        if not selectors and not unknown:
            QMessageBox.information(self, T("Extract"), T("Select one or more Subfiles or Entries."))
            return
        try:
            paths, meta = extract_selected(
                self.archive, self.report, archive_path=self.archive_path,
                output_dir=output, selectors=selectors, extract_unknown=unknown,
                all_bin=all_bin,
            )
            if not write_meta and meta.exists():
                meta.unlink()
            QMessageBox.information(self, T("Extraction complete"), f"{len(paths)} file(s) extracted.\nMetadata: {meta}")
        except Exception as exc:
            QMessageBox.critical(self, T("Extraction failed"), str(exc))

    def extract_filtered(self):
        if not self.report:
            return
        items = []
        for row in range(self.scan_table.rowCount()):
            if self.scan_table.isRowHidden(row):
                continue
            data = self.scan_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            if data:
                items.append(next(x for x in self.report.subfiles if (x.entry_index, x.subfile_index) == data))
        if items:
            folder = QFileDialog.getExistingDirectory(self, T("Extraction folder"), str(self.root / "extracted"))
            if folder:
                self._extract(2, Path(folder), False, True, items)

    def save_dialog(self):
        if not self.archive:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(T("Rebuild / Export"))
        form = QFormLayout(dialog)
        warning = QLabel(T("Rebuilding recompresses every Subfile. Original compressed byte streams are not preserved."))
        warning.setWordWrap(True)
        form.addRow(warning)
        level = QSpinBox()
        level.setRange(0, 9)
        level.setValue(6)
        presets = QHBoxLayout()
        for label, value in [(T("0 No compression"), 0), (T("1 Fast"), 1), (T("6 Standard"), 6), (T("9 Maximum"), 9)]:
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, v=value: level.setValue(v))
            presets.addWidget(button)
        verify = QCheckBox(T("Validate archive before saving"))
        verify.setChecked(True)
        overwrite = QCheckBox(T("Allow overwriting an existing file (normally disabled)"))
        form.addRow(T("Compression level"), level)
        form.addRow(presets)
        form.addRow("", verify)
        form.addRow("", overwrite)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if verify.isChecked():
            result = validate_archive(self.archive.header, self.archive.entries)
            if not result.is_valid:
                QMessageBox.warning(self, T("Validation failed"), f"{len(result.errors)} error(s). Fix them before saving.")
                return
        path, _ = QFileDialog.getSaveFileName(self, T("Save rebuilt DRP as"), str(self.archive_path.with_name(self.archive_path.stem + "_rebuilt.drp")), T("DRP (*.drp)"))
        if not path:
            return
        target = Path(path)
        if target.exists():
            if not overwrite.isChecked() or QMessageBox.question(self, T("Overwrite?"), f"Replace existing file?\n{target}") != QMessageBox.StandardButton.Yes:
                return
        if target.resolve() == self.archive_path.resolve() and not overwrite.isChecked():
            QMessageBox.warning(self, T("Overwrite blocked"), T("Choose another path or explicitly allow overwriting."))
            return
        self._run(self._save_archive, self._saved, T("Rebuilding archive…"), target, level.value())

    def _save_archive(self, target, level):
        temporary = target.with_name(target.name + ".drp-toolkit-tmp")
        if temporary.exists():
            raise FileExistsError(f"Temporary output already exists: {temporary}")
        try:
            self.archive.save(temporary, compression_level=level)
            os.replace(temporary, target)
        finally:
            if temporary.exists():
                temporary.unlink()
        return target

    def _saved(self, target):
        self.dirty = False
        self._refresh_title()
        self.status_text.setText(f"Saved {target}")

    def discard(self):
        if not self.archive_path:
            return
        if QMessageBox.question(self, T("Discard edits"), T("Reload the original archive and discard all unsaved edits?")) != QMessageBox.StandardButton.Yes:
            return
        self._run(self._load_archive, self._loaded, T("Reloading original…"), self.archive_path)

    def save_report(self):
        if not self.report:
            return
        path, _ = QFileDialog.getSaveFileName(self, T("Save scan report"), "scan_report.json", T("JSON (*.json)"))
        if path:
            try:
                save_report_json(self.report, Path(path))
                self.status_text.setText(f"Report saved: {path}")
            except Exception as exc:
                QMessageBox.critical(self, T("Report failed"), str(exc))

    def format_manager(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(T("Format Manager"))
        layout = QVBoxLayout(dialog)
        checks = []
        try:
            paths = self.registry.list_files()
        except Exception as exc:
            QMessageBox.critical(self, T("Format Manager"), str(exc))
            return
        disabled = {str(Path(x)) for x in self.format_selection.get("disable", [])}
        for path in paths:
            check = QCheckBox(path.name)
            check.setChecked(str(path) not in disabled and path.name not in disabled)
            checks.append((path, check))
            layout.addWidget(check)
        add = QPushButton(T("Add external JSON definition…"))
        layout.addWidget(add)
        def add_external():
            source, _ = QFileDialog.getOpenFileName(dialog, T("Add format JSON"), "", T("JSON (*.json)"))
            if not source:
                return
            try:
                from drp_toolkit.detection.loader import load_formats
                load_formats(source)
                target = self.root / "formats" / Path(source).name
                if target.exists():
                    raise FileExistsError(target)
                shutil.copy2(source, target)
                QMessageBox.information(dialog, T("Format Manager"), T("Definition copied. Reopen manager to enable it."))
            except Exception as exc:
                QMessageBox.critical(dialog, T("Invalid definition"), str(exc))
        add.clicked.connect(add_external)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.format_selection = {
                "disable": [str(p) for p, c in checks if not c.isChecked()],
                "add": [], "only": None,
            }
            if self.archive:
                self.scan_again()

    def load_profile(self):
        path, _ = QFileDialog.getOpenFileName(self, T("Load profile"), str(self.root), T("JSON (*.json)"))
        if not path:
            return
        try:
            selection = read_profile(Path(path))
            self.registry.load(**selection)
            self.format_selection = {"disable": selection.get("disable", []), "add": selection.get("add", []), "only": selection.get("only")}
            self.profile_path = Path(path)
            self.status_text.setText(f"Profile loaded: {path}")
            if self.archive:
                self.scan_again()
        except Exception as exc:
            QMessageBox.critical(self, T("Profile error"), str(exc))

    def save_profile_as(self):
        path, _ = QFileDialog.getSaveFileName(self, T("Save profile"), "profile.json", T("JSON (*.json)"))
        if not path:
            return
        try:
            save_profile(Path(path), self.format_selection)
            self.profile_path = Path(path)
            self.status_text.setText(f"Profile saved: {path}")
        except Exception as exc:
            QMessageBox.critical(self, T("Profile error"), str(exc))

    def compression_lab(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(T("Compression / Subfile Lab"))
        form = QFormLayout(dialog)
        operation = QComboBox()
        operation.addItems([
            T("Compress bytes (Zlib)"),
            T("Decompress Zlib bytes"),
            T("Build and serialize DRP Subfile"),
            T("Verify compressed bytes against original"),
        ])
        data = QPlainTextEdit()
        data.setPlaceholderText("UTF-8 text or hexadecimal bytes (depending on input mode).")
        hex_mode = QCheckBox(T("Interpret primary input as hexadecimal bytes"))
        level = QSpinBox()
        level.setRange(0, 9)
        level.setValue(6)
        padding = QLineEdit("00")
        original = QPlainTextEdit()
        original.setPlaceholderText("Original bytes for verification (hex or UTF-8, using the same input mode).")
        verify = QCheckBox("Verify compression round-trip")
        verify.setChecked(True)
        result = QPlainTextEdit()
        result.setReadOnly(True)
        run = QPushButton(T("Run operation"))

        def read_input(widget):
            return bytes.fromhex(widget.toPlainText()) if hex_mode.isChecked() else widget.toPlainText().encode("utf-8")

        def execute():
            try:
                raw = read_input(data)
                mode = operation.currentIndex()
                if mode == 0:
                    packed = compress_data(raw, level.value(), verify=verify.isChecked())
                    result.setPlainText(
                        f"Input: {len(raw)} bytes\nCompressed: {len(packed)} bytes\n"
                        f"get_compressed_size(): {get_compressed_size(raw, level.value())} bytes\n"
                        f"Ratio: {len(packed) / max(1, len(raw)) * 100:.1f}%\n"
                        f"Verified: {verify_compression(raw, packed)}\n\nHex:\n{packed.hex(' ')}"
                    )
                elif mode == 1:
                    expanded = decompress_data(raw)
                    result.setPlainText(f"Expanded: {len(expanded)} bytes\n\nHex:\n{expanded.hex(' ')}")
                elif mode == 2:
                    pad = bytes.fromhex(padding.text())
                    subfile = build_subfile(raw, level=level.value(), padding_byte=pad)
                    stored = serialize_subfile(subfile)
                    result.setPlainText(
                        f"Expanded: {subfile.decompressed_size} bytes\n"
                        f"Compressed: {len(subfile.compressed_data)} bytes\n"
                        f"Padding: {len(subfile.padding)} bytes\n"
                        f"Stored: {len(stored)} bytes (16-byte aligned)\n\n"
                        f"Serialized hex:\n{stored.hex(' ')}"
                    )
                else:
                    expected = read_input(original)
                    result.setPlainText(
                        f"Round-trip valid: {verify_compression(expected, raw)}\n"
                        f"Original: {len(expected)} bytes\nCompressed: {len(raw)} bytes"
                    )
            except Exception as exc:
                result.setPlainText(f"{type(exc).__name__}: {exc}")

        operation.currentIndexChanged.connect(lambda index: original.setVisible(index == 3))
        original.setVisible(False)
        run.clicked.connect(execute)
        form.addRow(T("Operation"), operation)
        form.addRow(T("Input"), data)
        form.addRow("", hex_mode)
        form.addRow(T("Zlib level"), level)
        form.addRow(T("Padding byte (hex)"), padding)
        form.addRow(T("Original data"), original)
        form.addRow("", verify)
        form.addRow(run)
        form.addRow(T("Result"), result)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        buttons.accepted.connect(dialog.accept)
        form.addRow(buttons)
        dialog.resize(720, 650)
        dialog.exec()

    def _tab_changed(self, index):
        if index == 2 and self.validation:
            self.status_text.setText(T("Validation passed") if self.validation.is_valid else f"{len(self.validation.errors)} validation error(s)")

    def closeEvent(self, event):
        if self.dirty and QMessageBox.question(self, T("Unsaved changes"), T("Close and discard unsaved edits?")) != QMessageBox.StandardButton.Yes:
            event.ignore()
        else:
            event.accept()


# ---- V1-specific behavior, in the same module as the workspace ----

class V1Window(V1BaseWindow):
    """V1 adds file-backed Entry import, selective export compression and history."""

    def __init__(self, root: Path):
        super().__init__(root)
        self.setWindowTitle(self.windowTitle().replace("V2", "V1"))
        self.settings = self.settings.__class__("DRP Toolkit", "drp-Toolkit-UI-V1")
        self._baseline = None
        self._history_current = None
        self._undo_stack = []
        self._redo_stack = []
        self._install_v1_actions()
        self.hex_view.setFont(QFont("Consolas, Cascadia Mono, monospace", 9))
        self.hex_view.setStyleSheet("QPlainTextEdit { line-height: 1.25; }")

    def _refresh_title(self):
        name = self.archive_path.name if self.archive_path else T("No archive")
        self.setWindowTitle(f"drp-Toolkit V1 — {name}{' *' if self.dirty else ''}")

    def _install_v1_actions(self):
        save_action = QAction(T("Export Wizard…"), self)
        save_action.setShortcut(QKeySequence.StandardKey.Save)
        save_action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        save_action.triggered.connect(self.save_dialog)
        self.addAction(save_action)

        undo_action = QAction(T("Undo"), self)
        undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        undo_action.triggered.connect(self.undo)
        self.addAction(undo_action)

        redo_action = QAction(T("Redo"), self)
        redo_action.setShortcut(QKeySequence.StandardKey.Redo)
        redo_action.triggered.connect(self.redo)
        self.addAction(redo_action)

        menu = self.menuBar().addMenu(T("Edit"))
        menu.addAction(undo_action)
        menu.addAction(redo_action)
        menu.addSeparator()
        menu.addAction(save_action)

        language_menu = self.menuBar().addMenu(T("Language"))
        for code in available_languages():
            action = language_menu.addAction(language_name(code))
            action.setCheckable(True)
            action.setChecked(code == self.settings.value("language", "en"))
            action.triggered.connect(lambda checked=False, value=code: self._set_language(value))

    def _set_language(self, code):
        self.settings.setValue("language", code)
        QMessageBox.information(self, T("Restart required"), T("The language will be applied the next time you launch drp-Toolkit."))

    def _loaded(self, result):
        super()._loaded(result)
        self._baseline = copy.deepcopy(self.archive)
        self._history_current = copy.deepcopy(self.archive)
        self._undo_stack.clear()
        self._redo_stack.clear()
        self.populate_tree()

    @staticmethod
    def _safe_name_bytes(name: str) -> bytes:
        raw = name.encode("utf-8", errors="replace")[:64]
        while raw:
            try:
                raw.decode("utf-8")
                break
            except UnicodeDecodeError:
                raw = raw[:-1]
        return raw.ljust(64, b"\x00")

    def _entry_from_files(self, paths, name, level):
        if not 1 <= len(paths) <= 4:
            raise ValueError("A single Entry can contain 1–4 files because Core supports at most four Subfiles per Entry.")
        payloads = [Path(p).read_bytes() for p in paths]
        template = self.archive.entries[0] if self.archive.entries else None
        raw_header = bytearray(template.raw_header if template else bytes(0x60))
        name_raw = self._safe_name_bytes(name)
        raw_header[:0x40] = name_raw
        raw_header[0x44:0x48] = (0x60).to_bytes(4, "big")
        raw_header[0x4A:0x4C] = len(payloads).to_bytes(2, "big")
        raw_header[0x50:0x60] = bytes(16)
        subfiles = [build_subfile(data, level=level, padding_byte=b"\x00") for data in payloads]
        entry = DRPEntry(
            name_raw=name_raw,
            filetype_a=template.filetype_a if template else 0,
            filetype_b=template.filetype_b if template else 0,
            entry_size=0x60,
            unknown_48=template.unknown_48 if template else 0,
            subfile_count=len(subfiles),
            padding_field=template.padding_field if template else 0,
            file_end_offsets=(0, 0, 0, 0),
            subfiles=subfiles,
            raw_header=bytes(raw_header),
        )
        return entry

    def _select_import_kind(self, title):
        choices = [T("DRP archive Entry"), T("All files (create an Entry)")]
        choice, ok = QInputDialog.getItem(self, title, T("Import source"), choices, 0, False)
        if not ok:
            return None
        return "drp" if choice == choices[0] else "files"

    def _import_drp_entry(self, path, title):
        source = DRPArchive.from_file(path)
        if not source.entries:
            raise ValueError(T("Source archive contains no Entries."))
        labels = [f"{i}: {self._entry_name(e)}" for i, e in enumerate(source.entries)]
        selected, ok = QInputDialog.getItem(self, title, T("Choose source Entry"), labels, 0, False)
        return source.entries[labels.index(selected)] if ok else None

    def _import_files_entry(self, title):
        paths, _ = QFileDialog.getOpenFileNames(
            self, title, "", T("All files (*)")
        )
        if not paths:
            return None
        if len(paths) > 4:
            raise ValueError(
                f"You selected {len(paths)} files. One Entry supports at most four Subfiles. "
                "Please select no more than four files."
            )
        layout_note = (
            "1 file will be packed as 1 Entry containing 1 Subfile."
            if len(paths) == 1
            else f"{len(paths)} files will be packed into 1 Entry containing {len(paths)} Subfiles."
        )
        QMessageBox.information(
            self, T("Entry / Subfile layout"),
            layout_note + "\nThe current DRP Core limit is 4 Subfiles per Entry."
        )
        default_name = Path(paths[0]).stem if len(paths) == 1 else f"{Path(paths[0]).stem}_group"
        name, ok = QInputDialog.getText(self, T("Entry name"), T("Name for the new Entry:"), text=default_name)
        if not ok:
            return None
        level, ok = QInputDialog.getInt(self, T("Compression"), T("Zlib level (0–9)"), 6, 0, 9)
        if not ok:
            return None
        return self._entry_from_files(paths, name, level)

    def add_entry(self):
        if not self.archive:
            return
        kind = self._select_import_kind(T("Add Entry"))
        if not kind:
            return
        try:
            if kind == "drp":
                path, _ = QFileDialog.getOpenFileName(self, T("Import Entry from DRP"), "", T("DRP archives (*.drp);;All files (*)"))
                if not path:
                    return
                entry = self._import_drp_entry(path, T("Select Entry to add"))
            else:
                entry = self._import_files_entry(T("Choose files for new Entry"))
            if entry is not None:
                self.archive.add_entry(entry)
                self._edit_done()
        except Exception as exc:
            QMessageBox.critical(self, T("Add Entry failed"), str(exc))

    def replace_entry(self):
        kind, ei, si = self._single_node()
        if not self.archive or kind != "entry":
            QMessageBox.information(self, T("Replace Entry"), T("Select exactly one Entry."))
            return
        source_kind = self._select_import_kind(T("Replace Entry"))
        if not source_kind:
            return
        try:
            if source_kind == "drp":
                path, _ = QFileDialog.getOpenFileName(self, T("Replacement source DRP"), "", T("DRP archives (*.drp);;All files (*)"))
                if not path:
                    return
                entry = self._import_drp_entry(path, T("Select replacement Entry"))
            else:
                entry = self._import_files_entry(T("Choose replacement files"))
            if entry is not None:
                self.archive.replace_entry(ei, entry)
                self._edit_done()
        except Exception as exc:
            QMessageBox.critical(self, T("Replace Entry failed"), str(exc))

    def _edit_done(self):
        if self.archive is not None and self._history_current is not None:
            self._undo_stack.append(copy.deepcopy(self._history_current))
            if len(self._undo_stack) > 100:
                self._undo_stack.pop(0)
            self._history_current = copy.deepcopy(self.archive)
            self._redo_stack.clear()
        super()._edit_done()

    def _restore_history(self, source_stack, destination_stack, label):
        if not self.archive or not source_stack:
            return
        destination_stack.append(copy.deepcopy(self.archive))
        self.archive = copy.deepcopy(source_stack.pop())
        self._history_current = copy.deepcopy(self.archive)
        self.dirty = self._baseline is None or self.archive.entries != self._baseline.entries or self.archive.header != self._baseline.header
        self._refresh_title()
        self._refresh_all()
        self._run(self._scan_current, self._edited_scanned, f"{label} — refreshing scan…")

    def undo(self):
        self._restore_history(self._undo_stack, self._redo_stack, T("Undo"))

    def redo(self):
        self._restore_history(self._redo_stack, self._undo_stack, T("Redo"))

    def populate_tree(self):
        super().populate_tree()
        if not self.archive:
            return
        baseline_entries = self._baseline.entries if self._baseline else []
        for ei in range(self.tree.topLevelItemCount()):
            node = self.tree.topLevelItem(ei)
            current = self.archive.entries[ei]
            changed = ei >= len(baseline_entries) or current != baseline_entries[ei]
            if changed:
                node.setText(0, node.text(0) + "  [Entry *]")
            for si in range(node.childCount()):
                child = node.child(si)
                sf = current.subfiles[si]
                sf_changed = ei >= len(baseline_entries) or si >= len(baseline_entries[ei].subfiles)
                if not sf_changed:
                    sf_changed = sf != baseline_entries[ei].subfiles[si]
                if sf_changed:
                    child.setText(0, child.text(0) + "  [*]")

    @staticmethod
    def _hex_dump(data):
        lines = []
        for offset in range(0, len(data), 16):
            chunk = data[offset:offset + 16]
            left = " ".join(f"{b:02X}" for b in chunk[:8])
            right = " ".join(f"{b:02X}" for b in chunk[8:])
            hex_part = f"{left:<23}  {right:<23}"
            ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            lines.append(f"{offset:08X}  {hex_part}  |{ascii_part}|")
        return "\n".join(lines)

    def _changed_subfiles(self):
        changed = set()
        baseline_entries = self._baseline.entries if self._baseline else []
        for ei, entry in enumerate(self.archive.entries):
            for si, sf in enumerate(entry.subfiles):
                if ei >= len(baseline_entries) or si >= len(baseline_entries[ei].subfiles):
                    changed.add((ei, si))
                elif sf != baseline_entries[ei].subfiles[si]:
                    changed.add((ei, si))
        return changed

    def _selected_subfiles(self):
        result = set()
        for kind, ei, si in self._nodes():
            if kind == "subfile":
                result.add((ei, si))
            elif kind == "entry":
                result.update((ei, x) for x in range(len(self.archive.entries[ei].subfiles)))
        return result

    def _build_export_bytes(self, level, scope, selected):
        entries = copy.deepcopy(self.archive.entries)
        changed = self._changed_subfiles()
        expanded_total = 0
        compressed_total = 0
        output_parts = []
        for ei, entry in enumerate(entries):
            rebuilt_subfiles = []
            for si, sf in enumerate(entry.subfiles):
                expanded_total += sf.decompressed_size
                should_recompress = (
                    scope == "all"
                    or (scope == "changed" and (ei, si) in changed)
                    or (scope == "selected" and (ei, si) in selected)
                )
                if should_recompress:
                    raw = decompress_subfile(sf)
                    sf = build_subfile(raw, level=level)
                compressed_total += len(sf.compressed_data)
                rebuilt_subfiles.append(sf)
            DRPArchive._sync_entry_layout(entry, rebuilt_subfiles)
            output_parts.append(entry.raw_header + b"".join(serialize_subfile(sf) for sf in entry.subfiles))
        header = bytearray(self.archive.header.raw)
        header[0x16:0x18] = len(entries).to_bytes(2, "big")
        archive_bytes = bytes(header) + b"".join(output_parts)
        return archive_bytes, compressed_total, expanded_total

    def save_dialog(self):
        if not self.archive:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(T("Export Wizard"))
        form = QFormLayout(dialog)
        description = QLabel(
            T("Choose which Subfiles should be recompressed. Other Subfiles retain their existing compressed streams.")
        )
        description.setWordWrap(True)
        level = QSpinBox()
        level.setRange(0, 9)
        level.setValue(6)
        scope = QComboBox()
        scope.addItem(T("All Subfiles"), "all")
        scope.addItem(T("Changed / New Subfiles"), "changed")
        scope.addItem(T("Selected Subfiles"), "selected")
        verify = QCheckBox(T("Validate archive before export"))
        verify.setChecked(True)
        form.addRow(description)
        form.addRow(T("Recompression scope"), scope)
        form.addRow(T("Zlib level"), level)
        form.addRow("", verify)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        selected = self._selected_subfiles()
        if scope.currentData() == "selected" and not selected:
            QMessageBox.information(self, T("Export Wizard"), T("Select one or more Entries/Subfiles first."))
            return
        if verify.isChecked():
            from drp_toolkit.validation import validate_archive
            report = validate_archive(self.archive.header, self.archive.entries)
            if not report.is_valid:
                QMessageBox.warning(self, T("Validation failed"), f"{len(report.errors)} error(s). Fix them before exporting.")
                return
        default = str(self.archive_path.with_name(self.archive_path.stem + "_v1_export.drp"))
        path, _ = QFileDialog.getSaveFileName(self, T("Export rebuilt DRP"), default, T("DRP archives (*.drp);;All files (*)"))
        if not path:
            return
        target = Path(path)
        if target.exists():
            if QMessageBox.question(self, T("Overwrite?"), f"Replace existing file?\n{target}") != QMessageBox.StandardButton.Yes:
                return
        self._run(self._save_v1_export, self._saved_v1_export, T("Building and exporting DRP…"), target, level.value(), scope.currentData(), selected)

    def _save_v1_export(self, target, level, scope, selected):
        if target.exists():
            temporary = target.with_name(target.name + ".v1-tmp")
        else:
            temporary = target.with_name(target.name + ".v1-tmp")
        if temporary.exists():
            raise FileExistsError(f"Temporary output already exists: {temporary}")
        try:
            data, compressed, expanded = self._build_export_bytes(level, scope, selected)
            temporary.write_bytes(data)
            os.replace(temporary, target)
        finally:
            if temporary.exists():
                temporary.unlink()
        ratio = (compressed / expanded * 100.0) if expanded else 0.0
        return target, compressed, expanded, ratio

    def _saved_v1_export(self, result):
        target, compressed, expanded, ratio = result
        self.dirty = False
        self._baseline = copy.deepcopy(self.archive)
        self._history_current = copy.deepcopy(self.archive)
        self._undo_stack.clear()
        self._redo_stack.clear()
        self._refresh_title()
        self.populate_tree()
        self.status_text.setText(f"Saved {target}")
        QMessageBox.information(
            self, T("Export complete"),
            f"File: {target}\nExpanded payload: {expanded:,} bytes\n"
            f"Compressed payload: {compressed:,} bytes\n"
            f"Compressed / expanded: {ratio:.2f}%"
        )
