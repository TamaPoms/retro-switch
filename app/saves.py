"""A Switch 1 save onto the Switch 2: a backup made on the Switch 1 (JKSV's: a folder of the save's files, or its .zip) put where the
Switch 2 takes it.

- A game played from its dump through NX2 BreRun (the library's Switch / Switch 2 console): BreRun keeps its saves as plain files,
  SD:/switch/nx2-brerun-sw1/contents/<TitleID>/saves/direct/slot-N/ (its Direct loader; slots 1-9). The backup's files go into a slot no
  save uses yet, so nothing there is overwritten; the player picks that slot in BreRun (Y > Saved data > Y Direct slot) when it isn't the
  game's first save.
- An installed game: JKSV-NS2 (JKSV for the Switch 2, kaiHEN) restores a backup into the game's own save. Backups are in
  sdmc:/JKSV/<the game's folder>/<backup>/; the game's folder is the one JKSV-NS2 made (a first backup of the game there makes it).
  The Switch 1 backup goes beside its backups, to be chosen there and restored.

The backup is first copied to ~/.retro-switch/saves/ (the folder it came from is left as it is), then sent as a game is."""
import os
import re
import shutil
import time
import zipfile

import backend as be
from rs_i18n import t as _L  # noqa: E402  (the messages in the language chosen)

core = be.core
BRERUN_DATA = '/switch/nx2-brerun-sw1/contents'  # (NX2 BreRun SW1's: it runs the Switch 1 games)
JKSV_ROOT = '/JKSV'
SLOTS = range(1, 10)


def staging():
    return os.path.join(core.HOME, 'saves')


def stage(src, log=print):
    """the backup (a folder, or a .zip of one) copied for sending: (its folder here, its files). A backup whose files are all in one
    folder at its top (a .zip made of the folder) is taken from inside it"""
    if not os.path.exists(src):
        raise RuntimeError(f"sauvegarde introuvable : {src}")
    name = re.sub(r'[^\w .()\[\]-]+', '_', os.path.splitext(os.path.basename(src.rstrip('/\\')))[0]).strip() or 'sauvegarde'
    dest = os.path.join(staging(), time.strftime('%Y%m%d-%H%M%S') + '_' + name)
    shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(dest)
    if os.path.isfile(src):
        if not zipfile.is_zipfile(src):
            raise RuntimeError(_L("une sauvegarde est un dossier (celui que JKSV a fait pour elle) ou son .zip"))
        with zipfile.ZipFile(src) as z:
            for m in z.namelist():
                out = os.path.realpath(os.path.join(dest, m))
                if not out.startswith(os.path.realpath(dest) + os.sep):
                    raise RuntimeError(_L('chemin refusé dans le .zip ({0})', m))
            z.extractall(dest)
    else:
        shutil.copytree(src, dest, dirs_exist_ok=True)
    # (a zip of the backup's folder: its files are one level down)
    top = [n for n in os.listdir(dest) if not n.startswith('.')]
    if len(top) == 1 and os.path.isdir(os.path.join(dest, top[0])):
        inner = os.path.join(dest, top[0])
        for n in os.listdir(inner):
            shutil.move(os.path.join(inner, n), os.path.join(dest, n))
        os.rmdir(inner)
    files = [os.path.relpath(os.path.join(b, f), dest).replace(os.sep, '/') for b, _d, fs in os.walk(dest) for f in fs]
    if not files:
        shutil.rmtree(dest, ignore_errors=True)
        raise RuntimeError(_L("cette sauvegarde est vide"))
    log(f"Sauvegarde « {name} » : {len(files)} fichier(s), {core.size_text(sum(os.path.getsize(os.path.join(dest, f)) for f in files))}\n")
    return dest, files


def title_of(file):
    """the base game's title id from a dump's name ([0100…800] → 0100…000), upper case; None if its name hasn't one"""
    m = be.TITLE_ID.search(file)
    if not m:
        return None
    tid = m.group(1).upper()
    return tid[:-3] + '000'


