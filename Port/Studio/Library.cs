using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

internal sealed class Mod {
    public string Id,Name,Version,Author,Error,Category="";
    public int Kind {
        get{
            string all=string.Join(" ",Files).ToLowerInvariant();
            if(Regex.IsMatch(Category+" "+Id+" "+Name,@"skin|character|скин|персонаж",RegexOptions.IgnoreCase)
                ||Regex.IsMatch(all,@"skin|character|costume|персонаж"))return 1;
            if(Category=="ui"||all.Contains("ui/"))return 2;
            if(Category=="audio"||Regex.IsMatch(all,@"sound|audio|music|wavebank|fmod|\.(wav|mp3|ogg|flac)"))return 3;
            if(Category.StartsWith("texture")||Regex.IsMatch(all,@"texture|texstrea|\.(dds|png|tga)"))return 4;
            return 5;
        }
    }
    public int Priority;
    public bool On {get{return Priority>0;}}
    public List<string> Files=new List<string>(), Pictures=new List<string>();
    public List<string[]> Conflicts=new List<string[]>();
}

internal sealed class Library {
    public static readonly string Root=AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
    public static readonly string Mods=Path.Combine(Root,"Mods"), Program=Path.Combine(Root,@"Gamma\Direct\GAMMA.exe");
    static readonly string Order=Path.Combine(Mods,"enabled.txt");
    public readonly List<Mod> Items=new List<Mod>();
    static readonly StringComparer CI=StringComparer.OrdinalIgnoreCase;
    readonly List<string> ids=new List<string>(), lines=new List<string>();
    static readonly UTF8Encoding utf8=new UTF8Encoding(false,true);
    static readonly Regex Good=new Regex(@"\A[A-Za-z0-9_-]{1,48}\z");
    static readonly Regex Device=new Regex(@"\A(CON|AUX|PRN|NUL|COM[0-9]|LPT[0-9])\z",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    public static bool Valid(string s){return Good.IsMatch(s)&&!Device.IsMatch(s);}
    public static string Folder(Mod m){return Path.Combine(Mods,m.Id);}
    [StructLayout(LayoutKind.Sequential)]struct FileInfoWin{
        public uint attr,ct1,ct2,access1,access2,write1,write2,volume,sizeHigh,sizeLow,links,idx1,idx2;
    }
    [DllImport("kernel32",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern SafeFileHandle CreateFile(string path,uint access,uint share,IntPtr security,uint disposition,uint flags,IntPtr tpl);
    [DllImport("kernel32")]static extern bool GetFileInformationByHandle(SafeFileHandle h,out FileInfoWin info);
    // Pin each directory while visiting its children. No reparse traversal.
    public static SafeFileHandle Pin(string path,bool dir=true,bool allowReadOnlyHardlinks=false){
        SafeFileHandle h=CreateFile(path,dir?128u:0x80000000u,1,IntPtr.Zero,3,0x02200000,IntPtr.Zero);
        FileInfoWin st;
        if(h.IsInvalid||!GetFileInformationByHandle(h,out st)||(st.attr&0x440)!=0||
           ((st.attr&16)!=0)!=dir||(!dir&&!allowReadOnlyHardlinks&&st.links!=1)){
            h.Dispose();throw new IOException(Language.Pick("Недоступный файл или ссылка — ","File or link unavailable — ")+Path.GetFileName(path));
        }
        return h;
    }
    static string Read(string path){
        using(var h=Pin(path,false))using(var stream=new FileStream(h,FileAccess.Read)){
            if(stream.Length>65536)throw new IOException(Language.Pick("Файл больше 64 КБ — ","File exceeds 64 KB — ")+Path.GetFileName(path));
            using(var sr=new StreamReader(stream,utf8,false))return sr.ReadToEnd().TrimStart('\uFEFF');
        }
    }
    static string Field(Dictionary<string,object> d,string name,string fallback){
        object obj;
        if(!d.TryGetValue(name,out obj)||!(obj is string))return fallback;
        string s=((string)obj).Trim();
        if(s.Length<1||s.Length>128||s.Any(char.IsControl))return fallback;
        return s;
    }
    static void Gather(Mod m,string path,string relative,int depth,ref int count){
        if(depth>24)throw new IOException(Language.Pick("Слишком глубокая вложенность","Too many nested folders"));
        using(Pin(path)){
            foreach(var p in Directory.EnumerateFileSystemEntries(path)){
                if(++count>8192)throw new IOException(Language.Pick("Более 8192 элементов","More than 8,192 entries"));
                string file=Path.GetFileName(p), name=relative+"/"+file;
                if((File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)throw new IOException(Language.Pick("Ссылка в моде","Mod contains a link"));
                if(Directory.Exists(p)){
                    if(relative=="ui")throw new IOException(Language.Pick("Лишняя папка в ui","Unexpected subfolder in ui"));
                    Gather(m,p,name,depth+1,ref count);
                }else using(Pin(p,false)){
                    if(relative=="ui"){
                        if(file!="Title.png"&&file!="Loading.png")throw new IOException(Language.Pick("Неизвестный ресурс ui","Unknown UI resource"));
                        m.Pictures.Add(file);
                    }else if(!Regex.IsMatch(file,@"\.(arc|ind|bin|usm|dat|txt|json|csv|tsv|xml|ini|cfg|dds|png|tga|wav|ogg|flac|mp3)\z",RegexOptions.IgnoreCase)||
                        CI.Equals(file,"settings.ini"))throw new IOException(Language.Pick("Недопустимый файл — ","Unsupported file — ")+file);
                    m.Files.Add(name);
                }
            }
        }
    }
    static Mod Load(string dir){
        string id=Path.GetFileName(dir);
        var m=new Mod{Id=id,Name=id,Version="—",Author=Language.Pick("Не указан","Unknown")};
        try{
            using(Pin(dir)){
                var json=Path.Combine(dir,"mod.json");
                if(File.Exists(json)){
                    var d=new JavaScriptSerializer{MaxJsonLength=65536,RecursionLimit=12}.Deserialize<Dictionary<string,object>>(Read(json));
                    if(d==null||!CI.Equals(id,Field(d,"id","")))throw new IOException(Language.Pick("Проверь id в mod.json","Check the ID in mod.json"));
                    m.Name=Field(d,"name",id);m.Author=Field(d,"author",m.Author);m.Version=Field(d,"version",m.Version);
                    m.Category=Field(d,"category","").ToLowerInvariant();
                }
                int count=0;
                foreach(var k in new[]{"game","ui"}){
                    var folder=Path.Combine(dir,k);
                    if(Directory.Exists(folder))Gather(m,folder,k,0,ref count);
                }
                if(m.Files.Count==0)throw new IOException(Language.Pick("Нет ресурсов game или ui","Missing game or ui assets"));
                m.Pictures.Sort((a,b)=>-CI.Compare(a,b));m.Files.Sort(CI);
                var preview=Path.Combine(dir,"preview.png");
                if(File.Exists(preview))using(Pin(preview,false))m.Pictures.Insert(0,"preview.png");
            }
        }catch(Exception e){m.Error=e.Message;m.Pictures.Clear();m.Files.Clear();}
        return m;
    }
    string initial="";
    static string Name(string line){return line.Split('#')[0].Trim(' ','\t','\r');}
    public void Scan(){
        Items.Clear();lines.Clear();ids.Clear();initial="";
        using(Pin(Root)){
            if(!Directory.Exists(Mods))return;
            using(Pin(Mods)){
                if(File.Exists(Order)){
                    initial=Read(Order);
                    foreach(var raw in initial.TrimEnd('\n').Split('\n')){
                        string line=raw.TrimEnd('\r'),id=Name(line);
                        if(line!=""||initial!="")lines.Add(line);
                        if(!Valid(id))continue;
                        ids.RemoveAll(x=>CI.Equals(x,id));ids.Add(id);
                    }
                }
                foreach(var dir in Directory.EnumerateDirectories(Mods)){
                    if(!Valid(Path.GetFileName(dir)))continue;
                    Items.Add(Load(dir));
                }
            }
        }
        int n=0;
        foreach(var id in ids){
            var mod=Items.FirstOrDefault(x=>CI.Equals(id,x.Id));
            if(mod!=null)mod.Priority=++n;
        }
        Items.Sort((a,b)=>a.Priority!=b.Priority?b.Priority.CompareTo(a.Priority):CI.Compare(a.Name,b.Name));
        var owners=new Dictionary<string,List<Mod>>(CI);
        foreach(var m in Items)foreach(var path in m.Files){
            List<Mod> list;if(!owners.TryGetValue(path,out list))owners[path]=list=new List<Mod>();
            list.Add(m);
        }
        foreach(var kv in owners){
            var active=kv.Value.Where(x=>x.On).ToList();
            if(active.Count==0)continue;
            foreach(var m in kv.Value){
                var other=active.FirstOrDefault(x=>x!=m);
                if(other==null)continue;
                m.Conflicts.Add(new[]{kv.Key,(!m.On?Language.Pick("Совпадает с ","Also used by "):m.Priority>other.Priority?Language.Pick("Выше ","Overrides "):Language.Pick("Уступает ","Overridden by "))+other.Name});
            }
        }
    }
    public void Change(Mod m,int direction){
        using(Pin(Root))using(Pin(Mods)){
            if((File.Exists(Order)?Read(Order):"")!=initial)throw new IOException(Language.Pick("Список изменился. Обнови его.","Load order changed. Refresh and try again."));
            int from=ids.FindIndex(x=>CI.Equals(x,m.Id));
            if(direction==0&&from<0){
                var fresh=Load(Folder(m));if(fresh.Error!=null)throw new IOException(fresh.Error);
                ids.Add(m.Id);
            }else if(direction==0)ids.RemoveAt(from);
            else{
                int index=Items.IndexOf(m)-direction;
                if(from<0||index<0||index>=Items.Count||!Items[index].On)return;
                int dest=ids.FindIndex(x=>CI.Equals(x,Items[index].Id));
                ids[from]=ids[dest];ids[dest]=m.Id;
            }
            // Keep standalone comments. Carry an inline note with its ID.
            var result=new List<string>();
            var notes=new Dictionary<string,string>(CI);
            foreach(string line in lines){
                string id=Name(line);
                if(!Valid(id)){result.Add(line);continue;}
                int hash=line.IndexOf('#');
                if(hash<0)continue;
                if(notes.ContainsKey(id))result.Add(notes[id]);
                if(!ids.Contains(id,CI))result.Add(line.Substring(hash));
                else notes[id]=line.Substring(hash);
            }
            result.AddRange(ids.Select(id=>id+(notes.ContainsKey(id)?"  "+notes[id]:"")));
            byte[] data=utf8.GetBytes(string.Join("\n",result)+(result.Count>0?"\n":""));
            if(data.Length>65536)throw new IOException(Language.Pick("Список больше 64 КБ","Load order exceeds 64 KB"));
            var tmp=Order+"."+Guid.NewGuid().ToString("N")+".tmp";
            using(var f=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){f.Write(data,0,data.Length);f.Flush(true);}
            try{if(File.Exists(Order))File.Replace(tmp,Order,null);else File.Move(tmp,Order);}
            finally{if(File.Exists(tmp))File.Delete(tmp);}
        }
    }
}
