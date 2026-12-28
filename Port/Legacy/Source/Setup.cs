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
[assembly:System.Reflection.AssemblyProduct("Project Gamma Beta 1")]
[assembly:System.Reflection.AssemblyCompany("GenryTheFox")]
[assembly:System.Reflection.AssemblyVersion("0.1.2.0")]

sealed class GammaSetup:Form {
    const int W=1080,H=648;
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
    bool english,busy,done,update,dragging;
    string phase="",detail="",error="";
    bool shortcut=true;
    string T(string ru,string en){return english?en:ru;}
    public GammaSetup(bool preview,string destination=null){
        Text="Project Gamma   /   Beta 1   /   Setup";
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        FormBorderStyle=FormBorderStyle.None;AutoScaleMode=AutoScaleMode.None;StartPosition=FormStartPosition.CenterScreen;
        BackColor=ink;DoubleBuffered=true;AllowDrop=true;KeyPreview=true;
        var bounds=Screen.PrimaryScreen.WorkingArea;
        scale=Math.Min(1,Math.Min((bounds.Width-32f)/W,(bounds.Height-32f)/H));
        ClientSize=new Size((int)(scale*W),(int)(scale*H));
        english=System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName!="ru";
        if(preview)english=false;
        update=destination!=null;
        dest.Text=destination??DefaultFolder();
        if(preview)dest.Text=@"D:\Games\Project Gamma";
        foreach(var box in new[]{source,dest}){
            box.BorderStyle=BorderStyle.None;box.BackColor=panel;box.ForeColor=white;
            box.Font=new Font("Segoe UI",15.6f*scale,FontStyle.Regular,GraphicsUnit.Pixel);
            box.TextChanged+=(s,e)=>{error="";Invalidate();};
            box.GotFocus+=(s,e)=>Invalidate();box.LostFocus+=(s,e)=>Invalidate();
            Controls.Add(box);
        }
        LayoutFields();
        DragEnter+=(s,e)=>{if(!busy&&!done&&e.Data.GetDataPresent(DataFormats.FileDrop)){
            e.Effect=DragDropEffects.Copy;dragging=true;Invalidate();}};
        DragLeave+=(s,e)=>{dragging=false;Invalidate();};
        DragDrop+=(s,e)=>{dragging=false;var files=(string[])e.Data.GetData(DataFormats.FileDrop);
            if(files!=null && files.Length==1){if(update)dest.Text=files[0];else source.Text=files[0];}Invalidate();};
        MouseMove+=(s,e)=>{int id=Find(e.Location);if(id!=hover){hover=id;Cursor=hover>=0?Cursors.Hand:Cursors.Default;Invalidate();}};
        MouseDown+=(s,e)=>{if(e.Button!=MouseButtons.Left)return;press=Find(e.Location);
            if(press==-1 && (e.Y<64*scale||e.X<416*scale)){ReleaseCapture();SendMessage(Handle,161,new IntPtr(2),IntPtr.Zero);}};
        MouseUp+=(s,e)=>{int id=Find(e.Location);if(id>=0&&id==press)Act(id);press=-1;};
        MouseLeave+=(s,e)=>{hover=-1;Invalidate();};
        KeyDown+=(s,e)=>{
            if(e.KeyCode==Keys.Enter){Act(focus>=0?focus:10);e.SuppressKeyPress=true;}
            if(e.KeyCode==Keys.Escape){Act(2);e.SuppressKeyPress=true;}
            if(e.Control&&e.KeyCode==Keys.O){Act(4);e.SuppressKeyPress=true;}
            if(e.Alt&&e.KeyCode==Keys.U&&!busy&&!done){Act(8);e.SuppressKeyPress=true;}
        };
        FormClosing+=(s,e)=>{if(busy){e.Cancel=true;if(job!=null)job.Cancel();}};
        timer.Interval=90;timer.Tick+=(s,e)=>{if(busy)Invalidate();};if(!preview)timer.Start();
    }
    static string DefaultFolder(){
        string local=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Games","Project Gamma");
        try{
            if(Disc.Installed(local))return local;
            var fixedDrives=DriveInfo.GetDrives().Where(d=>d.IsReady&&d.DriveType==DriveType.Fixed).OrderByDescending(d=>d.AvailableFreeSpace).ToArray();
            foreach(var d in fixedDrives){
                string path=Path.Combine(d.RootDirectory.FullName,"Games","Project Gamma");
                if(Disc.Installed(path))return path;
            }
            if(new DriveInfo(Path.GetPathRoot(local)).AvailableFreeSpace<VersionInfo.DiskGB*1024L*1024*1024&&fixedDrives.Length>0)
                return Path.Combine(fixedDrives[0].RootDirectory.FullName,"Games","Project Gamma");
        }catch(IOException){}catch(UnauthorizedAccessException){}
        return local;
    }
    void LayoutFields(){
        source.Visible=!busy&&!done&&!update;
        dest.Visible=!busy&&!done;
        source.Bounds=Rect(490,272,498,23);dest.Bounds=Rect(490,update?306:400,395,23);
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
            d.ShowNewFolderButton=!game;d.Description=game?T("Папка игры Xbox 360","Xbox 360 game folder"):T("Папка Project Gamma","Project Gamma folder");
            if(!game&&Directory.Exists(dest.Text))d.SelectedPath=dest.Text;
            if(d.ShowDialog(this)!=DialogResult.OK)return;
            if(game)source.Text=d.SelectedPath;
            else{
                var chosen=d.SelectedPath;
                if(!update&&Directory.EnumerateFileSystemEntries(chosen).Any()&&!Disc.Installed(chosen))chosen=Path.Combine(chosen,"Project Gamma");
                if(Disc.Installed(chosen)){update=true;shortcut=false;}
                dest.Text=chosen;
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
            if(id==3){english=!english;error="";}
            if(id==10){if(done){Launch();return;}BeginInstall();return;}
            if(done){if(id==11)Process.Start("explorer.exe","\""+dest.Text+"\"");return;}
            if(id==4&&!update)using(var d=new OpenFileDialog()){
                d.Filter=T("Игра Xbox 360","Xbox 360 game")+"|*.iso;*.xiso;*.zip;default.xex";
                if(d.ShowDialog(this)==DialogResult.OK)source.Text=d.FileName;
            }
            if(id==5)Browse(true);
            if(id==6)Browse(false);
            if(id==7)shortcut=!shortcut;
            if(id==8||id==9){update=id==8;shortcut=!update;error="";}
            if(id==12){source.Visible=true;source.Focus();}
            LayoutFields();
        }catch(Exception e){error=e.Message;}
        Invalidate();
    }
    void Shortcut(string folder){
        Type type=Type.GetTypeFromProgID("WScript.Shell");
        dynamic shell=Activator.CreateInstance(type);
        var path=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"Project Gamma Beta 1.lnk");
        if(File.Exists(path))return;
        dynamic link=shell.CreateShortcut(path);
        link.TargetPath=Path.Combine(folder,"Project GAMMA.exe");link.WorkingDirectory=folder;link.Description="Project Gamma Beta 1";link.Save();
    }
    void Launch(){
        string app=Path.Combine(dest.Text,"Project GAMMA.exe");
        var p=Process.Start(new ProcessStartInfo(app){UseShellExecute=false,WorkingDirectory=dest.Text});
        if(p!=null){p.Dispose();Close();}
    }
    public async void BeginInstall(){
        if(busy||done)return;
        string original=source.Text.Trim().Trim('"'),path=dest.Text.Trim().Trim('"');
        if(!update&&(original==""||(!File.Exists(original)&&!Directory.Exists(original)))){error=T("Выбери ISO, ZIP или папку с игрой.","Select an ISO, a ZIP or a game folder.");Invalidate();return;}
        if(!Path.IsPathRooted(path)){error=T("Укажи полный путь установки.","Enter a full installation path.");Invalidate();return;}
        path=Path.GetFullPath(path).TrimEnd('\\');dest.Text=path;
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
                if(update)Disc.Update(path,english,token,cb);else Disc.Install(original,path,english,token,cb);
            });
            done=true;
            if(shortcut)try{Shortcut(path);}catch{error=T("Не удалось создать ярлык. Запусти Project GAMMA.exe из папки игры.","Shortcut unavailable. Open Project GAMMA.exe in the game folder.");}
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
                Art.Quality(ctx);Art.Field(ctx,W,H,203,286,469);
                using(var b=new SolidBrush(ink))ctx.FillPolygon(b,new[]{new Point(451,0),new Point(W,0),new Point(W,H),new Point(383,H)});
                using(var p=new Pen(Color.FromArgb(130,Art.Lime),2))ctx.DrawLine(p,450,0,382,H);
                using(var b=new SolidBrush(green))ctx.FillRectangle(b,34,32,55,4);
                Art.Draw(ctx,"THE INCREDIBLE HULK",105,22,17,white,true);
                ctx.DrawImage(Art.mark,-11,53,435,435);
                Art.Draw(ctx,"PROJECT",33,470,34,white,true);
                Art.Draw(ctx,"GAMMA",29,492,82,green,true);
                Art.Draw(ctx,"GENRYTHEFOX    /    WINDOWS x64",36,605,14,white,true);
            }
        }
        g.DrawImageUnscaled(bg,0,0);
    }
    void ShowState(){
        hot.Clear();Poster();
        TextAt("PROJECT GAMMA",470,31,15,dim,true);Box(618,29,79,24,green);TextAt("BETA  1",633,32,14,ink,true);
        if(!busy)Button(3,891,22,66,34,english?"EN":"RU");
        var c=Hot(1,968,11,45,56)?green:dim;Line(981,44,996,44,c,2);
        c=Hot(2,1019,11,50,56)?green:dim;Line(1035,31,1049,45,c,2);Line(1035,45,1049,31,c,2);
        Line(470,71,1034,71,Color.FromArgb(55,70,70));
        if(!busy&&!done){
            string a=T("Установка","Install"),b=T("Обновление","Update");
            TextAt(a,470,93,26,!update||Hot(9,468,91,157,48)?white:dim,true);
            TextAt(b,643,93,26,update||Hot(8,642,91,192,48)?white:dim,true);
            Box(update?643:470,135,update?150:115,3,green);
            if(!update){
                Info(T("Выбери свою копию игры для Xbox 360.","Choose your copy of the Xbox 360 game."),470,159,563,47,18,white);
                TextAt(T("Версия "+VersionInfo.Edition+"   /   Проверка файлов по SHA-256",VersionInfo.Edition+" edition   /   SHA-256 file verification"),470,194,15,dim);
                TextAt(T("ИСТОЧНИК","SOURCE"),470,235,14,green,true);
                Box(470,260,562,48,panel);
                Line(470,307,1032,307,source.Focused?green:dim);
                if(source.Text.Length==0&&!source.Focused){
                    source.Visible=false;Hot(12,470,260,562,48);TextAt(T("Перетащи сюда ISO, ZIP или папку","Drop an ISO, ZIP or folder here"),489,273,16,dim);
                }
                TextAt(T("Поддерживаются ISO, ZIP и папки с вложенными файлами.","Supports ISO, ZIP and nested game folders."),470,318,14,dim);
                Button(4,749,222,140,31,T("Выбрать файл","Choose file"));Button(5,899,222,133,31,T("Папка игры","Game folder"));
            }else{
                Info(T("Выбери папку с установленной Project Gamma. Игровые данные, настройки и сохранения останутся на месте.","Select the installed Project Gamma folder. Your game data, preferences and saves will stay in place."),470,165,543,96,19,white);
                TextAt(T("Установщик сохранит копию предыдущей версии.","A backup of the current build will be kept."),470,373,16,dim);
            }
            int y=update?294:388;
            TextAt(update?T("ПАПКА PROJECT GAMMA","PROJECT GAMMA FOLDER"):T("ПАПКА УСТАНОВКИ","INSTALL FOLDER"),470,y-28,14,green,true);
            Box(470,y,422,48,panel);Line(470,y+47,892,y+47,dest.Focused?green:dim);
            Button(6,904,y,128,47,T("Изменить","Change"));
            bool check=Hot(7,470,450,532,38);
            Box(470,460,20,20,shortcut?green:panel);
            if(shortcut){Line(473,470,479,475,ink,2);Line(479,475,487,464,ink,2);}
            else using(var p=new Pen(dim))g.DrawRectangle(p,470,460,20,20);
            TextAt(T("Создать ярлык на рабочем столе","Create a desktop shortcut"),503,458,16,check?green:white);
            if(dragging){using(var p=new Pen(green,3){DashStyle=DashStyle.Dash})g.DrawRectangle(p,460,150,584,295);}
        }else if(busy){
            TextAt(update?T("Обновляем игру","Updating"):T("Устанавливаем игру","Installing"),470,123,36,white,true);
            TextAt(percent+"%",467,202,78,green,true);
            Box(472,320,558,12,panel);Box(472,320,558*percent/100,12,green);
            if(percent>6)Box(472+(int)(ticker.ElapsedMilliseconds/9%Math.Max(1,558*percent/100-19)),320,18,12,white);
            TextAt(phase,471,360,21,white,true);
            Info(detail,472,405,551,78,16,dim);
        }else{
            TextAt(update?T("Обновление готово","Update complete"):T("Всё готово","Ready to play"),470,133,43,white,true);
            TextAt(T("PROJECT GAMMA УСТАНОВЛЕНА","PROJECT GAMMA INSTALLED"),472,221,17,green,true);
            Info(dest.Text,472,256,545,65,17,dim);
            Info(T("Начни с Quad HD для экрана 1080p. Раскладка клавиш и консоль доступны в лаунчере.","Start with Quad HD on a 1080p display. Controls and Console are available in the launcher."),470,333,545,104,19,white);
            Button(11,470,445,231,44,T("Открыть папку","Open folder"));
        }
        if(error!="")Info(error,470,493,563,65,15,Color.FromArgb(255,169,114));
        else if(!busy&&!done)Info(update?T("Закрой игру и лаунчер перед обновлением.","Close the game and launcher before updating."):T("Нужно "+VersionInfo.DiskGB+" ГБ. Для ZIP с образом диска — до 15 ГБ.","Allow "+VersionInfo.DiskGB+" GB of space, or up to 15 GB for an ISO inside a ZIP."),470,509,565,48,15,dim);
        Line(470,555,1034,555,Color.FromArgb(55,70,70));
        if(!busy)Button(10,741,573,291,54,done?T("Открыть лаунчер","Open launcher"):update?T("Обновить","Update"):T("Установить","Install"),true);
        Button(2,470,573,142,54,done?T("Закрыть","Close"):T("Отмена","Cancel"));
    }
    protected override void OnPaint(PaintEventArgs e){
        g=e.Graphics;Art.Quality(g);g.ScaleTransform(scale,scale);ShowState();g=null;
    }
    public void Preview(string file){
        using(var bmp=new Bitmap(W,H))using(var ctx=Graphics.FromImage(bmp)){
            g=ctx;Art.Quality(g);ShowState();
            TextAt(dest.Text,490,401,16,white);g=null;bmp.Save(file,ImageFormat.Png);
        }
    }
    protected override void Dispose(bool disposing){
        if(disposing){timer.Dispose();if(bg!=null)bg.Dispose();}
        base.Dispose(disposing);
    }
    [STAThread] static int Main(string[] args){
        SetProcessDPIAware();
        try{
            if(args.Length==3&&args[0]=="--install"){
                Disc.Install(args[1],args[2],true,CancellationToken.None,(n,t,f)=>{});return 0;
            }
            if(args.Length==2&&args[0]=="--update"){
                Disc.Update(args[1],true,CancellationToken.None,(n,t,f)=>{});return 0;
            }
            Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);Art.Load();
            bool preview=args.Length==2&&args[0]=="--preview", upgrade=args.Length==3&&args[0]=="--upgrade";
            if(upgrade){
                try{using(var p=Process.GetProcessById(int.Parse(args[2])))if(String.Equals(p.MainModule.FileName,Path.Combine(args[1],"Project GAMMA.exe"),StringComparison.OrdinalIgnoreCase))p.WaitForExit(15000);}catch(ArgumentException){}
            }
            using(var f=new GammaSetup(preview,upgrade?args[1]:null)){
                if(preview)f.Preview(args[1]);
                else{
                    if(upgrade){f.shortcut=false;f.Shown+=(s,e)=>f.BeginInstall();}
                    if(args.Length==1&&args[0]=="--install-update"){f.update=true;f.shortcut=false;f.LayoutFields();}
                    Application.Run(f);
                }
            }return 0;
        }catch(Exception ex){
            if(args.Length==0)MessageBox.Show(ex.Message,"Project Gamma",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}
