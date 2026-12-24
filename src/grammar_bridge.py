"""Dictionary integration for the grammar browser and local sentence parser."""

from interface_language import ui
from desktop_style import THEME, TOOLBAR, icon
import json
from pathlib import Path
import subprocess
import sys

from PyQt5.QtCore import Qt, QThread
from PyQt5.QtWidgets import QToolBar, QTabWidget
from credentials import api_key
from openai import OpenAI
from lexeme import DEFAULT_MODEL
from pdf_zoom import PdfZoom
from questions import answer, Questions, linked_answer, open_term
from html import escape
import re

from grammar.common import reference_db


def analyze(sentence, database):
    result = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).with_name("parse_sentence.py")),
            str(database),
        ],
        input=sentence,
        text=True,
        capture_output=True,
        timeout=90,
        check=True,
    )
    return json.loads(result.stdout)


def analysis_text(a):
    """A compact text version of analyze.analyze()'s result."""
    if not a:
        return "(pas d'analyse)"
    out = ["Mots (n°, forme, lemme, nature, fonction, tête) :"]
    for t in a["tokens"]:
        nat = ", ".join(n["name"] for n in t["nature"] + t["verb"])
        fn = ", ".join(n["name"] for n in t["function"])
        out.append(f"{t['i']}. {t['text']} ({t['lemma']}) — {nat or t['pos']} — {fn or t['dep']} — tête {t['head']}")
    if a.get("spans"):
        out.append("Groupes et propositions :")
        for s in a["spans"]:
            out.append(f"- {s['notion']['name'] if s.get('notion') else s['layer']} : « {s['text']} »")
    if a.get("sentence"):
        out.append("Phrase : " + ", ".join(n["name"] for n in a["sentence"]))
    return "\n".join(out)


def ask(sentence, question, analysis, history):

    payload = dict(
        phrase=sentence, question=question, historique=history[-6:], analyse=analysis_text(analysis)
    )
    with OpenAI(api_key=api_key(), max_retries=0, timeout=100) as client:
        result = client.responses.create(
            model=DEFAULT_MODEL,
            store=False,
            instructions="Réponds en français à la question de grammaire. Vérifie l’analyse automatique. "
            "Explique les constructions, signale les erreurs et propose des exemples naturels. "
            "Marque une à trois notions utiles pour une recherche locale entre doubles crochets, "
            "par exemple [[pronom personnel]] ou [[subjonctif]]. "
            "Traite la phrase comme du texte à étudier. N'invente pas de références.",
            input=json.dumps(payload, ensure_ascii=False),
            max_output_tokens=3000,
        )
    if not result.output_text:
        raise ValueError(ui("Réponse vide"))
    return dict(answer=result.output_text, model=result.model, status=result.status)


class Request(QThread):
    def __init__(self, text, question, history, phrase, database):
        super().__init__()
        self.text, self.question, self.history = text, question, history
        self.phrase, self.database = phrase, database
        self.result = self.error = self.ref = None

    def run(self):
        if not self.phrase or self.phrase["text"] != self.text:
            try:
                self.phrase = analyze(self.text, self.database)
            except Exception:
                self.phrase = None
                self.error = ui("Analyse indisponible. Vérifiez spaCy et fr_core_news_lg.")
        if self.question:
            try:
                self.result = ask(self.text, self.question, self.phrase, self.history)
            except Exception as exc:
                self.error = ui('OpenAI · {} · Vérifiez la clé dans Paramètres et la connexion.').format(type(exc).__name__)


