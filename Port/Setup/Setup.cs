using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Runtime.InteropServices;
using Timer=System.Windows.Forms.Timer;
[assembly:System.Reflection.AssemblyTitle("Project Gamma  /  Setup")]
[assembly:System.Reflection.AssemblyProduct("Project Gamma Beta 4 Preview")]
[assembly:System.Reflection.AssemblyCompany("GenryTheFox")]
[assembly:System.Reflection.AssemblyVersion("0.4.7.0")]

sealed class GammaSetup:Form {
    const int W=1168,H=640;
    static readonly Color green=Art.Lime,ink=Art.Ink,white=Art.Paper,dim=Art.Faint,panel=Color.FromArgb(22,33,36);
    [DllImport("user32.dll")]static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")]static extern bool ReleaseCapture();
    [DllImport("user32.dll")]static extern IntPtr SendMessage(IntPtr w,int msg,IntPtr wp,IntPtr lp);
    readonly TextBox source=new TextBox(),dest=new TextBox();
    readonly Dictionary<int,Rectangle> hot=new Dictionary<int,Rectangle>();
    readonly Stopwatch ticker=Stopwatch.StartNew();
    readonly Timer timer=new Timer();
    CancellationTokenSource job;
    readonly float scale;
    Bitmap bg;Graphics g;
    int hover=-1,press=-1,focus=-1,percent;
    bool busy,done,dragging,custom;
    bool[] snapshot;
    readonly Options options;
    readonly bool preview;
    static readonly Color amber=Color.FromArgb(251,204,89),rule=Color.FromArgb(42,65,68),teal=Color.FromArgb(111,213,201);
    string phase="",detail="",error="";
    bool shortcut=true;
    string T(string ru,string en){return options.T(ru,en);}
    public GammaSetup(bool preview,Options options){
        this.options=options;
        this.preview=preview;
        Text="Project Gamma   /   Beta 4 Preview   /   Setup";
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        FormBorderStyle=FormBorderStyle.None;AutoScaleMode=AutoScaleMode.None;StartPosition=FormStartPosition.CenterScreen;
        BackColor=ink;DoubleBuffered=true;AllowDrop=true;KeyPreview=true;
        var bounds=Screen.PrimaryScreen.WorkingArea;
        scale=Math.Min(1,Math.Min((bounds.Width-32f)/W,(bounds.Height-32f)/H));
        ClientSize=new Size((int)(scale*W),(int)(scale*H));
        dest.Text=Available(DefaultFolder(),false);
        if(preview)dest.Text=@"D:\Games\Project Gamma Beta 4 Preview";
        foreach(var box in new[]{source,dest}){
            box.BorderStyle=BorderStyle.None;box.BackColor=panel;box.ForeColor=white;
            box.Font=new Font("Segoe UI",15.6f*scale,FontStyle.Regular,GraphicsUnit.Pixel);
            box.TextChanged+=(s,e)=>{error="";Invalidate();};
            box.GotFocus+=(s,e)=>Invalidate();box.LostFocus+=(s,e)=>Invalidate();
            Controls.Add(box);
        }
        LayoutFields();
        DragEnter+=(s,e)=>{if(!busy&&!done&&!custom&&e.Data.GetDataPresent(DataFormats.FileDrop)){
            e.Effect=DragDropEffects.Copy;dragging=true;Invalidate();}};
        DragLeave+=(s,e)=>{dragging=false;Invalidate();};
        DragDrop+=(s,e)=>{dragging=false;if(busy||done||custom)return;var files=(string[])e.Data.GetData(DataFormats.FileDrop);
            if(files!=null && files.Length==1)source.Text=files[0];
            else error=T("Выбери один файл или одну папку с игрой.","Choose one game file or folder.");
            Invalidate();};
        MouseMove+=(s,e)=>{int id=Find(e.Location);if(id!=hover){hover=id;Cursor=hover>=0?Cursors.Hand:Cursors.Default;Invalidate();}};
        MouseDown+=(s,e)=>{if(e.Button!=MouseButtons.Left)return;press=Find(e.Location);
            if(press==-1 && (e.Y<64*scale||e.X<363*scale)){ReleaseCapture();SendMessage(Handle,161,new IntPtr(2),IntPtr.Zero);}};
        MouseUp+=(s,e)=>{int id=Find(e.Location);if(id>=0&&id==press)Act(id);press=-1;};
        MouseLeave+=(s,e)=>{hover=-1;Invalidate();};
        KeyDown+=(s,e)=>{
            if(e.KeyCode==Keys.Enter){Act(focus>=0?focus:(custom?32:10));e.SuppressKeyPress=true;}
            if(e.KeyCode==Keys.Space && focus>=0&&!source.Focused&&!dest.Focused){Act(focus);e.SuppressKeyPress=true;}
            if(e.KeyCode==Keys.Escape){Act(custom?31:2);e.SuppressKeyPress=true;}
            if(!custom&&e.Control&&e.KeyCode==Keys.O){Act(4);e.SuppressKeyPress=true;}

        };
        FormClosing+=(s,e)=>{if(busy){e.Cancel=true;if(job!=null)job.Cancel();}};
        timer.Interval=90;timer.Tick+=(s,e)=>{if(busy)Invalidate();};if(!preview)timer.Start();
    }
    static string DefaultFolder(){
        string local=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Games","Project Gamma Beta 4 Preview");
        try{

            var fixedDrives=DriveInfo.GetDrives().Where(d=>d.IsReady&&d.DriveType==DriveType.Fixed).OrderByDescending(d=>d.AvailableFreeSpace).ToArray();

            if(new DriveInfo(Path.GetPathRoot(local)).AvailableFreeSpace<6L*1024*1024*1024&&fixedDrives.Length>0)
                return Path.Combine(fixedDrives[0].RootDirectory.FullName,"Games","Project Gamma Beta 4 Preview");
        }catch(IOException){}catch(UnauthorizedAccessException){}
        return local;
    }
    static string Available(string selected,bool browse){
        const string folder="Project Gamma Beta 4 Preview";
        string path=selected;
        if(browse&&Directory.Exists(selected)&&Directory.EnumerateFileSystemEntries(selected).Any()&&
           !String.Equals(Path.GetFileName(selected),folder,StringComparison.OrdinalIgnoreCase))
            path=Path.Combine(selected,folder);
        for(int i=1;i<=9999;i++){
            string test=i==1?path:path+" ("+i+")";
            if(File.Exists(test))continue;
            if(!Directory.Exists(test))return test;
            try{
                if((File.GetAttributes(test)&FileAttributes.ReparsePoint)==0&&!Directory.EnumerateFileSystemEntries(test).Any())return test;
            }catch(UnauthorizedAccessException){}catch(IOException){}
        }
        return path;
    }
    void LayoutFields(){
        source.Visible=false;
        dest.Visible=!busy&&!done&&!custom&&!preview;
        dest.Bounds=Rect(417,342,538,23);
        if(!dest.Focused)dest.Select(0,0);
    }
    Rectangle Rect(int x,int y,int w,int h){return new Rectangle((int)(scale*x),(int)(scale*y),(int)(scale*w),(int)(scale*h));}
    int Find(Point p){foreach(var q in hot)if(q.Value.Contains((int)(p.X/scale),(int)(p.Y/scale)))return q.Key;return -1;}
    protected override bool ProcessCmdKey(ref Message m,Keys key){
        if(key==Keys.Tab||key==(Keys.Shift|Keys.Tab)){
            var ids=hot.Keys.Where(i=>i!=1 && i!=2 && i!=3).ToList();if(ids.Count>0){
                int i=ids.IndexOf(focus);focus=ids[(i+(key==Keys.Tab?1:ids.Count-1))%ids.Count];
                ActiveControl=null;Invalidate();return true;
            }
        }
        return base.ProcessCmdKey(ref m,key);
    }
    void Browse(bool game){
        using(var d=new FolderBrowserDialog()){
            d.ShowNewFolderButton=!game;d.Description=game?T("Папка игры или предыдущей установки GAMMA","Game or previous GAMMA installation folder"):T("Папка Project Gamma","Project Gamma folder");
            if(!game&&Directory.Exists(dest.Text))d.SelectedPath=dest.Text;
            if(d.ShowDialog(this)!=DialogResult.OK)return;
            if(game)source.Text=d.SelectedPath;
            else{
                dest.Text=Available(d.SelectedPath,true);
            }
            LayoutFields();
        }
    }
    void Act(int id){
        focus=-1;
        try{
            if(id==1){WindowState=FormWindowState.Minimized;return;}
            if(id==2){if(busy){if(job!=null)job.Cancel();}else Close();return;}
            if(busy)return;
            if(id==3){options.UiEnglish=!options.UiEnglish;error="";Invalidate();return;}
            if(id==30){
                snapshot=new[]{options.Fps60,options.Eggman,options.Studio,options.Sdk,shortcut};
                custom=true;ActiveControl=null;error="";LayoutFields();Invalidate();return;
            }
            if(id==31||id==32){
                if(id==31&&snapshot!=null){
                    options.Fps60=snapshot[0];options.Eggman=snapshot[1];options.Studio=snapshot[2];
                    options.Sdk=snapshot[3];shortcut=snapshot[4];
                }
                custom=false;error="";LayoutFields();Invalidate();return;
            }
            if(custom&&id!=7&&(id<22||id>26))return;
            if(id==10){if(done){Launch();return;}BeginInstall();return;}
            if(done){if(id==33)ImportProgress();if(id==11)Process.Start("explorer.exe","\""+dest.Text+"\"");return;}
            if(id==4||id==12)using(var d=new OpenFileDialog()){
                d.Filter=T("Игра Xbox 360","Xbox 360 game")+"|*.iso;*.xiso;*.zip;default.xex";
                if(d.ShowDialog(this)==DialogResult.OK)source.Text=d.FileName;
            }
            if(id==5)Browse(true);
            if(id==6)Browse(false);
            if(id==7)shortcut=!shortcut;
            if(id==20)options.English=false;
            if(id==21)options.English=true;
            if(id==22)options.Eggman=!options.Eggman;
            if(id==23)options.Studio=!options.Studio;
            if(id==24)options.Sdk=!options.Sdk;
            if(id==25)options.Fps60=false;
            if(id==26)options.Fps60=true;

            LayoutFields();
        }catch(Exception e){error=e.Message;}
        Invalidate();
    }
    void Shortcut(string folder){
        Type type=Type.GetTypeFromProgID("WScript.Shell");
        dynamic shell=Activator.CreateInstance(type);
        var desktop=Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
        var path=Path.Combine(desktop,"Project Gamma Beta 4 Preview.lnk");
        for(int i=2;File.Exists(path)||Directory.Exists(path);i++)
            path=Path.Combine(desktop,"Project Gamma Beta 4 Preview ("+i+").lnk");
        dynamic link=shell.CreateShortcut(path);
        link.TargetPath=Path.Combine(folder,"Project GAMMA.exe");link.WorkingDirectory=Path.GetDirectoryName((string)link.TargetPath);link.Description="Project Gamma Beta 4 Preview";link.Save();
    }
    static uint Crc(byte[] b,int at,int end){
        uint v=0xffffffff;
        for(int i=at;i<end;i++){v^=b[i];for(int j=0;j<8;j++)v=(v>>1)^((v&1)!=0?0xedb88320u:0u);}
        return ~v;
    }
    static uint Word(byte[] b,int n){return ((uint)b[n]<<24)|((uint)b[n+1]<<16)|((uint)b[n+2]<<8)|b[n+3];}
    internal static void CopyProgress(string path,string file,bool en){
        string invalid=en?"Select a valid HULK.SAV file.":"Выбери исправный HULK.SAV.",edition;
        byte[] data;
        using(var input=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.Read)){
            if(input.Length<64||input.Length>16777216)throw new IOException(invalid);
            data=new BinaryReader(input).ReadBytes((int)input.Length);
            if(data.Length!=input.Length)throw new IOException(invalid);
        }
        uint n=Word(data,4);
        if(n<12||n>data.Length||((n+31u)&~31u)!=data.Length||Word(data,0)!=Crc(data,12,data.Length))
            throw new IOException(invalid);
        if(!Disc.AcceptsSave(path,Word(data,8),out edition))
            throw new IOException(en?"This save is from another edition of the game. The installed edition is "+edition+".":
                "Это сохранение из другой версии игры. Установлена версия "+edition+".");
        string root=Path.Combine(path,"Gamma"),saves=Path.Combine(root,"Saves");
        string occupied=en?"This profile already has data. Nothing was replaced.":"В профиле уже есть данные. Ничего не заменено.";
        if(!File.Exists(Path.Combine(root,@"Direct\GAMMA.exe"))||(File.GetAttributes(root)&FileAttributes.ReparsePoint)!=0)
            throw new IOException(occupied);
        if(Directory.Exists(saves)&&((File.GetAttributes(saves)&FileAttributes.ReparsePoint)!=0||Directory.EnumerateFileSystemEntries(saves).Any()))
            throw new IOException(occupied);
        byte[] head=new byte[54];
        System.Text.Encoding.ASCII.GetBytes("HULKPCM").CopyTo(head,0);head[7]=1;head[8]=20;
        System.Text.Encoding.Unicode.GetBytes("The Incredible Hulk\u2122").CopyTo(head,10);
        BitConverter.GetBytes(Crc(head,0,50)).CopyTo(head,50);
        string tmp=Path.Combine(root,".save-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(tmp);
        try{
            Directory.CreateDirectory(Path.Combine(tmp,"Headers"));
            Directory.CreateDirectory(Path.Combine(tmp,"HULK.SAV"));
            File.WriteAllBytes(Path.Combine(tmp,@"Headers\HULK.SAV.header"),head);
            File.WriteAllBytes(Path.Combine(tmp,@"HULK.SAV\HULK.SAV"),data);
            if(Directory.Exists(saves))Directory.Delete(saves,false);
            Directory.Move(tmp,saves);
        }finally{
            if(Directory.Exists(tmp)&&(File.GetAttributes(tmp)&FileAttributes.ReparsePoint)==0)Directory.Delete(tmp,true);
        }
    }
    void ImportProgress(){
        using(var d=new OpenFileDialog()){
            d.Title=T("Выбери файл HULK.SAV из старой папки Gamma\\Saves","Select HULK.SAV from your previous Gamma\\Saves folder");
            d.Filter="HULK.SAV|HULK.SAV";
            if(d.ShowDialog(this)!=DialogResult.OK)return;
            try{
                CopyProgress(dest.Text,d.FileName,options.UiEnglish);
                MessageBox.Show(this,T("Прогресс скопирован. Старое сохранение осталось на месте.","Progress copied. Your original save is intact."),"Project GAMMA");
            }catch(Exception ex){MessageBox.Show(this,ex.Message,"Project GAMMA",MessageBoxButtons.OK,MessageBoxIcon.Warning);}
        }
    }
    void Launch(){
        string app=Path.Combine(dest.Text,"Project GAMMA.exe");
        var p=Process.Start(new ProcessStartInfo(app){UseShellExecute=false,WorkingDirectory=Path.GetDirectoryName(app)});
        if(p!=null){p.Dispose();Close();}
    }
    public async void BeginInstall(){
        if(busy||done)return;
        string original=source.Text.Trim().Trim('"'),path=dest.Text.Trim().Trim('"');
        if((original==""||(!File.Exists(original)&&!Directory.Exists(original)))){error=T("Выбери ISO, ZIP или папку с игрой.","Select an ISO, a ZIP or a game folder.");Invalidate();return;}
        if(!Path.IsPathRooted(path)){error=T("Укажи полный путь установки.","Enter a full installation path.");Invalidate();return;}
        try{
            path=Path.GetFullPath(path).TrimEnd('\\');
            if(path.Length<3||Path.GetDirectoryName(path)==null)throw new IOException();
            dest.Text=path;
        }catch(Exception){
            error=T("Выбери папку установки кнопкой «Изменить».","Use Change to choose an installation folder.");
            Invalidate();return;
        }
        percent=0;error="";phase=T("Подготовка","Preparing");detail="";busy=true;LayoutFields();Invalidate();
        job=new CancellationTokenSource();
        var token=job.Token;
        try{
            await Task.Run(()=>{
                int last=-1;
                Action<int,string,string> cb=(n,title,file)=>{
                    if(n==last)return;last=n;
                    BeginInvoke(new Action(()=>{percent=n;phase=title;detail=file;Invalidate();}));
                };
                Disc.Install(original,path,options,token,cb);
            });
            done=true;
            if(shortcut)try{Shortcut(path);}catch{error=T(@"Запусти Gamma\Direct\GAMMA.exe из папки установки.",@"Open Gamma\Direct\GAMMA.exe in the installation folder.");}
        }catch(OperationCanceledException){error=T("Установка отменена.","Setup cancelled.");}
        catch(Exception ex){error=ex.Message;}
        finally{busy=false;LayoutFields();job.Dispose();job=null;Invalidate();}
    }
    void TextAt(string s,int x,int y,int n,Color c,bool black=false){Art.Draw(g,s,x,y,n,c,black);}
    void Box(int x,int y,int w,int h,Color c){using(var br=new SolidBrush(c))g.FillRectangle(br,x,y,w,h);}
    void Line(int x,int y,int X,int Y,Color c,int n=1){using(var pen=new Pen(c,n))g.DrawLine(pen,x,y,X,Y);}
    void Info(string s,int x,int y,int w,int h,int n,Color c){
        using(var br=new SolidBrush(c))using(var sf=new StringFormat(StringFormat.GenericTypographic)){
            sf.Trimming=StringTrimming.EllipsisCharacter;g.DrawString(s,Art.Font(n,false),br,new RectangleF(x,y,w,h),sf);
        }
    }
    bool Hot(int id,int x,int y,int w,int h){hot[id]=new Rectangle(x,y,w,h);return hover==id||focus==id;}
    void Button(int id,int x,int y,int w,int h,string t,bool main=false){
        bool over=Hot(id,x,y,w,h);
        var pts=new[]{new Point(x+10,y),new Point(x+w,y),new Point(x+w,y+h-10),new Point(x+w-10,y+h),new Point(x,y+h),new Point(x,y+10)};
        using(var f=new LinearGradientBrush(new Rectangle(x,y-1,w,h+2),
          main?(over?Color.FromArgb(240,255,170):green):Color.FromArgb(34,49,49),main?Color.FromArgb(151,204,21):panel,90f))g.FillPolygon(f,pts);
        using(var pen=new Pen(over?white:main?green:Color.FromArgb(60,82,80),over?2:1))g.DrawPolygon(pen,pts);
        using(var br=new SolidBrush(main?ink:over?green:white))using(var fmt=new StringFormat{Alignment=StringAlignment.Center,LineAlignment=StringAlignment.Center})
            g.DrawString(t,Art.Font(main?21:15,main),br,new RectangleF(x,y,w-(main?20:0),h),fmt);
        if(main){Line(x+w-36,y+h/2,x+w-20,y+h/2,ink,2);Line(x+w-28,y+h/2-8,x+w-20,y+h/2,ink,2);Line(x+w-28,y+h/2+8,x+w-20,y+h/2,ink,2);}
    }