def switch_games(s):
    """the library's Switch dumps: [{file, title, tid}] (tid None when the name doesn't say it)"""
    return [{'file': r['file'], 'title': r['title'], 'tid': title_of(r['file'])} for r in be.roms(s, 'switch')]


def free_slot(link, tid):
    """the first BreRun Direct slot of the game with no save and no backup in it (1 if the game never saved)"""
    base = f'{BRERUN_DATA}/{tid}'
    saves = link.listdir(f'{base}/saves/direct') if hasattr(link, 'listdir') else {}
    backups = link.listdir(f'{base}/backups/direct') if hasattr(link, 'listdir') else {}
    for n in SLOTS:
        if f'slot-{n}' in saves:
            if link.listdir(f'{base}/saves/direct/slot-{n}'):
                continue
            if f'slot-{n}' in backups:
                continue
            return n
        if f'slot-{n}' not in backups:
            return n
    raise RuntimeError(_L("les 9 emplacements de BreRun pour ce jeu sont pris : libères-en un dans BreRun (Y > Données sauvegardées)"))


def to_brerun(s, dump, src, job):
    """a Switch 1 backup into a free BreRun Direct slot of the game. Returns the slot"""
    tid = title_of(dump)
    if not tid:
        raise RuntimeError(_L("le nom du dump ne dit pas son title id ([0100…]) : {0}. Renomme-le avec, comme BreRun l'affiche", dump))
    folder, _files = stage(src, job.on_line)
    link = be.open_link(s)
    try:
        if not hasattr(link, 'listdir'):
            raise RuntimeError(_L('cette connexion ({0}) ne sait pas lister la carte : USB, FTP ou carte dans le PC', link.name))
        slot = free_slot(link, tid)
    finally:
        link.close()
    dest = f'{BRERUN_DATA}/{tid}/saves/direct/slot-{slot}'
    be.send_robust(s, folder, job, dest, what='Sauvegarde : ')
    job.on_line(_L("Sauvegarde mise dans l'emplacement {0} de BreRun ({1}). Dans BreRun : le jeu → Y → Données sauvegardées → Y (emplacement Direct) → {2} → A (Utiliser), puis lance le jeu en mode Direct. Tes autres emplacements ne sont pas touchés.\n", slot, dest, slot))
    return slot


def jksv_games(s):
    """the games' folders JKSV-NS2 made on the card (sdmc:/JKSV/), each with its backups: [{folder, backups}]"""
    link = be.open_link(s)
    try:
        if not hasattr(link, 'listdir'):
            raise RuntimeError(_L('cette connexion ({0}) ne sait pas lister la carte : USB, FTP ou carte dans le PC', link.name))
        top = link.listdir(JKSV_ROOT)
        out = []
        for name, size in sorted(top.items(), key=lambda x: x[0].lower()):
            if size is None and not name.startswith('.') and name.lower() not in ('_trash_', 'jksv.log'):
                out.append({'folder': name, 'backups': sorted(n for n in link.listdir(f'{JKSV_ROOT}/{name}'))})
        return out
    finally:
        link.close()


def to_jksv(s, game_folder, src, job):
    """a Switch 1 backup beside JKSV-NS2's backups of the game, named so it's told apart. Returns its name there"""
    if not game_folder or '/' in game_folder or '\\' in game_folder or game_folder in ('.', '..'):
        raise RuntimeError(_L('dossier de jeu de JKSV invalide'))
    folder, _files = stage(src, job.on_line)
    name = 'Switch 1 - ' + os.path.basename(folder).split('_', 1)[1] + ' - ' + time.strftime('%Y-%m-%d %H.%M')
    dest = f'{JKSV_ROOT}/{game_folder}/{name}'
    be.send_robust(s, folder, job, dest, what='Sauvegarde : ')
    job.on_line(_L('Sauvegarde mise dans {0}. Dans JKSV-NS2 : choisis ton profil, le jeu, puis la sauvegarde « {1} » → Restaurer. JKSV te demande de confirmer : la sauvegarde actuelle du jeu est remplacée (fais-en une copie avant dans JKSV si tu veux la garder).\n', dest, name))
    return name
