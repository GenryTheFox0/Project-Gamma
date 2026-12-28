using System;
using System.IO;
using System.Net;
using System.ComponentModel;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Linq;

internal sealed class UpdateChannel {
    public sealed class Release {public string tag_name{get;set;}public bool draft{get;set;} public Asset[] assets{get;set;} }
    public sealed class Asset {public string name{get;set;}public string browser_download_url{get;set;}}
    public sealed class Offer {public Version version;public string exe,signature;}
    static readonly Version current=new Version(VersionInfo.Number);
    public static string Repository(){
        string path=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Gamma","releases.txt");
        string repo=File.Exists(path)?File.ReadAllText(path).Trim():VersionInfo.Repo;
        if(!Regex.IsMatch(repo,@"^[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}$"))throw new FormatException("Invalid GitHub channel.");
        return repo;
    }
    public static Offer Choose(string json,string repo){
        var list=new JavaScriptSerializer{MaxJsonLength=4194304}.Deserialize<Release[]>(json);
        Offer best=null;
        foreach(var rel in list){
            if(rel==null || rel.draft || rel.assets==null || rel.tag_name==null || !Regex.IsMatch(rel.tag_name,@"^v?\d+\.\d+\.\d+$"))continue;
            Version version;if(!Version.TryParse(rel.tag_name.TrimStart('v'),out version)||version<=current||(best!=null&&version<=best.version))continue;
            string baseUrl="https://github.com/"+repo+"/releases/download/"+rel.tag_name+"/"+VersionInfo.Asset;
            if(rel.assets.Any(a=>a!=null&&a.name==VersionInfo.Asset&&a.browser_download_url==baseUrl)&&
               rel.assets.Any(a=>a!=null&&a.name==VersionInfo.Asset+".sig"&&a.browser_download_url==baseUrl+".sig"))
               best=new Offer{version=version,exe=baseUrl,signature=baseUrl+".sig"};
        }
        return best;
    }
    static void Download(string url,Stream dest,int max,CancellationToken cancel,Action<int> progress){
        ServicePointManager.SecurityProtocol=SecurityProtocolType.Tls12;
        var uri=new Uri(url);
        for(int hops=0;hops<5;hops++){
            cancel.ThrowIfCancellationRequested();
            string host=uri.DnsSafeHost.ToLowerInvariant();
            if(uri.Scheme!="https" || !uri.IsDefaultPort || uri.UserInfo!="" ||
               !(host=="api.github.com"||host=="github.com"||host.EndsWith(".githubusercontent.com",StringComparison.Ordinal)))
                throw new InvalidDataException("Invalid origin");
            var req=(HttpWebRequest)WebRequest.Create(uri);
            req.Timeout=16000;req.ReadWriteTimeout=20000;req.UserAgent="Project-Gamma/"+VersionInfo.Number;
            req.AllowAutoRedirect=false;req.UseDefaultCredentials=false;
            using(cancel.Register(()=>req.Abort()))
            using(var answer=(HttpWebResponse)req.GetResponse()){
                if((int)answer.StatusCode>=300&&(int)answer.StatusCode<=399){
                    uri=new Uri(uri,answer.Headers["Location"]);continue;
                }
                if(answer.StatusCode!=HttpStatusCode.OK||answer.ContentLength>max)throw new InvalidDataException("Invalid length");
                byte[] buf=new byte[65536];int n,received=0;
                using(var input=answer.GetResponseStream()){
                    while((n=input.Read(buf,0,buf.Length))>0){
                        cancel.ThrowIfCancellationRequested();received+=n;
                        if(received>max)throw new InvalidDataException("Too large");
                        dest.Write(buf,0,n);
                        if(progress!=null && answer.ContentLength>0)progress((int)(received*100L/answer.ContentLength));
                    }
                }
                if(answer.ContentLength>=0&&answer.ContentLength!=received)throw new InvalidDataException("Interrupted");
                return;
            }
        }
        throw new IOException("Too many redirects");
    }
    static string Read(string url,int max,CancellationToken token){
        using(var m=new MemoryStream()){Download(url,m,max,token,null);return Encoding.UTF8.GetString(m.ToArray());}
    }
    public static Offer Check(CancellationToken token){
        string repo=Repository();
        try{
            string tag=Read("https://raw.githubusercontent.com/"+repo+"/main/update-channel.txt",160,token).Trim();
            if(!Regex.IsMatch(tag,@"^v\d+\.\d+\.\d+$"))throw new InvalidDataException("Invalid update channel");
            var version=new Version(tag.Substring(1));
            if(version<=current)return null;
            string link="https://github.com/"+repo+"/releases/download/"+tag+"/"+VersionInfo.Asset;
            return new Offer{version=version,exe=link,signature=link+".sig"};
        }catch(WebException e){
            if(e.Response!=null)e.Response.Close();
            token.ThrowIfCancellationRequested();
        }
        try{return Choose(Read("https://api.github.com/repos/"+repo+"/releases?per_page=30",4194304,token),repo);}
        catch(WebException err){
            var response=err.Response as HttpWebResponse;
            if(response!=null&&response.StatusCode==HttpStatusCode.NotFound){response.Close();throw new FileNotFoundException("Release channel");}
            throw;
        }
    }
    public static void Verify(Stream file,string signature,Version expected){
        string[] lines=signature.Replace("\r","").Trim().Split('\n');
        if(lines.Length!=4||lines[0]!="GAMMA-UPDATE/1"||lines[1]!=expected.ToString())throw new CryptographicException("Invalid version");
        using(var sha=SHA256.Create()){
            file.Position=0;string hash=BitConverter.ToString(sha.ComputeHash(file)).Replace("-","");
            if(hash!=lines[2])throw new CryptographicException("Hash mismatch");
        }
        using(var key=new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("PublicKey.xml")))
        using(var rsa=new RSACryptoServiceProvider(new CspParameters(24){Flags=CspProviderFlags.CreateEphemeralKey})){
            rsa.PersistKeyInCsp=false;rsa.FromXmlString(key.ReadToEnd());
            if(!rsa.VerifyData(Encoding.ASCII.GetBytes(String.Join("\n",lines,0,3)),CryptoConfig.MapNameToOID("SHA256"),Convert.FromBase64String(lines[3])))
                throw new CryptographicException("Signature mismatch");
        }
    }
    public static string Fetch(Offer offer,CancellationToken token,Action<int> status){
        if(offer.version<=current)throw new InvalidOperationException();
        string sig=Read(offer.signature,4096,token);
        var dir=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Project Gamma","Downloads",Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);string file=Path.Combine(dir,VersionInfo.Asset);
        try{
            using(var dst=new FileStream(file,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)){
                Download(offer.exe,dst,200*1024*1024,token,status);Verify(dst,sig,offer.version);
            }
            File.WriteAllText(file+".sig",sig,Encoding.ASCII);
            return file;
        }catch{if(File.Exists(file))File.Delete(file);throw;}
    }
    public static void Apply(string file,Version version){
        using(var read=File.Open(file,FileMode.Open,FileAccess.Read,FileShare.Read)){
            Verify(read,File.ReadAllText(file+".sig"),version);
            string root=AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
            var psi=new ProcessStartInfo(file,"--upgrade \""+root+"\" "+Process.GetCurrentProcess().Id){
                UseShellExecute=false,WorkingDirectory=Path.GetDirectoryName(file)};
            using(var p=Process.Start(psi))if(p==null)throw new IOException("Update failed.");
        }
    }
}

