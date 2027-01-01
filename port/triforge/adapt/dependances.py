from pathlib import Path
import sys,hashlib,zipfile,io
libs=[
('concentus', '2.2.2', 'f487f890bef65757af1cecf420e357f00488cbfac0b409ba461ccbceef81481f', 'lib/net8.0/Concentus.dll'),
('concentus.oggfile', '1.0.7', 'd7a7b1b9b88ad9a62ecfb52c742190a522e14bcbd1275a36d33ebe4c3644c07c', 'lib/net8.0/Concentus.Oggfile.dll'),
('nlayer', '1.16.0', 'e0e112c3bfc3b4f49e87cc4855b0f3dc6ac28d257a58b6a4f22098f8d0d4a9b9', 'lib/netstandard2.0/NLayer.dll'),
('nvorbis', '0.10.5', 'd432921dc2be29c062a95cae247e12955c9b709fd347823d01dfd68a16c5387a', 'lib/netstandard2.0/NVorbis.dll'),
('litenetlib', '2.1.5', '889ec9ee4ce65319cf65996b5215b32632283d1eefa3d675fd37a524fc2ff97c', 'lib/net8.0/LiteNetLib.dll'),
('monogame.framework.desktopgl', '3.8.6.1', 'c255521cbd47b87c786208b4a6c9d857d40d7fdff5967ff3279c7737a1a638db', 'lib/net8.0/MonoGame.Framework.dll'),
]
out=Path(sys.argv[1])
out.mkdir(exist_ok=True)
for n,v,dllhash,path in libs:
    local=Path('packages',n+'.nupkg')
    data=local.read_bytes()
    if hashlib.sha256(data).hexdigest()!=dllhash:sys.exit('Paquet incorrect '+n)
    (out/Path(path).name).write_bytes(zipfile.ZipFile(io.BytesIO(data)).read(path))
