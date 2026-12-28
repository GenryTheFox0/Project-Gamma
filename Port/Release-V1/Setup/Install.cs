using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Drawing;
using System.Security.Cryptography;
using System.Threading.Tasks;
using System.Runtime.InteropServices;
using System.IO.Compression;
using System.Windows.Forms;
using System.Reflection;
using System.Collections.Generic;
[assembly:AssemblyTitle("Project GAMMA 1.0.0 Update")]
[assembly:AssemblyVersion("1.0.0.0")]
sealed class Community : Form {
    [DllImport("msdelta.dll",CharSet=CharSet.Unicode,SetLastError=true,ExactSpelling=true)]
    [return:MarshalAs(UnmanagedType.Bool)] static extern bool ApplyDeltaW(long flags,string src,string delta,string dest);
    static readonly bool ru=System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName=="ru";
    static string T(string r,string e){return ru?r:e;}
    static string Sha(string p){
        using(var file=File.OpenRead(p))using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(file)).Replace("-","").ToLowerInvariant();
    }
    static string Local(string root,string relative){
        string p=Path.GetFullPath(Path.Combine(root,relative.Replace('/','\\')));
        if(!p.StartsWith(root.TrimEnd('\\')+"\\",StringComparison.OrdinalIgnoreCase)||p.Length>245||relative.Contains(":"))
            throw new IOException("Invalid or too long path "+relative);
        return p;
    }
    static void Check(string p,string hash){
        if(!File.Exists(p)||Sha(p)!=hash)throw new IOException(T("Нужен исходный файл Beta 4 v0.4.7 — ","Expected the original Beta 4 v0.4.7 file — ")+p);
    }
    static void NoLinks(string path){
        if(File.Exists(path)&&(File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)throw new IOException(path);
        for(var di=new DirectoryInfo(File.Exists(path)?Path.GetDirectoryName(path):path);di!=null;di=di.Parent)
            if(di.Exists&&(di.Attributes&FileAttributes.ReparsePoint)!=0)throw new IOException("Use a direct folder path. "+di.FullName);
    }
    static bool verify;
    static Stream Read(string name){return Assembly.GetExecutingAssembly().GetManifestResourceStream(name);}
    static void Extract(string name,string dest){
        using(var f=Read(name))using(var dst=new FileStream(dest,FileMode.CreateNew,FileAccess.Write))f.CopyTo(dst);
    }
    static string Prepare(string source,string output,Action<int,string> progress){
        source=Path.GetFullPath(source).TrimEnd('\\');output=Path.GetFullPath(output).TrimEnd('\\');
        string parent=Path.GetDirectoryName(output);
        if(string.IsNullOrEmpty(parent)||!Directory.Exists(parent)||Directory.Exists(output)||File.Exists(output)||
           output.StartsWith(source+"\\",StringComparison.OrdinalIgnoreCase)||output.Equals(source,StringComparison.OrdinalIgnoreCase))
            throw new IOException(T("Нужна новая папка вне игры. Старая установка останется на месте.","Choose a new folder outside the game. Your old installation stays in place."));
        NoLinks(parent);NoLinks(source);
        string[][] lines;
        using(var reader=new StreamReader(Read("files.tsv")))lines=reader.ReadToEnd().Split(new[]{'\n'},StringSplitOptions.RemoveEmptyEntries).Select(s=>s.TrimEnd('\r').Split('\t')).ToArray();
        long size=0;
        foreach(var row in lines){
            var p=Local(source,row[0]);if(row[3]=="optional"&&!File.Exists(p))continue;NoLinks(p);
            if(!File.Exists(p)||new FileInfo(p).Length!=long.Parse(row[1]))throw new IOException(T("Не найден файл Beta 4 — ","Missing or different Beta 4 file — ")+row[0]);
            if(row[3]=="patch")Check(p,row[2]);
            size+=long.Parse(row[1]);
        }
        if(!verify&&new DriveInfo(Path.GetPathRoot(parent)).AvailableFreeSpace<size+300000000L)throw new IOException(T("Нужно 10 ГБ свободного места.","Allow 10 GB of free space."));
        var tmp=Path.Combine(parent,".GammaV1-"+Guid.NewGuid().ToString("N"));
        if(Directory.Exists(tmp))throw new IOException(tmp);
        Directory.CreateDirectory(tmp);
        long done=0;
        foreach(var row in lines){
            var p=Local(source,row[0]);if(row[3]=="optional"&&!File.Exists(p))continue;var dest=Local(tmp,row[0]);
            Directory.CreateDirectory(Path.GetDirectoryName(dest));
            progress((int)(92*done/size),Path.GetFileName(dest));
            if(row[3]=="patch"){
                string diff=Local(tmp,row[4]);Extract(row[4],diff);Check(diff,row[5]);
                if(!ApplyDeltaW(0,p,diff,dest))throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
                Check(dest,row[6]);File.Delete(diff);
            }else{
                if(!verify){File.Copy(p,dest,false);Check(dest,row[2]);}
            }
            done+=long.Parse(row[1]);
        }
        progress(93,"Gamma SDK");
        using(var stream=Read("tools.zip"))using(var z=new ZipArchive(stream,ZipArchiveMode.Read,false)){
            foreach(var entry in z.Entries){
                string dest=Local(tmp,entry.FullName);Directory.CreateDirectory(Path.GetDirectoryName(dest));
                using(var b=entry.Open())using(var f=new FileStream(dest,FileMode.CreateNew,FileAccess.Write))b.CopyTo(f);
            }
        }
        foreach(string name in new[]{"Mods","ModProjects","Packages","Exports",@"Gamma\Saves",@"Gamma\Backups",@"Gamma\Profiles",@"Gamma\Direct\logs"})
            Directory.CreateDirectory(Local(tmp,name));
        File.WriteAllText(Local(tmp,"Mods/enabled.txt"),"",Encoding.ASCII);
        File.WriteAllText(Local(tmp,"Gamma.version"),"1.0.0\r\n",Encoding.ASCII);
        File.WriteAllText(Local(tmp,"Gamma/settings.ini"),"[PC]\r\nProfile=1\r\nRussian="+(ru?"1":"0")+"\r\nUILanguage="+(ru?"1":"0")+"\r\nGameLanguage="+(ru?"1":"0")+"\r\nTargetFPS=60\r\nVideoMode=1\r\nFullscreen=1\r\nVsync=1\r\nFilterMode=2\r\nSensitivity=150\r\nRawMouse=1\r\nConfineCursor=1\r\nTextureDetail=1\r\nBloom=0\r\nSharpen=0\r\nEdgeAA=0\r\n",Encoding.ASCII);
        NoLinks(tmp);NoLinks(parent);
        if(!Path.GetDirectoryName(Path.GetFullPath(tmp)).Equals(parent,StringComparison.OrdinalIgnoreCase)||!Path.GetFileName(tmp).StartsWith(".GammaV1-"))throw new IOException(tmp);
        if(verify){
            if(!File.Exists(Local(tmp,"Gamma/Assets/ps-prompts.bin"))||!File.Exists(Local(tmp,"SDK/addresses.bin"))||!File.Exists(Local(tmp,"SDK/Gamma SDK.exe")))
                throw new IOException("Missing SDK or PlayStation prompts");
            Directory.Delete(tmp,true);
            return "OK";
        }
        Directory.Move(tmp,output);
        progress(100,"Project GAMMA.exe");
        return output;
    }
    Label step;ProgressBar bar;Button start;bool busy;
    Community(){
        Text="Project GAMMA  /  1.0.0";ClientSize=new Size(650,338);
        BackColor=Color.FromArgb(11,19,25);ForeColor=Color.White;StartPosition=FormStartPosition.CenterScreen;
        FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;
        Font=new Font("Segoe UI",10);
        var h=new Label{Text="GAMMA   /   V1.0.0",Bounds=new Rectangle(28,22,596,45),ForeColor=Color.FromArgb(196,249,57),Font=new Font("Segoe UI",19,FontStyle.Bold)};
        var note=new Label{Text=T("Выбери Project GAMMA.exe из установленной Beta 4 v0.4.7, затем папку для новой копии. Потребуется 10 ГБ. Сохранения и моды останутся в прежней установке. Закрой игру перед копированием.","Choose Project GAMMA.exe from an installed Beta 4 v0.4.7, then select a parent folder for a new copy. Allow 10 GB. Close the game first. Saves and mods remain in the original installation."),Bounds=new Rectangle(30,81,590,96)};
        step=new Label{Bounds=new Rectangle(30,183,590,31),AutoEllipsis=true,Text=T("Готов к установке","Requires Beta 4 v0.4.7")};
        bar=new ProgressBar{Bounds=new Rectangle(30,221,590,10)};
        start=new Button{Bounds=new Rectangle(30,254,590,52),Text=T("Выбрать Beta 4","Choose Beta 4"),BackColor=h.ForeColor,ForeColor=BackColor,FlatStyle=FlatStyle.Flat,Font=new Font("Segoe UI",12,FontStyle.Bold)};
        Controls.AddRange(new Control[]{h,note,step,bar,start});
        start.Click+=async (sender,ev)=>{
            using(var src=new OpenFileDialog{Title=T("Выбери Project GAMMA.exe","Select Project GAMMA.exe"),Filter="Project GAMMA|Project GAMMA.exe"})
            using(var dst=new FolderBrowserDialog{Description=T("Где создать отдельную папку GAMMA 1.0.0?","Where should I create the GAMMA 1.0.0 folder?")}){
                if(src.ShowDialog(this)!=DialogResult.OK||dst.ShowDialog(this)!=DialogResult.OK)return;
                string a=Path.GetDirectoryName(src.FileName),b=Path.Combine(dst.SelectedPath,"GAMMA 1.0.0");
                busy=true;start.Enabled=false;
                try{
                    await Task.Run(()=>Prepare(a,b,(n,name)=>BeginInvoke(new Action(()=>{bar.Value=n;step.Text=n+"%    "+name;}))));
                    MessageBox.Show(this,T("Готово. Запусти Project GAMMA.exe в новой папке.\n","Ready. Open Project GAMMA.exe in the new folder.\n")+b,Text);
                    busy=false;Close();
                }catch(Exception ex){
                    busy=false;start.Enabled=true;step.Text=T("Копирование остановлено","Preparation stopped");
                    MessageBox.Show(this,ex.Message,Text);
                }
            }
        };
        FormClosing+=(sender,e)=>{if(busy)e.Cancel=true;};
    }
    [STAThread] static int Main(string[] args){
        if(args.Length==3&&(args[0]=="--build"||args[0]=="--verify")){
            verify=args[0]=="--verify";
            try{Prepare(args[1],args[2],(n,f)=>{});return 0;}
            catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
        }
        if(args.Length!=0)return 2;
        Application.EnableVisualStyles();Application.Run(new Community());return 0;
    }
}

