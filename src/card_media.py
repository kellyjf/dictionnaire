"""Optional local image and audio attachments for study cards."""

from interface_language import current_language, ui
from pathlib import Path
from urllib.parse import urlencode
import shutil
import sys

from PyQt5.QtCore import Qt, QTemporaryFile, QDir, QUrl, QBuffer, QIODevice
from PyQt5.QtGui import QImage, QPixmap, QTextDocument, QDesktopServices
from media_generation import GenerationDialog
from study import LISTENING
from PyQt5.QtWidgets import (
    QApplication,
    QInputDialog,
    QMenu,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QWidget,
)

SLOTS = {"picture": "Image · question", "front": "Audio · question", "back": "Audio · réponse"}
AUDIO = ("wav", "mp3", "m4a", "aif", "aiff", "flac", "ogg")


class Attachment(QWidget):
    def __init__(self, editor, slot):
        super().__init__()
        self.editor, self.slot = editor, slot
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.name = QLabel()
        self.name.setTextFormat(Qt.PlainText)
        row.addWidget(self.name, 1)
        self.play = QPushButton("▶")
        self.play.clicked.connect(self.preview)
        choose = QPushButton(ui("Choisir…"))
        menu = QMenu(choose)
        choose.setMenu(menu)
        menu.addAction(ui("Fichier…"), self.choose)
        if slot == "picture":
            menu.addAction("Google Images…", self.google)
            menu.addAction(ui("Coller l’image"), self.paste)
            menu.addAction(ui("Indice visuel avec OpenAI…"), self.generate)
        else:
            menu.addAction(ui("Voix du système"), lambda: self.update_file(None))
            menu.addAction(ui("Voix OpenAI…"), self.generate)
        self.clear = QPushButton(ui("Retirer"))
        self.clear.clicked.connect(lambda: self.update_file(None))
        for b in (self.play, choose, self.clear):
            b.setAutoDefault(False)
            row.addWidget(b)
        self.update_file(editor.files.get(slot))

    def text(self, key):
        return self.editor.fields[key].toPlainText().strip()

    def preview(self):
        if self.slot == "picture":
            view = QMessageBox(self)
            view.setWindowTitle(ui("Indice visuel"))
            image = QImage.fromData(self.editor.files["picture"][1])
            view.setIconPixmap(
                QPixmap.fromImage(image.scaled(560, 420, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            )
            view.exec_()
            return
        if self.slot in self.editor.files:
            self.editor.app.play_clip(self.editor.files[self.slot])
        else:
            text = self.spoken_text()
            if text:
                self.editor.app.speak(text)

    def spoken_text(self):
        if self.editor.kind.currentData() == LISTENING:
            return self.text("back").split("\n")[0]
        if self.slot == "front":
            return self.text("front").replace("____", " … ")
        return self.text("sentence") or self.text("back")

    def google(self):
        query, ok = QInputDialog.getText(
            self,
            "Google Images",
            ui("Copiez ensuite l’image dans le navigateur puis choisissez « Coller l’image »."),
            text=self.text("back") or self.text("front"),
        )
        if ok and query.strip():
            url = "https://www.google.com/search?" + urlencode({"tbm": "isch", "q": query.strip()})
            if not QDesktopServices.openUrl(QUrl(url)):
                QMessageBox.warning(self, "Google Images", ui("Impossible d’ouvrir le navigateur."))

    def paste(self):
        image = QApplication.clipboard().image()
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        if image.isNull() or not image.save(buf, "PNG"):
            QMessageBox.information(self, "Image", ui("Utilisez « Copier l’image » dans votre navigateur."))
            return
        self.update_file(("Presse-papiers.png", bytes(buf.data())))

    def generate(self):
        image = self.slot == "picture"
        if image:
            if current_language() == 'en':
                template = (
                    "Create a simple illustration for a French flashcard. "
                    "Hint at the answer with a concrete scene. Include no text, letters or captions.\n"
                    "Question: {}\nAnswer: {}\nContext: {}"
                )
            else:
                template = (
                    "Crée une illustration simple pour une carte de français. "
                    "Suggère la réponse par une scène concrète, sans aucun texte, lettre ou légende.\n"
                    "Question : {}\nRéponse : {}\nContexte : {}"
                )
            prompt = template.format(self.text('front'), self.text('back'), self.text('sentence'))
        else:
            prompt = self.spoken_text()
        dialog = GenerationDialog(self, prompt, image)
        if dialog.exec_():
            self.update_file(dialog.file)
        dialog.deleteLater()

    def choose(self):
        pattern = (
            "Images (*.png *.jpg *.jpeg *.webp *.bmp)"
            if self.slot == "picture"
            else ("Audio (" + " ".join("*." + ext for ext in AUDIO) + ")")
        )
        name, _ = QFileDialog.getOpenFileName(self, ui(SLOTS[self.slot]), "", pattern)
        if name:
            path = Path(name)
            try:
                content = path.read_bytes()
                if not content or (self.slot == "picture" and QImage.fromData(content).isNull()):
                    raise ValueError("Fichier vide ou image illisible.")
                self.update_file((path.name, content))
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, ui("Média"), str(exc))

    def update_file(self, file):
        if self.slot == "picture":
            self.play.setText(ui("Aperçu"))
            self.play.setVisible(bool(file))
        self.clear.setEnabled(bool(file))
        if not file:
            self.editor.files.pop(self.slot, None)
            self.name.setText(ui("Aucune image") if self.slot == "picture" else ui("Voix du système"))
            self.name.setToolTip("")
            return
        self.editor.files[self.slot] = file
        self.name.setToolTip(file[0])
        if self.slot == "picture":
            image = QImage.fromData(file[1]).scaled(104, 50, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.name.setPixmap(QPixmap.fromImage(image))
        else:
            self.name.setText(self.fontMetrics().elidedText(file[0], Qt.ElideMiddle, 240))


def display(view, html, files):
    if "picture" in files:
        picture = QImage.fromData(files["picture"][1])
        if not picture.isNull():
            picture = picture.scaled(
                min(540, max(180, view.viewport().width() - 64)),
                300,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            view.document().addResource(QTextDocument.ImageResource, QUrl("card:picture"), picture)
            html = '<img src="card:picture">' + html
    view.setHtml(html)


def start_clip(player, file):
    name, data = file
    suffix = Path(name).suffix.lower()
    if suffix[1:] not in AUDIO:
        raise ValueError("Format audio non reconnu.")
    if sys.platform == "darwin":
        command = ["afplay"]
    elif shutil.which("ffplay"):
        command = ["ffplay", "-nodisp", "-autoexit", "-loglevel", "error"]
    elif suffix == ".wav" and shutil.which("aplay"):
        command = ["aplay", "-q"]
    else:
        raise ValueError("Installez ffmpeg pour lire les enregistrements.")
    temp = QTemporaryFile(QDir.tempPath() + "/carte-XXXXXX" + suffix)
    if not temp.open() or temp.write(data) != len(data) or not temp.flush():
        raise OSError(temp.errorString())
    temp.close()
    player.start(command[0], command[1:] + [temp.fileName()])
    return temp