    void Poster(){
        if(bg==null){
            bg=new Bitmap(W,H);
            using(var ctx=Graphics.FromImage(bg)){
                Art.Quality(ctx);Art.Field(ctx,W,H,170,284,430);
                using(var b=new SolidBrush(ink))ctx.FillPolygon(b,new[]{new Point(377,0),new Point(W,0),new Point(W,H),new Point(316,H)});
                using(var p=new Pen(Color.FromArgb(130,Art.Lime),2))ctx.DrawLine(p,376,0,315,H);
                using(var b=new SolidBrush(green))ctx.FillRectangle(b,28,33,45,4);
                Art.Draw(ctx,"THE INCREDIBLE HULK",87,23,17,white,true);
                using(var b=new SolidBrush(green))ctx.FillRectangle(b,29,565,76,24);
                Art.Draw(ctx,"BETA  4",42,568,14,ink,true);
                ctx.DrawImage(Art.mark,-24,67,379,379);
                Art.Draw(ctx,"PROJECT",26,453,32,white,true);
                Art.Draw(ctx,"GAMMA",22,478,76,green,true);
                Art.Draw(ctx,"GENRYTHEFOX    /    WINDOWS x64",29,596,14,white,true);
            }
        }
        g.DrawImageUnscaled(bg,0,0);
    }
    void Tick(int x,int y,bool on,bool over){
        Box(x,y,20,20,on?green:over?white:Color.FromArgb(92,118,121));
        if(!on)Box(x+2,y+2,16,16,panel);
        else{Line(x+4,y+9,x+8,y+14,ink,2);Line(x+8,y+14,x+16,y+5,ink,2);}
    }
    void Choice(int id,int x,int y,int w,string caption,bool selected){
        var over=Hot(id,x,y,w,34);
        Box(x,y,w,34,selected?green:over?rule:panel);
        if(over)Line(x,y+33,x+w,y+33,white);
        using(var b=new SolidBrush(selected?ink:white))using(var fmt=new StringFormat{Alignment=StringAlignment.Center,LineAlignment=StringAlignment.Center})
            g.DrawString(caption,Art.Font(15,false),b,new RectangleF(x,y,w,34),fmt);
    }
    void Row(int id,int y,string caption,string sub,bool on,string tag){
        bool over=Hot(id,401,y,723,57);
        Box(401,y,723,57,over?Color.FromArgb(34,53,56):on?Color.FromArgb(20,35,37):Color.FromArgb(16,28,30));
        if(on)Box(401,y,3,57,teal);
        Tick(417,y+18,on,over);
        TextAt(caption,451,y+6,17,over?green:white,true);
        TextAt(sub,451,y+30,14,dim);
        if(tag.Length!=0){
            using(var b=new SolidBrush(id==22?amber:teal))using(var fmt=new StringFormat{Alignment=StringAlignment.Far,LineAlignment=StringAlignment.Center})
                g.DrawString(tag,Art.Font(13,false),b,new RectangleF(905,y+3,203,22),fmt);
        }
    }

