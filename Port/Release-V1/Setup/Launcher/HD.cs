using System;
using System.IO;
using System.Text;
using System.Linq;
using System.Collections.Generic;
using System.IO.Compression;
using System.Windows.Forms;
using System.Net;
using System.Security.Cryptography;

partial class Launcher {
    static readonly string[] hdSets={"Manhattan_HD","Traffic_HD","Characters_HD","SkinDetail_HD","More_HD","Squad_HD"};
    const string hdZip="Project-GAMMA-v1.0.0-Optional-HD.zip";
    const string hdDigest="910423e8775d21ee6589f07d53f2604a724fe0da6905599a9e7712291aea47b6";
    const string hdLink="https://github.com/GenryTheFox0/Project-Gamma/releases/download/v1.0.0/"+hdZip;
    bool hdWork,hdPresent,hdEnabled;
    int hdPercent;
    string hdRoot;
    string HDTitle(){return L("HD-текстуры","HD textures","Texturas HD","Texturas HD","Textures HD");}
    static string HDId(string s){return s.Split('#')[0].Trim();}
    void CheckHD(){
        hdRoot=hdRoot??Gamma.PathOf("Mods");
        hdPresent=hdSets.All(id=>File.Exists(Path.Combine(hdRoot,id,"mod.json")) &&
                              Directory.Exists(Path.Combine(hdRoot,id,"game","GammaHD")));
        hdEnabled=hdPresent&&hdSets.All(id=>mods.Any(m=>HDId(m)==id));
    }
    void PaintHD(){
        const int x=685,y=496,w=346,h=78;
        bool hot=Hot(145,x,y,w,h);
        Box(hot?Over:Card,x,y,w,h,7);
        Label(HDTitle(),706,y+3,218,40,22,Paper,true);
        string sub=hdWork?hdPercent+"%":hdPresent?
          L("Город, транспорт, персонажи","City, traffic, characters","Ciudad, coches, personajes","Cidade, carros, personagens","Ville, voitures, personnages"):
          L("Скачать и установить","Download and install","Descargar e instalar","Baixar e instalar","Télécharger et installer");
        Label(sub,706,y+37,243,29,16,Mid);
        if(hdWork){Box(Lime,x+12,y+71,(w-24)*hdPercent/100,3,1);}
        else if(hdPresent){
            Box(hdEnabled?Lime:C(0x536060),950,y+23,61,32,16);
            Dot(hdEnabled?Ink:Paper,hdEnabled?995:966,y+39,11);
        }else Label("HD  ↓",954,y+6,64,62,18,Lime,true,1);
    }
    static void CheckReal(string path){
        if((File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)throw new IOException("Unexpected link in Mods.");
    }
    // Preserve unrelated IDs, comments, relative order and individually installed mods.
    static void SelectHD(string root,bool enable){
        CheckReal(root);
        var list=Path.Combine(root,"enabled.txt");
        var utf=new UTF8Encoding(false,true);
        bool exists=File.Exists(list);
        if(exists){CheckReal(list);if(new FileInfo(list).Length>1048576)throw new InvalidDataException("Mod list too large.");}
        string[] old=exists?File.ReadAllLines(list,utf):new string[0];
        var lines=old.Where(line=>!hdSets.Contains(HDId(line))).ToList();
        if(enable)lines.InsertRange(0,hdSets);
        string temp=Path.Combine(root,".switch-"+Guid.NewGuid().ToString("N")+".tmp");
        try{
            File.WriteAllLines(temp,lines,utf);
            if(exists){
                if(!File.ReadAllLines(list,utf).SequenceEqual(old))throw new IOException("Mod list changed. Refresh and retry.");
                File.Replace(temp,list,null);
            }else File.Move(temp,list);
        }finally{if(File.Exists(temp))File.Delete(temp);}
    }
    static void InstallHD(string root,string zip){
        Directory.CreateDirectory(root);
        CheckReal(root);
        foreach(var id in hdSets)if(Directory.Exists(Path.Combine(root,id)))throw new IOException("HD folder already exists. Keep your copy or move it first. "+id);
        string stage=Path.Combine(root,".hd-"+Guid.NewGuid().ToString("N"));
        var moved=new List<string>();
        var paths=new List<string>();
        var dirs=new HashSet<string>();
        try{
            using(var file=new FileStream(zip,FileMode.Open,FileAccess.Read,FileShare.Read)){
                using(var hash=SHA256.Create()){
                    var actual=BitConverter.ToString(hash.ComputeHash(file)).Replace("-","");
                    if(!actual.Equals(hdDigest,StringComparison.OrdinalIgnoreCase))throw new InvalidDataException("HD pack checksum failed.");
                }
                file.Position=0;
                using(var archive=new ZipArchive(file,ZipArchiveMode.Read,false)){
                    if(archive.Entries.Count!=392)throw new InvalidDataException("Incomplete pack.");
                    long length=0;
                    foreach(var e in archive.Entries){
                        var t=e.FullName.Split('/');
                        if(t.Length<3||t[0]!="Mods"||!hdSets.Contains(t[1])||
                          !(t.Length==3&&t[2]=="mod.json"||t.Length==5&&t[2]=="game"&&t[3]=="GammaHD"&&
                            System.Text.RegularExpressions.Regex.IsMatch(t[4],"^[a-f0-9]{16}\\.dds$")))throw new InvalidDataException("Invalid HD entry.");
                        if((length+=e.Length)>461373440L)throw new InvalidDataException("Invalid HD size.");
                        string dest=Path.Combine(stage,String.Join("/",t.Skip(1).ToArray()));
                        var folder=Path.GetDirectoryName(dest);
                        Directory.CreateDirectory(folder);
                        for(string d=folder;d.Length>=stage.Length;d=Path.GetDirectoryName(d))dirs.Add(d);
                        using(var src=e.Open())using(var dst=new FileStream(dest,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                            paths.Add(dest);src.CopyTo(dst);
                        }
                    }
                }
            }
            foreach(string id in hdSets){
                Directory.Move(Path.Combine(stage,id),Path.Combine(root,id));moved.Add(id);
            }
            SelectHD(root,true);
        }catch{
            for(int i=moved.Count-1;i>=0;i--){
                string id=moved[i];Directory.Move(Path.Combine(root,id),Path.Combine(stage,id));
            }
            throw;
        }finally{
            foreach(string path in paths)if(File.Exists(path))File.Delete(path);
            foreach(string path in dirs.OrderByDescending(s=>s.Length))if(Directory.Exists(path))Directory.Delete(path,false);
        }
    }
    void ChangeHD(){
        if(hdWork||proof)return;
        if(active!=IntPtr.Zero||Gamma.GameWindow()!=IntPtr.Zero){
            Toast(L("Сначала закрой игру.","Close the game first.","Cierra el juego primero.","Feche o jogo primeiro.","Fermez d’abord le jeu."));return;
        }
        RefreshLibrary();
        if(hdPresent){SelectHD(hdRoot,!hdEnabled);RefreshLibrary();Invalidate();return;}
        string local=Gamma.PathOf(hdZip);
        bool offline=File.Exists(local);
        string note=offline?
          L("Установить HD из ZIP в папке игры?","Install HD from the local ZIP?","¿Instalar el ZIP local?","Instalar o ZIP local?","Installer le ZIP local ?"):
          L("Скачать HD-пак с GitHub и включить его? Нужно 1 ГБ свободного места.","Download and enable the HD pack from GitHub? Allow 1 GB of free space.","¿Descargar y activar el paquete HD de GitHub? Reserva 1 GB.","Baixar e ativar o pacote HD do GitHub? Reserve 1 GB.","Télécharger le pack HD depuis GitHub et l’activer ? Prévoyez 1 Go.");
        if(MessageBox.Show(this,note,HDTitle(),MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes)return;
        hdWork=true;hdPercent=0;Invalidate();
        string root=hdRoot;
        var worker=new System.ComponentModel.BackgroundWorker();
        worker.WorkerReportsProgress=true;
        worker.ProgressChanged+=(o,e)=>{hdPercent=e.ProgressPercentage;Invalidate();};
        worker.DoWork+=(o,e)=>{
            string zip=offline?local:Path.GetTempFileName();
            try{
                if(!offline){
                    ServicePointManager.SecurityProtocol|=SecurityProtocolType.Tls12;
                    var req=(HttpWebRequest)WebRequest.Create(hdLink);
                    req.UserAgent="Project-GAMMA-Launcher/1.0";req.Timeout=60000;
                    using(var response=req.GetResponse())using(var stream=response.GetResponseStream())
                    using(var fs=new FileStream(zip,FileMode.Create,FileAccess.Write,FileShare.None)){
                        byte[] b=new byte[131072];int n,prev=-1;
                        while((n=stream.Read(b,0,b.Length))>0){
                            fs.Write(b,0,n);
                            if(fs.Length>480000000L)throw new InvalidDataException("HD download size");
                            var v=response.ContentLength>0?(int)Math.Min(92,92*fs.Length/response.ContentLength):0;
                            if(v!=prev){worker.ReportProgress(v);prev=v;}
                        }
                    }
                }
                worker.ReportProgress(94);
                if(Gamma.GameWindow()!=IntPtr.Zero)throw new IOException("Close the game and retry.");
                InstallHD(root,zip);
            }finally{if(!offline&&File.Exists(zip))File.Delete(zip);}
        };
        worker.RunWorkerCompleted+=(o,e)=>{
            hdWork=false;RefreshLibrary();Invalidate();
            if(e.Error!=null)MessageBox.Show(this,e.Error.Message+Environment.NewLine+hdZip,HDTitle(),MessageBoxButtons.OK,MessageBoxIcon.Warning);
            else Toast(L("HD-текстуры включены.","HD textures enabled.","Texturas HD activadas.","Texturas HD ativadas.","Textures HD activées."));
            worker.Dispose();
        };
        worker.RunWorkerAsync();
    }
    protected override void OnFormClosing(FormClosingEventArgs e){
        if(hdWork&&e.CloseReason==CloseReason.UserClosing){e.Cancel=true;Toast(HDTitle()+"  "+hdPercent+"%");return;}
        base.OnFormClosing(e);
    }
}
