"""Optional offline speech via the installed Qt platform plugin."""
from PyQt5.QtCore import QLocale


class SystemVoice:
    def __init__(self):
        self.engine = None
        self.on_error = None
        self.options = {}
        self.checked = False

    def voices(self):
        if not self.checked:
            self.checked = True
            try:
                from PyQt5.QtTextToSpeech import QTextToSpeech
            except ImportError:
                return {}
            if not QTextToSpeech.availableEngines():
                return {}
            self.engine = QTextToSpeech()
            self.engine.stateChanged.connect(self.state_changed)
            locales = [loc for loc in self.engine.availableLocales() if loc.language() == QLocale.French]
            for locale in sorted(locales, key=lambda loc: loc.name() != 'fr_FR'):
                self.engine.setLocale(locale)
                if self.engine.locale().name() != locale.name():
                    continue
                for voice in self.engine.availableVoices():
                    key = f'{voice.name()} · {locale.name()}'
                    self.options[key] = (locale, voice)
        return {key: key for key in self.options}

    def state_changed(self, state):
        if state == self.engine.BackendError and self.on_error:
            self.on_error()

    def speak(self, key, text):
        if not self.voices():
            return False
        locale, voice = self.options.get(key, next(iter(self.options.values())))
        self.engine.setLocale(locale)
        self.engine.setVoice(voice)
        self.engine.say(text)
        return self.engine.state() != self.engine.BackendError

    def stop(self):
        if self.engine is not None:
            self.engine.stop()
