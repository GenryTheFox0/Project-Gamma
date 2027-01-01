using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.Drawing.Imaging;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows.Forms;
[assembly:AssemblyTitle("Gamma Studio")]
[assembly:AssemblyCompany("GenryTheFox")]
[assembly:AssemblyProduct("Project GAMMA Studio")]
[assembly:AssemblyVersion("0.4.8.0")]

sealed class Studio:DrawnWindow{
    // A text box that shows its accessible name while it is empty. The hint of Windows is too dark for this theme.
    sealed class SearchBox:TextBox{
        internal Color Hint;
        protected override void WndProc(ref Message m){
            base.WndProc(ref m);
            if(m.Msg!=15||TextLength>0||Focused)return;
            using(var ctx=CreateGraphics())TextRenderer.DrawText(ctx,AccessibleName,Font,ClientRectangle,Hint,BackColor,
                TextFormatFlags.NoPadding|TextFormatFlags.EndEllipsis|TextFormatFlags.NoPrefix);
        }
        protected override void OnGotFocus(EventArgs e){base.OnGotFocus(e);Invalidate();}
        protected override void OnLostFocus(EventArgs e){base.OnLostFocus(e);Invalidate();}
    }
    const int W=1180,H=634;
    readonly Color bg=C(0x0B1319),card=C(0x122029),lift=C(0x1B3039),line=C(0x28404A),
        ink=C(0xEDF5F6),muted=C(0x9AB2BC),lime=C(0xC4F939),amber=C(0xFFCA55),teal=C(0x65D9CC);
    static Color C(int rgb){return Color.FromArgb(255,(rgb>>16)&255,(rgb>>8)&255,rgb&255);}
    string[] Categories(){ return new string[]{Language.Pick("Все","All"),Language.Pick("Скины","Skins"),Language.Pick("Интерфейс","Interface"),Language.Pick("Звук","Audio"),Language.Pick("Текстуры","Textures"),Language.Pick("Прочее","Other")}; }
    readonly Library lib=new Library();
    readonly SearchBox search=new SearchBox();
    readonly PrivateFontCollection fonts=new PrivateFontCollection();
    FontFamily display;IntPtr fontPtr;
    Mod selected;
    List<Mod> view=new List<Mod>();
    Graphics g;Bitmap picture;
    int cat,top,offset,pic,tab;
    string status=File.Exists(Path.Combine(Library.Root,"SDK","gamma_mod.py"))?Language.Pick("Изменения вступят в силу при следующем запуске игры.","Changes take effect the next time you start the game."):Language.Pick("ZIP и упаковка требуют SDK. Распакованные моды можно включать и выключать.","Install the SDK to create or pack ZIP files. You can still enable and disable unpacked mods.");
    bool failure,busy,links;
    Studio(bool preview){
        Text="GAMMA Studio";FormBorderStyle=FormBorderStyle.None;StartPosition=FormStartPosition.CenterScreen;
        KeyPreview=true;DoubleBuffered=true;BackColor=bg;Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        var area=Screen.PrimaryScreen.WorkingArea;
        scale=preview?1:Math.Min(1.25f,Math.Min((area.Width-32f)/W,(area.Height-24f)/H));
        ClientSize=new Size((int)(W*scale),(int)(H*scale));
        try{
            using(var s=Assembly.GetExecutingAssembly().GetManifestResourceStream("Display")){
                var src=new BinaryReader(s).ReadBytes((int)s.Length);
                fontPtr=Marshal.AllocCoTaskMem(src.Length);Marshal.Copy(src,0,fontPtr,src.Length);
                fonts.AddMemoryFont(fontPtr,src.Length);display=fonts.Families.First();
                if(!display.IsStyleAvailable(FontStyle.Italic))display=null;
            }
        }catch{display=null;}
        search.BorderStyle=BorderStyle.None;search.BackColor=lift;search.ForeColor=ink;search.Hint=muted;
        search.Font=new Font("Segoe UI",15*scale,FontStyle.Regular,GraphicsUnit.Pixel);
        search.Bounds=new Rectangle((int)(883*scale),(int)(91*scale),(int)(248*scale),(int)(23*scale));
        search.TextChanged+=(a,b)=>{top=0;Filter();};
        search.GotFocus+=(a,b)=>Invalidate();search.LostFocus+=(a,b)=>Invalidate();
        if(!preview){Controls.Add(search);LabelSearch();}
        MouseMove+=(a,e)=>PointerMoved(e.Location);
        MouseDown+=(a,e)=>{
            if(e.Button!=MouseButtons.Left)return;
            int id=At(e.Location);
            if(links&&id<0){links=false;Invalidate();return;}
            if(id<0&&e.Y<68*scale){Canvas.ReleaseCapture();Canvas.SendMessage(Handle,161,(IntPtr)2,IntPtr.Zero);}
            else if(id>=0)Act(id);
        };
        MouseWheel+=(a,e)=>{if(e.X<422*scale)Scroll(e.Delta>0?-1:1);else Page(e.Delta>0?-1:1);};
        KeyDown+=(a,e)=>{
            if(e.Control&&e.KeyCode==Keys.F){search.Focus();e.SuppressKeyPress=true;}
            if(e.KeyCode==Keys.Escape){if(links)focus=70;links=false;search.Clear();ActiveControl=null;Invalidate();}
            if(e.KeyCode==Keys.F5)Act(4);
            if(!search.Focused&&e.KeyCode==Keys.Space)Act(20);
        };
        FormClosing+=(a,e)=>{if(busy)e.Cancel=true;};
        RefreshMods(null);ActiveControl=null;
    }
    string SearchName(){return Language.Pick("Поиск по названию или автору","Search by name or author");}
    void LabelSearch(){search.AccessibleName=SearchName();search.Invalidate();}
    protected override void Press(int id){Act(id);}
    // Select another mod with the keyboard and keep it in view.
    protected override bool Navigate(Keys key){
        int step=key==Keys.Up?-1:key==Keys.Down?1:key==Keys.PageUp?-5:key==Keys.PageDown?5:key==Keys.Home?-view.Count:key==Keys.End?view.Count:0;
        if(step==0||links||busy||view.Count==0)return true;
        int from=keyboard&&focus>=100?focus-100+top:view.IndexOf(selected);
        int next=Math.Max(0,Math.Min(view.Count-1,from+step));
        Pick(view[next]);top=Math.Max(Math.Min(top,next),next-4);
        FocusZone(100+next-top);return true;
    }
    void Message(string text,bool error=false){status=text.Replace('\n',' ').Replace('\r',' ');failure=error;Invalidate();}
    void RefreshMods(string id){
        try{lib.Scan();Filter(id);}catch(Exception e){lib.Items.Clear();Filter();Message(e.Message,true);}
    }
    void Filter(string id=null){
        view=lib.Items.Where(m=>(cat==0||m.Kind==cat)&&
            (m.Name+" "+m.Author+" "+m.Id).IndexOf(search.Text.Trim(),StringComparison.OrdinalIgnoreCase)>=0).ToList();
        Pick(view.FirstOrDefault(x=>x.Id==id)??view.FirstOrDefault());
        top=Math.Max(0,Math.Min(view.Count-5,view.IndexOf(selected)));
        Invalidate();
    }
    void Pick(Mod m){selected=m;offset=pic=0;tab=m!=null&&m.Conflicts.Count>0?1:0;LoadPreview();}
    void LoadPreview(){
        if(picture!=null){picture.Dispose();picture=null;}
        var m=selected;
        if(m==null||m.Pictures.Count==0)return;
        try{
            string f=m.Pictures[pic];
            string dir=Library.Folder(m);
            bool cover=f=="preview.png";
            if(!cover)dir=Path.Combine(dir,"ui");
            using(Library.Pin(Library.Root))using(Library.Pin(Library.Mods))using(Library.Pin(Library.Folder(m)))
            using(cover?null:Library.Pin(dir))
            using(var h=Library.Pin(Path.Combine(dir,f),false))
            using(var stream=new FileStream(h,FileAccess.Read)){
                if(stream.Length<33||stream.Length>64*1024*1024)throw new IOException();
                var header=new byte[24];
                if(stream.Read(header,0,24)!=24||BitConverter.ToUInt32(header,0)!=0x474E5089)throw new IOException();
                for(int i=16;i<24;i+=4)if(header[i]!=0||header[i+1]!=0||header[i+2]>16)throw new IOException();
                stream.Position=0;
                using(var src=Image.FromStream(stream,true,true)){
                    if(src.Width>4096||src.Height>4096)throw new IOException();
                    picture=new Bitmap(src);
                }
            }
        }catch{Message(Language.Pick("Не удалось открыть PNG для предпросмотра.","Could not open the PNG preview."),true);}
    }
    new void Scroll(int step){top=Math.Max(0,Math.Min(view.Count-5,top+step));Invalidate();}
    void Page(int step){if(selected==null)return;offset=Math.Max(0,Math.Min((tab==1?selected.Conflicts.Count:selected.Files.Count)-3,offset+step));Invalidate();}
    void Tab(int id,int x,int y,int w,int h,string name,bool on){
        var z=AddZone(id,x,y,w,h,name);z.role=AccessibleRole.PageTab;if(on)z.state=AccessibleStates.Selected;
    }
    void Box(int x,int y,int w,int h,Color c,int r=0){Canvas.Box(g,c,x,y,w,h,r);}
    void T(string text,int x,int y,int w,int size,Color c,bool bold=false,bool center=false,bool brand=false){
        AddText(text,x,y-18,w,36);
        using(var f=brand&&display!=null?new Font(display,size,FontStyle.Italic,GraphicsUnit.Pixel):
            new Font(bold?"Segoe UI Semibold":"Segoe UI",size,FontStyle.Regular,GraphicsUnit.Pixel))
        using(var b=new SolidBrush(c))using(var fmt=Canvas.SingleLine(center))
            g.DrawString(text??"",f,b,new RectangleF(x,y-18,w,36),fmt);
    }
    void Line(int x,int y,int a,int b,Color c,float width=1){Canvas.Line(g,c,x,y,a,b,width);}
    void Dot(int x,int y,Color color){using(var b=new SolidBrush(color))g.FillEllipse(b,x-3,y-3,6,6);}
    static readonly bool HasSdk=File.Exists(Path.Combine(Library.Root,"SDK","gamma_mod.py"));
    static readonly bool HasWorld=File.Exists(Path.Combine(Library.Root,"Gamma World.exe"));
    static string Plain(string caption){return caption.Trim(' ','▶','▾','＋','↗','↑','↓');}
    void Button(int id,string caption,int x,int y,int w,int h,bool primary=false,bool enabled=true,string name=null){
        if(id==73 && !HasWorld)enabled=false;
        if(!HasSdk && (id==12||id==13||id==14||id==25||id==26))enabled=false;
        Color b=primary?lime:lift;
        if(!enabled){b=C(0x17262D);AddZone(-1,x,y,w,h,name??Plain(caption)).state=AccessibleStates.Unavailable;}else{AddZone(id,x,y,w,h,name??Plain(caption)).icon=name!=null;if(Lit(id))b=primary?C(0xDCFF89):C(0x2A4650);}
        Box(x,y,w,h,b,7);T(caption,x+3,y+h/2,w-6,15,enabled?(primary?bg:ink):C(0x718992),true,true);
    }
    void Mark(int x,int y,int s){
        using(var brush=new SolidBrush(lime)){
            int q=s/4;
            g.FillPolygon(brush,new[]{new Point(x+q,y),new Point(x+s,y),new Point(x+s-q,y+q),new Point(x+q+3,y+q),
                new Point(x+q,y+s-q),new Point(x+2*q,y+s-q),new Point(x+2*q+2,y+s/2),new Point(x+3*q+3,y+s/2),new Point(x+3*q,y+s),new Point(x,y+s)});
        }
    }
    void Header(){
        Box(0,0,W,68,C(0x101C23));Mark(25,18,32);
        T("GAMMA",69,33,111,25,ink,true,false,true);T("STUDIO",177,33,114,25,lime,true,false,true);
        Button(73,Language.Pick("Редактор уровней","World editor"),289,15,158,38);
        Button(70,Language.Pick("Где найти моды   ▾","Find mods   ▾"),457,15,174,38);
        Button(4,Language.Pick("Обновить","Refresh"),641,15,101,38);
        Button(5,Language.Pick("Папка Mods","Mods folder"),752,15,127,38);
        Button(6,Language.Pick("▶   Играть","▶   Play"),889,15,132,38,true);
        Line(1047,20,1047,48,line);
        AddZone(1,1062,10,46,48,Language.Pick("Свернуть","Minimize")).icon=true;Line(1077,37,1091,37,Lit(1)?lime:muted,2);
        AddZone(2,1114,10,54,48,Language.Pick("Закрыть","Close")).icon=true;Line(1135,27,1148,40,Lit(2)?amber:muted,2);Line(1148,27,1135,40,Lit(2)?amber:muted,2);
        var cats=Categories();int x=24;int[] width={62,95,134,83,115,98};
        for(int i=0;i<cats.Length;i++){
            int w=width[i];Tab(40+i,x,82,w,37,cats[i],i==cat);
            if(i==cat||Lit(40+i))Box(x,82,w,37,i==cat?C(0x273A32):lift,8);
            T(cats[i],x,100,w,16,i==cat?lime:ink,true,true);x+=w+5;
        }
        Button(75,"SDK",638,82,65,37,true,File.Exists(Path.Combine(Library.Root,@"SDK\Gamma SDK.exe")));
        Button(74, Language.English ? "Русский" : "English", 710,82,112,37);
        Box(842,82,314,37,lift,8);AddZone(9,842,82,314,37,SearchName()).field=search;if(search.Focused)using(var p=new Pen(ink,2))g.DrawRectangle(p,842,82,313,36);
        using(var p=new Pen(muted,1.8f))g.DrawEllipse(p,858,93,12,12);
        Line(869,104,874,109,muted,2);
        if(search.Text.Length==0&&!search.Focused)T(SearchName(),883,100,258,14,muted);
    }
    static string State(Mod m){return m.On?Language.Pick("Включён","Enabled"):Language.Pick("Выключен","Disabled");}
    void Shelf(){
        Box(24,134,378,450,card,12);
        T(Language.Pick("Мои моды","My mods"),44,163,165,21,ink,true);T(view.Count+Language.Pick(" из "," of ")+lib.Items.Count,212,163,97,14,muted,true,true);
        Button(10,"↑",315,148,31,30,false,top>0,Language.Pick("Список модов вверх","Scroll mods up"));Button(11,"↓",352,148,31,30,false,top+5<view.Count,Language.Pick("Список модов вниз","Scroll mods down"));
        for(int i=0;i<5&&i+top<view.Count;i++){
            var m=view[i+top];int y=191+i*63;bool active=m==selected;
            var row=AddZone(100+i,34,y,358,58,m.Name+", "+Categories()[m.Kind]+" "+m.Version+", "+State(m)+
                (m.On?", "+Language.Pick("порядок ","order ")+m.Priority:"")+(m.Conflicts.Count>0?", "+Language.Pick("конфликты: ","conflicts: ")+m.Conflicts.Count:""));
            row.role=AccessibleRole.ListItem;if(active)row.state=AccessibleStates.Selected;
            if(active||Lit(100+i))Box(34,y,358,58,active?C(0x1B3B40):lift,7);
            if(active)Box(34,y+10,3,38,lime);
            Box(48,y+11,36,36,active?C(0x285256):lift,8);
            T(m.Name.Substring(0,1).ToUpperInvariant(),48,y+28,36,18,m.On?lime:muted,true,true,true);
            T(m.Name,96,y+18,222,16,active?ink:m.On?ink:muted,true);
            T(Categories()[m.Kind]+"   ·   "+m.Version,96,y+39,218,13,muted);
            if(m.Conflicts.Count>0)T("!",319,y+28,17,19,amber,true,true);
            Color state=m.Error!=null?amber:m.On?lime:muted;
            Dot(350,y+29,state);T(m.On?m.Priority.ToString():"—",357,y+28,27,14,state,true,true);
        }
        if(view.Count==0){
            T(lib.Items.Count==0?Language.Pick("Пока нет модов","No mods yet"):Language.Pick("Ничего не найдено","No matches"),43,309,340,19,ink,true,true);
            T(lib.Items.Count==0?Language.Pick("Начни с шаблона или ZIP-архива.","Start with a template or a ZIP file."):Language.Pick("Измени запрос или категорию.","Try another search or category."),43,339,340,15,muted,false,true);
        }
        Line(43,514,382,514,line);
        Button(12,Language.Pick("＋  Установить ZIP","＋  Install ZIP"),43,528,188,39,true);Button(13,Language.Pick("Создать мод","Create mod"),241,528,142,39);
    }
    void Empty(){
        Box(418,134,738,450,card,12);
        int x=786,y=269;
        using(var b=new LinearGradientBrush(new Rectangle(670,193,228,153),C(0x214348),card,90f))g.FillEllipse(b,x-75,y-75,150,150);
        for(int j=0;j<3;j++){
            using(var p=new Pen(j==0?lime:teal,3))g.DrawPolygon(p,new[]{new Point(x-40,y+j*15-16),new Point(x,y+j*15-35),new Point(x+40,y+j*15-16),new Point(x,y+j*15+3)});
        }
        bool empty=lib.Items.Count==0;
        T(empty?Language.Pick("Собери свою версию игры","Make your own mod"):Language.Pick("Других совпадений нет","No other results"),449,372,677,27,ink,true,true);
        T(empty?(HasSdk?Language.Pick("Меняй скины, звуки, текстуры и экраны игры.","Change skins, sounds, textures and menu screens."):Language.Pick("Помести распакованный мод в Mods и нажми «Обновить».","Put an unpacked mod in Mods and select Refresh.")):Language.Pick("Попробуй убрать фильтр или изменить запрос.","Clear the category or try a different search."),449,411,677,17,muted,false,true);
        T(empty?(HasSdk?Language.Pick("Оригинальные файлы останутся на месте.","Your original game files stay untouched."):Language.Pick("Для работы с ZIP добавь SDK из архива релиза.","Choose the SDK in Setup to work with ZIP files.")):"",449,438,677,17,muted,false,true);
        Button(empty?(HasSdk?14:5):15,empty?(HasSdk?Language.Pick("Открыть руководство","Open SDK guide"):Language.Pick("Открыть папку Mods","Open Mods folder")):Language.Pick("Сбросить фильтр","Reset filters"),675,484,220,43);
    }
    void Details(){
        var m=selected;if(m==null){Empty();return;}
        Box(418,134,738,450,card,12);Box(439,155,309,174,C(0x080E12),8);
        if(picture!=null){
            float s=Math.Min(309f/picture.Width,174f/picture.Height);float w=s*picture.Width,h=s*picture.Height;
            g.DrawImage(picture,439+(309-w)/2,155+(174-h)/2,w,h);
        }else{
            Mark(571,205,44);
            T(Language.Pick("Нет изображения","No preview"),445,276,297,15,muted,false,true);
        }
        if(m.Pictures.Count>1){Button(23,"‹",447,292,30,29,false,true,Language.Pick("Предыдущее изображение","Previous picture"));Button(24,"›",709,292,30,29,false,true,Language.Pick("Следующее изображение","Next picture"));}
        T(Categories()[m.Kind].ToUpperInvariant(),770,168,195,13,teal,true);
        Dot(1019,169,m.On?lime:muted);T(State(m),1030,168,102,14,m.On?lime:muted,true);
        T(m.Name,769,207,362,25,ink,true);
        T(Language.Pick("Автор","Author"),770,244,79,15,muted);T(m.Author,852,244,277,15,ink,true);
        T(Language.Pick("Версия","Version"),770,268,79,15,muted);T(m.Version,852,268,277,15,ink,true);
        Button(20,m.On?Language.Pick("Выключить","Disable"):Language.Pick("Включить","Enable"),770,292,156,37,!m.On,m.On||m.Error==null);
        Button(21,Language.Pick("↑  Выше","↑  Up"),936,292,94,37,false,m.On&&lib.Items.IndexOf(m)>0);
        Button(22,Language.Pick("↓  Ниже","↓  Down"),1040,292,94,37,false,m.On&&m.Priority>1);
        Button(25,Language.Pick("Проверить","Check files"),439,347,163,38);Button(26,Language.Pick("Упаковать","Pack ZIP"),612,347,161,38);
        Button(27,Language.Pick("Папка мода","Mod folder"),783,347,167,38);Button(14,Language.Pick("Руководство","SDK guide"),960,347,174,38);
        int clashes=m.Conflicts.Count;
        string files=Language.Pick("Файлы   ","Files   ")+m.Files.Count,conflicts=Language.Pick("Конфликты   ","Conflicts   ")+clashes;
        Tab(30,439,396,136,42,files,tab==0);Tab(31,575,396,172,42,conflicts,tab==1);
        T(files,441,418,128,16,tab==0?ink:muted,true);
        T(conflicts,583,418,166,16,clashes>0?amber:tab==1?ink:muted,true);
        int count=tab==0?m.Files.Count:clashes;
        if(count>3){
            Button(32,"↑",1064,402,30,29,false,offset>0,Language.Pick("Список файлов вверх","Scroll files up"));Button(33,"↓",1104,402,30,29,false,offset+3<count,Language.Pick("Список файлов вниз","Scroll files down"));
            T((offset+1)+"–"+Math.Min(count,offset+3)+Language.Pick(" из "," of ")+count,903,418,150,13,muted,false,true);
        }
        Line(440,440,1133,440,line);Box(tab==0?440:583,439,tab==0?100:137,3,tab==1&&clashes>0?amber:lime);
        for(int i=0;i<3&&i+offset<count;i++){
            int n=i+offset,y=464+i*37;
            Dot(447,y,tab==0?teal:amber);
            T(tab==0?m.Files[n]:m.Conflicts[n][0],461,y,tab==0?666:392,14,ink);
            if(tab==1)T(m.Conflicts[n][1],860,y,268,14,amber,true);
            if(i<2&&n+1<count)Line(440,y+18,1133,y+18,line);
        }
        if(count==0)T(m.Error??Language.Pick("С другими включёнными модами конфликтов нет.","No file conflicts with other enabled mods."),441,485,686,16,m.Error==null?teal:amber);
    }
    protected override void Render(Graphics ctx){
        g=ctx;g.Clear(bg);g.SmoothingMode=SmoothingMode.AntiAlias;g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;
        g.InterpolationMode=InterpolationMode.HighQualityBicubic;Header();Shelf();Details();
        Dot(32,609,busy||failure?amber:lime);
        AddAlert(status,46,591,925,36);T(status,46,609,925,14,failure?amber:muted);T(Language.Pick("Включено   ","Enabled   ")+lib.Items.Count(x=>x.On)+" / "+lib.Items.Count,985,609,170,14,teal,true,true);
        if(links){
            zones.Clear();AddZone(70,457,15,174,38,Language.Pick("Закрыть список","Close list"));
            Box(453,59,356,173,Color.FromArgb(110,0,0,0),12);
            Box(457,58,348,168,line,10);Box(458,59,346,166,C(0x10232C),10);
            Button(71,"GameBanana   ↗",471,72,320,36);
            Button(72,"Nexus Mods   ↗",471,115,320,36);
            T(Language.Pick("Моды для ПК-версии 2008 года нужно","Mods for the 2008 Windows release need"),474,177,319,14,amber);
            T(Language.Pick("адаптировать для GAMMA.","to be adapted for GAMMA."),474,198,319,14,amber);
        }
    }
    static string Q(string arg){return "\""+arg.TrimEnd('\\')+"\"";}
    static void Open(string file){Process.Start(new ProcessStartInfo(file){UseShellExecute=true});}
    async Task RunSDK(string cmd){
        string sdk=Path.Combine(Library.Root,"SDK"), script=Path.Combine(sdk,"gamma_mod.py");
        string py=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),"py.exe");
        string args="-3 ";
        string runner=Path.Combine(sdk,"Gamma SDK.exe");
        bool bundled=File.Exists(runner);
        if(bundled){py=runner;args="--cli ";}
        if(!File.Exists(py)){
            var dir=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","Python");
            if(Directory.Exists(dir))py=Directory.EnumerateDirectories(dir,"Python3*").OrderByDescending(x=>x.Length)
                .Select(x=>Path.Combine(x,"python.exe")).FirstOrDefault(File.Exists);
            args="";
        }
        if(!File.Exists(py))throw new IOException(Language.Pick("Для работы с пакетами установи Python 3.10 или новее с py.exe.","Install Python 3.10 or later with the py.exe launcher to work with packages."));
        using(Library.Pin(sdk))using(Library.Pin(script,false)){
            busy=true;Message(Language.Pick("Выполняется проверка файлов…","Checking files…"));
            try{
                var result=await Task.Run(()=>{
                    var info=new ProcessStartInfo(py,args+(bundled?"":"-I -B -X utf8 "+Q(script)+" ")+cmd){
                        WorkingDirectory=sdk,UseShellExecute=false,CreateNoWindow=true,RedirectStandardError=true,StandardErrorEncoding=Encoding.UTF8};
                    using(var proc=Process.Start(info)){
                        string error=proc.StandardError.ReadToEnd();proc.WaitForExit();
                        return proc.ExitCode==0?"":(error.Length>0?error:Language.Pick("Ошибка SDK.","SDK command failed."));
                    }
                });
                cat=0;search.Clear();RefreshMods(selected==null?null:selected.Id);
                Message(result==""?Language.Pick("Готово. Файлы проверены.","File check complete."):result,result!="");
            }finally{busy=false;Invalidate();}
        }
    }
    async void Act(int id){
        if(busy)return;ActiveControl=null;
        try{
            var m=selected;
            if(id==75 || (id==13 && File.Exists(Path.Combine(Library.Root,@"SDK\Gamma SDK.exe")))){
                var program=Path.Combine(Library.Root,@"SDK\Gamma SDK.exe");
                Process.Start(new ProcessStartInfo(program,Language.English?"--en":"--ru"){UseShellExecute=false,WorkingDirectory=Library.Root});
                return;
            }
            if(id==74){
                Language.English=!Language.English;
                RefreshMods(m==null?null:m.Id);
                LabelSearch();
                Message(Language.Pick("Выбран русский язык.","Language set to English."));
                Language.Save();
                return;
            }
            if(id==70){links=!links;Invalidate();return;}
            if(id==73){
                string path=Path.Combine(Library.Root,"Gamma World.exe");
                if(!File.Exists(path))throw new IOException(Language.Pick("Не найден редактор Gamma World.exe.","Gamma World.exe was not found."));
                Process.Start(new ProcessStartInfo(path){WorkingDirectory=Library.Root,UseShellExecute=false});
            }
            if(id==71||id==72){links=false;Open(id==71?"https://gamebanana.com/games/8510":"https://www.nexusmods.com/theincrediblehulk2008/mods/top");}
            if(id==1){WindowState=FormWindowState.Minimized;return;}
            if(id==2){Close();return;}
            if(id==4){Message(Language.Pick("Список обновлён.","Mod list refreshed."));RefreshMods(m==null?null:m.Id);}
            if(id==5){Directory.CreateDirectory(Library.Mods);using(Library.Pin(Library.Mods))Open(Library.Mods);}
            if(id==6){
                if(!File.Exists(Library.Program))throw new IOException(Language.Pick("Не найден файл Gamma\\Direct\\GAMMA.exe.","Gamma\\Direct\\GAMMA.exe was not found."));
                Process.Start(new ProcessStartInfo(Library.Program){WorkingDirectory=Path.GetDirectoryName(Library.Program),UseShellExecute=false});
            }
            if(id==9)search.Focus();
            if(id==10||id==11)Scroll(id==10?-1:1);
            if(id==12)using(var d=new OpenFileDialog{Filter=Language.Pick("Моды GAMMA|*.zip","GAMMA mods|*.zip"),Title=Language.Pick("Установить мод","Install a mod")}){
                if(d.ShowDialog(this)==DialogResult.OK)await RunSDK("install "+Q(d.FileName)+" --root "+Q(Library.Root)+" --enable");
            }
            if(id==13)using(var d=new SaveFileDialog{Title=Language.Pick("Создать папку мода. Введи ID латиницей","Create a mod folder. Use an ID with letters A–Z, digits, _ or -."),FileName="MyMod",AddExtension=false,CheckFileExists=false}){
                if(d.ShowDialog(this)==DialogResult.OK)await RunSDK("init "+Q(d.FileName));
            }
            if(id==14){
                var path=Path.Combine(Library.Root,"SDK",Language.English?"Guide.md":"Guide.ru.md");
                if(!File.Exists(path))path=Path.Combine(Library.Root,"SDK",Language.English?"README.md":"README.ru.md");
                if(!File.Exists(path))throw new IOException(Language.Pick("В папке SDK нет README.ru.md.","README.md was not found in the SDK folder."));
                Process.Start(Path.Combine(Environment.SystemDirectory,"notepad.exe"),Q(path));
            }
            if(id==15){cat=0;search.Clear();Filter();}
            if(id>=20&&id<=22&&m!=null){
                try{lib.Change(m,id==20?0:id==21?1:-1);Message(Language.Pick("Список сохранён. Изменения вступят в силу при запуске игры.","Load order saved. Restart the game to apply changes."));}
                finally{RefreshMods(m.Id);}
            }
            if((id==23||id==24)&&m!=null&&m.Pictures.Count>0){pic=(pic+(id==23?-1:1)+m.Pictures.Count)%m.Pictures.Count;LoadPreview();}
            if(id==25&&m!=null)await RunSDK("check "+Q(Library.Folder(m)));
            if(id==26&&m!=null)using(var d=new SaveFileDialog{Filter="ZIP|*.zip",FileName=m.Id+".zip",Title=Language.Pick("Упаковать мод в новый ZIP","Pack mod into a new ZIP file")}){
                if(d.ShowDialog(this)==DialogResult.OK)await RunSDK("pack "+Q(Library.Folder(m))+" -o "+Q(d.FileName));
            }
            if(id==27&&m!=null)using(Library.Pin(Library.Mods))using(Library.Pin(Library.Folder(m)))Open(Library.Folder(m));
            if(id==30||id==31){offset=0;tab=id-30;}
            if(id==32||id==33)Page(id==32?-1:1);
            if(id>=40&&id<=45){cat=id-40;Filter();}
            if(id>=100&&id-100+top<view.Count)Pick(view[id-100+top]);
        }catch(Exception e){Message(e.Message,true);}
        Invalidate();
    }
    protected override void Dispose(bool disposing){
        if(disposing){if(picture!=null)picture.Dispose();fonts.Dispose();if(fontPtr!=IntPtr.Zero){Marshal.FreeCoTaskMem(fontPtr);fontPtr=IntPtr.Zero;}}
        base.Dispose(disposing);
    }
    [STAThread]static int Main(string[] args){
        Canvas.SetProcessDPIAware();Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        bool test=args.Length==2&&args[0]=="--preview";
        if(test) Language.English=Environment.GetEnvironmentVariable("GAMMA_STUDIO_PREVIEW")!="ru";
        if(args.Length>0&&!test)return 2;
        using(var app=new Studio(test)){
            if(test){using(var img=new Bitmap(W,H))using(var graphics=Graphics.FromImage(img)){
                app.Preview(graphics);using(var stream=new FileStream(args[1],FileMode.CreateNew,FileAccess.Write))img.Save(stream,ImageFormat.Png);
            }}else Application.Run(app);
        }
        return 0;
    }
}

internal static class Language {
    static readonly string FileName=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
        "Project GAMMA","Studio","language.txt");
    public static bool English=Read();
    public static string Pick(string ru,string en){return English?en:ru;}
    static bool Read(){
        try{
            if(File.Exists(FileName)){
                string preference=File.ReadAllText(FileName).Trim();
                if(preference=="en"||preference=="ru")return preference=="en";
            }
        }catch(IOException){}catch(UnauthorizedAccessException){}
        return System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName!="ru";
    }
    public static void Save(){
        Directory.CreateDirectory(Path.GetDirectoryName(FileName));
        File.WriteAllText(FileName,English?"en":"ru");
    }
}

