from datetime import date
import unittest
from unittest.mock import Mock

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication
from voyelles.lab import Lab
from voyelles.routine import ACTIVITIES, allocate, weekly


class RoutineTests(unittest.TestCase):
    def test_allocation(self):
        for n in (10, 20, 30):
            self.assertEqual(sum(allocate(n, ACTIVITIES).values()), n * 60)
        self.assertEqual(allocate(10, ['weak']), {'weak': 600})
        self.assertEqual(allocate(10, []), {})

    def test_session(self):
        app = QApplication.instance() or QApplication([])
        lab = Lab(':memory:')
        lab.play_key = Mock()
        lab.show()
        lab.open_routine()
        dialog = lab.routine_dialog
        dialog.minutes.setCurrentIndex(0)
        dialog.checks['pairs'].setChecked(False)
        for key in ('warm', 'consonants', 'connected', 'shadow'):
            QTimer.singleShot(5, lambda: app.activeModalWidget().accept())
            dialog.launch()
            self.assertIn(key, dialog.completed)
        dialog.launch()
        self.assertTrue(dialog.in_lab)
        lab.end_workout()
        dialog.skip_activity()
        self.assertFalse(dialog.running)
        self.assertEqual(dialog.skipped, 1)
        dialog.reject()
        lab.dashboard.refresh()
        self.assertEqual(weekly(lab.db, date.today())[0], 1)
        lab.open_routine()
        self.assertEqual(lab.routine_dialog.minutes.currentData(), 10)
        self.assertNotIn('pairs', lab.routine_dialog.plan)
        lab.routine_dialog.reject()
        lab.close()
