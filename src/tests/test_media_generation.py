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
