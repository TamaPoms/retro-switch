"""The mods' French: fr/<mod id>.txt (N|French for strings.json's Nth text of that mod, N|~French for a piece, +English|French and
+~English|French for a text or a piece the mod puts together) into Triforge.Switch2/ModLanguages/fr.po, checked (values, [commands],
the letters the menus have, one French for one English).
Usage: merge.py"""
import json,re,sys,glob,os
HERE=os.path.dirname(os.path.abspath(__file__))
cand=json.load(open(os.path.join(HERE,'strings.json')))
out=os.path.join(HERE,'..','Triforge.Switch2','ModLanguages','fr.po')
entries={}   # (ctx,en) -> (fr, mods)
bad=[]
OK=set(range(32,384))|{ord(c) for c in '«»…’‘“”–—›‹•·\n€°²³×'}
def ph(s): return sorted(re.findall(r'\{\d+[^}]*\}',s))
for f in sorted(glob.glob(os.path.join(HERE,'fr','*.txt'))):
    mod=os.path.basename(f)[:-4]
    for ln,line in enumerate(open(f,encoding='utf-8').read().split('\n'),1):
        if not line.strip() or line.startswith('#'): continue
        k,_,fr=line.partition('|')
        fr=fr.replace('\\n','\n')
        piece=fr.startswith('~') or k.startswith('+~')
        if fr.startswith('~'): fr=fr[1:]
        if k.startswith('+'):
            en=k[1:].lstrip('~').replace('\\n','\n')
        else:
            en=cand[mod][int(k)]
        if piece and ((en[:1]==' ' and fr[:1].isalnum()) or (en[-1:]==' ' and fr[-1:].isalnum())):
            bad.append(f'{mod}:{ln} piece spacing differs')
        if ph(en)!=ph(fr): bad.append(f'{mod}:{ln} placeholders {ph(en)} vs {ph(fr)}')

        if sorted(re.findall(r'\[[A-Za-z0-9 .]*\]',en))!=sorted(re.findall(r'\[[A-Za-z0-9 .]*\]',fr)): bad.append(f'{mod}:{ln} [commands] differ')
        chars=[c for c in fr if ord(c) not in OK]
        if chars: bad.append(f'{mod}:{ln} chars {set(chars)}')
        key=('piece' if piece else '',en)
        if key in entries and entries[key][0]!=fr:
            bad.append(f'{mod}:{ln} {en!r}: {entries[key][0]!r} vs {fr!r} ({entries[key][1]})')
            continue
        entries.setdefault(key,[fr,[]])[1].append(mod)
def q(s): return '"'+s.replace('\\','\\\\').replace('"','\\"').replace('\n','\\n')+'"'
lines=['# The mods\' texts in French, for Triforge on the Switch 2 (Retro Switch: port/triforge/full/ModWords.cs).',
 '# The English is each mod\'s own (github.com/Lejiww/Triforge-mods, MIT); the French is Retro Switch\'s.',
 '# msgctxt "piece": replaced inside a longer text; {0}: a value.','msgid ""','msgstr ""','"Language: fr\\n"','"Content-Type: text/plain; charset=UTF-8\\n"','']
for (ctx,en),(fr,mods) in sorted(entries.items(), key=lambda e:(e[1][1][0],e[0][1])):
    lines.append('#. '+', '.join(dict.fromkeys(mods)))
    if ctx: lines.append('msgctxt "piece"')
    lines+=['msgid '+q(en),'msgstr '+q(fr),'']
open(out,'w',encoding='utf-8').write('\n'.join(lines))
print(len(entries),'entries;',len(bad),'problems')
for b in bad: print(' ',b)
sys.exit(1 if bad else 0)
