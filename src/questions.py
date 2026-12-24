"""Permanent local history of questions asked from the grammar window."""

from interface_language import ui
from desktop_style import THEME, caption, decorate
import hashlib
from html import escape
import re
from urllib.parse import quote, unquote
import json
from pathlib import Path
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QHeaderView, QHBoxLayout, QCheckBox,
    QLineEdit,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)
from cards import button, selected_card


def import_history(db, path=Path.home() / ".config/grammaire/history.json"):
    if not path.exists():
        return
    history = json.loads(path.read_text(encoding="utf8"))
    with db:
        for sentence, rows in history.get("answers", {}).items():
            for i, entry in enumerate(rows):
                result = entry["result"]
                key = json.dumps([sentence, i, entry], sort_keys=True)
                db.execute(
                    """INSERT OR IGNORE INTO questions
                    (created,sentence,question,model,response,legacy_key) VALUES (?,?,?,?,?,?)""",
                    (
                        entry["time"],
                        sentence,
                        entry["question"],
                        result.get("model", "Archive"),
                        json.dumps(result, ensure_ascii=False),
                        hashlib.sha256(key.encode()).hexdigest(),
                    ),
                )


def answer(row):
    if not row["response"]:
        return row["error"] or "En attente"
    data = json.loads(row["response"])
    lines = [data.get("answer", "")]
    for e in data.get("errors") or []:
        lines.append(f"{e['passage']} → {e['correction']} · {e['explanation']}")
    lines.extend([data.get("corrected"), *(data.get("better") or [])])
    return "\n\n".join(filter(None, lines))


TERM = re.compile(r"\[\[([^\[\]\n]{2,80})\]\]")


def linked_answer(value):
    """Only locally constructed grammar links are clickable."""
    parts = TERM.split(value)
    for i, text in enumerate(parts):
        if i % 2:
            parts[i] = f'<a href="grammar:{quote(text, safe="")}">{escape(text)}</a>'
        else:
            parts[i] = escape(text)
    return "".join(parts).replace("\n", "<br>")


def open_term(app, url):
    if url.scheme() == "grammar":
        app.search_grammar(unquote(bytes(url.toEncoded()).decode().partition(":")[2]))


class Questions(QWidget):
    def __init__(self, app):
        super().__init__(app, Qt.Window)
        self.setStyleSheet(THEME)
        self.app = app
        self.resize(1050, 690)
        self.setWindowTitle(ui("Questions et réponses"))
        layout = QVBoxLayout(self)
        self.search = QLineEdit(placeholderText=ui("Rechercher une phrase, une question ou une réponse…"))
        self.search.textChanged.connect(lambda: self.refresh())
        self.search.setClearButtonEnabled(True)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        bar.addWidget(self.search, 1)
        self.full_table = QCheckBox(ui("Toutes les colonnes"))
        bar.addWidget(self.full_table)
        self.split = split = QSplitter()
        split.setHandleWidth(10)
        split.setChildrenCollapsible(False)
        layout.addWidget(split)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Date", ui("Phrase"), "Question", ui("Réponse"), ui("Modèle")])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setDefaultSectionSize(39)
        self.table.currentCellChanged.connect(self.preview)
        split.addWidget(self.table)
        self.text = QTextBrowser()
        self.text.setOpenLinks(False)
        self.text.document().setDocumentMargin(22)
        self.text.anchorClicked.connect(lambda url: open_term(app, url))
        split.addWidget(self.text)
        self.resume = button(ui("Reprendre dans le diagrammeur"), self.reopen)
        self.full_table.toggled.connect(self.set_columns)
        self.set_columns(False)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.count = caption()
        actions.addWidget(self.count, 1)
        actions.addWidget(decorate(self.resume, "diagram"))
        self.table.cellDoubleClicked.connect(lambda: self.reopen())
        self.create = button(ui("Créer une carte · sélection pour un texte à trous"), self.card)
        actions.addWidget(decorate(self.create, "plus", primary=True))
        self.create.setText(ui("Créer une carte"))

    def set_columns(self, full):
        self.split.setOrientation(Qt.Vertical if full else Qt.Horizontal)
        self.split.setSizes([300, 330] if full else [420, 590])
        for column in (1, 3, 4):
            self.table.setColumnHidden(column, not full)

    def refresh(self, ref=None):
        key = self.app.fold(self.search.text())
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        self.rows = {}
        focus = None
        total = 0
        for row in self.app.study.db.execute("SELECT * FROM questions ORDER BY id DESC"):
            total += 1
            values = [
                row["created"],
                row["sentence"],
                row["question"],
                TERM.sub(r"\1", answer(row)),
                row["model"],
            ]
            if key not in self.app.fold(" ".join(values)):
                continue
            i = len(self.rows)
            self.rows[row["id"]] = row
            self.table.insertRow(i)
            for j, value in enumerate(values):
                cell = QTableWidgetItem(value)
                cell.setData(Qt.UserRole, row["id"])
                cell.setToolTip(escape(value))
                self.table.setItem(i, j, cell)
                if ref == row["id"] and j == 2:
                    focus = cell
        self.count.setText(ui("Résultats  {} / {}").format(len(self.rows), total))
        self.table.setSortingEnabled(True)
        if self.rows:
            self.table.setCurrentItem(focus or self.table.item(0, 0))
        self.preview()

    def preview(self):
        cell = self.table.currentItem()
        self.row = self.rows.get(cell.data(Qt.UserRole)) if cell else None
        self.resume.setEnabled(bool(self.row))
        self.create.setEnabled(bool(self.row and self.row["response"]))
        self.text.clear()
        if self.row:
            self.front = self.row["sentence"] + "\n\n" + self.row["question"]
            self.text.setHtml(
                '<p style="color:#526d7c">' + escape(self.row["created"]) + '  ·  ' +
                escape(self.row["model"]) + '</p><p style="color:#14675f;font-size:18px">' +
                escape(self.row["sentence"]).replace("\n", "<br>") + '</p><h2>' +
                escape(self.row["question"]).replace("\n", "<br>") + '</h2>' + linked_answer(answer(self.row))
            )
        else:
            self.text.setPlainText(ui("Aucun résultat. Essayez un autre mot.") if self.search.text()
                                   else ui("Les questions posées dans le diagrammeur apparaîtront ici."))

    def reopen(self):
        if self.row:
            self.app.show_diagram(sentence=self.row["sentence"])

    def card(self):
        row = self.row
        data = (
            selected_card(self.text)
            if self.text.textCursor().hasSelection()
            else dict(
                kind="Grammaire",
                front=self.front,
                back=TERM.sub(r"\1", answer(row)),
                sentence=row["sentence"],
            )
        )
        data["source"] = "Questions · " + row["model"]
        self.app.edit_card(data, [("question", str(row["id"]), row["question"])])
