import asyncio
import base64
from io import BytesIO
import os
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
import wave

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QApplication
from card_media import Attachment
from cards import Editor
from gui import Dictionary
from media_generation import speech, picture
from storage import initialize_schema
import sqlite3


@patch('credentials.saved_key', new=lambda: 'offline-test')
class MediaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_realtime_clip(self):
        with patch("media_generation.AsyncOpenAI") as api:
            client = MagicMock()
            api.return_value.__aenter__.return_value = client
            socket = MagicMock()
            client.realtime.connect.return_value.__aenter__.return_value = socket
            socket.response.create = AsyncMock()
            socket.__aiter__.return_value = [
                SimpleNamespace(type="response.output_audio.delta", delta="AAAAAA=="),
                SimpleNamespace(type="response.done", response=SimpleNamespace(status="completed")),
            ]
            name, data = asyncio.run(speech("J’y pense.", "marin"))
            self.assertTrue(name.endswith(".wav"))
            with wave.open(BytesIO(data)) as clip:
                self.assertEqual((clip.getframerate(), clip.getnframes()), (24000, 2))
            self.assertEqual(
                socket.response.create.await_args.kwargs["response"]["audio"]["output"]["voice"], "marin"
            )

    def test_editor_sources(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize_schema(db)
        app = Dictionary(db)
        self.addCleanup(app.close)
        editor = Editor(app, dict(front="J’____ pense.", back="y", sentence="J’y pense."))
        slots = {a.slot: a for a in editor.findChildren(Attachment)}
        with (
            patch("card_media.QInputDialog.getText", return_value=("café & lait", True)),
            patch("card_media.QDesktopServices.openUrl", return_value=True) as launch,
        ):
            slots["picture"].google()
            self.assertIn("caf%C3%A9+%26+lait", bytes(launch.call_args.args[0].toEncoded()).decode())
        image = QImage(12, 12, QImage.Format_RGB32)
        image.fill(0)
        with patch("card_media.QApplication") as qt:
            qt.clipboard.return_value.image.return_value = image
            slots["picture"].paste()
        data = editor.files["picture"][1]
        with patch("media_generation.OpenAI") as api:
            client = api.return_value.__enter__.return_value
            client.images.generate.return_value.data = [SimpleNamespace(b64_json=base64.b64encode(data))]
            self.assertEqual(picture("indice")[1], data)
        with patch.object(app, "speak") as speak:
            slots["front"].preview()
            speak.assert_called_with("J’ …  pense.")
            slots["back"].preview()
            speak.assert_called_with("J’y pense.")
        editor.commit()
        self.assertEqual(app.study.media(editor.cid)["picture"][1], data)

    def test_custom_model_and_preview_survive_failed_retry(self):
        from media_generation import GenerationDialog, Generate
        from PyQt5.QtCore import QBuffer, QIODevice
        dialog = GenerationDialog(None, "Une scène", True)
        self.addCleanup(dialog.close)
        dialog.model.setEditText("modele-test")
        dialog.guidance.setPlainText("Au bord de la mer")
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        im = QImage(12, 12, QImage.Format_RGB32)
        im.fill(0)
        im.save(buf, "PNG")
        file = ("test.png", bytes(buf.data()))
        with patch.object(Generate, "start"), patch("media_generation.picture", return_value=file) as api:
            dialog.generate()
            dialog.job.run()
            dialog.complete()
            api.assert_called_once_with("Une scène\n\nAu bord de la mer", "modele-test")
            self.assertFalse(dialog.result())
            self.assertTrue(dialog.use.isEnabled())
            dialog.dimensions.setCurrentText("1536x768")
            dialog.quality.setCurrentText("high")
            api.side_effect = RuntimeError()
            dialog.generate()
            dialog.job.run()
            dialog.complete()
            self.assertEqual(api.call_args.kwargs, dict(size="1536x768", quality="high"))
            self.assertEqual(dialog.file, file)
            dialog.use.click()
            self.assertTrue(dialog.result())

    def test_english_image_prompts(self):
        from interface_language import configure
        from nuance_view import Group
        from nuance_editor import GroupEditor
        self.addCleanup(configure, None)
        configure(None, 'en')
        group = Group(7, 'appétit', 'Une distinction', '', words=['faim'], english='A distinction')
        prompt = group.image_prompt()
        self.assertIn('French labels in order: appétit · faim', prompt)
        self.assertIn('A distinction', prompt)
        self.assertNotIn('Une distinction', prompt)
        group.english = ''
        self.assertIn('French source notes: Une distinction', group.image_prompt())
        editor = GroupEditor(None, None)
        self.addCleanup(editor.close)
        editor.terms.setPlainText('appétit, faim')
        editor.english.setPlainText('An English draft')
        with patch('nuance_editor.GenerationDialog') as dialog:
            dialog.return_value.exec_.return_value = False
            editor.illustrate.click()
            self.assertIn('Meaning and usage: An English draft', dialog.call_args.args[1])
        card = SimpleNamespace(slot='picture', text=lambda field: 'appétit')
        with patch('card_media.GenerationDialog') as dialog:
            dialog.return_value.exec_.return_value = False
            Attachment.generate(card)
            self.assertIn('Answer: appétit', dialog.call_args.args[1])
            configure(None, 'fr')
            Attachment.generate(card)
            self.assertIn('Réponse : appétit', dialog.call_args.args[1])

    def test_nuance_prompt_uses_contrasts(self):
        from nuance_view import Group
        group = Group(7, "appétit", "Une distinction", "Astra", words=["faim"],
                      contrasts={"faim": ("Besoin physique", "J’ai faim.")})
        prompt = group.image_prompt()
        self.assertIn("appétit", prompt)
        self.assertIn("faim — Besoin physique — J’ai faim.", prompt)
