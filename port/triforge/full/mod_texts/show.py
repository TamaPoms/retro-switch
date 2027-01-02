"""A mod's texts, numbered as fr/<mod>.txt counts them. Usage: show.py <mod id> [from] [to]"""
import json,sys,os
d=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'strings.json')))
m=sys.argv[1]; a=int(sys.argv[2]) if len(sys.argv)>2 else 0; b=int(sys.argv[3]) if len(sys.argv)>3 else 10**9
for i,s in enumerate(d[m]):
    if a<=i<b: print(i, json.dumps(s,ensure_ascii=False))