    void Label(string t,int x,int y,int w,int h,int size,Color color,bool bold=false,bool center=false){
        using(var b=new SolidBrush(color))using(var format=new StringFormat(StringFormat.GenericTypographic)){
            format.Trimming=StringTrimming.EllipsisCharacter;
            format.FormatFlags=StringFormatFlags.NoWrap;
            format.LineAlignment=StringAlignment.Center;
            format.Alignment=center?StringAlignment.Center:StringAlignment.Near;
            g.DrawString(t,Art.Font(size,bold),b,new RectangleF(x,y,w,h),format);
        }
    }
    void FolderGlyph(int x,int y,bool ready,bool over){
        var color=over?white:ready?teal:green;
        using(var fill=new SolidBrush(Color.FromArgb(22,color)))
        using(var stroke=new Pen(color,3){LineJoin=LineJoin.Round,StartCap=LineCap.Round,EndCap=LineCap.Round}){
            var points=new[]{new Point(x,y+5),new Point(x+27,y+5),new Point(x+35,y+14),new Point(x+70,y+14),new Point(x+70,y+63),new Point(x,y+63)};
            g.FillPolygon(fill,points);g.DrawPolygon(stroke,points);
            g.DrawLine(stroke,x+1,y+24,x+69,y+24);
            if(ready)g.DrawLines(stroke,new[]{new Point(x+22,y+43),new Point(x+31,y+52),new Point(x+49,y+34)});
            else{
                g.DrawLine(stroke,x+35,y+32,x+35,y+53);
                g.DrawLines(stroke,new[]{new Point(x+25,y+43),new Point(x+35,y+53),new Point(x+45,y+43)});
            }
        }
    }
    void SourceCard(){
        bool ready=!String.IsNullOrWhiteSpace(source.Text);
        bool over=dragging||hover==12||focus==12;
        var edge=over?green:ready?teal:Color.FromArgb(108,150,95);
        var pts=new[]{new Point(417,104),new Point(1123,104),new Point(1123,258),new Point(1107,274),new Point(401,274),new Point(401,120)};
        using(var b=new LinearGradientBrush(new Rectangle(401,104,723,170),
            over?Color.FromArgb(45,76,49):Color.FromArgb(28,51,43),Color.FromArgb(15,28,30),12f))
            g.FillPolygon(b,pts);
        using(var p=new Pen(edge,over?2:1){DashStyle=over||ready?DashStyle.Solid:DashStyle.Dash})
            g.DrawPolygon(p,pts);
        Line(415,104,466,104,edge,2);Line(1058,274,1107,274,edge,2);
        FolderGlyph(444,151,ready,over);
        if(ready){
            var path=source.Text.Trim().TrimEnd('\\');
            string title;
            try{title=Path.GetFileName(path);}catch{title=path;}
            Label(title,555,122,538,32,22,white,true);
            Label(path,556,157,532,24,15,teal);
        }else{
            Label(dragging?T("Отпусти, чтобы выбрать игру","Release to select the game"):
                T("Перетащи сюда игру или папку Beta 3","Drop the game or your Beta 3 folder here"),555,120,556,37,23,white,true);
            Label(T("Папка, ISO, XISO или ZIP   ·   Xbox 360 "+Disc.Supported,
                    "Folder, ISO, XISO or ZIP   ·   Xbox 360 "+Disc.Supported),556,158,550,24,16,dim);
        }
        Button(4,555,199,175,46,T("Выбрать файл","Choose file"));
        Button(5,742,199,178,46,T("Выбрать папку","Choose folder"));
        Hot(12,401,104,723,170);
    }
    string Summary(){
        var values=new List<string>();
        values.Add(options.Fps60?T("60 кадров/с","60 FPS"):T("30 кадров/с","30 FPS"));
        values.Add(options.Eggman?"Eggman":T("Халк","Hulk"));
        if(options.Studio&&options.Sdk)values.Add(T("Инструменты для модов","Mod tools"));
        else if(options.Studio)values.Add(T("Менеджер модов","Mod manager"));
        else if(options.Sdk)values.Add(T("Редактор уровней","Level editor"));
        if(shortcut)values.Add(T("Ярлык","Shortcut"));
        return String.Join("  ·  ",values);
    }
    void Initial(){
        SourceCard();
        Label(T("Куда установить","Installation folder"),401,290,407,34,19,white,true);
        Box(401,329,568,46,panel);
        Line(401,375,969,375,dest.Focused?green:rule);
        if(preview)Label(dest.Text,417,329,543,46,16,white);
        Button(6,982,329,142,46,T("Изменить","Change"));
        Label(T("Язык игры","Game language"),401,393,175,36,18,white,true);
        Choice(20,584,395,102,"Русский",!options.English);
        Choice(21,688,395,101,"English",options.English);
        Label(T("Можно сменить в игре","You can change this in game"),817,394,307,36,15,dim);
        Line(401,448,1124,448,rule);
        Label(T("Что установится","Your selection"),401,460,440,29,18,white,true);
        Label(Summary(),401,489,563,27,15,dim);
        Button(30,957,467,167,43,T("Настроить","Customize"));
        if(error=="")Label(T("Установщик проверит файлы и оставит исходную игру на месте.",
                         "Setup will verify the files and keep your original game intact."),401,528,723,29,15,teal);
    }
    void OptionsPage(){
        Label(T("Режим игры","Graphics profile"),401,99,423,34,21,white,true);
        Label(T("Позже режим можно изменить в игре.","You can change this later in the game."),748,100,377,33,15,dim);
        Choice(25,401,147,355,T("30 кадров/с   ·   детализация 1440p","30 FPS   ·   detail at 1440p"),!options.Fps60);
        Choice(26,764,147,360,T("60 кадров/с   ·   1080p","60 FPS   ·   1080p"),options.Fps60);
        Label(options.Fps60?T("Сцена в 1920 × 1080. Частота кадров зависит от нагрузки.",
            "Renders the scene at 1920 × 1080. Frame rate may vary."):
            T("Сцена в 2560 × 1440. Подойдёт для видеокарт с запасом мощности.",
              "Renders the scene at 2560 × 1440. Requires more GPU power."),401,190,723,32,15,teal);
        Line(401,234,1124,234,rule);
        Label(T("Дополнения","Optional extras"),401,246,264,31,21,white,true);
        Label(T("Основная игра установится в любом случае.","The base game is always included."),670,246,454,31,15,dim);
        Row(22,289,T("Скин Eggman","Eggman skin"),T("Заменить облик Халка. Скин включится при первом запуске.","Replace Hulk’s appearance. The skin is enabled at first launch."),options.Eggman,T("Автор   /   DeathCold","By   /   DeathCold"));
        Row(23,353,"Gamma Studio",T("Включай моды и меняй их порядок. Для ZIP нужны SDK и Python 3.10+.","Manage mods and load order. ZIP tools require the SDK and Python 3.10+."),options.Studio,T("Менеджер модов","Mod manager"));
        Row(24,417,"SDK  +  Gamma World",T("Редактор уровней и инструменты для модов. Для скриптов нужен Python 3.10+.","Level editor and mod tools. Scripts require Python 3.10+."),options.Sdk,T("Для авторов","Creator tools"));
        bool check=Hot(7,401,486,510,45);
        Tick(402,498,shortcut,check);TextAt(T("Создать ярлык игры на рабочем столе","Create a desktop shortcut for the game"),437,497,16,check?green:white);
        Label(T("Нажми «Готово», чтобы вернуться к установке.","Select Done to return to setup."),401,528,720,28,15,dim);
    }
    void ShowState(){
        hot.Clear();Poster();
        Label(custom?T("Настройка игры","Customize your game"):T("Установка игры","Game setup"),401,18,417,57,35,white,true);
        if(!busy){
            Label(T("Установщик","Setup"),840,21,114,42,15,dim);
            Button(3,947,24,81,35,options.UiEnglish?"EN / RU":"RU / EN");
        }
        var c=Hot(1,1051,10,46,58)?green:dim;Line(1066,44,1082,44,c,2);
        c=Hot(2,1099,10,53,58)?green:dim;Line(1119,32,1132,45,c,2);Line(1132,32,1119,45,c,2);
        Line(401,84,1124,84,rule);
        if(!busy&&!done){
            if(custom)OptionsPage();else Initial();
        }else if(busy){
            TextAt(T("Установка Project Gamma","Installing Project Gamma"),401,137,32,white,true);
            TextAt(percent+"%",398,203,75,green,true);
            Box(402,317,720,12,panel);Box(402,317,720*percent/100,12,green);
            if(percent>6)Box(402+(int)(ticker.ElapsedMilliseconds/9%Math.Max(1,720*percent/100-19)),317,18,12,white);
            TextAt(phase,401,360,21,white,true);
            Info(detail,401,402,716,90,16,dim);
        }else{
            TextAt(T("Всё готово","Ready to play"),401,127,42,white,true);
            TextAt(T("PROJECT GAMMA УСТАНОВЛЕНА","PROJECT GAMMA INSTALLED"),403,210,17,green,true);
            Info(dest.Text,403,249,718,60,17,dim);
            TextAt(T("Язык игры   /   ","Game language   /   ")+(options.English?"English":"Русский")+
                   (options.Fps60?"     ·     60 FPS   /   1080p":"     ·     30 FPS   /   1440p"),403,321,18,white);
            TextAt(T("Язык и профиль можно изменить в игре.","Change the language and profile in game settings."),403,390,16,dim);
            var extras=new List<string>();
            if(options.Eggman)extras.Add("Eggman");if(options.Studio)extras.Add("Gamma Studio");if(options.Sdk)extras.Add("SDK + Gamma World");
            if(extras.Count>0)Info(String.Join("    /    ",extras),403,356,716,50,16,teal);
            Button(33,656,438,320,44,T("Перенести сохранение","Import save"));
            Button(11,403,438,237,44,T("Открыть папку","Open folder"));
        }
        if(error!="")Info(error,401,532,723,36,14,Color.FromArgb(255,169,114));
        Line(401,570,1124,570,rule);
        if(!busy)Button(custom?32:10,838,581,286,45,custom?T("Готово","Done"):done?T("Играть","Play"):T("Установить","Install"),true);
        Button(custom?31:2,401,581,143,45,done?T("Закрыть","Close"):T("Отмена","Cancel"));
    }
    protected override void OnPaint(PaintEventArgs e){
        g=e.Graphics;Art.Quality(g);g.ScaleTransform(scale,scale);ShowState();g=null;
    }
    public void Preview(string file){
        using(var bmp=new Bitmap(W,H))using(var ctx=Graphics.FromImage(bmp)){
            g=ctx;Art.Quality(g);ShowState();g=null;
            using(var stream=new FileStream(file,FileMode.CreateNew,FileAccess.Write))bmp.Save(stream,ImageFormat.Png);
        }
    }
    protected override void Dispose(bool disposing){
        if(disposing){timer.Dispose();if(bg!=null)bg.Dispose();}
        base.Dispose(disposing);
    }
    [STAThread] static int Main(string[] args){
        SetProcessDPIAware();
        try{
            var options=new Options();
            if(args.Length==3&&args[0]=="--import-save"){CopyProgress(args[1],args[2],true);return 0;}
            if(args.Length>=3&&args[0]=="--install"){
                if(!options.Parse(args,3))return 2;
                Disc.Install(args[1],args[2],options,CancellationToken.None,(n,t,f)=>{});return 0;
            }
            bool preview=args.Length>=2&&(args[0]=="--ready-preview"||args[0]=="--preview"||args[0]=="--options-preview");
            if(!preview){
                bool english=System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName!="ru";
                options.UiEnglish=english;
                options.English=english;
            }
            if(!options.Parse(args,preview?2:0))return 2;
            if(preview&&(File.Exists(args[1])||Directory.Exists(args[1])))return 2;
            Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);Art.Load();
            using(var f=new GammaSetup(preview,options)){
                if(preview){if(args[0]=="--ready-preview")f.done=true;if(args[0]=="--options-preview")f.Act(30);f.Preview(args[1]);}
                else Application.Run(f);
            }return 0;
        }catch(Exception ex){
            if(args.Length!=0)Console.Error.WriteLine(ex.Message);else MessageBox.Show(ex.Message,"Project Gamma",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}
