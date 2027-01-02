"""The texts of the mods' DLLs that a player may see (their strings, less keys, paths and log lines), for translating them.
Usage: extract.py <the DLLs' folder, as mod_dlls.py makes it> <mod id>... : adds them to strings.json (pip install dnfile)"""
import dnfile,glob,os,re,json,sys
HERE=os.path.dirname(os.path.abspath(__file__))
def us_strings(f):
    pe=dnfile.dnPE(f)
    d=pe.net.metadata.streams[b'#US'].__data__
    i=1;out=[]
    while i<len(d):
        b=d[i]
        if b&0x80==0: n=b;i+=1
        elif b&0xC0==0x80: n=((b&0x3f)<<8)|d[i+1];i+=2
        else: n=((b&0x1f)<<24)|(d[i+1]<<16)|(d[i+2]<<8)|d[i+3];i+=4
        if n>0: out.append(d[i:i+n-1].decode('utf-16-le','replace'))
        i+=n
    return out
def shown(s):
    if not re.search(r'[A-Za-z]{2}',s): return False
    if re.search(r'[\u0400-\u04ff\u4e00-\u9fff]',s): return False
    if s.startswith(('[','{"','http','#','$','0x','<')) and ' ' not in s[:12]: return False
    if re.fullmatch(r'https?://\S+',s): return False
    if ' ' not in s.strip():
        if re.search(r'[./\\_:=]|\.(json|png|wav|ogg|txt|dll|zip)$',s): return False
        if re.fullmatch(r'[a-z][A-Za-z0-9]*',s): return False   # keys
        if re.fullmatch(r'[A-Z][a-z]+[A-Z]\w*',s): return False  # CamelCase ids
        if re.fullmatch(r'[A-Z0-9_]+',s) and len(s)>3: return False
    if re.search(r'\b(Exception|stack|failed to load|\.cs\b)',s): return False
    return True
dlls=sys.argv[1]
mods=sys.argv[2:]
res=json.load(open(os.path.join(HERE,'strings.json'))) if os.path.isfile(os.path.join(HERE,'strings.json')) else {}
for m in mods:
    for f in glob.glob(os.path.join(dlls,m,'*.dll')):
        ss=[s for s in dict.fromkeys(us_strings(f)) if shown(s)]
        res[m]=ss
        print(m,len(ss),sum(len(s.split()) for s in ss))
json.dump(res,open(os.path.join(HERE,'strings.json'),'w'),ensure_ascii=False,indent=0)
