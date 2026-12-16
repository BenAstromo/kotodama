"""Personal word bar and its local, draft-only editor."""
from __future__ import annotations

from html import escape

from aqt.qt import *

from . import focus, meanings, theme
from .jlpt_data import LEVELS


def _bar(item, known, total, gold, preview=False):
    from .progress_dialog import LevelBar
    return LevelBar("focus", known, total, force_max_gold=gold, compact=True,
                    colors=(item.fill, QColor(item.fill).darker(145).name()), glow=item.glow,
                    clickable=not preview, preview=preview)


def add_focus(page, header, tab, gold):
    from .progress_dialog import _section_card, _neon_quiet
    try:
        item = focus.load()
    except (OSError, ValueError) as exc:
        warning = QLabel("単語リストを読み込めません" if gold else "Cannot read word list")
        warning.setToolTip(str(exc))
        header.addWidget(warning)
        return

    def edit():
        dialog = Picker(tab, item, gold)
        saved = dialog.exec()
        dialog.deleteLater()
        if saved:
            pos = tab._scroll.verticalScrollBar().value()
            with _neon_quiet():
                tab.update_results(tab._results)
            scroll = tab._scroll
            QTimer.singleShot(0, lambda: scroll.verticalScrollBar().setValue(pos))

    if not item.words:
        button = QPushButton("＋ 単語リスト" if gold else "+ Word list")
        button.clicked.connect(edit)
        header.addWidget(button)
        return

    sources, known = focus.catalog(tab._results)
    row = QHBoxLayout()
    _section_card(page).addLayout(row)
    name = QLabel()
    name.setTextFormat(Qt.TextFormat.PlainText)
    name.setProperty("jlpt_gold_skip", True)
    name.setText(name.fontMetrics().elidedText(item.name, Qt.TextElideMode.ElideRight, 165))
    name.setToolTip(item.name)
    row.addWidget(name)
    bar = _bar(item, len(item.words & known), len(item.words & sources.keys()), gold)
    bar.setToolTip("Progress on selected words only. Click to see what’s left or edit the list.")
    bar.clicked.connect(edit)
    row.addWidget(bar, 1)
    button = QPushButton("編集…" if gold else "Edit…")
    button.clicked.connect(edit)
    row.addWidget(button)


class Words(QAbstractTableModel):
    """Only render visible rows, even when all 20,000 ranks are shown."""
    def __init__(self, picker):
        super().__init__(picker)
        self.picker = picker
        self.rows = []
        self.headers = ("", "単語", "読み", "意味", "出典", "状態") if picker.gold else (
            "", "Word", "Reading", "Meaning", "Lists", "Status")

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.headers)

    def headerData(self, section, orientation, role):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.headers[section]

    def data(self, index, role):
        if not index.isValid():
            return
        p = self.picker
        pair = self.rows[index.row()]
        if role == Qt.ItemDataRole.ToolTipRole:
            return meanings.tooltip_html(*pair)
        if role == Qt.ItemDataRole.DisplayRole:
            if index.column() == 3:
                entry = meanings.lookup(*pair)
                return entry[1][0][1] if entry and entry[1] else ""
            status = p.tr("Known", "習得済み") if pair in p.known else p.tr("To learn", "未習得")
            if not p.sources[pair]:
                status = p.tr("Excluded", "対象外")
            return ("✓" if pair in p.item.words else "＋", *pair, "",
                    "  ·  ".join(p.sources[pair]), status)[index.column()]
        if role == Qt.ItemDataRole.ForegroundRole and pair in p.item.words:
            return QColor("#ffda73" if p.gold else "#78e6da")


def _button(row, title, action):
    button = QPushButton(title)
    button.setAutoDefault(False)
    button.clicked.connect(action)
    row.addWidget(button)
    return button


def _row(layout):
    row = QHBoxLayout()
    layout.addLayout(row)
    return row


