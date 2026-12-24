import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtWidgets import QApplication, QLineEdit
import credentials
from practice import Preferences
from study import Study


class CredentialsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        vault = patch('credentials._vault')
        self.vault = vault.start().return_value
        self.addCleanup(vault.stop)
        self.vault.get_password.return_value = None
        env = patch.dict(os.environ, OPENAI_API_KEY='environment-test')
        env.start()
        self.addCleanup(env.stop)
        self.store = Study(':memory:')
        self.addCleanup(self.store.db.close)
        with patch('practice.voices', return_value={}):
            self.page = Preferences(self.store, lambda *_: None)
        self.addCleanup(self.page.close)

    def test_password_precedence_clear_and_no_database_copy(self):
        self.page.show()
        field = self.page.key_field
        self.assertEqual(field.echoMode(), QLineEdit.Password)
        self.assertFalse(field.text())
        self.assertEqual(credentials.api_key(), 'environment-test')
        self.page.apply()
        self.vault.set_password.assert_not_called()
        field.setText('  local-test  ')
        self.vault.get_password.return_value = 'local-test'
        self.page.apply()
        self.vault.set_password.assert_called_once_with('Dictionnaire', 'OPENAI_API_KEY', 'local-test')
        self.assertEqual(credentials.api_key(), 'local-test')
        self.assertNotIn('local-test', field.displayText())
        self.assertNotIn('local-test', '\n'.join(self.store.db.iterdump()))
        field.clear()
        self.vault.get_password.side_effect = ['local-test', None, None]
        self.page.apply()
        self.vault.delete_password.assert_called_once_with('Dictionnaire', 'OPENAI_API_KEY')
        self.assertEqual(credentials.api_key(), 'environment-test')

    def test_locked_keyring(self):
        self.vault.get_password.side_effect = RuntimeError('sensitive')
        self.page.show()
        self.assertFalse(self.page.key_field.isEnabled())
        self.assertNotIn('sensitive', self.page.key_status.text())
        self.assertEqual(credentials.api_key(), 'environment-test')
        del os.environ['OPENAI_API_KEY']
        self.assertIsNone(credentials.api_key())

    def test_key_storage_failure(self):
        self.page.show()
        self.vault.set_password.side_effect = RuntimeError('sensitive')
        self.page.key_field.setText('local-test')
        self.page.apply()
        self.assertTrue(self.page.key_changed)
        self.assertNotIn('sensitive', self.page.key_status.text())
        self.assertNotIn('local-test', '\n'.join(self.store.db.iterdump()))
