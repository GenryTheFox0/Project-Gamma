"""Read existing PC TexMod packages as data. Never load the TexMod executable."""
import argparse, io, re, sys, zipfile, json, os, stat
from pathlib import Path
from tempfile import TemporaryDirectory
# TexMod's fixed 42-byte wire-format constant. Public format reference:
# https://github.com/JakobPCoder/TexModTools/blob/master/texturesToTpf.py
TPF_FORMAT=bytes.fromhex('732a637d5f0aa6bd7d657e67612a7f7f7461675b607045745c22745d6e6a7341776e464777490c4b466f')
MAX=128*1024*1024
def require(ok,why):
    if not ok: raise ValueError(why)
def entries(z):
    infos=z.infolist()
    require(len(infos)<=1024 and sum(i.file_size for i in infos)<=MAX,'Archive size limit')
    for f in infos:
        require(not stat.S_ISLNK(f.external_attr>>16) and not f.external_attr&0x400,'Link blocked')
    return infos
def load(input_file):
    require(input_file.is_file() and input_file.stat().st_size<=MAX,'Expected a TPF or ZIP up to 128 MiB')
    if input_file.suffix.lower()=='.zip':
        with zipfile.ZipFile(input_file) as z:
            files=[f for f in entries(z) if f.filename.lower().endswith('.tpf') and not f.is_dir()]
            require(len(files)==1,'Expected one TPF in the ZIP')
            data=z.read(files[0])
    else:data=input_file.read_bytes()
    require(data[:4]==b'\xf4t\xa7;','Not a TexMod TPF')
    buf=bytearray(data)
    for i,c in enumerate([164,63]):
        buf[i::2]=buf[i::2].translate(bytes(x^c for x in range(256)))
    return zipfile.ZipFile(io.BytesIO(buf))
def unpack(source,dest):
    require(not os.path.lexists(dest),'Choose a new directory')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with load(source) as z,TemporaryDirectory(dir=dest.parent) as tmp:
        z.setpassword(TPF_FORMAT)
        images={};mapping={}
        for f in entries(z):
            name=re.split(r'[\\/]',f.filename)[-1]
            if name.lower()=='texmod.def':
                require(f.file_size<=131072,'Definition too large')
                for line in z.read(f).decode('cp1252',errors='replace').strip('\x00').splitlines():
                    m=re.match(r'(?i)^(0x[0-9a-f]{8})\|(.+)$',line)
                    if m:mapping[re.split(r'[\\/]',m.group(2))[-1].lower()]=m.group(1).upper()
            elif re.search(r'(?i)\.(tga|png|dds|bmp|jpg|jpeg)$',name):
                require(name.lower() not in images,'Duplicate texture')
                images[name.lower()]=f
        require(images,'No supported texture images')
        here=Path(tmp)/'out';here.mkdir()
        result={'source':'TexMod','credits':z.comment.decode('cp1252',errors='replace')[:1024],'textures':[]}
        for name,f in images.items():
            code=mapping.get(name)
            if code is None:
                m=re.search(r'(?i)0x[0-9a-f]{8}',name);require(m,'Texture ID missing');code=m.group(0).upper()
            target=here/(code+Path(name).suffix)
            with target.open('xb') as out:out.write(z.read(f))
            result['textures'].append({'file':target.name,'pc_id':code})
        (here/'texmod.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
        require(not os.path.lexists(dest),'Output exists')
        here.rename(dest)
        print('Extracted',len(images),'texture(s). Map PC texture IDs and UV coordinates before using gamma_dds.py.')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('output',type=Path)
    opt=p.parse_args()
    try:unpack(opt.source,opt.output)
    except (ValueError,OSError,RuntimeError,zipfile.BadZipFile) as ex:sys.exit(str(ex))
