"""Bilingual mod authoring for Project GAMMA Beta 4."""
import sys, os, io, json, traceback, contextlib, threading, queue, struct, subprocess, re
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image,ImageTk
HERE=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
sys.path.insert(0,str(Path(__file__).resolve().parent))
import gamma_kit as kit
import gamma_mod as mod
import gamma_slots as slots
import gamma_world as world
import gamma_dds as dds

ROOT=HERE.parent
BG='#0b1319'; PANEL='#122029'; INK='#ebf3f5'; MUTE='#acbec7'; LIME='#c4f939'; TEAL='#65d9cc'; LIFT='#1d333e'
def lang():
    if '--ru' in sys.argv:return True
    if '--en' in sys.argv:return False
    f=Path(os.environ.get('LOCALAPPDATA',str(HERE)))/'Project GAMMA/Studio/language.txt'
    try:return f.read_text().strip()=='ru'
    except OSError:
        try:return 'UILanguage=1' in (ROOT/'Gamma/settings.ini').read_text(encoding='utf-8-sig',errors='ignore')
        except OSError:return False
RU=lang()
def L(ru,en):return ru if RU else en
class Studio:
    def __init__(self,window):
        self.w=window
        window.title('Project GAMMA   /   Mod SDK')
        window.configure(bg=BG)
        w,h=min(1160,window.winfo_screenwidth()-32),min(800,window.winfo_screenheight()-95)
        window.geometry('%dx%d'%(w,h));window.minsize(min(945,w),min(645,h))
        self.working=False;self.messages=queue.Queue();self.rows=[];self.visible=[];self.ref=[];self.book=None
        self.selected=None
        self.init_style()
        self.id=tk.StringVar(value='MyFirstMod')
        self.name=tk.StringVar(value='My first mod')
        self.author=tk.StringVar()
        self.ver=tk.StringVar(value='1.0.0')
        self.kind=tk.StringVar(value='ui')
        self.starter=tk.BooleanVar(value=True)
        self.edition=tk.StringVar(value='RU' if (ROOT/'RU_Game/data/xenon/index.ind').is_file() else 'USA')
        self.top=tk.Frame(window,bg=BG);self.top.pack(fill='x',padx=20,pady=(14,9))
        self.label(self.top,'GAMMA',22,INK,bg=BG).pack(side='left')
        self.label(self.top,'  MOD SDK',22,LIME,bg=BG).pack(side='left')
        self.button(self.top,'English' if RU else 'Русский',self.switch).pack(side='right',padx=(8,0))
        self.combo(self.top,self.edition,['USA','RU'],7).pack(side='right',padx=8)
        self.label(self.top,L('База','Data'),11,MUTE,bg=BG).pack(side='right')
        self.indicator=self.label(self.top,'',11,TEAL,bg=BG)
        self.indicator.pack(side='right',padx=22)
        self.foot=tk.Frame(window,bg=PANEL);self.foot.pack(side='bottom',fill='x',padx=20,pady=(7,14))
        self.log=tk.Text(self.foot,height=4,wrap='word',font=('Consolas',10),fg=TEAL,bg=PANEL,bd=0,padx=10,pady=8,state='disabled')
        self.log.pack(side='left',fill='both',expand=True)
        self.button(self.foot,L('Папка ZIP','Packages'),lambda:self.open(kit.folder(ROOT/'Packages'))).pack(side='right',padx=10)
        self.tabs=ttk.Notebook(window);self.tabs.pack(expand=True,fill='both',padx=20)
        self.projects();self.assets();self.build();self.symbols()
        self.edition.trace_add('write',lambda *_: self.change_base())
        self.refresh()
        self.write(L('Создай проект с готовым экраном загрузки или открой свой мод.','Create a project with a visible loading screen or open an existing mod.'))
        self.w.protocol('WM_DELETE_WINDOW',self.close)
        self.w.after(100,self.poll)

    def init_style(self):
        style=ttk.Style(self.w);style.theme_use('clam')
        style.configure('TNotebook',background=BG,borderwidth=0)
        style.configure('TNotebook.Tab',background=LIFT,foreground=INK,padding=(17,9),font=('Segoe UI',11,'bold'),borderwidth=0)
        style.map('TNotebook.Tab',background=[('selected',LIME)],foreground=[('selected',BG)])
        style.configure('Treeview',background=LIFT,foreground=INK,fieldbackground=LIFT,rowheight=26,font=('Segoe UI',10))
        style.configure('Treeview.Heading',background=BG,foreground=TEAL,font=('Segoe UI',10,'bold'))
        style.map('Treeview',background=[('selected','#365845')],foreground=[('selected',LIME)])
        style.configure('TCombobox',fieldbackground=LIFT,background=LIFT,foreground=INK,arrowcolor=LIME)
        style.map('TCombobox',fieldbackground=[('readonly',LIFT)],foreground=[('readonly',INK)])
        self.w.option_add('*TCombobox*Listbox.background',LIFT);self.w.option_add('*TCombobox*Listbox.foreground',INK)

    def tab(self,title):
        t=tk.Frame(self.tabs,bg=PANEL,padx=16,pady=12); self.tabs.add(t,text=title);return t
    def box(self,t,**kw):
        f=tk.Frame(t,bg=PANEL); f.pack(**kw);return f
    def label(self,p,txt,size=11,fg=INK,bg=PANEL):
        return tk.Label(p,text=txt,bg=bg,fg=fg,font=('Segoe UI',size,'bold' if size>12 else 'normal'),anchor='w',justify='left')
    def button(self,p,title,action,active=False):
        def run():
            if self.working:return
            try:action()
            except Exception as e:self.error(e)
        return tk.Button(p,command=run,text=title,fg=BG if active else INK,bg=LIME if active else LIFT,
            activeforeground=BG,activebackground=TEAL,bd=0,highlightthickness=0,padx=11,pady=7,
            cursor='hand2',font=('Segoe UI',10,'bold'))
    def combo(self,p,v,items,w):
        return ttk.Combobox(p,textvariable=v,values=items,state='readonly',width=w,font=('Segoe UI',11))
    def entry(self,p,v,w=22):
        return tk.Entry(p,textvariable=v,bg=LIFT,fg=INK,insertbackground=LIME,font=('Segoe UI',11),width=w,
                        bd=0,highlightthickness=1,highlightbackground='#34515b',highlightcolor=TEAL)
    def row(self,p,name,v):
        f=self.box(p,fill='x',pady=3)
        a=self.label(f,name,10,MUTE);a.configure(width=11);a.pack(side='left')
        self.entry(f,v).pack(side='left',ipady=4,expand=True,fill='x')
    def buttons(self,t,items):
        f=self.box(t,fill='x',pady=5)
        for i,item in enumerate(items):
            self.button(f,*item).pack(side='left',padx=(0,6))
    def write(self,text):
        self.log.configure(state='normal');self.log.insert('end',str(text).strip()+'\n');self.log.see('end');self.log.configure(state='disabled')
    def error(self,e):
        self.write('! '+str(e))
        messagebox.showerror('GAMMA SDK',str(e)[:800],parent=self.w)
    def job(self,f,done=None):
        if self.working:return
        self.working=True;self.indicator.configure(text=L('Обработка…','Working…'));self.w.configure(cursor='watch')
        def run():
            out=io.StringIO()
            try:
                with contextlib.redirect_stdout(out):v=f()
                self.messages.put((v,done,out.getvalue(),None))
            except Exception as e:self.messages.put((None,None,out.getvalue(),e))
        threading.Thread(target=run,daemon=True).start()
    def poll(self):
        self.w.after(100,self.poll)
        try:v,done,log,err=self.messages.get_nowait()
        except queue.Empty:return
        self.working=False;self.w.configure(cursor='')
        self.indicator.configure(text=self.selected.name if self.selected else '')
        if log:self.write(log[-6000:])
        try:
            if err: raise err
            if done:done(v)
            elif v is not None:self.write(str(v))
        except Exception as e:self.error(e)
    def close(self):
        if self.working:self.write(L('Дождись завершения текущей операции.','Please let the current operation finish.'));return
        self.w.destroy()
    def switch(self):
        f=Path(os.environ.get('LOCALAPPDATA',str(HERE)))/'Project GAMMA/Studio/language.txt'
        kit.put(f,b'en' if RU else b'ru')
        global_next='--en' if RU else '--ru'
        cmd=[sys.executable] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).resolve())]
        subprocess.Popen(cmd+[global_next],cwd=HERE,creationflags=0x08000000)
        self.close()
    def open(self,p):
        if p.is_dir():os.startfile(str(p))
        elif p.suffix.lower()=='.md':subprocess.Popen([str(Path(os.environ['WINDIR'])/'notepad.exe'),str(p)])
        else:raise ValueError('Folder missing')
    def exe(self,file):
        p=mod.safe(ROOT/file)
        subprocess.Popen([str(p)],cwd=p.parent)
    def pick(self,title,mask,many=False):
        fn=filedialog.askopenfilenames if many else filedialog.askopenfilename
        a=fn(title=title,filetypes=[(title,mask)],parent=self.w)
        return [Path(p) for p in a] if many else (Path(a) if a else None)
    def project(self):
        if not self.selected:raise ValueError(L('Сначала создай или открой проект.','Create or open a project first.'))
        return kit.safe(self.selected)
    def current_base(self):
        return ROOT/('RU_Game' if self.edition.get()=='RU' else 'TRG/Base/IncredibleHulk/games/incredible_hulk/game')/'data/xenon'
    def change_base(self):
        self.book=None;self.rows=[];self.filtered()
    def projects(self):
        t=self.tab(L('Проект','Project'))
        right=self.box(t,side='right',fill='both',expand=True,padx=(18,0))
        left=self.box(t,side='left',fill='y')
        self.label(left,L('Мои проекты','My projects'),15).pack(fill='x')
        self.available=tk.StringVar()
        self.list=self.combo(left,self.available,[],34);self.list.pack(fill='x',pady=(4,9))
        self.list.bind('<<ComboboxSelected>>',lambda e:self.load_active())
        self.row(left,'ID',self.id)
        self.row(left,L('Название','Name'),self.name)
        self.row(left,L('Автор','Author'),self.author)
        self.row(left,L('Версия','Version'),self.ver)
        group=self.box(left,fill='x',pady=4)
        self.label(group,L('Категория','Category'),10,MUTE).pack(side='left')
        self.combo(group,self.kind,['ui','textures','skin','audio','world','other'],18).pack(side='right')
        tk.Checkbutton(left,text=L('Добавить тестовый экран загрузки','Include a sample loading screen'),variable=self.starter,
            font=('Segoe UI',10),bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,activeforeground=LIME).pack(anchor='w',pady=4)
        self.buttons(left,[(L('Создать','New project'),self.create,True),(L('Сохранить','Save details'),self.save),(L('Папка','Folder'),lambda:self.open(self.project()))])
        self.buttons(left,[(L('Открыть мод…','Open mod…'),self.browse),(L('Гайд SDK','SDK guide'),lambda:self.open(HERE/('Guide.ru.md' if RU else 'Guide.md')))])
        self.label(right,L('Заставки и превью','Artwork and preview'),15).pack(fill='x')
        self.preview=tk.Label(right,text=L('Здесь появится изображение проекта','Your project artwork will appear here'),bg=BG,fg=MUTE,font=('Segoe UI',11))
        self.preview.pack(fill='both',expand=True,pady=(8,4))
        self.buttons(right,[(L('Логотип PNG','Title PNG'),lambda:self.art('Title')),(L('Загрузка PNG','Loading PNG'),lambda:self.art('Loading')),(L('Обложка','Thumbnail'),lambda:self.art('preview'))])
        self.buttons(right,[(L('Проверить','Validate'),self.check),(L('Собрать ZIP','Build ZIP'),self.pack),(L('Поставить тест','Install test'),self.test,True)])
        self.label(right,L('Тест создаёт отдельную папку в Mods.','Test builds get their own folder in Mods.'),10,MUTE).pack(fill='x')
    def refresh(self):
        p=ROOT/'ModProjects';self.list['values']=sorted(x.name for x in p.iterdir() if x.is_dir() and (x/'mod.json').is_file()) if p.is_dir() else []
    def load_active(self):
        if self.working:return
        try:self.load(ROOT/'ModProjects'/self.available.get())
        except Exception as e:self.error(e)
    def load(self,p):
        meta=kit.metadata(p)
        if p.name!=meta['id']:raise ValueError('Folder and mod ID must match')
        self.selected=p;self.available.set(p.name);self.refresh()
        self.id.set(p.name);self.name.set(meta.get('name',p.name));self.author.set(meta.get('author',''))
        self.ver.set(meta.get('version','1.0'));self.kind.set(meta.get('category','other'))
        self.indicator.configure(text=p.name)
        self.draw_preview()
        self.write(str(p))
    def draw_preview(self,path=None):
        p=self.project()
        if path is None:path=next((x for x in (p/'preview.png',p/'ui/Loading.png',p/'ui/Title.png') if x.is_file()),None)
        self.pic=None
        if path:
            with Image.open(kit.safe(path)) as im:
                if im.width*im.height>33554432:raise ValueError('Image too large')
                im.thumbnail((min(max(420,self.w.winfo_width()-520),594),min(max(self.w.winfo_height()-416,145),310)))
                self.pic=ImageTk.PhotoImage(im)
        self.preview.configure(image=self.pic or '',text='' if self.pic else L('Выбери PNG','Choose a PNG'))
    def create(self):
        self.load(kit.project(ROOT,self.id.get().strip(),self.name.get(),self.author.get(),self.ver.get(),self.kind.get(),self.starter.get()))
    def save(self):
        p=self.project()
        if p.name!=self.id.get().strip():raise ValueError(L('Для нового ID нажми «Создать».','Use New project for a new ID.'))
        kit.info(p,self.name.get(),self.author.get(),self.ver.get(),self.kind.get())
        self.write(L('Описание сохранено','Details saved'))
    def browse(self):
        path=filedialog.askdirectory(parent=self.w,initialdir=ROOT/'Mods')
        if path:
            p=Path(path);mod.check(p)
            base=kit.folder(ROOT/'ModProjects')
            if p.parent.resolve()==base.resolve():self.load(p);return
            dst=mod.new_path(base/mod.mod_id(p.name))
            def copy():
                with mod.staging(base) as tmp:
                    src=tmp/'checked';src.mkdir()
                    inv=mod.Inventory();inv.folder(p);mod.transfer(inv,folder=src)
                    if not (src/'mod.json').exists():kit.put(src/'mod.json',json.dumps({'schema':1,'id':p.name,'name':p.name,'version':'1.0'}).encode())
                    mod.check(src);mod.publish(src,dst)
                return dst
            self.job(copy,self.load)
    def art(self,kind):
        p=self.project();image=self.pick('PNG','*.png')
        if not image:return
        out=p/('preview.png' if kind=='preview' else 'ui/'+kind+'.png')
        if out.exists() and not messagebox.askyesno('GAMMA',L('Заменить изображение проекта?','Replace this project image?')):return
        path=kit.picture(p,kind,image);self.draw_preview(path);self.write(path)
    def check(self):
        p=self.project();self.job(lambda:mod.check(p))
    def pack(self):
        p=self.project();self.job(lambda:kit.export(ROOT,p))
    def test(self):
        p=self.project();self.job(lambda:kit.preview(ROOT,p),lambda result:self.write(L('Тест включён. Перезапусти игру. ','Test enabled. Restart the game. ')+str(result)))

    def table(self,t,columns):
        f=self.box(t,fill='both',expand=True,pady=4)
        tree=ttk.Treeview(f,columns=list(range(len(columns))),show='headings',selectmode='browse',height=9)
        scroll=ttk.Scrollbar(f,command=tree.yview)
        scroll.pack(side='right',fill='y');tree.configure(yscrollcommand=scroll.set)
        for i,(name,width) in enumerate(columns):
            tree.heading(i,text=name);tree.column(i,width=width,minwidth=56,stretch=(i==0 or width>250))
        tree.pack(fill='both',expand=True)
        return tree
    def assets(self):
        t=self.tab(L('Ресурсы','Game assets'))
        row=self.box(t,fill='x')
        self.type=tk.StringVar(value='Textures')
        self.combo(row,self.type,['Textures','Models','Audio'],12).pack(side='left',padx=(0,8))
        self.button(row,L('Прочитать архивы','Scan archives'),self.scan,True).pack(side='left')
        self.query=tk.StringVar();self.query.trace_add('write',lambda *_: self.filtered())
        self.entry(row,self.query,32).pack(side='right',ipady=4)
        self.label(row,L('Поиск  ','Search  '),10,MUTE).pack(side='right')
        self.note=self.label(t,L('Выбери тип ресурса и прочитай архивы игры.','Choose an asset type, then scan your installed game.'),10,TEAL)
        self.note.pack(fill='x',pady=6)
        self.table_assets=self.table(t,[(L('Ресурс','Asset'),540),(L('Группа','Group'),145),('ID',155)])
        self.buttons(t,[(L('Экспорт','Export'),self.extract,True),(L('Заменить в проекте','Replace in project'),self.replace),
                        (L('Открыть экспорт','Open exports'),lambda:self.open(kit.folder(ROOT/'Exports'))),
                        ('Gamma World',lambda:self.exe('Gamma World.exe'))])
        self.label(t,L('PNG и DDS для материалов BC1/2/3   ·   OBJ без смены топологии   ·   WAV для коротких звуков IMA',
            'PNG and DDS for BC1/2/3 materials   ·   OBJ with original topology   ·   WAV for short IMA effects'),10,MUTE).pack(fill='x')
    def scan(self):
        xenon=self.current_base();kind=self.type.get()
        def run():
            cat=kit.Catalog(xenon)
            return cat,cat.scan(kind)
        def done(pair):
            if xenon!=self.current_base():return
            self.book,self.rows=pair;self.filtered()
            self.write(str(len(self.rows))+'  '+kind+'  /  '+str(xenon))
        self.job(run,done)
    @staticmethod
    def refill(table,rows):
        table.delete(*table.get_children())
        for i,values in enumerate(rows):table.insert('','end',iid=str(i),values=values)
    def filtered(self):
        q=self.query.get().strip().casefold()
        self.visible=[r for r in self.rows if q in r[0].casefold() or q in ('%08x'%r[2])]
        self.refill(self.table_assets,((row[0],row[1],'%08X'%row[2]) for row in self.visible[:600]))
        self.note.configure(text=L('Показано %d из %d. Уточни поиск.','Showing %d of %d. Refine the search.')%(min(600,len(self.visible)),len(self.visible)))
    def asset(self):
        sel=self.table_assets.selection()
        if not sel:raise ValueError(L('Выбери ресурс','Choose an asset first'))
        return self.visible[int(sel[0])]
    def extract(self):
        row=self.asset();book=self.book
        self.job(lambda:book.extract(row,ROOT/'Exports'/row[1]))
    def replace(self):
        row=self.asset();p=self.project();book=self.book
        path=self.pick(row[0],{'Textures':'*.png *.dds','Models':'*.obj'}.get(row[1],'*.wav'))
        if path and messagebox.askyesno('GAMMA',L('Записать в проект ','Write to project ')+p.name+'?\n'+row[0]):
            self.job(lambda:book.replace(p,row,path))
    def build(self):
        t=self.tab(L('Сборка и конфликты','Build and conflicts'))
        self.label(t,L('Пакеты модов','Mod packages'),15).pack(fill='x')
        self.buttons(t,[(L('Установить ZIP','Install ZIP'),self.install,True),
            (L('Проверить ZIP','Check ZIP'),self.checkzip),(L('Конфликты файлов','File conflicts'),lambda:self.job(lambda:mod.listing(ROOT))),
            ('Gamma Studio',lambda:self.exe('Gamma Studio.exe'))])
        self.label(t,L('Записи архивов   /   .gslots','Archive records   /   .gslots'),15).pack(fill='x',pady=(12,0))
        self.label(t,L('Фиксированные записи MODELS, TEXTURES и DATASETS. Для сборки нужен новый ID.',
                      'Fixed-size MODELS, TEXTURES and DATASETS records. Choose a new ID to combine them.'),10,MUTE).pack(fill='x')
        self.buttons(t,[(L('Собрать .gslots','Export .gslots'),self.packet),
                        (L('Сравнить пакеты','Inspect packages'),lambda:self.combine(False)),
                        (L('Объединить','Combine'),lambda:self.combine(True))])
        self.label(t,L('Текстуры и уровни','Textures and levels'),15).pack(fill='x',pady=(10,0))
        self.buttons(t,[(L('Собрать DDS','Build DDS patch'),self.dds),
                        (L('Прямой DDS','Use direct DDS'),lambda:self.applydds(True)),
                        (L('Собрать ARC','Rebuild ARC'),lambda:self.applydds(False)),
                        (L('Синхронизация мира','Sync world edits'),self.sync)])
        self.label(t,L('Новые моды сохраняются в ModProjects. ZIP и компактные пакеты лежат в Packages.',
                      'New projects are in ModProjects. Archive packages and ZIP exports go to Packages.'),10,MUTE).pack(fill='x',pady=(12,0))
    def with_zip(self,title,action,done=None):
        z=self.pick(title,'*.zip')
        if z:self.job(lambda:action(z),done)
    def install(self):self.with_zip('Mod ZIP',lambda z:mod.install(ROOT,z,True))
    def checkzip(self):self.with_zip('Mod ZIP',mod.check)
    def packet(self):
        p=self.project();x=self.current_base();out=kit.free(ROOT/'Packages',p.name+'.gslots')
        self.job(lambda:slots.make(x,p,out),lambda _:self.write(out))
    def name_for(self):
        from tkinter import simpledialog
        n=simpledialog.askstring('GAMMA',L('Новый ID проекта','New project ID'),parent=self.w)
        if n:return mod.new_path(kit.folder(ROOT/'ModProjects')/mod.mod_id(n.strip()))
    def combined(self,p):
        self.load(p);self.tabs.select(0)
    def combine(self,write):
        files=self.pick('GAMMA Slots','*.gslots',True)
        if not files:return
        out=self.name_for() if write else None;x=self.current_base()
        if not write or out:self.job(lambda:slots.compose(x,files,out),lambda _:self.combined(out) if out else None)
    def dds(self):
        files=self.pick('DDS','*.dds',True)
        if not files:return
        mid=mod.mod_id(self.id.get().strip())
        out=kit.free(ROOT/'Packages',mid+'.gdds')
        self.job(lambda:dds.make(files,mid,out),lambda _:self.write(out))
    def applydds(self,direct):
        file=self.pick('GAMMA DDS','*.gdds *.zip');x=self.current_base()
        if not file:return
        with kit.zipfile.ZipFile(file) as z:
            kit.require(z.getinfo('patch.json').file_size<=65536,'Manifest too large')
            mid=mod.mod_id(json.loads(z.read('patch.json'))['id'])
        out=mod.new_path(kit.folder(ROOT/'ModProjects')/mid)
        self.job(lambda:dds.apply(file,x,out,direct=direct),lambda _:self.combined(out))
    def sync(self):
        p=self.project();out=self.name_for();x=self.current_base()
        if out:self.job(lambda:world.execute(x,p,out),lambda _:self.combined(out))
    def symbols(self):
        t=self.tab(L('Функции','Functions'))
        row=self.box(t,fill='x')
        self.button(row,L('Открыть ZIP декомпиляции','Open decomp ZIP'),self.openref,True).pack(side='left')
        self.search=tk.StringVar();self.search.trace_add('write',lambda *_:self.find())
        self.entry(row,self.search,35).pack(side='right',ipady=4)
        self.label(row,L('Имя или адрес  ','Name or address  '),10,MUTE).pack(side='right')
        self.hint=self.label(t,L('Загрузи таблицы functions.tsv и missing_values.tsv из своего архива.',
                            'Load functions.tsv and missing_values.tsv from your local archive.'),10,TEAL)
        self.hint.pack(fill='x',pady=8)
        self.symboltable=self.table(t,[(L('Имя','Name'),450),('PPC',116),('GameStop',122),('x64 RVA',120),('Status',134)])
        self.symboltable.bind('<<TreeviewSelect>>',self.details)
        self.buttons(t,[(L('Копировать адрес','Copy address'),self.copy_address),
                         (L('Рэгдолл','Ragdoll'),lambda:self.search.set('Ragdoll')),
                         (L('Камера','Camera'),lambda:self.search.set('camera'))])
        self.label(t,L('GameStop проверяет наличие адреса. Метка review означает неполные данные вызова.',
                        'GameStop checks address presence only. Review flags a reported call-value problem.'),10,MUTE).pack(fill='x')
    def copy_address(self):
        sel=self.symboltable.selection()
        if sel:self.w.clipboard_clear();self.w.clipboard_append(self.results[int(sel[0])][0])
    def details(self,event):
        sel=self.symboltable.selection()
        if sel and int(sel[0])<len(self.results):self.write(self.results[int(sel[0])][3] or self.results[int(sel[0])][1])
    def openref(self):self.with_zip('Hulk 2008 decomp',kit.reference,self.gotref)
    def gotref(self,rows):
        self.ref=rows
        self.map={}
        path=HERE/'addresses.bin'
        if path.is_file():
            raw=path.read_bytes()
            if raw[:5]==b'GADR2': self.map=dict(struct.iter_unpack('<II',raw[5:]))
        self.find()
    def find(self):
        q=self.search.get().strip().lower()
        self.results=[r for r in self.ref if q in r[1].lower() or q in r[0].lower() or q in r[3].lower()]
        def shown(addr,name,status,doc):
            v=self.map.get(int(addr,16))
            return name,addr,'✓' if v else '—',('%08X'%v) if v else '—',status
        self.refill(self.symboltable,(shown(*row) for row in self.results[:500]))
        self.hint.configure(text='%d / %d    ·    '%(len(self.results),len(self.ref))+L('Первые 500 строк','First 500 results'))


