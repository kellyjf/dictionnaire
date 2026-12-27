import os
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pymupdf
from PyQt5.QtCore import Qt, QUrl
from gui import QApplication, Dictionary
from reference import Difficulties, index_book
from questions import import_history
from grammar_bridge import Request, ask
from storage import initialize_schema


@patch('credentials.saved_key', new=lambda: 'offline-test')
class ReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize_schema(db)
        self.window = Dictionary(db)
        self.addCleanup(self.window.close)

    def test_both_books_and_navigation(self):
        index = self.root / "search.db"
        for name in ("A", "B"):
            path = self.root / (name + ".pdf")
            with pymupdf.open() as doc:
                doc.new_page().insert_text((30, 30), "Écrire")
                doc.new_page().insert_text((30, 30), "Fin")
                doc.save(path)
            index_book(path, index)
        books = Difficulties(self.window, self.root, index)
        books.reload()
        books.search.setText("ecrire")
        books.populate()
        self.assertEqual(books.tree.topLevelItemCount(), 2)
        books.tree.setCurrentItem(books.tree.topLevelItem(1).child(0))
        self.assertEqual(books.viewer.path.stem, "B")
        books.viewer.next.click()
        self.assertEqual(books.text.toPlainText().strip(), "Fin")
        self.assertFalse(books.viewer.next.isEnabled())
        books.viewer.prev.click()
        self.assertTrue(books.text.toPlainText().startswith("Écrire"))
        self.assertEqual(books.viewer.zoom, 1)

    def test_question_import_and_card_link(self):
        path = self.root / "history.json"
        path.write_text(
            json.dumps(
                {
                    "answers": {
                        "Il y va.": [
                            dict(
                                time="2026-12-20",
                                question="Pourquoi y ?",
                                result=dict(answer="Lieu", model="test"),
                            )
                        ]
                    }
                }
            )
        )
        w = self.window
        for _ in range(2):
            import_history(w.study.db, path)
        w.show_questions()
        self.assertEqual(w.questions.table.rowCount(), 1)
        w.questions.search.setText("absent")
        self.assertEqual(w.questions.table.rowCount(), 0)
        w.jump(QUrl("question/1"))
        with patch.object(w, "edit_card") as edit:
            w.questions.card()
            data, links = edit.call_args.args
            self.assertEqual(data["back"], "Lieu")
            self.assertEqual(links[0][:2], ("question", "1"))

    def test_index_sort_and_link(self):
        w = self.window
        view = w.robert
        view.articles = [(1, "âne", "ane", 1, 9), (2, "banc", "banc", 2, 100), (3, "ami", "ami", 3, None)]
        w.db.executemany("INSERT INTO pages_robert VALUES (?,'texte','test')", [(1,), (2,), (3,)])
        w.db.executemany(
            "INSERT INTO articles_robert VALUES (?,?,?,?)",
            [(i, name, name, p) for i, name, _, p, _ in view.articles],
        )
        view.filter()
        self.assertEqual(view.items.item(0, 0).text(), "banc")
        view.items.horizontalHeader().setSortIndicator(0, Qt.AscendingOrder)
        view.filter()
        self.assertEqual(view.items.item(0, 0).text(), "ami")
        with patch.object(w, "lookup_word") as lookup:
            view.items.cellClicked.emit(0, 0)
            lookup.assert_called_once_with("ami")

    def test_collocation_headword_groups_preserve_articles(self):
        w = self.window
        view = w.robert
        view.articles = [(1, "pas", "pas", 1, 12.7), (2, "pas", "pas", 2, 12.7), (3, "mot", "mot", 3, 12.6)]
        w.db.executemany("INSERT INTO pages_robert VALUES (?,'texte','test')", [(1,), (2,), (3,)])
        w.db.executemany(
            "INSERT INTO articles_robert VALUES (?,?,?,?)",
            [(i, name, name, p) for i, name, _, p, _ in view.articles],
        )
        view.filter()
        self.assertEqual(view.items.rowCount(), 2)
        self.assertEqual(view.items.item(0, 0).text(), "pas")
        self.assertEqual(view.items.item(0, 1).text(), "13")
        self.assertEqual(view.variants.count(), 2)
        view.variants.setCurrentIndex(1)
        self.assertEqual(view.article, 2)
        w.jump(QUrl("robert/2"))
        self.assertEqual(view.article, 2)
        self.assertEqual(view.items.rowCount(), 1)
        self.assertEqual(view.variants.currentIndex(), 1)

    def test_explicit_question_only(self):
        with (
            patch("grammar_bridge.analyze", return_value={"text": "Oui."}),
            patch("grammar_bridge.ask") as send,
        ):
            Request("Oui.", "", [], None, None).run()
            send.assert_not_called()
            send.side_effect = RuntimeError("private details")
            job = Request("Oui.", "Pourquoi ?", [], None, None)
            job.run()
            self.assertNotIn("private details", job.error)
            send.assert_called_once()

    def test_openai_response(self):
        with (
            patch("grammar_bridge.OpenAI") as api,
        ):
            create = api.return_value.__enter__.return_value.responses.create
            create.return_value = SimpleNamespace(
                output_text="Une réponse.", model="mock", status="completed"
            )
            self.assertEqual(ask("Oui.", "Pourquoi ?", None, [])["answer"], "Une réponse.")
            self.assertFalse(create.call_args.kwargs["store"])

    def test_book_outline_and_offsets(self):
        from difficulty_index import printed

        self.assertEqual(printed("Larousse", 55), 52)
        self.assertEqual(printed("Hanse", 159), 159)
        self.assertIsNone(printed("Larousse", 162))
        books = self.window.difficulties
        path = self.root / "Larousse.pdf"
        books.books[path] = (162, [])
        box = (10, 40, 100, 12)
        books.outlines[path] = [[("ÉCRIRE", 55, box, 0, ""), ("ÉCRIRE", 56, box, 1, "Exemple")]]
        with patch.object(books.viewer, "open") as show:
            books.populate()
            letter = books.tree.topLevelItem(0)
            self.assertEqual(letter.text(0), "E")
            heading = letter.child(0)
            self.assertEqual(heading.text(0), "ÉCRIRE")
            node = heading.child(0)
            self.assertEqual((node.text(2), node.text(3)), ("53", "56"))
            books.select(node)
            show.assert_called_with(path, 56, "", box)

    def test_saved_answer_search_link(self):
        from questions import linked_answer, open_term

        w = self.window
        html = linked_answer("<img> [[complément direct]]")
        self.assertNotIn("<img>", html)
        with patch.object(w, "search_grammar") as search:
            open_term(w, QUrl("grammar:compl%C3%A9ment%20direct"))
            search.assert_called_once_with("complément direct")
            open_term(w, QUrl("https://example.org"))
            search.assert_called_once()

    def test_diagram_window_if_installed(self):
        from grammar.common import reference_db

        if not Path(reference_db()).exists():
            self.skipTest("Grammar database absent")
        w = self.window
        with w.study.db:
            w.study.db.execute(
                "INSERT INTO questions(sentence,question,model,response) VALUES(?,?,?,?)",
                ("Il y va.", "Pourquoi ?", "test", json.dumps({"answer": "[[Pronom]]"})),
            )
        w.show_diagram()
        b = w.books
        self.assertTrue(b.d_phrase.isVisible())
        self.assertFalse(b.isVisible())
        b.diagram_tabs.setCurrentIndex(1)
        self.assertEqual(b.archive.table.rowCount(), 1)
        with patch.object(b, "analyze_sentence") as analyze:
            b.archive.resume.click()
            analyze.assert_called_once()
            self.assertEqual(b.p_text.toPlainText(), "Il y va.")
        b.p_answer.anchorClicked.emit(QUrl("grammar:pronom"))
        self.assertTrue(b.d_search.isVisible())
        self.assertTrue(b.results.count())
        w.show_books()
        b.close()
        self.assertTrue(b.d_phrase.isVisible())

    def test_grammar_pdf_menu_on_page_and_margin(self):
        from PyQt5.QtCore import QSettings
        from PyQt5.QtGui import QContextMenuEvent, QPixmap
        from PyQt5.QtTest import QSignalSpy, QTest
        from grammar import desktop
        from grammar_bridge import browser

        settings = QSettings(str(self.root / "reader.ini"), QSettings.IniFormat)
        counts = dict(concepts=0, topics=0, passages=0, examples=0, rules=0)
        meta = dict(sources=[], trees=[], counts=counts)
        with (
            patch.object(desktop.Q, "api_meta", return_value=meta),
            patch.object(desktop.Q, "api_topics", return_value=[]),
            patch.object(desktop.Q, "api_concepts", return_value=[]),
            patch.object(desktop.P, "load_config", return_value=desktop.P.DEFAULTS),
            patch.object(desktop.P, "HISTORY", self.root / "history.json"),
            patch.object(desktop, "QSettings", return_value=settings),
        ):
            b = browser(self.window)
        self.addCleanup(b.d_phrase.close)
        self.addCleanup(b.close)
        # A deferred resize must not render the synthetic book in the next test.
        self.addCleanup(b.page_scroll._t.stop)
        b.resize(800, 560)
        b.guide.hide()
        b.ttabs.show()
        b.show()
        b.topic = dict(code="test", source_id=1)
        b.sources[1] = dict(pdf_pages=2, layout="single")
        with patch.object(desktop, "render_page", return_value=QPixmap(900, 980)):
            b.goto_pdf_page(1)
            QTest.qWait(50)
            menu = b.page_menu
            self.addCleanup(menu.hide)
            opened = QSignalSpy(menu.aboutToShow)
            with patch("pdf_zoom.sys.platform", "darwin"):
                QTest.mouseClick(b.page_img, Qt.LeftButton, Qt.ControlModifier)
                self.assertFalse(menu.isVisible())  # Command-click
                QTest.mouseClick(b.page_img, Qt.LeftButton, Qt.MetaModifier)
            self.assertIs(self.app.activePopupWidget(), menu)
            self.assertIsNone(b.zoom_input.drag)
            pos = b.page_img.rect().center()
            event = QContextMenuEvent(QContextMenuEvent.Mouse, pos, b.page_img.mapToGlobal(pos))
            self.app.sendEvent(b.page_img, event)
            self.assertEqual(len(opened), 1)
            actions = {a.shortcut().toString(): a for a in menu.actions()}
            self.assertFalse(actions["Alt+PgUp"].isEnabled())
            QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(actions["Alt+PgDown"]).center())
            self.assertEqual(b.cur_page[1], 2)
            self.assertFalse(actions["Alt+PgDown"].isEnabled())
            self.assertTrue(actions["Alt+PgUp"].isEnabled())
            QTest.mouseClick(b.page_scroll.viewport(), Qt.RightButton)
            self.assertTrue(menu.isVisible())
            self.assertEqual(len(opened), 2)
            QTest.mouseClick(menu, Qt.LeftButton, pos=menu.actionGeometry(actions["Ctrl+G"]).center())
            self.assertTrue(b.page_spin.hasFocus())
            QTest.keyClicks(b.page_spin, "1")
            QTest.keyClick(b.page_spin, Qt.Key_Return)
            self.assertEqual(b.cur_page[1], 1)
            actions["Ctrl++"].trigger()
            self.assertGreater(b.zoom, 1)
            QTest.keyClick(b.page_scroll, Qt.Key_0, Qt.ControlModifier)
            self.assertEqual((b.zoom, b.fit_mode), (1, "width"))
            actions["Ctrl++"].trigger()
            actions["Ctrl+0"].trigger()
            self.assertEqual(b.zoom, 1)
            actions["Ctrl+Shift+0"].trigger()
            self.assertEqual(b.fit_mode, "page")

    def test_pdf_zoom_inputs_and_pan(self):
        from PyQt5.QtCore import QPoint
        from PyQt5.QtGui import QNativeGestureEvent, QWheelEvent
        from PyQt5.QtTest import QTest
        from reference import PageView

        path = self.root / "Zoom.pdf"
        with pymupdf.open() as doc:
            doc.new_page(width=400, height=420)
            doc.new_page(width=400, height=420)
            doc.save(path)
        page = PageView()
        self.addCleanup(page.close)
        page.resize(540, 510)
        page.show()
        page.open(path, 1)
        QTest.qWait(100)
        viewport = page.scroll.viewport()
        point = viewport.rect().center() + QPoint(30, 50)

        def wheel(delta, pixels=0, modifier=Qt.NoModifier):
            event = QWheelEvent(
                point,
                viewport.mapToGlobal(point),
                QPoint(0, pixels),
                QPoint(0, delta),
                Qt.NoButton,
                modifier,
                Qt.ScrollUpdate if pixels else Qt.NoScrollPhase,
                False,
            )
            self.app.sendEvent(viewport, event)

        def anchor():
            relative = point - page.image.pos()
            return (relative.x() / page.image.width(), relative.y() / page.image.height())

        old = anchor()
        wheel(120)
        page.paint_page()  # Redrawing the same page must preserve pending zoom.
        wheel(120)
        QTest.qWait(80)
        self.assertAlmostEqual(page.zoom, 1.44)
        local = page.image.mapFrom(viewport, point)
        event = QNativeGestureEvent(
            Qt.ZoomNativeGesture, local, point, viewport.mapToGlobal(point), 0.5, 1, 0
        )
        self.app.sendEvent(page.image, event)
        QTest.qWait(80)
        self.assertAlmostEqual(page.zoom, 2.16)
        for before, after in zip(old, anchor()):
            self.assertAlmostEqual(before, after, delta=0.005)
        bar = page.scroll.verticalScrollBar()
        prior = bar.value()
        wheel(0, -40)
        QTest.qWait(80)
        self.assertAlmostEqual(page.zoom, 2.16)
        self.assertGreater(bar.value(), prior)
        from PyQt5.QtGui import QMouseEvent
        from PyQt5.QtCore import QEvent
        horizontal = page.scroll.horizontalScrollBar()
        for axis in (horizontal, bar):
            axis.setValue(axis.maximum() // 2)
        x, y = horizontal.value(), bar.value()
        local = page.image.mapFrom(viewport, point)
        QTest.mousePress(page.image, Qt.LeftButton, pos=local)
        move = QMouseEvent(QEvent.MouseMove, local - QPoint(16, 24),
                           viewport.mapToGlobal(point - QPoint(16, 24)),
                           Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
        self.app.sendEvent(page.image, move)
        QTest.mouseRelease(page.image, Qt.LeftButton, pos=local)
        self.assertEqual((horizontal.value(), bar.value()), (x + 16, y + 24))
        self.assertIsNone(page.zoom_input.drag)
        QTest.keyClick(page.scroll, Qt.Key_Left)
        QTest.keyClick(page.scroll, Qt.Key_Up)
        self.assertLess(horizontal.value(), x + 16)
        self.assertLess(bar.value(), y + 24)
        wheel(-120, -20, Qt.ControlModifier)
        QTest.qWait(80)
        self.assertAlmostEqual(page.zoom, 1.8)
        wheel(120)
        page.next.click()
        QTest.qWait(80)
        self.assertAlmostEqual(page.zoom, 1.8)
