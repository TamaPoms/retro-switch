"""Retro Switch's languages, for the PC app (its window and its messages): French, the one it's written in, and English, from
app/data/i18n/en.json ({French: English}). A French text is its own key; one with values in it is a template whose values are
numbered ({0}, {1}...), as the tools that wrapped the messages made them. A text with no English yet stays French.

    from rs_i18n import t as _t
    _t('Jaquettes')                      # 'Box art' in English
    _t('{0} jeu(x) envoyé(s)', n)        # '{0} game(s) sent'.format(n)
"""
import json
import locale
import os

HERE = os.path.dirname(os.path.abspath(__file__))
TABLES = os.path.join(HERE, '..', '..', 'app', 'data', 'i18n')
LANGS = ('fr', 'en')
_lang = 'fr'
_table = {}


def system_lang():
    """the PC's language, if it's one of Retro Switch's (else English)"""
    try:
        code = (locale.getlocale()[0] or os.environ.get('LANG') or '').lower()
    except ValueError:
        code = ''
    if not code and os.name == 'nt':
        try:
            import ctypes
            code = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), '').lower()
        except Exception:
            code = ''
    return 'fr' if code.startswith('fr') else 'en'


def table(lang):
    if lang == 'fr':
        return {}
    try:
        with open(os.path.join(TABLES, lang + '.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def set_lang(lang):
    global _lang, _table
    _lang = lang if lang in LANGS else 'fr'
    _table = table(_lang)


def lang():
    return _lang


def tr(text):
    """a text in the language chosen (itself in French, or with no translation)"""
    return _table.get(text, text) if _table else text


def t(template, *values):
    """a message in the language chosen: its template translated, then its values put in"""
    s = tr(template)
    if not values:
        return s
    try:
        return s.format(*values)
    except (IndexError, KeyError, ValueError):
        return template.format(*values)
