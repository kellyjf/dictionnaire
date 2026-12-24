import random
import unittest
from datetime import date, timedelta
from unittest.mock import Mock, patch

from voyelles.lab import QApplication, Lab, PAIRS, open_profile
from voyelles.workout import plan, priorities, attempt, weak_plan


class WorkoutTests(unittest.TestCase):
    def test_plan_and_schedule(self):
        db = open_profile(':memory:')
        self.addCleanup(db.close)
        today = date(2026, 12, 24)
        rounds = plan(db, PAIRS, rng=random.Random(123), today=today)
        self.assertEqual(len(rounds), 40)
        self.assertEqual(len({r.pair for r in rounds[:3]}), 3)
        self.assertEqual({r.skill for r in rounds if r.phase == 'Assessment'}, {'Listen','Speak'})
        db.execute("INSERT INTO drill_counts VALUES('2026-12-24','Male','y','u',4)")
        before = priorities(db, PAIRS, 80, 3, today)
        self.assertGreater(before['Speak','yu'], before['Listen','yu'])
        for n in range(3):
            db.execute("INSERT INTO workout_scores VALUES(?,?,'Speak','yu',4,5)",
                       (str(n),today.isoformat()))
        after = priorities(db, PAIRS, 80, 3, today)
        self.assertLess(after['Speak','yu'], after['Listen','yu'])
        self.assertGreater(priorities(db, PAIRS, 80, 3, today+timedelta(days=2))['Speak','yu'],
                           after['Speak','yu'])

    def test_weak_directions(self):
        db = open_profile(':memory:')
        self.addCleanup(db.close)
        for _ in range(4):
            db.execute(*attempt('Listen', 'ɛ', 'e'))
            db.execute(*attempt('Speak', 'y', 'u', 'Male', (300, 800)))
        rounds = weak_plan(db, PAIRS, rng=random.Random(2))
        self.assertEqual([r.skill for r in rounds], ['Listen', 'Speak'] * 4)
        self.assertEqual([r.target for r in rounds[0:5:4]], ['ɛ', 'e'])
        self.assertEqual([rounds[i].target for i in (3, 7)], ['y', 'u'])
        self.assertEqual(sum(r.phase == 'Review' for r in rounds), 2)

    def test_short_session(self):
        self.app = QApplication.instance() or QApplication([])
        lab = Lab(':memory:')
        self.addCleanup(lab.close)
        lab.show()
        with patch.object(lab, 'play_key'):
            lab.weak.click()
            self.assertEqual(len(lab.workout), 8)
            lab.skip.click()
            item = lab.workout[1]
            lab.chart.point = lab.comparison()[item.target]
            lab.score_workout(item.target)
            lab.history_toggle.click()
            self.assertEqual(lab.chart.past, [tuple(lab.chart.point)])
            self.assertFalse(lab.chart.grab().isNull())
            lab.daily.click()
            self.assertTrue(lab.weak.isVisible())
            self.assertEqual(lab.db.execute('SELECT count(*) FROM vowel_attempts').fetchone()[0], 1)

    def test_full_workout(self):
        app = QApplication.instance() or QApplication([])
        lab = Lab(':memory:')
        try:
            lab.show()
            lab.parameters[0].setValue(3)
            lab.audio = Mock()
            lab.raw = bytearray()
            with patch.object(lab, 'play_key') as play, patch.object(lab, 'tick'):
                lab.daily.click()
                self.assertEqual(len(lab.workout), 12)
                for item in lab.workout:
                    play.assert_called_with(item.words[item.target])
                    if item.phase == 'Assessment':
                        self.assertTrue(lab.chart.isHidden())
                        self.assertTrue(lab.tip.isHidden())
                    if item.skill == 'Listen':
                        self.assertTrue(lab.goal.isHidden())
                        self.assertTrue(lab.blind_card.isVisible())
                        lab.answers[item.pair.index(item.target)].click()
                    else:
                        lab.score_workout(None)
                        self.assertFalse(lab.answered)
                        lab.chart.point = lab.comparison()[item.target]
                        lab.timer.start(100)
                        lab.finish()
                    self.assertTrue(lab.advance.isEnabled())
                    if item.phase == 'Assessment':
                        self.assertIn('Answer recorded',lab.status.text())
                    lab.advance.click()
                self.assertIsNone(lab.workout)
                self.assertTrue(lab.tabs.isEnabled())
                self.assertIn('Assessment', lab.status.text())
                self.assertEqual(lab.db.execute('SELECT sum(hits),sum(total) FROM workout_scores').fetchone(), (12,12))
                lab.tabs.setCurrentIndex(2)
                self.assertIn('Listen',lab.daily_history.text())
                self.assertIn('Speak',lab.daily_history.text())
        finally:
            lab.close()
            app.processEvents()
