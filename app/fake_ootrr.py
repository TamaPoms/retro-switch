#!/usr/bin/env python3
"""A stand-in for OOTRR's `ootrr serve --stdio`, for test_app.py (a_ootrr): the same hello line, token, HTTP framing and routes (schema, settings
string, generate, build and its job), with a small schema of every kind of setting and a mod of two files"""
import base64
import json
import os
import sys

TOKEN = os.environ.get('OOTRR_STDIO_TOKEN', 'x' * 32)
SCHEMA = {
    'schema_version': 1,
    'groups': [{'id': 'world', 'label': 'World', 'tip': 'How open the world is and who you start as.'},
               {'id': 'goal', 'label': 'Goals', 'tip': 'What you need to do to finish the game.'},
               {'id': 'difficulty', 'label': 'Difficulty', 'tip': 'How hard enemies are and how much help you get.'}],
    'settings': [
        {'id': 'door_of_time', 'num': 1, 'label': 'Door of Time', 'group': 'world', 'kind': 'choice', 'tag': 'core', 'tip': '',
         'default': 'vanilla', 'choices': [{'id': 'vanilla', 'label': 'Closed - Vanilla'}, {'id': 'open', 'label': 'Open'}], 'deps': []},
        {'id': 'starting_age', 'num': 2, 'label': 'Starting age', 'group': 'world', 'kind': 'choice', 'tag': 'core',
         'tip': 'Which Link you control at the start.', 'default': 'child', 'deps': [],
         'choices': [{'id': 'child', 'label': 'Child', 'tip': 'Start as a child in Kokiri Forest.'},
                     {'id': 'adult', 'label': 'Adult', 'needs': [[{'on': 'door_of_time', 'not': 'vanilla'}]],
                      'why': 'Adult cannot be used with Door of Time Closed - Vanilla.'},
                     {'id': 'secret', 'label': 'Secret', 'hidden': True}]},
        {'id': 'triforce_hunt', 'num': 3, 'label': 'Triforce Hunt', 'group': 'goal', 'kind': 'toggle', 'tag': 'core', 'tip': '',
         'default': False, 'deps': []},
        {'id': 'triforce_count', 'num': 4, 'label': 'Triforce pieces in the pool', 'group': 'goal', 'kind': 'number', 'tag': 'core',
         'tip': '', 'default': 30, 'min': 1, 'max': 100, 'deps': [{'on': 'triforce_hunt', 'is': True}]},
        {'id': 'triforce_goal', 'num': 5, 'label': 'Triforce pieces needed', 'group': 'goal', 'kind': 'number', 'tag': 'core',
         'tip': '', 'default': 20, 'min': 1, 'max': 100, 'max_by': 'triforce_count', 'deps': [{'on': 'triforce_hunt', 'is': True}]},
        {'id': 'enemy_health', 'num': 6, 'label': 'Enemy Health', 'group': 'difficulty', 'kind': 'number', 'tag': 'common', 'tip': '',
         'default': 100, 'min': 0, 'max': 500, 'step': 25, 'times': 100, 'min_label': 'Insta-Kill', 'deps': []},
        {'id': 'starting_items', 'num': 7, 'label': 'Starting items', 'group': 'world', 'kind': 'multi', 'tag': 'common', 'tip': '',
         'default': [], 'choices': [{'id': 'ocarina', 'label': 'Ocarina'}, {'id': 'bow', 'label': 'Bow'}], 'deps': []},
        {'id': 'disabled_locations', 'num': 8, 'label': 'Excluded locations', 'group': 'world', 'kind': 'list', 'tag': 'common',
         'tip': '', 'default': [], 'max_items': 3, 'deps': []},
        {'id': 'location_names', 'num': 9, 'label': 'Show location names', 'group': 'world', 'kind': 'toggle', 'tag': 'niche',
         'tip': '', 'default': False, 'deps': []},
        {'id': 'old_one', 'num': 10, 'label': 'Old', 'group': 'world', 'kind': 'toggle', 'tag': 'core', 'legacy': True,
         'tip': '', 'default': False, 'deps': []},
        {'id': 'shuffle_scrubs', 'num': 12, 'label': 'Business Scrubs', 'group': 'world', 'kind': 'choice', 'tag': 'core', 'tip': '',
         'default': 'off', 'deps': [], 'choices': [{'id': 'off', 'label': 'Off'}, {'id': 'low', 'label': 'Affordable'}]},
        {'id': 'shuffle_hideoutkeys', 'num': 13, 'label': "Thieves' Hideout keys", 'group': 'world', 'kind': 'choice', 'tag': 'core',
         'tip': '', 'default': 'vanilla', 'deps': [], 'choices': [{'id': 'vanilla', 'label': 'Vanilla'}, {'id': 'keysanity', 'label': 'Anywhere'}]},
        {'id': 'shuffle_smallkeys', 'num': 14, 'label': 'Small Keys', 'group': 'world', 'kind': 'choice', 'tag': 'core', 'tip': '',
         'default': 'dungeon', 'deps': [], 'choices': [{'id': 'vanilla', 'label': 'Vanilla'}, {'id': 'dungeon', 'label': 'Own dungeon'}]},
        {'id': 'key_rings', 'num': 15, 'label': 'Keyrings', 'group': 'world', 'kind': 'choice', 'tag': 'core', 'tip': '',
         'default': 'off', 'deps': [], 'choices': [{'id': 'off', 'label': 'Off'}, {'id': 'random', 'label': 'Random'}]},
        {'id': 'brand_new', 'num': 11, 'label': 'Brand new option', 'group': 'world', 'kind': 'toggle', 'tag': 'core',
         'tip': '', 'default': False, 'deps': []},
    ],
    'presets': [{'id': 'default', 'name': 'Default', 'tip': '', 'order': 0, 'settings': {}},
                {'id': 'easy', 'name': 'Easy', 'tip': 'Boss keys are removed, the world is mostly open and the goals are short. A good first seed.',
                 'order': 10, 'settings': {'door_of_time': 'open'}},
                {'id': 'all_shuffled', 'name': 'All shuffled', 'tip': 'Every kind of check is shuffled and keys can be in any dungeon. Long and demanding.',
                 'order': 20, 'settings': {'shuffle_scrubs': 'low', 'door_of_time': 'open'}, 'supported': False,
                 'unsupported': ['shuffle_scrubs is low, which this build cannot shuffle yet (only off works)']}],
}
JOBS = {}


