using System;
using System.IO;
using System.Windows.Forms;
using System.Drawing;
using System.Drawing.Imaging;
partial class Launcher {
    void ScreenProof(string dir,string name){
        Snapshot(new Size(W,H),Path.Combine(dir,name+".png"));
    }
    // Draw every page in the shapes of real windows and screens. No control may leave the window or cover another one.
    void VerifySizes(string dir){
        var sizes=new[]{new Size(810,560),new Size(800,600),new Size(1024,768),new Size(1280,720),new Size(1366,768),new Size(1080,1920),
            new Size(1920,1080),new Size(1920,1200),new Size(2560,1440),new Size(3440,1440),new Size(3840,2160),new Size(5120,1440),new Size(1081,747)};
        foreach(var size in sizes)for(int n=0;n<5;n++){
            Arrange(size);OpenPage(n);
            string what=size.Width+"x"+size.Height+"-"+n;
            Snapshot(size,Path.Combine(dir,"size-"+what+".png"));
            var window=new Rectangle(0,0,W,H);
            var stops=zones.FindAll(z=>z.Stop);
            foreach(var a in stops){
                Check(window.Contains(a.box),what+" outside: "+a.name);
                foreach(var b in stops)Check(a==b||!Rectangle.Inflate(a.box,-2,-2).IntersectsWith(b.box),what+" overlap: "+a.name+" / "+b.name);
            }
            foreach(var z in zones)Check(window.Contains(z.box.X+z.box.Width/2,z.box.Y+z.box.Height/2),what+" text outside: "+z.name);
            if(n!=4)continue;
            for(int fps=30;fps<=240;fps++){SetCap(Knob(fps));Check(s.fps==fps,what+" slider "+fps);}
            foreach(int id in new[]{3,30,31,53}){
                InvokeItem(id);Snapshot(size,null);
                foreach(var z in zones)if(z.Stop)Check(window.Contains(z.box),what+" menu "+id+" outside: "+z.name);
                menu=0;
            }
        }
        Arrange(new Size(BaseW,BaseH));OpenPage(0);
    }
    void Snapshot(Size size,string file){
        using(var b=new Bitmap(size.Width,size.Height,PixelFormat.Format32bppArgb)){
            using(var ctx=Graphics.FromImage(b)){ctx.ScaleTransform(scale,scale);Preview(ctx);}
            if(file!=null)b.Save(file,ImageFormat.Png);
        }
    }
    void Check(bool success,string what){if(!success)throw new InvalidOperationException(what);}
    int AdjustFrom(int id,Keys key){focus=id;Adjust(key,false);return focus;}
    void Verify(string dir){
        string file=Path.Combine(dir,"settings-test.ini");
        if(File.Exists(file))throw new IOException("Use a fresh preview folder");
        Directory.CreateDirectory(dir);
        File.WriteAllText(file,"[PC]\r\nUILanguage=1\r\nProfile=2\r\nRussian=1\r\nTargetFPS=71\r\nVideoMode=1\r\n[Controls]\r\nGrab=2\r\n",System.Text.Encoding.ASCII);
        s=new Choices(file);s.profile=2;RefreshLibrary();
        Check(s.fps==71,"Read fps");
        InvokeItem(43);Check(s.fps==72,"Increment");
        SetCap(Start);Check(s.fps==30,"Minimum");
        SetCap(End);Check(s.fps==240,"Maximum");
        for(int i=30;i<=240;i++){SetCap(Knob(i));Check(s.fps==i,"Slider precision");}
        InvokeItem(40);Check(s.fps==Gamma.Clip(Gamma.desktopRate,30,240),"Display shortcut");
        InvokeItem(22);s.Save(file);
        Check(s.Fingerprint()==new Choices(file).Fingerprint(),"Round trip");
        Check(Gamma.Read(file,"Profile","")=="2"&&File.ReadAllText(file).Contains("Grab=2"),"Preserve profile");
        baseline=s.Fingerprint();
        previewTime=38;
        ScreenProof(dir,"play");
        foreach(int old in new[]{12,120,133,20})Check(AdjustFrom(old,Keys.Right)==old+1,"Arrow key from "+old);
        Check(AdjustFrom(22,Keys.Right)==22&&AdjustFrom(122,Keys.Down)==125&&AdjustFrom(12,Keys.End)==16,"Arrow keys at the edge");
        InvokeItem(22);InvokeItem(121);
        AdjustFrom(41,Keys.Home);Check(s.fps==30,"Slider Home");
        AdjustFrom(41,Keys.Right);Check(s.fps==31,"Slider arrow");
        InvokeItem(40);keyboard=false;
        InvokeItem(13);ScreenProof(dir,"profiles");
        InvokeItem(15);ScreenProof(dir,"awards");
        InvokeItem(14);ScreenProof(dir,"mods");
        var pack=Environment.GetEnvironmentVariable("GAMMA_VERIFY_HD");
        if(!String.IsNullOrEmpty(pack)){
            string root=Path.Combine(dir,"Mods");Directory.CreateDirectory(root);
            string list=Path.Combine(root,"enabled.txt");
            string old="# user settings\r\nCityPlugin\r\nCrimson_HD\r\nOther\r\n";
            File.WriteAllText(list,old,new System.Text.UTF8Encoding(false));
            InstallHD(root,pack);
            Check(Directory.GetFiles(root,"*.dds",SearchOption.AllDirectories).Length==386,"HD DDS");
            mods.Clear();mods.AddRange(File.ReadAllLines(list));
            hdRoot=root;CheckHD();Check(hdPresent&&hdEnabled,"Install and enable");
            ScreenProof(dir,"hd-on");
            SelectHD(root,false);
            Check(File.ReadAllText(list)==old,"Preserve third-party mod order and comments");
            mods.Clear();mods.AddRange(File.ReadAllLines(list));
            CheckHD();Check(hdPresent&&!hdEnabled,"Disable");
            ScreenProof(dir,"hd-off");
            SelectHD(root,true);SelectHD(root,true);Check(File.ReadAllLines(list).Length==10,"Idempotent");
            File.WriteAllText(Path.Combine(dir,"hd-passed.txt"),"Verified HD pack, 386 DDS, 6 groups, on/off/on, user mods retained.");
            hdRoot=null;RefreshLibrary();
        }
        InvokeItem(16);ScreenProof(dir,"settings");
        for(int j=0;j<Choices.options.Length;j++){
            int old=s.fine[j];
            InvokeItem(150+j);
            Check(s.fine[j]==(old+1)%(Choices.high[j]+1),"Fine setting "+j);
        }
        s.Save(file);
        Check(s.Fingerprint()==new Choices(file).Fingerprint(),"Fine controls persist");
        for(int n=8;n<Gamma.Width.Length;n++){
            int before=Gamma.Hz[n];Gamma.Hz[n]=60;
            InvokeItem(30);InvokeItem(101+n);Check(s.screen==n,"Panel selection");
            s.Save(file);Check(new Choices(file).screen==n,"Panel round trip");
            Gamma.Hz[n]=before;
        }
        var oldHz=(int[])Gamma.Hz.Clone();
        for(int i=1;i<Gamma.Hz.Length;++i)Gamma.Hz[i]=144;
        s.screen=17;
        InvokeItem(30);ScreenProof(dir,"ultrawide-list");
        Check(Gamma.Width[17]==3440 && Gamma.Height[17]==1440,"21:9 mode");
        Check(Gamma.Width[20]==5120 && Gamma.Height[20]==1440,"32:9 mode");
        InvokeItem(121);Check(s.screen==20,"32:9 selection");
        Array.Copy(oldHz,Gamma.Hz,oldHz.Length);
        s.screen=0;
        InvokeItem(53);ScreenProof(dir,"support");InvokeItem(9);
        InvokeItem(30);ScreenProof(dir,"screen");InvokeItem(100);
        Check(s.screen==-1,"Windowed");
        InvokeItem(31);InvokeItem(107);Check(s.scene==2,"3D choice");
        InvokeItem(3);InvokeItem(100);Check(s.lang==0,"Language");
        s.fps=240;ScreenProof(dir,"settings-en");InvokeItem(12);ScreenProof(dir,"en");
        for(int i=2;i<5;i++){s.lang=i;ScreenProof(dir,Gamma.Languages[i]);}
        s.lang=1;VerifySizes(dir);
        for(int i=0;i<Gamma.Urls.Length;i++)Check(new Uri(Gamma.Urls[i]).Scheme=="https","Non-HTTPS");
        File.WriteAllText(Path.Combine(dir,"PASSED.txt"),"211 integer rates, settings round trip, profile and key preservation, 5 languages, 7 URLs, 13 window sizes.");
    }
    [STAThread] public static int Main(string[] args){
        bool testing=args.Length==2&&args[0]=="--preview";
        try{
            Canvas.SetProcessDPIAware();Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
            using(var f=new Launcher(testing)){
                if(testing){
                    IntPtr window=f.Handle;
                    f.Verify(args[1]);
                    f.InvokeItem(5);
                    if(!f.IsDisposed)throw new InvalidOperationException("Window not released");
                }else Application.Run(f);
            }
            return 0;
        }catch(Exception e){
            if(testing)Console.Error.WriteLine(e);
            else MessageBox.Show(e.Message,"Project GAMMA",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}