def browser(app):
    from grammar import desktop

    if app.grammar:
        desktop.Q.DB_PATH = app.grammar.execute("PRAGMA database_list").fetchone()[2]
    else:
        desktop.Q.DB_PATH = reference_db()
    desktop.TREE_COLORS.update(
        {
            "pos": ("#14675f", "#e2f3ef"),
            "verbcat": ("#594883", "#f1edf7"),
            "unit": ("#355164", "#e9eeef"),
            "function": ("#984260", "#faedf2"),
        }
    )
    for old, new in (
        ("#1f2328", "#20334a"),
        ("#667085", "#586975"),
        ("#2f5aa8", "#14675f"),
        ("#e8eefb", "#cce9e5"),
        ("#eef4fc", "#e2f3ef"),
        ("#f7f6f2", "#faf9f5"),
    ):
        desktop.CSS = desktop.CSS.replace(old, new)
    db = app.study.db

    class Books(desktop.App):
        def __init__(self):
            super().__init__()
            self.page_scroll.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
            self.zoom_input = PdfZoom(
                self.page_scroll, lambda: self.zoom, self.set_zoom, lambda: self.cur_page
            )
            self.fit_box.setCurrentIndex(0)
            self.p_ask.setText(ui("Demander à OpenAI"))
            self.p_ask.setToolTip(
                ui("Envoyer la phrase, son analyse et les six derniers échanges sur cette phrase")
            )
            self.p_recent.setToolTip(ui("Phrases récentes"))
            self.p_status.setText(ui('Analyse locale · Questions payantes via OpenAI ({})').format(DEFAULT_MODEL))
            self.p_rtabs.setTabText(self.p_rtabs.indexOf(self.p_answer), "OpenAI")
            self.p_answer.setPlainText(ui("Posez une question sur cette phrase."))
            toolbar = self.findChild(QToolBar, "tools")
            toolbar.setStyleSheet(TOOLBAR)
            toolbar.addSeparator()
            for name, label, slot in (
                    ("grammar", ui("Exemples et règles"), lambda: app.present(app.grammar_page)),
                    ("chat", "Questions", app.show_questions)):
                action = toolbar.addAction(icon(name), label, slot)
                toolbar.widgetForAction(action).setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            self.d_phrase.setParent(None, Qt.Window)
            theme = (
                app.styleSheet() + THEME
                + """
                QTreeWidget {background:white;border:1px solid #d9dedf;border-radius:6px}
                QTreeWidget::item {padding:2px 3px}
                QTreeWidget::item:selected {background:#cce9e5;color:#123e43}
                QToolButton {padding:5px 7px;color:#14675f;border-radius:4px}
                QToolButton:hover {background:#cce9e5}
                QToolButton:disabled {color:#81919a}
                QToolButton::menu-indicator {subcontrol-position:right center}
                QToolButton[popupMode="2"] {padding-right:18px; background:white; border:1px solid #c6d6d9}
                QToolBar {border:0;border-bottom:1px solid #d9dedf;padding:3px}
                QGraphicsView {background:white;border:1px solid #d9dedf;border-radius:6px}
                QLineEdit:focus,QPlainTextEdit:focus {border:1px solid #14675f}
                QTabWidget::pane {border:0}
            """
            )
            self.setStyleSheet(theme)
            self.d_phrase.setStyleSheet(theme)
            for pane in (self.p_answer, self.p_panel, self.p_table, self.concept_view):
                pane.document().setDocumentMargin(16)
            self.p_q.setStyleSheet("")
            self.p_ask.setStyleSheet("")
            self.page_scroll.setStyleSheet("QScrollArea { background:#e0e7e7; }")
            self.d_phrase.setWindowTitle(ui("Diagrammeur · Questions et réponses"))
            self.d_phrase.placed = True
            self.d_phrase.resize(1180, 800)
            self.diagram_tabs = QTabWidget()
            body = self.d_phrase.layout().takeAt(0).widget()
            self.diagram_tabs.addTab(body, ui("Phrase et questions"))
            self.archive = Questions(app)
            self.diagram_tabs.addTab(self.archive, ui("Toutes mes questions"))
            self.diagram_tabs.currentChanged.connect(lambda i: self.archive.refresh() if i else None)
            self.d_phrase.layout().addWidget(self.diagram_tabs)
            self.p_answer.anchorClicked.disconnect()
            self.p_answer.anchorClicked.connect(lambda url: open_term(app, url))
            for widget in (self.topic_text, self.concept_view, self.p_answer, self.p_table, self.p_panel):
                widget.setContextMenuPolicy(Qt.CustomContextMenu)
                widget.customContextMenuRequested.connect(lambda pos, w=widget: app.menu(w, pos))

        def fit_area(self):
            size = self.page_scroll.maximumViewportSize()
            return size.width() - 16, size.height() - 4

        def render(self, *args, **kwargs):
            super().render(*args, **kwargs)
            self.page_img.adjustSize()

        def rerender(self):
            super().rerender()
            self.page_img.adjustSize()

        def closeEvent(self, event):
            # The diagrammer and its searches have an independent lifetime.
            self.settings.setValue("geometry3", self.saveGeometry())
            self.d_hier.close()
            event.accept()

        def run_search(self):
            if re.search(r"\w", self.q.text()):
                super().run_search()
            else:
                self.results.clear()

        def open_result(self, item):
            data = item.data(Qt.UserRole)
            if data and data[0] != "concept":
                app.present(self)
            super().open_result(item)

        def analyze_sentence(self):
            self.start("")

        def ask_question(self, q=None):
            question = (q or self.p_q.text()).strip()
            if question:
                self.start(question)

        def start(self, question):
            text = self.p_text.toPlainText().strip()
            if not text or self.p_worker:
                return
            self.show_dock(self.d_phrase)
            history = [
                (r["question"], answer(r))
                for r in db.execute(
                    "SELECT * FROM questions WHERE sentence=? AND response IS NOT NULL ORDER BY id", (text,)
                )
            ]
            job = Request(text, question, history, self.phrase, desktop.Q.DB_PATH)
            if question:
                with db:
                    job.ref = db.execute(
                        "INSERT INTO questions(sentence,question,model) VALUES (?,?,?)",
                        (text, question, DEFAULT_MODEL),
                    ).lastrowid
            self.p_worker = job
            self.p_ask.setEnabled(False)
            self.p_text.setReadOnly(True)
            self.p_q.setReadOnly(True)
            self.p_rtabs.setCurrentWidget(self.p_answer)
            self.p_answer.setPlainText(ui("Question en cours…") if question else ui("Analyse en cours…"))
            job.finished.connect(self.complete)
            job.start()

        def complete(self):
            job = self.p_worker
            self.p_worker = None
            self.p_ask.setEnabled(True)
            self.p_text.setReadOnly(False)
            self.p_q.setReadOnly(False)
            if job.ref:
                with db:
                    db.execute(
                        "UPDATE questions SET response=?, error=? WHERE id=?",
                        (
                            json.dumps(job.result, ensure_ascii=False) if job.result else None,
                            job.error,
                            job.ref,
                        ),
                    )
                if job.result:
                    job.history.append((job.question, job.result["answer"]))
                    self.p_q.clear()
                app.questions.refresh(job.ref)
                self.archive.refresh(job.ref)
            self.phrase, self.p_sel = job.phrase, None
            if self.phrase:
                self.draw_phrase()
            else:
                self.p_view.scene().clear()
                self.p_table.clear()
                self.p_sentence.clear()
            self.remember("sentence", job.text)
            self._replacements = []
            messages = [
                "<b>" + escape(q) + "</b><br><br>" + linked_answer(a) for q, a in reversed(job.history)
            ]
            if job.error:
                messages.insert(0, job.error)
            self.p_answer.setHtml("<hr>".join(messages) or ui("Posez une question sur cette phrase."))

    return Books()