def answer(out, status, body):
    data = json.dumps(body).encode('utf-8')
    out.write(f'HTTP/1.1 {status} X\r\nContent-Type: application/json\r\nContent-Length: {len(data)}\r\nConnection: close\r\n\r\n'.encode() + data)
    out.flush()


def handle(method, path, head, body):
    if head.get('x-ootrr-token') != TOKEN or head.get('host') != '127.0.0.1:1':
        return 401, {'error': 'the token is wrong'}
    if method == 'POST' and head.get('origin') != 'http://127.0.0.1:1':
        return 403, {'error': 'POST needs an Origin header'}
    if (method, path) == ('GET', '/api/schema'):
        return 200, SCHEMA
    if (method, path) == ('GET', '/api/info'):
        return 200, {'name': 'ootrr', 'version': '0.9.1', 'color_parts': [
            {'id': 'kokiri', 'label': 'Tunic', 'group': 'Kokiri tunic'}, {'id': 'kokiri_cloth', 'label': 'Cloth weave', 'group': 'Kokiri tunic', 'parent': 'kokiri'},
            {'id': 'hair', 'label': 'Hair', 'group': 'Other'}, {'id': 'brand_new', 'label': 'Brand new part', 'group': 'Other'}]}
    if (method, path) == ('POST', '/api/settings/encode'):
        return 200, {'settings_string': 'OOTRR1-' + base64.urlsafe_b64encode(json.dumps(body['settings'], sort_keys=True).encode()).decode()}
    if (method, path) == ('POST', '/api/settings/decode'):
        t = body['settings_string']
        if not t.startswith('OOTRR1-'):
            return 422, {'error': 'this is not an OOTRR settings string'}
        return 200, {'settings': json.loads(base64.urlsafe_b64decode(t[7:]))}
    if (method, path) == ('POST', '/api/generate'):
        seed = body.get('seed') or 'Random Seed 42'
        bad = [f'{k} is {v}, which this build cannot {w} yet (only {o} works)' for k, w, o in
               (('shuffle_scrubs', 'shuffle', 'off'), ('shuffle_hideoutkeys', 'place', 'vanilla'))
               if (v := body['settings'].get(k)) not in (None, o)]
        if bad:
            return 422, {'error': 'This build cannot apply these settings yet:\n' + '\n'.join('  ' + b for b in bad)}
        if body['settings'].get('starting_age') == 'adult' and body['settings'].get('door_of_time') == 'vanilla':
            return 422, {'error': 'starting_age: Adult cannot be used with Door of Time Closed - Vanilla.'}
        rows = [['KF Midos Top Left Chest', 'Boomerang', "Mido's top left chest", 'major']]
        sp = {'available': not body.get('race') and body.get('spoiler', True), 'locations': rows, 'playthrough': [rows]}
        return 200, {'ok': True, 'seed': seed, 'seed_text': json.dumps({'seed': seed, 'settings': body['settings']}),
                     'settings_string': 'OOTRR1-x', 'settings': body['settings'], 'placement_count': 1, 'checksum': 'abc',
                     'file_name': 'ootrr-x.ootrr', 'report': 'Randomized 1 location', 'spoiler': sp, 'warnings': []}
    if (method, path) == ('POST', '/api/build'):
        game = body['game_dir']
        if not os.path.isfile(game) or not game.endswith('.nup'):
            return 422, {'error': 'Game folder: That path is a file, not a folder, a .nup or a .nx.'}
        if body.get('host') != 'eden' or not body.get('install'):
            return 422, {'error': 'unexpected host'}
        # (as OOTRR 0.9.1 does: under the title id, a .zip of the mod beside it; FAKE_OOTRR_FLAT: the mod right in mod_dir)
        flat = os.environ.get('FAKE_OOTRR_FLAT')
        root = os.path.join(body['mod_dir'], *([] if flat else ['0400486024DEC000']), body['mod_name'])
        os.makedirs(os.path.join(root, 'romfs', 'System', 'Resource'), exist_ok=True)
        os.makedirs(os.path.join(root, 'exefs'), exist_ok=True)
        with open(os.path.join(root, 'romfs', 'System', 'Resource', 'ResourceSizeTable.Product.rsizetable.zs'), 'w') as f:
            f.write(body['seed_text'])
        with open(os.path.join(root, 'romfs', 'seed.txt'), 'w') as f:
            f.write(json.loads(body['seed_text'])['seed'])
        if body.get('colors', 'off') not in ('off', 'custom', 'random', 'shared'):
            return 422, {'error': 'Colors: use off, custom, random or shared.'}
        if body.get('colors', 'off') != 'off':  # (a texture of Link's, painted: the look the build was asked for)
            os.makedirs(os.path.join(root, 'romfs', 'Model'), exist_ok=True)
            with open(os.path.join(root, 'romfs', 'Model', 'Link.bntx'), 'w') as f:
                json.dump({'colors': body['colors'], 'parts': body.get('color_parts', {}), 'title': body.get('title_logo')}, f, sort_keys=True)
        if not flat:
            import zipfile
            with zipfile.ZipFile(root + '.zip', 'w') as z:
                for base, _d, files in os.walk(root):
                    for f in files:
                        z.write(os.path.join(base, f), os.path.relpath(os.path.join(base, f), os.path.dirname(root)))
        JOBS[1] = 0
        return 200, {'job_id': 1, 'target': root, 'writes_files': True}
    if method == 'GET' and path.startswith('/api/jobs/'):
        n = JOBS[int(path.rsplit('/', 1)[1])] = JOBS.get(int(path.rsplit('/', 1)[1]), 0) + 1
        done = n >= 2
        return 200, {'id': 1, 'state': 'done' if done else 'running', 'finished': done, 'percent': 100 if done else 50,
                     'steps': [{'label': 'Seed file checked, 1 placements', 'state': 'done'},
                               {'label': 'Write the mod', 'state': 'done' if done else 'running'}],
                     'message': 'built' if done else ''}
    return 404, {'error': f'no route {path}'}


def main():
    if sys.argv[1:] != ['serve', '--stdio']:
        sys.exit('usage: serve --stdio')
    inp, out = sys.stdin.buffer, sys.stdout.buffer
    out.write(f'OOTRR stdio {TOKEN}\r\n'.encode())
    out.flush()
    while True:
        line = inp.readline()
        if not line:
            return
        method, path, _ = line.decode().split(' ', 2)
        head = {}
        while True:
            h = inp.readline().decode().strip()
            if not h:
                break
            k, _, v = h.partition(':')
            head[k.strip().lower()] = v.strip()
        n = int(head.get('content-length', 0))
        body = json.loads(inp.read(n)) if n else None
        answer(out, *handle(method, path, head, body))


if __name__ == '__main__':
    main()
