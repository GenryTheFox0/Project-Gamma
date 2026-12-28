using System;
using System.IO;
using System.Diagnostics;
using System.Text;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using System.Drawing;

internal static class Gamma {
    internal const string Version="0.4.7  TEST";
    internal static readonly string Root=AppDomain.CurrentDomain.BaseDirectory;
    internal static string PathOf(string name){return System.IO.Path.Combine(Root,name);}
    internal static readonly string Game=PathOf(@"Gamma\Direct\GAMMA.exe");
    internal static readonly string Config=PathOf(@"Gamma\settings.ini");
    internal static readonly string[] Sites={"Discord","Telegram","GitHub","Boosty","DonationAlerts","DonatePay","Patreon"};
    internal static readonly string[] Urls={
        "https://discord.gg/T2Y2PwAuz7","https://t.me/teamgenrythefox","https://github.com/GenryTheFox0/Project-Gamma",
        "https://boosty.to/genrythefox","https://www.donationalerts.com/r/genrythefoxmax",
        "https://donatepay.ru/don/1411886","https://www.patreon.com/cw/GenryTheFox"
    };
    internal static readonly string[] Keys={"d3d12","d3d11","vulkan"};
    internal static readonly string[] Renderers={"DirectX 12","DirectX 11","Vulkan"};
    internal static readonly int[] Width={0,1280,1600,1920,2048,2560,3840,7680,1280,1440,1680,1920,2560,2880,3200,3840};
    internal static readonly int[] Height={0,720,900,1080,1080,1440,2160,4320,800,900,1050,1200,1600,1800,2000,2400};
    internal static readonly int[] Order={5,4,6,3,7,0,1,2};
    internal static readonly string[] Scene={"1280 × 720","1920 × 1080","2560 × 1440","960 × 540","854 × 480","640 × 360","800 × 600","1024 × 768"};
    internal static readonly string[] Languages={"EN","RU","ES","PT","FR"};
    internal static readonly int[] Hz=new int[Width.Length];
    internal static int desktopX,desktopY,desktopRate=60;
    internal static int Clip(int value,int lo,int hi){return Math.Max(lo,Math.Min(hi,value));}
    [DllImport("kernel32",CharSet=CharSet.Unicode)] static extern uint GetPrivateProfileString(string sec,string key,string def,StringBuilder data,uint size,string file);
    [DllImport("kernel32",CharSet=CharSet.Unicode,SetLastError=true)] static extern bool WritePrivateProfileString(string section,string key,string value,string file);
    [DllImport("user32",CharSet=CharSet.Unicode)] static extern bool EnumDisplaySettingsW(string name,int index,IntPtr mode);
    [DllImport("user32.dll")] internal static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] internal static extern bool SetForegroundWindow(IntPtr hwnd);
    [DllImport("user32.dll")] internal static extern bool ShowWindow(IntPtr h,int mode);
    [DllImport("user32.dll")] internal static extern bool ReleaseCapture();
    [DllImport("user32.dll")] internal static extern IntPtr SendMessage(IntPtr h,uint msg,IntPtr w,IntPtr l);
    internal static void Displays(){
        Array.Clear(Hz,0,Hz.Length);
        var mem=Marshal.AllocHGlobal(220);
        try{
            for(int i=-1;i<8192;i++){
                Marshal.WriteInt16(mem,68,220);Marshal.WriteInt16(mem,70,0);
                if(!EnumDisplaySettingsW(null,i,mem)){if(i<0)continue;break;}
                int x=Marshal.ReadInt32(mem,172),y=Marshal.ReadInt32(mem,176),hz=Marshal.ReadInt32(mem,184);
                if(i<0){desktopX=x;desktopY=y;desktopRate=hz>1?hz:60;continue;}
                if(Marshal.ReadInt32(mem,168)!=32||(Marshal.ReadInt32(mem,180)&2)!=0)continue;
                for(int n=1;n<Width.Length;n++)if(Width[n]==x&&Height[n]==y)Hz[n]=Math.Max(Hz[n],Math.Max(1,hz));
            }
        }finally{Marshal.FreeHGlobal(mem);}
    }
    internal static string Read(string path,string key,string fallback){
        var b=new StringBuilder(160);GetPrivateProfileString("PC",key,fallback,b,160,path);return b.ToString();
    }
    internal static int Number(string path,string key,int fallback,int hi){
        int n;if(!Int32.TryParse(Read(path,key,""),out n)||n<0||n>hi)return fallback;return n;
    }
    internal static void Write(string path,string key,object value){
        if(!WritePrivateProfileString("PC",key,value.ToString(),path))throw new IOException("Cannot write "+key);
    }
    internal static IntPtr GameWindow(){
        foreach(var p in Process.GetProcessesByName("GAMMA")){
            using(p)try{
                if(String.Equals(p.MainModule.FileName,Game,StringComparison.OrdinalIgnoreCase))return p.MainWindowHandle==IntPtr.Zero?new IntPtr(-1):p.MainWindowHandle;
            }catch(InvalidOperationException){}catch(System.ComponentModel.Win32Exception){}
        }
        return IntPtr.Zero;
    }
    internal static void OpenSite(int n){
        if(n<0||n>=Urls.Length)throw new ArgumentOutOfRangeException();
        Uri u=new Uri(Urls[n]);if(u.Scheme!=Uri.UriSchemeHttps)throw new InvalidOperationException();
        Process.Start(new ProcessStartInfo(u.AbsoluteUri){UseShellExecute=true});
    }
}
internal sealed class Choices {
    internal int fps,renderer,screen,scene,lang,profile,volume;
    internal bool music;
    internal static readonly string[] options={"TextureDetail","Bloom","Sharpen","EdgeAA","RawMouse","ConfineCursor"};
    internal static readonly int[] high={2,3,3,2,1,1};
    internal readonly int[] fine={1,0,0,0,1,1};
    internal bool sync;
    internal Choices(string file){
        for(int i=0;i<options.Length;i++)fine[i]=Gamma.Number(file,options[i],fine[i],high[i]);
        fps=Gamma.Clip(Gamma.Number(file,"TargetFPS",60,240),30,240);
        scene=Gamma.Number(file,"VideoMode",1,7);
        lang=Gamma.Number(file,"UILanguage",Gamma.Number(file,"Russian",1,1),4);
        renderer=Math.Max(0,Array.IndexOf(Gamma.Keys,Gamma.Read(file,"GraphicsAPI","d3d12").ToLowerInvariant()));
        screen=Gamma.Number(file,"ScreenMode",0,Gamma.Width.Length-1);
        if(screen>0&&Gamma.Hz[screen]==0)screen=0;
        if(Gamma.Number(file,"Fullscreen",1,1)==0)screen=-1;
        profile=Math.Max(1,Gamma.Number(file,"Profile",1,6));
        volume=Gamma.Number(file,"LauncherVolume",22,100);
        music=Gamma.Number(file,"LauncherMusic",1,1)!=0;
        sync=Gamma.Number(file,"Vsync",1,1)==1;
    }
    internal string Fingerprint(){return String.Join("/",fps,renderer,screen,scene,lang,sync,profile,String.Join(",",fine));}
    internal void Save(string path){
        if(fps<30||fps>240||renderer<0||renderer>2||scene<0||scene>7||lang<0||lang>4||screen< -1||screen>=Gamma.Width.Length||
           (screen>0&&Gamma.Hz[screen]==0))throw new InvalidDataException("Profile");
        string dir=Path.GetDirectoryName(path);
        string tmp=Path.Combine(dir,".launcher-"+Guid.NewGuid().ToString("N")+".tmp");
        using(var lease=new FileStream(Path.Combine(dir,".GammaPC-session.lock"),FileMode.CreateNew,
                                 FileAccess.ReadWrite,FileShare.None,4096,FileOptions.DeleteOnClose)){
            if(File.Exists(path))File.Copy(path,tmp,false);
            else File.WriteAllText(tmp,"[PC]\r\n",Encoding.ASCII);
            Gamma.Write(tmp,"Profile",profile);Gamma.Write(tmp,"TargetFPS",fps);Gamma.Write(tmp,"GraphicsAPI",Gamma.Keys[renderer]);
            Gamma.Write(tmp,"ScreenMode",Math.Max(0,screen));Gamma.Write(tmp,"Fullscreen",screen<0?0:1);
            Gamma.Write(tmp,"VideoMode",scene);Gamma.Write(tmp,"Vsync",sync?1:0);Gamma.Write(tmp,"UILanguage",lang);
            for(int i=0;i<options.Length;i++)Gamma.Write(tmp,options[i],fine[i]);
            var proof=new Choices(tmp);
            if(proof.Fingerprint()!=Fingerprint())throw new InvalidDataException("Could not verify settings");
            if(File.Exists(path))File.Replace(tmp,path,null);else File.Move(tmp,path);
        }
    }
}