sealed partial class Gamma {
    readonly CancellationTokenSource network=new CancellationTokenSource();
    bool checking;
    async void CheckReleases(){
        if(checking)return;
        if(FindGame()!=IntPtr.Zero){notice=T("Закрой игру перед обновлением.","Close the game before updating.");return;}
        checking=true;
        try{
            notice=T("Проверяем GitHub Releases…","Checking GitHub Releases…");Invalidate();
            var offer=await Task.Run(()=>UpdateChannel.Check(network.Token));
            if(IsDisposed)return;
            if(offer==null){notice=T("Новых подписанных сборок нет.","No newer signed builds.");return;}
            if(MessageBox.Show(this,T("Загрузить версию ","Download version ")+offer.version+T("? Лаунчер перезапустится. Сохранения останутся на месте.","? The launcher will restart. Your saves will stay in place."),"Project Gamma",MessageBoxButtons.YesNo,MessageBoxIcon.Information)!=DialogResult.Yes){notice="";return;}
            IProgress<int> progress=new Progress<int>(p=>{if(!IsDisposed){notice=T("Загрузка обновления   ","Downloading update   ")+p+"%";Invalidate();}});
            var file=await Task.Run(()=>UpdateChannel.Fetch(offer,network.Token,progress.Report));
            if(IsDisposed||network.IsCancellationRequested)return;
            if(FindGame()!=IntPtr.Zero){notice=T("Закрой игру и проверь обновления снова.","Close the game and retry.");return;}
            UpdateChannel.Apply(file,offer.version);Close();
        }catch(FileNotFoundException){notice=T("Канал релизов пока недоступен. Установлена версия ","Release channel unavailable. Installed version ")+VersionInfo.Number;}
        catch(CryptographicException){notice=T("Подпись не прошла проверку. Обновление отменено.","Signature verification failed. Update cancelled.");}
        catch(Exception){notice=T("Обновление недоступно. Файлы игры не изменены.","Update unavailable. Game files were not changed.");}
        finally{checking=false;if(!IsDisposed)Invalidate();}
    }
}
