import unittest

from voyelles.lab import QApplication, Lab
from voyelles.workout import attempt


class ProgressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.lab = Lab(':memory:')
        self.addCleanup(self.lab.close)
        self.lab.show()
        self.db = self.lab.db
        self.lab.tabs.setCurrentIndex(2)

    def test_clouds(self):
        panel = self.lab.clouds
        self.lab.history.setCurrentWidget(panel)
        self.assertEqual(panel.chart.clouds, [])
        for i in range(12):
            self.db.execute(*attempt('Speak', 'y', 'i', 'Male', (310+i, 1800)))
        self.db.execute(*attempt('Speak', 'i', 'i', 'Female', (312, 1800)))
        self.db.execute(*attempt('Listen', 'i', 'y'))
        panel.limit.setCurrentIndex(panel.limit.findData(10))
        self.assertEqual(len(panel.chart.clouds), 2)
        self.assertIn('10 of 12', panel.legend.text())
        self.assertFalse(panel.chart.grab().isNull())
        panel.source.setCurrentText('Male')
        self.assertEqual(len(panel.chart.clouds), 1)
        vowel, _, points = panel.chart.clouds[0]
        self.assertEqual(vowel, 'y')
        self.assertEqual(points[-1], (312, 1800))
        panel.family.setCurrentIndex(panel.family.findData('eɛ'))
        self.assertFalse(panel.chart.clouds)

    def test_matrix(self):
        panel = self.lab.matrix
        self.lab.history.setCurrentWidget(panel)
        self.db.execute(*attempt('Speak', 'y', 'y', 'Male', (312, 1800)))
        self.db.execute("UPDATE vowel_attempts SET day='2000-01-01'")
        self.db.execute(*attempt('Speak', 'y', 'u', 'Male', (312, 800)))
        self.db.execute(*attempt('Listen', 'u', 'y'))
        self.db.execute("INSERT INTO drill_counts VALUES(date('now','localtime'),'Nasal listening','ɛ̃','ɑ̃',3)")
        self.lab.show_history()
        table = panel.table
        y, u = map(panel.vowels.index, 'yu')
        self.assertEqual(table.item(y, u).text(), '1')
        self.assertEqual(table.item(y, len(panel.vowels)).text(), '50%')
        panel.period.setCurrentIndex(1)
        self.assertIn('1 of 2', panel.summary.text())
        self.assertEqual(table.item(y, len(panel.vowels)).text(), '0%')
        panel.skill.setCurrentIndex(1)
        self.assertEqual(table.item(u, y).text(), '1')
        self.assertEqual(table.item(y, u).text(), '')
        panel.skill.setCurrentIndex(2)
        self.assertEqual(table.item(0, 1).text(), '3')
        self.assertFalse(table.grab().isNull())
