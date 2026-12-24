"""Machine-local OpenAI credentials. Never store secrets in the study database."""
import os
import sys

SERVICE = 'Dictionnaire'
ACCOUNT = 'OPENAI_API_KEY'


class CredentialError(Exception):
    pass


def _vault():
    # Select native stores explicitly, so a third-party plaintext backend
    # cannot silently become the destination for a saved key.
    if sys.platform == 'darwin':
        from keyring.backends.macOS import Keyring
    elif sys.platform.startswith('linux'):
        from keyring.backends.SecretService import Keyring
    elif sys.platform == 'win32':
        from keyring.backends.Windows import WinVaultKeyring as Keyring
    else:
        raise CredentialError()
    return Keyring()


def saved_key():
    try:
        return (_vault().get_password(SERVICE, ACCOUNT) or '').strip()
    except Exception:
        raise CredentialError('Trousseau inaccessible.') from None


def api_key():
    try:
        saved = saved_key()
    except CredentialError:
        saved = ''
    return saved or os.environ.get(ACCOUNT, '').strip() or None


def save_key(value):
    value = value.strip()
    if value and (not value.isascii() or not value.isprintable() or ' ' in value):
        raise CredentialError('La clé contient des caractères non valides.')
    try:
        vault = _vault()
        if value:
            vault.set_password(SERVICE, ACCOUNT, value)
        elif vault.get_password(SERVICE, ACCOUNT) is not None:
            vault.delete_password(SERVICE, ACCOUNT)
    except Exception:
        raise CredentialError('Modification impossible. Vérifiez le trousseau système.') from None
