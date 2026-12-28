"""Project GAMMA community SDK. Project files and builds are separate from installed game data."""
from pathlib import Path
import csv, io, json, os, re, shutil, struct, tempfile, zipfile, stat
import gamma_mod as mod
import gamma_slots as slots
import gamma_world as world
import gamma_dds as dds
from gamma_mod import require, safe, mod_id, staging, publish, check, new_path, component


def folder(path):
    path=safe(path,missing=True)
    path.mkdir(parents=True,exist_ok=True)
    return safe(path)


def free(parent,name):
    parent=folder(parent)
    component(name)
    p=parent/name
    for i in range(1,10000):
        if not p.exists() and not p.is_symlink():return p
        p=parent/(Path(name).stem+'_'+str(i+1)+Path(name).suffix)
    raise ValueError('Too many exported versions')


def put(path,data):
    component(path.name)
    parent=folder(path.parent)
    safe(path,missing=True)
    with tempfile.NamedTemporaryFile(dir=parent,delete=False) as f:
        f.write(data)
        temp=Path(f.name)
    try: os.replace(temp,path)
    finally:temp.unlink(missing_ok=True)


def metadata(p):
    return json.loads(safe(p/'mod.json').read_text(encoding='utf-8-sig'))


def info(p,display,author,version,category):
    mid=mod_id(p.name)
    text=[s.strip() for s in (display,author,version)]
    require(all(len(s)<=110 and not any(ord(c)<32 for c in s) for s in text),'Invalid name, author or version')
    obj=metadata(p) if (p/'mod.json').exists() else {}
    obj.update(schema=1,id=mid,name=text[0] or mid,version=text[2] or '1.0.0',category=category)
    if text[1]:obj['author']=text[1]
    else:obj.pop('author',None)
    put(p/'mod.json',(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode())


def png_bytes(img):
    buf=io.BytesIO()
    img.save(buf,format='PNG')
    return buf.getvalue()


def sample(p):
    """A self-contained loading screen so the first project has a visible change."""
    from PIL import Image,ImageDraw,ImageFont
    panel=Image.new('RGB',(1360,752),'#0c1618')
    draw=ImageDraw.Draw(panel)
    def font(n):
        try:return ImageFont.truetype('segoeuib.ttf',n)
        except OSError:return ImageFont.load_default(size=n)
    for i in range(20):
        x=1260-i*31
        draw.line((x,0,x-340,752),fill='#1a3736',width=2)
    for i in range(4):
        x=1070+i*104
        draw.polygon([(x,0),(x+78,0),(x-262,752),(x-340,752)],fill=('#234238','#407056','#9abd58','#c2fa49')[i])
    draw.rectangle((78,93,158,104),fill='#c2fa49')
    draw.text((76,136),'GAMMA   /   MOD SDK',fill='#7adac3',font=font(31))
    size=92
    while size>22 and draw.textlength(p.name,font=font(size))>840:size-=2
    draw.text((70,273),p.name,fill='#f0f8fc',font=font(size))
    draw.text((78,448),'LOADING SCREEN   /   01',fill='#c2fa49',font=font(22))
    put(p/'ui/Loading.png',png_bytes(panel))
    panel.thumbnail((480,270))
    put(p/'preview.png',png_bytes(panel))


def project(root,mid,name,author,version,category,starter):
    dest=new_path(folder(root/'ModProjects')/mod_id(mid))
    with staging(dest.parent) as tmp:
        p=tmp/dest.name;p.mkdir()
        info(p,name,author,version,category)
        if starter:sample(p);check(p)
        publish(p,dest)
    return dest


def picture(p,kind,image):
    from PIL import Image,ImageOps
    sizes={'Title':(1280,720),'Loading':(1360,752),'preview':(480,270)}
    dest=p/('preview.png' if kind=='preview' else 'ui/'+kind+'.png')
    with Image.open(safe(image)) as raw:
        require(raw.width*raw.height<=33554432,'Source exceeds 32 megapixels')
        src=ImageOps.exif_transpose(raw).convert('RGBA')
        if kind=='Title':
            src.thumbnail((1280,708),Image.Resampling.LANCZOS)
            out=Image.new('RGB',sizes[kind],'black')
            out.paste(src,((1280-src.width)//2,(708-src.height)//2),src)
        else:
            out=ImageOps.fit(src,sizes[kind],Image.Resampling.LANCZOS)
    put(dest,png_bytes(out))
    return dest


def export(root,p):
    check(p)
    name=mod_id(metadata(p)['id'])
    dst=free(root/'Packages',name+'.zip')
    mod.pack(p,dst)
    check(dst)
    return dst


def preview(root,p):
    """Install a new numbered test build; never remove a previous build or a user's mod."""
    check(p)
    mods=folder(mod.mod_dir(root))
    base='Test_'+mod_id(p.name)[:35]
    dest=free(mods,base)
    with staging(mods) as tmp:
        packet=tmp/'checked'
        inv=mod.Inventory();inv.folder(p)
        packet.mkdir()
        mod.transfer(inv,folder=packet)
        m=metadata(packet)
        m.update(id=dest.name,name=m['name'][:112]+' [Test]')
        put(packet/'mod.json',json.dumps(m,ensure_ascii=False,indent=2).encode())
        check(packet);publish(packet,dest)
    mod.write_order(mods,dest.name,True)
    return dest


def reference(archive):
    """Read metadata only. Never unpack or execute files from a decompilation archive."""
    rows=[]
    with zipfile.ZipFile(safe(archive)) as z:
        def table(leaf,limit):
            entries=[i for i in z.infolist() if i.filename.split('/')[-1]==leaf]
            require(len(entries)==1 and entries[0].file_size<limit,'Expected a single '+leaf)
            data=z.read(entries[0]).decode('utf-8-sig').replace('\r','')
            return csv.DictReader(io.StringIO(data),delimiter='\t',quoting=csv.QUOTE_NONE)
        bad={row['function'] for row in table('missing_values.tsv',4<<20)}
        for row in table('functions.tsv',40<<20):
            if row['status'] in ('jump stub','library'): continue
            require(len(rows)<90000,'Too many functions')
            status='review' if row['function'] in bad else row['status']
            rows.append((row['address'],row['game_name'] or row['function'],status,row['description'][:450]))
    return rows


class Catalog:
    def __init__(self,xenon):
        import sys
        if not getattr(sys, 'frozen', False):
            sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
        import hulk_assets as h
        self.a=h.Archives(safe(xenon))
        self.base=xenon
        world.read_index(xenon)
        self.rows=[]
        self.h=h

    def scan(self,kind):
        groups={'Textures':['Textures'],'Models':['Models'],'Audio':['WaveBanks','Sounds']}[kind]
        rows=[]
        for group in groups:
            if group not in self.a.groups:continue
            with self.a.path(group).open('rb') as f:
                for r in sorted(self.a.groups[group].values(),key=lambda x:x.offset):
                    f.seek(r.offset);head=f.read(min(256,r.size))
                    try:
                        if kind=='Audio':
                            if b'FSB3' not in head[:160]:continue
                            f.seek(r.offset)
                            name,samples=self.h.parse_bank(f.read(r.size))
                            for i,s in enumerate(samples):
                                if s.codec=='ima' and s.channels in (1,2) and s.rate>0 and s.frames<=s.rate*30:
                                    rows.append((name+'/'+s.name,group,r.key,i))
                        else:
                            name=self.h.cstring(head,4 if group=='Textures' else 6)[0]
                            if name:rows.append((name,group,r.key,-1))
                    except (ValueError,UnicodeError,IndexError,struct.error,self.h.AssetError):continue
        self.rows=sorted(rows,key=lambda a:a[0].lower())
        return self.rows

    def read(self,row):
        name,g,k,i=row
        r=self.a.groups[g][k]
        return r,self.a.read(g,r)

    def tex(self,row,raw):
        h=self.h
        stream=self.a.groups.get("TexStreams",{}).get(h.crc(row[0]+"_STREAM"))
        data=self.a.read("TexStreams",stream) if stream else None
        return h.parse_texture(raw,data),data

    def extract(self,row,folder):
        h=self.h
        name,g,k,i=row
        r,raw=self.read(row)
        base=re.sub(r'[^A-Za-z0-9_-]','_',name)[:96] or 'asset'
        if g=='Textures':
            texture,stream=self.tex(row,raw);m=texture.mips[0]
            img=h.to_image(texture.format,m.width,m.height,h.read_level(texture,0,raw,stream))
            require(img is not None and texture.faces==1,'Unsupported image type')
            dst=free(folder,base+'.png');put(dst,png_bytes(img))
        elif g=='Models':
            label,meshes=h.parse_meshes(raw)
            require(meshes,'No editable geometry in this record')
            dst=free(folder,base+'.obj')
            put(dst,h.mesh_to_obj(label,meshes,raw).encode('utf-8'))
        else:
            item=h.parse_bank(raw)[1][i]
            require(item.codec=='ima','Only short IMA effects are supported')
            dst=free(folder,base+'.wav')
            h.write_wav(dst,h.ima_decode(raw[item.offset:item.offset+item.size],item.channels,item.frames//64*64),item.rate)
        return dst

    def replace(self,p,row,path):
        h=self.h
        name,g,k,i=row
        r,raw=self.read(row)
        path=safe(path)
        require(path.stat().st_size<=128<<20,'Asset exceeds 128 MiB')
        if g=='Textures':
            tex,stream=self.tex(row,raw)
            require(stream is None and tex.faces==1 and tex.format in ('BC1','BC2','BC3'),
                    'Import supports non-streamed flat BC1/2/3 textures')
            if path.suffix.lower()=='.dds':data=path.read_bytes()
            else:
                from PIL import Image
                with Image.open(path) as img:
                    require(img.size==(tex.mips[0].width,tex.mips[0].height),'Match original dimensions')
                data=h.build_texture(path,tex)
            filename,footprint=dds.direct_info(raw,name,data)
            dst=p/'game/GammaDDS'/filename
            put(dst,data)
            return dst
        original=self.a.path(g)
        dst=p/'game/data/xenon'/original.name
        existing=safe(dst,missing=True)
        if existing.exists():
            require(existing.stat().st_size==original.stat().st_size,'Different archive size')
            with existing.open('rb') as f:
                f.seek(r.offset);raw=f.read(r.size)
        if g=='Models':
            require(path.suffix.lower()=='.obj','Choose an OBJ')
            new=h.obj_to_model(path.read_text(encoding='utf-8-sig'),raw)
        else:
            item=h.parse_bank(raw)[1][i]
            require(item.codec=='ima' and path.suffix.lower()=='.wav','Choose a 16-bit PCM WAV')
            samples,rate=h.read_wav(path)
            require(rate>0 and len(samples)>0 and len(samples)<=rate*30,'Use a sound effect of 30 seconds or less')
            pcm=h.fit_pcm(samples,rate,item)
            body=h.ima_encode(pcm)
            require(len(body)<=item.size,'Sound exceeds allocated size')
            new=raw[:item.offset]+body.ljust(item.size,b'\0')+raw[item.offset+item.size:]
        require(len(new)==r.size,'Invalid record size')
        folder(dst.parent)
        with staging(dst.parent) as tmp:
            out=tmp/'edited'
            shutil.copyfile(existing if existing.exists() else original,out)
            with out.open('r+b') as f:
                f.seek(r.offset);f.write(new);f.seek(r.offset)
                require(f.read(r.size)==new,'Write verification failed')
            os.replace(out,dst)
        return dst