def main():
    if '--cli' in sys.argv:
        return mod.main(sys.argv[sys.argv.index('--cli')+1:])
    w=tk.Tk()
    if '--self-test' in sys.argv:w.withdraw()
    ui=Studio(w)
    if '--self-test' in sys.argv:
        target=HERE.parent
        kit.require(target.name.startswith('Test-') and not (target/'ModProjects'/'SDKSmoke').exists(),'Use an isolated Test- folder')
        ui.id.set('SDKSmoke');ui.name.set('Studio test');ui.create()
        p=ui.project()
        z=kit.export(ROOT,p);mod.install(ROOT,z,True)
        assert (ROOT/'Mods/SDKSmoke/ui/Loading.png').read_bytes()==(p/'ui/Loading.png').read_bytes()
        ui.gotref([('0x8249F8D0','Example','sample','')])
        assert ui.map,"SDK/addresses.bin was not loaded"  # Addresses differ per edition.
        ui.tabs.select(1);w.update_idletasks()
        b=kit.Catalog(ui.current_base())
        result={kind:len(b.scan(kind)) for kind in ('Textures','Models','Audio')}
        result.update(map=len(ui.map),zip=z.name)
        (ROOT/'sdk-check.json').write_text(json.dumps(result,indent=2))
        w.destroy();return 0
    w.mainloop()
    return 0


if __name__=='__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    if sys.stdout is None:sys.stdout=io.StringIO()
    if sys.stderr is None:sys.stderr=io.StringIO()
    try:sys.exit(main())
    except Exception:
        if '--self-test' in sys.argv:(HERE.parent/'sdk-failure.log').write_text(traceback.format_exc(),encoding='utf-8')
        else:messagebox.showerror('GAMMA SDK',traceback.format_exc()[-800:])
        sys.exit(1)
