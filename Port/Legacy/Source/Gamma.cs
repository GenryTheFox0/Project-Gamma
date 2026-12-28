using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Text;
using System.Drawing.Imaging;
using System.Drawing.Drawing2D;
using System.Collections.Generic;
using System.Windows.Forms;
using System.Runtime.InteropServices;
[assembly:System.Reflection.AssemblyTitle("Project Gamma")]
[assembly:System.Reflection.AssemblyProduct("Project Gamma")]
[assembly:System.Reflection.AssemblyCompany("GenryTheFox")]
[assembly:System.Reflection.AssemblyCopyright("GenryTheFox")]
[assembly:System.Reflection.AssemblyVersion("0.1.2.0")]

sealed partial class Gamma : Form {
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode)] static extern uint GetPrivateProfileInt(string section,string name,int def,string file);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode)] static extern bool WritePrivateProfileString(string section,string name,string val,string file);
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr w);
    [DllImport("user32.dll")] static extern bool ShowWindowAsync(IntPtr w,int n);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr w);
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr w,int m,IntPtr wp,IntPtr lp);
    const int W=1280,H=720;
    static readonly string root=AppDomain.CurrentDomain.BaseDirectory;
    static string P(string s){return Path.Combine(root,s);}
    static string A(string s){return P(@"Gamma\Assets\"+s);}
    static readonly string ini=P(@"Gamma\settings.ini");
    static readonly string titleExe=P(@"Gamma\Direct\incredible_hulk.exe");
    static readonly string data=P(@"TRG\Base\IncredibleHulk\games\incredible_hulk\game");
    readonly Dictionary<string,int> cfg=new Dictionary<string,int>();
    void LoadPref(){
      var keys="Russian Keyboard PreferKeyboard Fullscreen Vsync AA Aniso Sensitivity Mouse Music Sounds Live Sparks MusicVol SfxVol Threads Hints Width Minimize FX4K SceneScale DirectColor IntegratedGPU Scaler Distance SkipIntro Mods Precompile".Split(' ');
      int[] defaults={1,1,0,0,1,0,3,150,1,1,1,1,1,30,35,3,1,1920,1,1,Screen.PrimaryScreen.Bounds.Height<=1080?4:2,1,0,0,100,0,1,1};
      for(int i=0;i<keys.Length;i++)cfg[keys[i]]=(int)GetPrivateProfileInt("PC",keys[i],defaults[i],ini);
    }
    void Put(string key,int value){cfg[key]=value;WritePrivateProfileString("PC",key,value.ToString(),ini);}
    string T(string ru,string en){return cfg["Russian"]!=0?ru:en;}
    string notice="";
    int tab,hover=-1,drag,pressed=-1,lastFrame=-1;
    float scale=1;
    bool testing,muted,returnWhenClosed;
    IntPtr game;
    Graphics g;
    Dictionary<int,Rectangle> hit=new Dictionary<int,Rectangle>();
    Dictionary<string,Bitmap> images=new Dictionary<string,Bitmap>();
    Dictionary<string,Font> faces=new Dictionary<string,Font>();
    readonly PrivateFontCollection fonts=new PrivateFontCollection();
    FontFamily heavy,body,condensed;
    Color green=C(0xbafb47),light=C(0xedf6f7),mutedC=C(0xabbec1),gold=C(0xffc857),ink=C(0x0b1417);
    Timer clock=new Timer();
    Stopwatch watch=Stopwatch.StartNew();
    GammaMixer audio;
    const int point=0,click=1,launch=2;
    Bitmap wallpaper;
    int TrackIndex(){return audio==null?0:audio.Track;}
    long transition,lastGameCheck,lastSound;
    readonly string[] shots={"factory.png","alley.png","emergence.png"};
    Image frame;

    string[] urls={"https://boosty.to/genrythefox","https://www.donationalerts.com/r/genrythefoxmax","https://donatepay.ru/don/1411886","https://www.patreon.com/cw/GenryTheFox","https://t.me/neoteamgenrythefox","https://github.com/GenryTheFox0","https://github.com/TekRantGaming/incredible-hulk-recompiled","https://github.com/rexglue/rexglue-sdk"};
    static Color C(int x){return Color.FromArgb(255,x>>16,(x>>8)&255,x&255);}
    static Color Alpha(Color c,int a){return Color.FromArgb(Math.Max(0,Math.Min(255,a)),c);}
    Bitmap Img(string file){if(!images.ContainsKey(file))images.Add(file,new Bitmap(A(file)));return images[file];}
    Font F(int n,int style){
        string id=n+"."+style;if(!faces.ContainsKey(id)){
            var face=style==2?heavy:style==1?condensed:body;
            var attr=style==2?FontStyle.Italic:style==1?FontStyle.Bold:FontStyle.Regular;
            if(!face.IsStyleAvailable(attr))attr=FontStyle.Regular;
            faces.Add(id,new Font(face,n,attr,GraphicsUnit.Pixel));
        }return faces[id];
    }
    void StartAudio(){
      audio=new GammaMixer(P(@"Gamma\Assets"),P(@"Gamma\QA\sound.log"),(int)GetPrivateProfileInt("PC","Track",0,ini)); Mix();
    }
    void Mix(){
      if(audio==null)return;
      audio.musicLevel=muted||cfg["Music"]==0?0:cfg["MusicVol"];
      audio.soundLevel=cfg["Sounds"]==0?0:cfg["SfxVol"];
    }
    void Sfx(int item){if(audio!=null&&!muted&&cfg["Sounds"]!=0)audio.Click(item);}
    void Movie(){
      int k=(int)(watch.ElapsedMilliseconds/5600)%shots.Length;
      if(k==lastFrame)return;
      frame=Img(shots[k]);lastFrame=k;
    }
    public Gamma(bool preview){
      testing=preview;Directory.CreateDirectory(P(@"Gamma\QA"));LoadPref();Text="Project Gamma   /   Beta 1"; Icon=new Icon(A("Gamma.ico"));
      StartPosition=FormStartPosition.CenterScreen;FormBorderStyle=FormBorderStyle.None;
      DoubleBuffered=true;KeyPreview=true;AutoScaleMode=AutoScaleMode.None;BackColor=ink;
      var r=Screen.PrimaryScreen.WorkingArea;scale=Math.Min(1,Math.Min((r.Width-32f)/W,(r.Height-32f)/H));
      ClientSize=new Size((int)(scale*W),(int)(scale*H));
      fonts.AddFontFile(A("GS06Exo2BlackItalic.ttf"));fonts.AddFontFile(A("GS06Exo2SemiBold.ttf"));fonts.AddFontFile(A("Oswald-700.ttf"));
      foreach(var f in fonts.Families){if(f.Name.Contains("Black"))heavy=f;else if(f.Name.Contains("SemiBold"))body=f;else if(f.Name.Contains("Oswald"))condensed=f;}
      if(heavy==null||body==null||condensed==null)throw new IOException("Не найдены шрифты Gamma.");
      Img("cover.png");game=FindGame();muted=game!=IntPtr.Zero;
      if(!testing && muted){returnWhenClosed=true;WindowState=FormWindowState.Minimized;}
      if(!testing)StartAudio();
      clock.Interval=16;
      clock.Tick+=(s,e)=>{if(audio!=null&&audio.Problem!="")notice=audio.Problem;
        long now=watch.ElapsedMilliseconds;
        ConsoleTick(now);
        if(now-lastGameCheck>1400){
          lastGameCheck=now;IntPtr h=FindGame();
          if(h!=game){game=h;muted=game!=IntPtr.Zero||WindowState==FormWindowState.Minimized;
            if(game==IntPtr.Zero&&returnWhenClosed){returnWhenClosed=false;LoadPref();WindowState=FormWindowState.Normal;muted=false;}
            Mix();Invalidate();}
        }
        if(WindowState!=FormWindowState.Minimized&&((tab==0&&(cfg["Sparks"]!=0||cfg["Live"]!=0))||now-transition<510))Invalidate();
      };
      if(!testing)clock.Start();
      Activated+=(s,e)=>{LoadPref();muted=game!=IntPtr.Zero;Mix();Invalidate();};
      Resize+=(s,e)=>{muted=game!=IntPtr.Zero||WindowState==FormWindowState.Minimized;Mix();};
      MouseMove+=(s,e)=>{int i=Find(e.Location);if(drag>0){DragTo((int)(e.X/scale));return;}
         if(i!=hover){hover=i;Cursor=i<0?Cursors.Default:Cursors.Hand;
            if(i>=0&&watch.ElapsedMilliseconds-lastSound>120){lastSound=watch.ElapsedMilliseconds;Sfx(point);}Invalidate();}};
      MouseDown+=(s,e)=>{if(e.Button!=MouseButtons.Left)return;
        pressed=Find(e.Location);if(pressed>=80&&pressed<=82){drag=pressed;Capture=true;DragTo((int)(e.X/scale));}
        else if(pressed<0&&e.Y<68*scale){ReleaseCapture();SendMessage(Handle,161,new IntPtr(2),IntPtr.Zero);}};
      MouseUp+=(s,e)=>{if(drag!=0){drag=0;Capture=false;}else if(pressed>=0&&pressed==Find(e.Location))Act(pressed);pressed=-1;};
      MouseLeave+=(s,e)=>{hover=-1;Invalidate();};
      MouseWheel+=(s,e)=>{if(tab==5){scroll=Math.Max(0,scroll+3*Math.Sign(e.Delta));Invalidate();}};
      KeyDown+=(s,e)=>{if(e.KeyCode==Keys.Escape){if(tab==0)Close();else Act(0);}
        if(e.KeyCode==Keys.Enter)Act(10);if(e.KeyCode==Keys.F11)Act(33);
        if(e.KeyCode==Keys.Left||e.KeyCode==Keys.Right){int t=(tab+(e.KeyCode==Keys.Left?5:1))%6;Act(t==5?9:t);}
        if(tab==5&&e.Control&&e.KeyCode==Keys.C)Act(78);if(tab==5&&e.KeyCode==Keys.End)Act(83);};
    }
    void DragTo(int x){
      var b=hit[drag];float q=Math.Max(0,Math.Min(1,(x-b.X)/(float)b.Width));
      if(drag==82)Put("Sensitivity",20+(int)Math.Round(q*380));
      else Put(drag==80?"MusicVol":"SfxVol",(int)Math.Round(q*100));
      Mix();Invalidate();
    }
    IntPtr FindGame(){
        foreach(var p in Process.GetProcessesByName("incredible_hulk"))using(p){
          try{if(p.MainModule.FileName.Equals(titleExe,StringComparison.OrdinalIgnoreCase))return p.MainWindowHandle==IntPtr.Zero?new IntPtr(-1):p.MainWindowHandle;}catch{}
        }return IntPtr.Zero;
    }
    // 1 to 3 are multiples of 720p. 4 is native 1080p, which uses the storage of 1440p and draws three quarters of it.
    int SceneMode(){return Math.Max(1,Math.Min(4,cfg["SceneScale"]));}
    int SceneScale(){return SceneMode()==4?2:SceneMode();}
    int SceneHeight(){return SceneMode()==4?1080:SceneMode()*720;}
    int Distance(){return Math.Max(100,Math.Min(300,cfg["Distance"]));}
    int DisplayWidth(){
      if(cfg["Fullscreen"]==0)return cfg["Width"];
      var screen=Screen.PrimaryScreen.Bounds;
      return screen.Width>=3840&&screen.Height>=2160?3840:screen.Width>=2560&&screen.Height>=1440?2560:1920;
    }
    string Args(){
      int w=DisplayWidth(), scene=SceneScale();
      var aa=cfg["AA"]==0?"none":cfg["AA"]==1?"fxaa":"fxaa_extreme";
      return "\"--game_data_root="+data+"\" \"--user_data_root="+P(@"Gamma\Saves")+"\" \"--log_file="+P(@"logs\gamma.log")+"\""+
      " --resolution=1080p --d3d12_adapter=-1 --window_width="+w+" --window_height="+(w*9/16)+" --fullscreen="+B("Fullscreen")+
      " --vsync="+B("Vsync")+" --store_shaders=true --resolution_scale="+scene+" --draw_resolution_scale_x="+scene+" --draw_resolution_scale_y="+scene+" --d3d12_pipeline_creation_threads="+cfg["Threads"]+
      " --swap_post_effect="+aa+" --present_effect="+(cfg["Scaler"]==1?"cas":cfg["Scaler"]==2?"fsr":"bilinear")+" --anisotropic_override="+cfg["Aniso"]+" --mnk_mode="+B("Keyboard")+" --mnk_mouse="+B("Mouse")+
      " --mnk_sensitivity="+(cfg["Sensitivity"]*.01).ToString("0.00",System.Globalization.CultureInfo.InvariantCulture)+
      " --keybind_start=Escape --keybind_back=Tab --keybind_a=Space,Return --keybind_b=RMB,E,Backspace --keybind_x=LMB --keybind_y=Q --keybind_left_trigger=C --keybind_right_trigger=R --keybind_left_shoulder=1 --keybind_right_shoulder=3 --keybind_lstick_press=F --keybind_rstick_press=K,MMB --keybind_rstick_up=I --keybind_rstick_down=M --keybind_rstick_left=J --keybind_rstick_right=L --keybind_dpad_up=Up --keybind_dpad_down=Down --keybind_dpad_left=Left --keybind_dpad_right=Right";
    }
    string B(string key){return cfg[key]!=0?"true":"false";}
    int Find(Point p){foreach(var q in hit)if(q.Value.Contains((int)(p.X/scale),(int)(p.Y/scale)))return q.Key;return -1;}
    string SavePath(){return Directory.GetFiles(P(@"Gamma\Saves"),"HULK.SAV",SearchOption.AllDirectories).FirstOrDefault();}
    void Backup(){
      if(FindGame()!=IntPtr.Zero)throw new IOException(T("Сначала выйди из игры, чтобы запись завершилась.","Close the game before managing saves."));
      var src=SavePath();if(src==null)throw new IOException(T("Сохранений пока нет.","No save yet."));
      var folder=P(@"Gamma\Backups");Directory.CreateDirectory(folder);
      byte[] b=File.ReadAllBytes(src);
      if(b.Length==0)throw new IOException("Empty save");
      var tag=DateTime.Now.ToString("yyyy-MM-dd_HH-mm-ss-fff");
      string file=Path.Combine(folder,tag+".sav");
      File.WriteAllBytes(file,b);
      if(!File.ReadAllBytes(file).SequenceEqual(b))throw new IOException("Backup error");
      notice=T("Сохранена копия  ","Backup created  ")+tag;
    }
    void Restore(){
      if(FindGame()!=IntPtr.Zero)throw new IOException(T("Сначала выйди из игры.","Exit the game first."));
      using(var dlg=new OpenFileDialog()){
        Directory.CreateDirectory(P(@"Gamma\Backups"));dlg.InitialDirectory=P(@"Gamma\Backups");dlg.Filter="Project Gamma (*.sav)|*.sav";dlg.Title=T("Выбери копию","Choose a backup");
        if(dlg.ShowDialog()!=DialogResult.OK)return;
        var dest=SavePath();var b=File.ReadAllBytes(dlg.FileName);
        if(dest==null||b.Length<16||b.Length!=new FileInfo(dest).Length||!String.Equals(Path.GetDirectoryName(dlg.FileName),P(@"Gamma\Backups"),StringComparison.OrdinalIgnoreCase))throw new IOException(T("Выбери совместимую копию из папки Backups.","Select a matching backup from Backups."));
        if(MessageBox.Show(T("Вернуть выбранное сохранение? Текущий прогресс останется в резервной копии.","Restore this save? Current progress will be backed up."),"Project Gamma",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
        Backup();string temp=dest+"."+Guid.NewGuid().ToString("N");File.WriteAllBytes(temp,b);File.Replace(temp,dest,null);notice=T("Копия восстановлена.","Backup restored.");
      }
    }
    void PlayGame(){
      game=FindGame();if(game==IntPtr.Zero){
        if(!File.Exists(Path.Combine(data,"default.xex"))||!File.Exists(titleExe))throw new IOException(T("Не найдена игра. Проверь папку Project Gamma.","Game is missing."));
        Directory.CreateDirectory(P("logs"));Directory.CreateDirectory(P(@"Gamma\Saves"));
        if(SavePath()!=null)Backup();
        var s=new ProcessStartInfo(titleExe,Args()){WorkingDirectory=Path.GetDirectoryName(titleExe),UseShellExecute=false};
        s.EnvironmentVariables["GAMMA_PROFILE"]=ini;
        s.EnvironmentVariables["GAMMA_GPU"]=cfg["IntegratedGPU"]==1?"integrated":"discrete";
        s.EnvironmentVariables["GAMMA_FX_MODE"]=cfg["FX4K"]==1?"2160":"1080";
        foreach(string opt in new[]{"GAMMA_CAPTURE_LAB","GAMMA_NATIVE_COLOR","GAMMA_COMPAT","HULK_GPU_TRACE","GAMMA_OPEN_SETTINGS","HULK_TEST_BACKGROUND","GAMMA_NATIVE_1080","GAMMA_SKIP_INTRO","GAMMA_OVERLAY","GAMMA_PRECOMPILE","GAMMA_PRECOMPILE_TEXT"})
          s.EnvironmentVariables.Remove(opt);
        if(SceneMode()==4)s.EnvironmentVariables["GAMMA_NATIVE_1080"]="1";
        if(cfg["SkipIntro"]!=0)s.EnvironmentVariables["GAMMA_SKIP_INTRO"]="1";
        if(cfg["Precompile"]!=0){
          s.EnvironmentVariables["GAMMA_PRECOMPILE"]=data;
          s.EnvironmentVariables["GAMMA_PRECOMPILE_TEXT"]=T("Компиляция шейдеров","Compiling shaders");
        }
        // Later folders win, so mods come last.
        var overlays=new List<string>();
        if(Distance()>100){
          string folder=P(@"Gamma\Cache\Distance-"+Distance());
          DrawDistance.Prepare(Path.Combine(data,@"data\xenon"),folder,Distance());overlays.Add(folder);
        }
        if(cfg["Mods"]!=0&&Directory.Exists(P(@"Gamma\Mods")))overlays.Add(P(@"Gamma\Mods"));
        if(overlays.Count>0)s.EnvironmentVariables["GAMMA_OVERLAY"]=String.Join(";",overlays);
        if(SceneScale()>1 && cfg["DirectColor"]!=0)s.EnvironmentVariables["GAMMA_NATIVE_COLOR"]="1";
        Sfx(launch);muted=true;Mix();
        console.Start(s,"D3D12  "+SceneHeight()+"p -> "+(DisplayWidth()*9/16)+"p  FX "+(cfg["FX4K"]==1?"2160":"1080")+"p  Direct "+(s.EnvironmentVariables.ContainsKey("GAMMA_NATIVE_COLOR")?"on":"off"));game=new IntPtr(-1);notice="";scroll=0;errorsOnly=false;
      }else if(game!=new IntPtr(-1)){if(IsIconic(game))ShowWindowAsync(game,9);SetForegroundWindow(game);}
      returnWhenClosed=true;
      if(cfg["Minimize"]!=0&&tab!=5)WindowState=FormWindowState.Minimized;
    }
    void Toggle(string n){Put(n,cfg[n]==0?1:0);}
    void Act(int id){
      notice="";try{
        if(id<=4){tab=id;transition=watch.ElapsedMilliseconds;}
        else if(id==5)WindowState=FormWindowState.Minimized;
        else if(id==6){Close();return;}
        else if(id==7||id==27)Toggle("Music");
        else if(id==8||id==28)Toggle("Russian");
        else if(id==9){tab=5;scroll=0;transition=watch.ElapsedMilliseconds;}
        else if(id==75){CheckReleases();}
        else if(id==76||id==77){errorsOnly=id==77;scroll=0;}
        else if(id==78){Clipboard.SetText(console.Report());notice=T("Очищенный отчёт скопирован.","Redacted report copied.");}
        else if(id==79){Process.Start("explorer.exe","\""+P("logs")+"\"");}
        else if(id==83){scroll=0;}
        else if(id==10){PlayGame();return;}
        else if(id==72||id==73){int v=(TrackIndex()+(id==72?2:1))%3;Put("Track",v);Put("Music",1);if(audio!=null)audio.Select(v);}
        else if(id==12){Directory.CreateDirectory(P(@"Gamma\Saves"));Process.Start("explorer.exe","\""+P(@"Gamma\Saves")+"\"");}
        else if(id==13)Backup();
        else if(id==14)Restore();
        else if(id==15)Toggle("Live");
        else if(id==16)Toggle("Sparks");
        else if(id==17)Toggle("Sounds");
        else if(id==18)Toggle("Minimize");
        else if(id==19)Toggle("Keyboard");
        else if(id==20)Toggle("Mouse");
        else if(id==21){Put("Keyboard",1);Put("PreferKeyboard",1);}
        else if(id==22){Put("Keyboard",0);Put("PreferKeyboard",0);}
        else if(id==23){Put("Keyboard",1);Put("PreferKeyboard",0);}
        else if(id>=24&&id<=26)Put("SceneScale",id-23);
        else if(id==29)Put("SceneScale",4);
        else if(id==30)Toggle("SkipIntro");
        else if(id==31)Toggle("Mods");
        else if(id==32)Toggle("Precompile");
        else if(id>=90&&id<=92)Put("Scaler",id-90);
        else if(id>=94&&id<=97)Put("Distance",new int[]{100,150,200,300}[id-94]);
        else if(id==33)Toggle("Fullscreen");
        else if(id==34)Toggle("Vsync");
        else if(id==55)Toggle("FX4K");
        else if(id==56 && SceneScale()>1)Toggle("DirectColor");
        else if(id==57||id==58)Put("IntegratedGPU",id-57);
        else if(id>=35&&id<=37)Put("AA",id-35);
        else if(id>=40&&id<=43)Put("Aniso",id-38);
        else if(id>=45&&id<=47){Put("Width",new int[]{1280,1600,1920}[id-45]);Put("Fullscreen",0);}
        else if(id>=50&&id<=52)Put("Threads",id-48);
        else if(id>=60&&id<68)Process.Start(new ProcessStartInfo(urls[id-60]){UseShellExecute=true});
        Mix();Sfx(click);
      }catch(Exception e){notice=e.Message;muted=false;Mix();}
      Invalidate();
    }
    bool Hot(int id,int x,int y,int w,int h){hit[id]=new Rectangle(x,y,w,h);return hover==id;}
    void Label(string t,int x,int y,int size,Color c,int style=0,int width=0,int height=0){
      using(var b=new SolidBrush(c))using(var sf=(StringFormat)StringFormat.GenericTypographic.Clone()){
        sf.FormatFlags|=StringFormatFlags.NoWrap;
        if(width>0){sf.Alignment=sf.LineAlignment=StringAlignment.Center;
          while(size>11&&g.MeasureString(t,F(size,style),2000,sf).Width>width-8)size--;
          g.DrawString(t,F(size,style),b,new RectangleF(x,y,width,height),sf);
        }else g.DrawString(t,F(size,style),b,x,y,sf);
      }
    }
    void Line(Color c,int x,int y,int a,int b,float thick=1){using(var p=new Pen(c,thick))g.DrawLine(p,x,y,a,b);}
    void Fill(Color c,int x,int y,int w,int h){using(var b=new SolidBrush(c))g.FillRectangle(b,x,y,w,h);}
    void Grad(int x,int y,int w,int h,Color top,Color bottom,float angle=90){
      using(var brush=new LinearGradientBrush(new Rectangle(x-1,y-1,w+2,h+2),top,bottom,angle))g.FillRectangle(brush,x,y,w,h);
    }
    GraphicsPath Shape(int x,int y,int w,int h,int cut,int lean){
      var p=new GraphicsPath();
      p.AddPolygon(new Point[]{new Point(x+lean+cut,y),new Point(x+w+lean-cut,y),new Point(x+w+lean,y+cut),new Point(x+w,y+h-cut),
        new Point(x+w-cut,y+h),new Point(x+cut,y+h),new Point(x,y+h-cut),new Point(x+lean,y+cut)});
      return p;
    }
    void Panel(int x,int y,int w,int h,bool active=false,int lean=0,bool highlight=false){
      using(var gp=Shape(x,y,w,h,Math.Min(10,h/5),lean)){
       var col=active?C(0x415820):C(0x18272c);
       using(var b=new LinearGradientBrush(new Rectangle(x,y-1,w,h+2),Alpha(highlight?C(0x394845):col,245),Alpha(active?C(0x182c14):C(0x0b141a),246),90))g.FillPath(b,gp);
       using(var pen=new Pen(active?green:highlight?light:C(0x43575c),active?1.8f:1f))g.DrawPath(pen,gp);
       Line(active?green:Alpha(light,70),x+lean+11,y,x+lean+w/3,y,2);
      }
    }
    void Badge(int id,int x,int y,int w,string name,bool on=false){
      bool hover=Hot(id,x,y,w,38);Panel(x,y,w,38,on,0,hover);
      Label(name,x,y,15,on?green:light,0,w,38);
    }
    void Switch(int id,int x,int y,int w,string name,string cfgName){
      bool h=Hot(id,x,y+6,w,32),on=cfg[cfgName]!=0;
      Label(name,x,y+12,16,h?green:light);
      int a=x+w-54,b=y+10;
      using(var pen=new Pen(on?C(0x779c27):C(0x40525c),24){StartCap=LineCap.Round,EndCap=LineCap.Round})g.DrawLine(pen,a+12,b+12,a+38,b+12);
      using(var brush=new SolidBrush(on?green:mutedC))g.FillEllipse(brush,a+(on?29:3),b+3,18,18);
    }
    void Range(int id,int x,int y,int w,int v,string label){
      float a=id==82?(v-20)/380f:v/100f;
      bool hot=Hot(id,x,y+30,w,28);
      Label(label,x,y,16,light);Label(id==82?(v*.01).ToString("0.00"):v+"%",x+w-56,y-1,16,green,2);
      Fill(C(0x3c504c),x,y+41,w,5);Fill(green,x,y+41,(int)(w*a),5);
      using(var b=new SolidBrush(hot?green:light))g.FillEllipse(b,x+w*a-9,y+34,19,19);
    }
    void Play(int x,int y,int w,bool big){
      int h=big?78:48; bool focus=Hot(10,x,y,w+12,h);
      using(var gp=Shape(x,y,w,h,9,16)){
        if(focus)using(var pen=new Pen(Alpha(green,80),9))g.DrawPath(pen,gp);
        using(var b=new LinearGradientBrush(new Rectangle(x,y-1,w,h+2),C(0xebff98),C(0x78b516),90f)){
         b.InterpolationColors=new ColorBlend(4){Colors=new[]{C(0xefefb0),focus?C(0xe4ff84):C(0xc9f956),C(0x9ee32b),C(0x7aae1b)},Positions=new[]{0f,.08f,.52f,1f}};
         g.FillPath(b,gp);
        }
        using(var pen=new Pen(C(0xdcff94),2))g.DrawPath(pen,gp);
        var st=g.Save();g.SetClip(gp);
        float offset=cfg["Sparks"]==0?-120:(watch.ElapsedMilliseconds%4700)/4f-200;
        using(var b=new SolidBrush(Color.FromArgb(49,255,255,255)))g.FillPolygon(b,new[]{new PointF(x+offset,y),new PointF(x+offset+41,y),new PointF(x+offset-12,y+h),new PointF(x+offset-54,y+h)});
        g.Restore(st);
      }
      int a=x+(big?44:23),d=big?15:10;
      using(var brush=new SolidBrush(ink))g.FillPolygon(brush,new[]{new Point(a,y+h/2-d),new Point(a,y+h/2+d),new Point(a+d+8,y+h/2)});
      string l=game!=IntPtr.Zero?T("В ИГРУ","RETURN"):T("ИГРАТЬ","PLAY");
      Label(l,x+30,y,big?34:22,ink,2,w-36,h-2);
    }
    void Metal(string text,int x,int y,int w,int h,bool accent){
        using(var path=new GraphicsPath()){
            path.AddString(text,heavy,(int)FontStyle.Italic,112,new PointF(0,0),StringFormat.GenericTypographic);
            var bb=path.GetBounds();float a=w/bb.Width,b=h/bb.Height;
            using(var t=new Matrix(a,0,0,b,x-bb.X*a,y-bb.Y*b))path.Transform(t);
            using(var s=new Pen(C(0x05100d),10){LineJoin=LineJoin.Round})g.DrawPath(s,path);
            using(var edge=new Pen(C(0xe6efdc),2.6f){LineJoin=LineJoin.Round})g.DrawPath(edge,path);
            using(var br=new LinearGradientBrush(new Rectangle(x,y-1,w,h+2),Color.White,ink,90f)){
                br.InterpolationColors=new ColorBlend(5){Colors=accent?
                   new[]{C(0xeaffb0),C(0xbbff4b),C(0x78b010),C(0xa3e928),C(0x496a09)}:
                   new[]{C(0xffffff),C(0xb9c9c8),C(0x495d5e),C(0xa3babe),C(0x647778)},
                   Positions=new[]{0f,.45f,.485f,.81f,1f}};
                g.FillPath(br,path);
            }
            var st=g.Save();g.SetClip(path);
            for(int i=1;i<h;i+=3)Line(Alpha(Color.Black,28),x,y+i,x+w,y+i);
            if(cfg["Sparks"]!=0){
                int shine=(int)(watch.ElapsedMilliseconds%6000)/3-360;
                using(var brush=new SolidBrush(Alpha(Color.White,74)))g.FillPolygon(brush,new[]{new Point(x+shine,y),new Point(x+shine+34,y),new Point(x+shine-8,y+h),new Point(x+shine-46,y+h)});
            }
            g.Restore(st);
        }
    }
    void Back(){
        g.Clear(ink);
        if(wallpaper==null){
           wallpaper=new Bitmap(W,655,PixelFormat.Format32bppPArgb);
           using(var wg=Graphics.FromImage(wallpaper)){
            wg.InterpolationMode=InterpolationMode.HighQualityBicubic;
            wg.DrawImage(Img("cover.png"),new Rectangle(0,0,W,655),new Rectangle(0,0,1920,970),GraphicsUnit.Pixel);
           }
        }
        g.DrawImageUnscaled(wallpaper,0,66);
        Grad(0,65,1280,69,Alpha(ink,167),Alpha(ink,0));
        Grad(0,468,1280,227,Alpha(ink,0),C(0x081114));
        if(cfg["Live"]!=0&&tab==0){
          try{
            Movie();
            if(frame!=null){
              var state=g.Save();
              using(var panel=Shape(679,539,542,119,9,24))g.SetClip(panel);
              g.DrawImage(frame,new Rectangle(679,539,542,119),new Rectangle(0,316,1920,422),GraphicsUnit.Pixel);
              Grad(675,516,580,164,Alpha(ink,160),Alpha(ink,36),0f);g.Restore(state);
              using(var panel=Shape(679,539,542,119,9,24))using(var border=new Pen(C(0x65746b)))g.DrawPath(border,panel);
              Fill(green,713,625,4,18);Label(T("ИГРОВЫЕ КАДРЫ","GAME FOOTAGE"),726,622,16,Color.White,2);
            }
          }catch{frame=null;cfg["Live"]=0;}
        }
        if(tab!=0)Fill(Alpha(C(0x020b11),195),0,65,W,619);
        if(cfg["Sparks"]!=0){
           float t=watch.ElapsedMilliseconds*.001f;
           for(int i=0;i<75;i++){
             int x=(int)((i*147.815+t*(8+i%17))%1360)-45,y=665-(int)((i*93.545+t*(17+i%37))%607);
             float fade=(float)Math.Sin((665-y)*Math.PI/607);
             if(x<610&&y<430)continue;
             Line(Alpha(i%5==1?gold:green,(int)((43+i%105)*fade)),x,y,x+(i%3),y-2-i%4,i%10==0?2:1);
           }
        }
        if(!testing&&cfg["Sparks"]!=0&&watch.ElapsedMilliseconds-transition<260){
           float p=(watch.ElapsedMilliseconds-transition)/260f;
           g.TranslateTransform(28*(1-p)*(1-p),0);
        }
    }
    void DrawTopBar(){
      Grad(0,0,W,66,C(0x0d1b20),C(0x071115));Line(C(0x334742),0,65,W,65);
      g.DrawImage(Img("Gamma.png"),19,11,45,45);
      Label("PROJECT GAMMA",76,10,19,light,2);
      Label("BETA  1    /    WINDOWS  x64",78,37,11,green);
      var nav=new[]{T("Главная","Home"),T("Графика","Graphics"),T("Управление","Controls"),T("Звук и меню","Audio & menu"),T("О проекте","About"),T("Консоль","Console")};
      int[] widths={103,115,146,141,129,117};
      int left=261;
      for(int i=0;i<6;i++){
        int w=widths[i];bool hot=Hot(i==5?9:i,left,0,w,65);
        if(tab==i||hot){Grad(left+2,1,w-5,63,Alpha(green,3),Alpha(green,tab==i?54:24));if(tab==i)Fill(green,left+13,62,w-26,3);}
        Label(nav[i],left,0,17,tab==i?green:hot?light:mutedC,2,w,68);
        left+=w;
      }
      Badge(8,1025,14,55,T("RU","EN"));
      bool m=Hot(7,1094,5,62,54);
      for(int j=0;j<5;j++){
         int h=cfg["Music"]==0?4:(int)(6+(1+Math.Sin(watch.ElapsedMilliseconds*.006+j*1.6))*10);
         Fill(m?light:cfg["Music"]==0?mutedC:green,1106+j*8,33-h/2,4,h);
      }
      var c=Hot(5,1166,0,51,65)?green:light;Line(c,1181,35,1197,35,2);
      var close=Hot(6,1218,0,62,65)?gold:light;
      Line(close,1240,25,1255,40,2);Line(close,1255,25,1240,40,2);
    }
    void Home(){
      Metal("PROJECT",54,266,148,21,false);
      Metal("GAMMA",49,295,493,83,true);
      Label("BETA  1",54,391,16,green,2);
      Line(C(0x6f847e),214,402,245,402);
      Label(T("Версия для Windows","Windows edition"),260,391,16,light);
      Label(T("УПРАВЛЕНИЕ","INPUT"),53,437,15,mutedC,1);
      string[] names={T("Автовыбор","Automatic"),T("Клавиатура и мышь","Mouse + keys"),T("Геймпад","Controller")};
      int sel=cfg["Keyboard"]==0?2:cfg["PreferKeyboard"]==1?1:0;
      for(int i=0;i<3;i++){
        int x=52+i*188;int id=i==0?23:i==1?21:22;bool hot=Hot(id,x,468,178,61);
        Panel(x,468,178,61,i==sel,0,hot);
        if(i==1){g.DrawImage(Img("M1.png"),x+9,483,32,32);}
        else if(i==2){g.DrawImage(Img("Gamma.png"),x+12,485,28,28);}
        else Label("A",x+13,479,23,green,2);
        Label(names[i],x+34,469,16,i==sel?green:light,0,137,60);
      }
      Play(52,562,390,true);
      Label(T("НАЖМИ","PRESS"),486,573,15,green,1);Label("ENTER",483,598,26,light,2);
    }
    void Head(string title,string subtitle){
      Label(title,48,90,35,light,2);Label(subtitle,49,143,17,mutedC);
    }
    void Section(string title,int x,int y){Label(title,x,y,18,green,2);}
    void GraphicsPage(){
      Head(T("Графика","Graphics"),T("Выбери видеокарту и разрешение сцены. Изменения вступят в силу при следующем запуске.","Choose your GPU and rendering resolution. Changes take effect next launch."));
      string[] presets={T("Апскейл Gamma","Gamma upscale"),"Full HD","Quad HD","Ultra HD"};
      string[] detail={T("1280 × 720  •  Быстрый режим","1280 × 720  •  Performance"),T("1920 × 1080  •  Без масштаба","1920 × 1080  •  Native 1080p"),"2560 × 1440",T("3840 × 2160  •  Высокая нагрузка","3840 × 2160  •  High load")};
      int[] modes={1,4,2,3};
      for(int i=0;i<4;i++){
        int x=48+299*i;bool hot=Hot(modes[i]==4?29:23+modes[i],x,189,286,89);
        bool sel=SceneMode()==modes[i];
        Panel(x,189,286,89,sel,0,hot);Label(presets[i],x+23,201,22,sel?green:light,2);Label(detail[i],x+23,238,15,light);
      }
      Panel(48,295,581,360);Panel(648,295,583,360);
      Section(T("Видеокарта","GPU"),74,315);
      Badge(57,238,307,174,T("Дискретная","Dedicated"),cfg["IntegratedGPU"]!=1);
      Badge(58,422,307,174,T("Встроенная","Integrated"),cfg["IntegratedGPU"]==1);
      Label(T("Если выбранной карты нет, игра использует доступную.","If your GPU is unavailable, the game will use a compatible one."),74,350,13,mutedC);
      Switch(33,74,365,524,T("Во весь экран","Fullscreen"),"Fullscreen");
      Switch(34,74,397,524,T("Вертикальная синхронизация","Vertical sync"),"Vsync");
      Switch(30,74,429,524,T("Сразу к титульному экрану","Skip to the title screen"),"SkipIntro");
      Switch(32,74,461,524,T("Компилировать шейдеры заранее","Pre-compile shaders"),"Precompile");
      Switch(31,74,493,524,T("Моды из папки Gamma\\Mods","Mods from the Gamma\\Mods folder"),"Mods");
      Label(T("Размер окна","Window size"),74,550,16,light);
      int[] res={1280,1600,1920};for(int i=0;i<3;i++)Badge(45+i,218+i*127,540,120,res[i]+" × "+(res[i]*9/16),cfg["Width"]==res[i]&&cfg["Fullscreen"]==0);
      Label(T("Потоки компиляции","Compiler threads"),74,592,16,light);
      for(int i=0;i<3;i++)Badge(50+i,308+i*97,582,90,(i+2).ToString(),cfg["Threads"]==2+i);
      int output=DisplayWidth()*9/16, scene=SceneHeight();
      Label(T("Сцена  ","Scene  ")+(scene*16/9)+" × "+scene+T("    /    Вывод  ","    /    Output  ")+DisplayWidth()+" × "+output+
        (scene>output?T("    /    Суперсэмплинг","    /    Supersampled"):scene<output?T("    /    Апскейл","    /    Upscaled"):T("    /    Точно 1:1","    /    Exactly 1:1")),74,627,14,mutedC);
      Section(T("Качество изображения","Image quality"),675,315);
      Label(T("Сглаживание","Anti-aliasing"),675,358,16,light);
      for(int i=0;i<3;i++)Badge(35+i,910+i*99,348,94,i==0?T("Выкл.","Off"):i==1?"FXAA":"FXAA +",cfg["AA"]==i);
      Label(T("Масштаб и резкость","Upscaling and sharpening"),675,403,16,light);
      for(int i=0;i<3;i++)Badge(90+i,910+i*99,393,94,i==0?T("Обычный","Standard"):i==1?"CAS":"FSR 1",cfg["Scaler"]==i);
      Label(T("Фильтрация текстур","Texture filtering"),675,448,16,light);
      for(int i=0;i<4;i++)Badge(40+i,908+i*75,438,70,(2<<i)+"×",cfg["Aniso"]==2+i);
      Label(T("Дальность прорисовки","Draw distance"),675,493,16,light);
      string[] far={"1×","1.5×","2×","3×"};int[] distances={100,150,200,300};
      for(int i=0;i<4;i++)Badge(94+i,908+i*75,483,70,far[i],Distance()==distances[i]);
      Switch(55,675,534,519,T("Эффекты","Effects")+(cfg["FX4K"]==1?"   4K":"   1080p"),"FX4K");
      if(SceneScale()>1)Switch(56,675,580,519,T("Прямая передача текстур","Direct texture transfer"),"DirectColor");
      else Label(T("Прямая передача недоступна при 1280 × 720","Direct transfer is not available at 1280 × 720"),675,594,15,mutedC);
    }
    void InputPage(){
      Head(T("Управление","Controls"),T("Значки меняются в самой игре, когда ты берёшь геймпад или пользуешься клавиатурой.","In-game prompts follow the device you are using."));
      Panel(48,185,1182,101);
      Switch(19,76,211,313,T("Клавиатура и геймпад","Mouse, keys and pad"),"Keyboard");
      Switch(20,441,211,266,T("Камера мышью","Mouse camera"),"Mouse");
      Range(82,765,203,418,cfg["Sensitivity"],T("Чувствительность","Sensitivity"));
      string[] caps={"LS","RS","M1","M2","Space","Q","Esc","Tab","1","3","C","R","Dpad","F","K"};
      string[] actions={T("Движение","Move"),T("Обзор","Look"),T("Удар","Attack"),T("Схватить","Grab"),T("Прыжок","Jump"),T("Действие Y","Y action"),T("Пауза","Pause"),T("Карта","Map"),"LB","RB","LT","RT",T("Крестовина","D-pad"),T("Нажать LS","LS click"),T("Нажать RS","RS click")};
      string[] label={"WASD",T("Мышь","Mouse"),T("ЛКМ","LMB"),T("ПКМ / E","RMB / E"),T("Пробел","Space"),"Q","Esc","Tab","1","3","C","R",T("Стрелки","Arrows"),"F","K / MMB"};
      for(int i=0;i<15;i++){
        int x=48+(i/5)*398,y=305+(i%5)*62;
        Panel(x,y,384,54);g.DrawImage(Img(caps[i]+".png"),x+12,y+4,46,46);
        Label(actions[i],x+74,y+16,16,light);Label(label[i],x+245,y+1,17,green,2,122,52);
      }
      Label(T("Esc — пауза.   Enter или пробел — выбор.   ПКМ или Backspace — назад.","Esc pauses. Enter or Space selects. Backspace or RMB goes back."),51,624,16,mutedC);
    }
    void AudioPage(){
      Head(T("Звук и меню","Sound and menu"),T("Громкость относится к лаунчеру. Во время игры музыка меню автоматически останавливается.","Launcher audio pauses automatically during the game."));
      Panel(48,195,578,414);Panel(648,195,581,414);
      Section(T("Музыка и эффекты","Music and effects"),78,225);
      Switch(27,78,264,510,T("Музыка из игры","Game soundtrack"),"Music");
      Range(80,78,329,510,cfg["MusicVol"],T("Громкость музыки","Music volume"));
      Switch(17,78,401,510,T("Звуки интерфейса","Interface sounds"),"Sounds");
      Range(81,78,470,510,cfg["SfxVol"],T("Громкость эффектов","Effects volume"));
      Badge(72,78,546,50,"<");Label(GammaMixer.titles[TrackIndex()],153,554,17,green,2);Badge(73,535,546,50,">");
      Section(T("Лаунчер","Launcher"),678,225);
      Switch(15,678,264,516,T("Скриншоты на главной","Home screenshots"),"Live");
      Switch(16,678,323,516,T("Анимация и частицы","Animations and particles"),"Sparks");
      Switch(18,678,382,516,T("Сворачивать при запуске игры","Minimize on play"),"Minimize");
      Label(T("Язык лаунчера","Launcher language"),678,461,18,light);
      Badge(28,990,450,205,T("Русский","English"),true);
      Label(T("Перевод игры в работе. Сохранения общие.","Game translation in progress. Both languages share saves."),678,550,15,mutedC);
    }
    void About(){
      Head(T("О проекте","About"),"Project Gamma   /   Beta 1   /   v"+VersionInfo.Number+"   /   Windows x64");
      Badge(75,924,98,303,checking?T("Проверяем…","Checking…"):T("Проверить обновления","Check for updates"),true);
      Panel(48,189,576,446);Panel(645,189,585,446);
      Section(T("Команда и исходники","Team and sources"),76,215);
      Label("GenryTheFox",76,260,24,light,2);
      Label(T("Лаунчер, управление, значки и вывод Full HD.","Launcher, controls, button art and Full HD output."),76,300,16,mutedC);
      Label("Edge of Reality   /   SEGA",76,342,17,light);
      Label(T("Оригинальная игра для Xbox 360.","Original game for Xbox 360."),76,372,16,mutedC);
      Label(T("Основа сборки и среда исполнения","Game build and runtime"),76,412,16,green);
      Badge(66,76,448,249,"TekRantGaming   ↗");Badge(67,341,448,250,"ReXGlue SDK   ↗");
      Label(T("Исследование ресурсов и меню — AD010.","Asset and menu research by AD010."),76,517,16,mutedC);
      Label(T("Фанатский проект. Права на игру у правообладателей.","Fan project. Game rights belong to their respective owners."),76,560,14,mutedC);
      Section(T("Поддержать проект","Support the project"),676,215);
      string[] names={"Boosty","DonationAlerts","DonatePay","Patreon","Telegram","GitHub"};
      string[] kinds={T("Подписка","Membership"),T("Разовый донат","One-off donation"),T("Разовый донат","One-off donation"),T("Подписка","Membership"),T("Новости","News"),T("Проекты","Projects")};
      int[] colors={0xff7547,0xf5a333,0x33e392,0xff796b,0x56bffc,0xdbdfeb};
      for(int i=0;i<6;i++){
        int x=675+(i%2)*269,y=256+(i/2)*83;
        bool hot=Hot(60+i,x,y,254,70);Panel(x,y,254,70,false,0,hot);
        Fill(C(colors[i]),x+13,y+15,4,40);Label(names[i],x+30,y+9,18,light,2);Label(kinds[i],x+30,y+37,14,mutedC);
        Line(C(colors[i]),x+216,y+31,x+229,y+18,2);Line(C(colors[i]),x+217,y+18,x+229,y+18,2);Line(C(colors[i]),x+229,y+18,x+229,y+30,2);
      }
      Section(T("Сохранения","Saved games"),675,516);
      Badge(12,674,563,151,T("Папка","Folder"));Badge(13,836,563,165,T("Сделать копию","Back up"));Badge(14,1013,563,185,T("Восстановить","Restore"));
    }
    void Render(Graphics ctx){
      hit.Clear();g=ctx;g.SmoothingMode=SmoothingMode.AntiAlias;g.PixelOffsetMode=PixelOffsetMode.HighQuality;g.InterpolationMode=InterpolationMode.Bilinear;g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;
      var st=g.Save();Back();
      switch(tab){case 0:Home();break;case 1:GraphicsPage();break;case 2:InputPage();break;case 3:AudioPage();break;case 4:About();break;case 5:LogPage();break;}
      g.Restore(st);DrawTopBar();
      Fill(C(0x081115),0,668,W,52);Line(C(0x374846),0,668,W,668);
      bool ready=File.Exists(titleExe)&&File.Exists(Path.Combine(data,"default.xex"));
      using(var b=new SolidBrush(ready?green:gold))g.FillEllipse(b,37,691,9,9);
      string state=game!=IntPtr.Zero?T("Игра запущена","Running"):ready?T("Игра найдена","Ready"):T("Игра не найдена","Missing files");
      int width=DisplayWidth();
      Label(state,58,684,15,light);Label("DX12",244,684,15,green,2);
      Label(SceneHeight()+"p   /   "+T("Экран  ","Output  ")+width+" × "+width*9/16,331,684,15,mutedC);
      if(tab!=0)Play(1017,670,201,false);
      else {
        Badge(72,677,676,48,"<");Badge(73,1174,676,48,">");
        int sec=audio==null?0:audio.Seconds;
        Label(cfg["Music"]==0?T("Музыка выключена","Music off"):GammaMixer.titles[TrackIndex()],751,681,17,light,2);
        Label((sec/60)+":"+(sec%60).ToString("00")+"  /  1:20",1047,684,15,green);
        Fill(C(0x415344),751,707,393,3);Fill(green,751,707,(int)(393*sec/80f),3);
      }
      if(notice!=""){Fill(C(0x28342f),26,661,949,51);Label(notice,41,676,16,light);}
      using(var pen=new Pen(C(0x414f47)))g.DrawRectangle(pen,0,0,W-1,H-1);
      g=null;
    }
    protected override void OnPaint(PaintEventArgs e){e.Graphics.ScaleTransform(scale,scale);Render(e.Graphics);
    }
    protected override void Dispose(bool disposing){
      if(disposing){clock.Stop();clock.Dispose();if(audio!=null)audio.Dispose();if(wallpaper!=null)wallpaper.Dispose();
        network.Cancel();console.Dispose();fixedFace.Dispose();
        foreach(var f in faces.Values)f.Dispose();foreach(var b in images.Values)b.Dispose();fonts.Dispose();}
      base.Dispose(disposing);
    }
    void Preview(){
      for(int i=0;i<6;i++){tab=i;
        using(var bm=new Bitmap(W,H))using(var gr=Graphics.FromImage(bm)){
           Render(gr);bm.Save(P(@"Gamma\QA\gamma-"+i+".png"),ImageFormat.Png);
        }
      }
      if(cfg["Live"]!=0&&lastFrame<0)throw new IOException("Slides failed");
      File.WriteAllText(P(@"Gamma\QA\launch.txt"),Args(),Encoding.UTF8);
    }
    [STAThread] public static int Main(string[] args){
       SetProcessDPIAware();Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
       bool preview=args.Length>0&&args[0]=="--preview";
       try{using(var f=new Gamma(preview)){if(preview)f.Preview();else Application.Run(f);}return 0;}
       catch(Exception e){File.WriteAllText(P(@"Gamma\QA\launcher-error.txt"),e.ToString());return 1;}
    }
}