class Picker(QDialog):
    def __init__(self, tab, old, gold):
        super().__init__(tab)
        self.gold = gold
        t = self.tr
        self.setWindowTitle(t("Custom word list", "単語リスト"))
        self.resize(740, 585)
        self.item = focus.Focus(old.name, old.fill, old.glow, old.words.copy())
        self.sources, self.known = focus.catalog(tab._results)
        self.available = set(self.sources)
        for pair in old.words - self.available:
            self.sources[pair] = []  # keep suspended choices across edits
        self.searchable = {p: (focus.norm(p[0]), focus.hira(p[1])) for p in self.sources}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        top = _row(layout)
        self.name = QLineEdit()
        self.name.setMaxLength(48)
        self.name.setPlaceholderText(t("List name", "リスト名"))
        self.name.setText(old.name if old.words else t("My words", "私の単語"))
        top.addWidget(self.name, 1)
        self.colors = {}
        for key, title in (("fill", t("Bar", "バー")), ("glow", t("Glow", "光"))):
            self.colors[key] = _button(top, title, lambda _, k=key: self.choose(k))
        self.preview = _bar(self.item, 3, 5, gold, preview=True)
        self.preview.setToolTip(t("Color preview", "色のプレビュー"))
        top.addWidget(self.preview, 1)
        self.paint_colors()
        if gold:
            layout.addWidget(QLabel("天照モードでは選んだ色の代わりに金色で表示されます。"))

        filters = _row(layout)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("Search by word or reading", "単語・読みで検索"))
        self.search.setClearButtonEnabled(True)
        filters.addWidget(self.search, 1)
        self.source = QComboBox()
        self.source.addItems([t("All lists", "すべて"), "JLPT", *LEVELS, t("Top 20,000", "頻度上位2万語")])
        filters.addWidget(self.source)
        self.unknown = QCheckBox(t("Unknown only", "未習得のみ"))
        filters.addWidget(self.unknown)
        _button(filters, t("Paste words…", "単語を貼り付け…"), self.paste)

        controls = _row(layout)
        self.selected = QCheckBox(t("Selected only", "選択済みのみ"))
        controls.addWidget(self.selected)
        self.count = QLabel()
        controls.addWidget(self.count)
        controls.addStretch()
        self.bulk = _button(controls, "", self.toggle_all)
        self.model = Words(self)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        head.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 42)
        self.table.clicked.connect(self.toggle)
        layout.addWidget(self.table, 1)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        buttons = _row(layout)
        if old.words:
            _button(buttons, t("Remove bar", "バーを削除"), self.remove)
        buttons.addStretch()
        self.copy_btn = _button(buttons, t("Copy remaining", "未習得をコピー"), self.copy_remaining)
        _button(buttons, t("Cancel", "キャンセル"), self.reject)
        self.save_btn = _button(buttons, t("Save", "保存"), self.commit)
        self.selected.setChecked(bool(old.words))
        self.unknown.setChecked(bool(old.words - self.known))
        self.search.textChanged.connect(self.filter)
        self.source.currentIndexChanged.connect(self.filter)
        self.unknown.toggled.connect(self.filter)
        self.selected.toggled.connect(self.filter)
        theme.apply(self, gold=gold)
        self.filter()
        self.search.setFocus()

    def copy_remaining(self):
        remaining = (self.item.words & self.available) - self.known
        QApplication.clipboard().setText("\n".join(d + "\t" + r for d, r in sorted(remaining)))
        self.copy_btn.setText(self.tr("Copied", "コピー済み"))

    def tr(self, en, ja):
        return ja if self.gold else en

    def choose(self, key):
        color = QColorDialog.getColor(QColor(getattr(self.item, key)), self)
        if color.isValid():
            setattr(self.item, key, color.name())
            self.paint_colors()

    def paint_colors(self):
        for key, button in self.colors.items():
            color = QColor(getattr(self.item, key))
            icon = QPixmap(16, 16)
            icon.fill(color)
            button.setIcon(QIcon(icon))
        self.preview._fg = self.item.fill
        self.preview._bg = QColor(self.item.fill).darker(145).name()
        self.preview._glow = self.item.glow
        self.preview.update()

    def filter(self):
        query = focus.norm(self.search.text())
        reading = focus.hira(query)
        source = self.source.currentIndex()
        selected = self.selected.isChecked()
        unknown = self.unknown.isChecked()
        rows = []
        for pair, labels in self.sources.items():
            if selected and pair not in self.item.words or unknown and pair in self.known:
                continue
            if not labels and not selected:
                continue
            if source == 1 and not any(s.startswith("N") for s in labels):
                continue
            if 2 <= source < 7 and LEVELS[source - 2] not in labels:
                continue
            if source == 7 and not any(s.startswith("#") for s in labels):
                continue
            d, r = self.searchable[pair]
            if query in d or reading in r:
                rows.append(pair)
        if source == 7:
            rows.sort(key=lambda p: int(self.sources[p][-1][1:].replace(",", "")))
        if query:
            rows.sort(key=lambda p: (self.searchable[p][0] != query, self.searchable[p][1] != reading))
        self.model.beginResetModel()
        self.model.rows = rows
        self.model.endResetModel()
        self.table.scrollToTop()
        self.count.setText(self.tr(f"{len(rows):,} shown", f"{len(rows):,}件") if rows else
                           self.tr("No matches", "一致なし"))
        self.bulk.setEnabled(bool(rows))
        self.bulk.setText(self.tr("Remove shown", "表示分を外す") if selected
                          else self.tr("Add shown", "表示分を追加"))
        self.update_summary()

    def update_summary(self):
        words = self.item.words
        n, k = len(words), len(words & self.known)
        excluded = len(words - self.available)
        left = n - k - excluded
        text = self.tr(f"{n:,} selected   ·   {k:,} known   ·   {left:,} to learn",
                       f"{n:,}語を選択   ·   習得済み {k:,}語   ·   未習得 {left:,}語")
        if excluded:
            text += self.tr(f"   ·   {excluded} excluded from progress", f"   ·   対象外 {excluded}語")
        self.summary.setText(text)
        self.copy_btn.setText(self.tr("Copy remaining", "未習得をコピー"))
        self.copy_btn.setEnabled(bool(left))
        self.save_btn.setEnabled(bool(n))

    def toggle(self, index):
        self.item.words.symmetric_difference_update([self.model.rows[index.row()]])
        if self.selected.isChecked():
            pos = self.table.verticalScrollBar().value()
            self.filter()
            self.table.verticalScrollBar().setValue(pos)
        else:
            self.model.dataChanged.emit(index.siblingAtColumn(0), index.siblingAtColumn(5))
            self.update_summary()

    def toggle_all(self):
        if self.selected.isChecked():
            self.item.words.difference_update(self.model.rows)
        else:
            self.item.words.update(self.model.rows)
        self.filter()

    def commit(self):
        self.item.name = self.name.text().strip() or self.tr("My words", "私の単語")
        try:
            focus.save(self.item)
        except OSError as exc:
            QMessageBox.warning(self, self.windowTitle(), str(exc))
            return
        self.accept()

    def remove(self):
        if QMessageBox.question(self, self.windowTitle(), self.tr(
                "Remove this list and bar? Your Anki cards will stay unchanged.",
                "単語リストとバーを削除しますか？Ankiのカードは変わりません。")) == QMessageBox.StandardButton.Yes:
            self.item.words.clear()
            self.commit()

    def paste(self):
        t = self.tr
        dialog = QDialog(self)
        dialog.setWindowTitle(t("Select words by pasting", "貼り付けて単語を選択"))
        dialog.resize(600, 490)
        layout = QVBoxLayout(dialog)
        hint = QLabel(t(
            "Paste dictionary forms, one per line or separated by commas. "
            "Only matches from the JLPT lists and the top 20,000 count toward your bar.",
            "辞書形を改行か読点で区切ってください。JLPTリストか頻度上位2万語に一致した単語だけがバーの対象です。"))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        field = QPlainTextEdit()
        field.setPlaceholderText("食べる\n猫\n映画")
        layout.addWidget(field)
        status = QLabel()
        status.setWordWrap(True)
        layout.addWidget(status)
        report = QTextBrowser()
        report.setOpenLinks(False)
        layout.addWidget(report)
        buttons = _row(layout)
        skip = QCheckBox(t("Skip known words", "習得済みを除く"))
        buttons.addWidget(skip)
        buttons.addStretch()
        _button(buttons, t("Cancel", "キャンセル"), dialog.reject)
        add = _button(buttons, "", dialog.accept)
        pending = set()
        index = focus.index_words(self.available)
        choices, links = {}, []

        def preview():
            new, repeats, ambiguous, missing = focus.match(
                field.toPlainText(), index, self.item.words, choices)
            known = len(new & self.known)
            pending.clear()
            pending.update(new - self.known if skip.isChecked() else new)
            unresolved = sum(choices.get(key) not in options for key, options in ambiguous.items())
            status.setText(t(
                f"{len(pending):,} to add  ·  {len(missing):,} unmatched  ·  {unresolved:,} need a reading"
                f"  ·  {repeats:,} repeated  ·  {known:,} known",
                f"追加 {len(pending):,}語  ·  一致なし {len(missing):,}件  ·  読み未選択 {unresolved:,}件"
                f"  ·  重複 {repeats:,}件  ·  習得済み {known:,}語"))
            lines = []
            links.clear()
            if ambiguous:
                lines.append("<b>" + t("Pick a reading or leave it out", "読みを選択（未選択は除外）") + "</b>")
                for token, options in ambiguous.items():
                    parts = [escape(token)]
                    for pair in options:
                        mark = "✓ " if choices.get(token) == pair else ""
                        label = escape(pair[1] if pair[0] == token else f"{pair[0]} ({pair[1]})")
                        color = "#ffda73" if self.gold else "#78e6da"
                        parts.append(f'<a style="color:{color}" href="pick:{len(links)}">{mark}{label}</a>')
                        links.append((token, pair))
                    lines.append("　".join(parts))
            for title, values in [(t("No match", "一致なし"), missing),
                                  (t("Ready to add", "追加予定"), [f"{d} ({r})" for d, r in sorted(pending)])]:
                if values:
                    lines.append(f"<b>{title} ({len(values):,})</b><br>" + escape("、".join(values)))
            report.setHtml("<br>".join(lines))
            add.setText(t(f"Add {len(pending):,}", f"{len(pending):,}語を追加"))
            add.setEnabled(bool(pending))

        def pick(url):
            token, pair = links[int(url.path())]
            choices[token] = None if choices.get(token) == pair else pair
            pos = report.verticalScrollBar().value()
            preview()
            report.verticalScrollBar().setValue(pos)

        report.anchorClicked.connect(pick)
        field.textChanged.connect(preview)
        skip.toggled.connect(preview)
        theme.apply(dialog, gold=self.gold)
        preview()
        if dialog.exec():
            self.item.words.update(pending)
            self.search.clear()
            self.source.setCurrentIndex(0)
            self.selected.setChecked(True)
            self.unknown.setChecked(False)
            self.filter()
        dialog.deleteLater()
