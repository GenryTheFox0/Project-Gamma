// Project Gamma Beta 1, offline importer. Only files on the signed-off disc
// manifest can reach the game folder, and the paths come from that manifest.
using System;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Text;
using System.Collections.Generic;
using System.Reflection;
using System.Security.Cryptography;
using System.Threading;

internal sealed class Disc {
    sealed class Item {
        public string Name,Hash;
        public long Bytes;
    }
    sealed class Part {
        public long Size,Offset;
        public Func<Stream> Open;
        public bool Shared;
    }
    readonly List<Item> catalog=new List<Item>();
    readonly Dictionary<string,Part> parts=new Dictionary<string,Part>(StringComparer.OrdinalIgnoreCase);
    readonly CancellationToken cancel;
    readonly Action<int,string,string> callback;
    readonly bool en;
    readonly byte[] block=new byte[1024*1024];
    readonly string stage,game;
    long current,total;
    int visited;
    const long MaxImage=10L*1024*1024*1024;
    const string DiscFolder=@"TRG\Base\IncredibleHulk\games\incredible_hulk\game";
    public static Stream Resource(string name){
        var s=Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
        if(s==null)throw new IOException("Missing package resource "+name);
        return s;
    }
    public Disc(string staging,bool english,CancellationToken cancelToken,Action<int,string,string> progress){
        stage=staging;game=Path.Combine(stage,DiscFolder);
        en=english;cancel=cancelToken;callback=progress;
        using(var reader=new StreamReader(Resource("Disc.manifest"))){
            string line;
            while((line=reader.ReadLine())!=null){
                var fields=line.Split(new[]{' '},3);
                var item=new Item{Hash=fields[0],Bytes=long.Parse(fields[1]),Name=fields[2]};
                Normalize(item.Name);catalog.Add(item);total+=item.Bytes;
            }
        }
        if(catalog.Count!=VersionInfo.DiscFiles||catalog[0].Name!="default.xex")throw new InvalidDataException("Disc.manifest");
    }
    string T(string ru,string eng){return en?eng:ru;}
    string Normalize(string s){
        s=s.Replace('\\','/').TrimEnd('/');
        if(s.Length==0||s.Length>2048||s.Any(c=>c<32||c==':')||
           s.Split('/').Any(x=>x==""||x=="."||x==".."||x.EndsWith(" ")||x.EndsWith(".")))
            throw new InvalidDataException(T("Недопустимый путь в архиве.","Unsafe path in archive."));
        return s;
    }
    void Show(int pct,string ru,string eng,string label){
        cancel.ThrowIfCancellationRequested();callback(pct,T(ru,eng),label);
    }
    static string Canonical(string root,string relative){
        var baseDir=Path.GetFullPath(root).TrimEnd('\\')+"\\";
        string result=Path.GetFullPath(Path.Combine(baseDir,relative.Replace('/','\\')));
        if(!result.StartsWith(baseDir,StringComparison.OrdinalIgnoreCase)||result.Length>246)throw new IOException("Invalid output path / Слишком длинный путь.");
        return result;
    }
    static void CheckSpace(string folder,long bytes){
        var root=Path.GetPathRoot(folder);
        if(root.Length==3 && new DriveInfo(root).AvailableFreeSpace<bytes)
            throw new IOException("Свободное место / Free space required   "+Math.Ceiling(bytes/1073741824d)+" GB");
    }
    void Register(string key,Part p){
        key=Normalize(key);
        if(parts.ContainsKey(key))throw new InvalidDataException(T("Повторяющийся файл игры.","Duplicate game file."));
        parts.Add(key,p);
    }
    void ImportFiles(int start){
        string prefix=null;
        foreach(var kv in parts){
            if(!kv.Key.Equals("default.xex",StringComparison.OrdinalIgnoreCase)&&!kv.Key.EndsWith("/default.xex",StringComparison.OrdinalIgnoreCase))continue;
            string test=kv.Key.Substring(0,kv.Key.Length-11);
            if(!parts.ContainsKey(test+"data/xenon/index.ind"))continue;
            if(prefix!=null)throw new InvalidDataException(T("Найдено несколько игр. Выбери одну папку.","Several games found. Select a single folder."));
            prefix=test;
        }
        if(prefix==null)throw new InvalidDataException(T("Нужна версия для Xbox 360 с default.xex и data/xenon.","Select an Xbox 360 copy containing default.xex and data/xenon."));
        foreach(var item in catalog){
            Part part;
            if(!parts.TryGetValue(prefix+item.Name,out part)||part.Size!=item.Bytes)
                throw new InvalidDataException(T("Отсутствует или отличается файл "+VersionInfo.Edition+" — ","Missing or different "+VersionInfo.Edition+" file — ")+item.Name);
        }
        // Verify the exact XEX before importing assets. Stream everything in disc order.
        foreach(var item in catalog.OrderBy(i=>i.Name=="default.xex"?-1L:parts[prefix+i.Name].Offset)){
            var part=parts[prefix+item.Name];
            string dest=Canonical(game,item.Name);
            Directory.CreateDirectory(Path.GetDirectoryName(dest));
            var input=part.Open();
            try{
                if(part.Shared)input.Position=part.Offset;
                using(var output=new FileStream(dest,FileMode.CreateNew,FileAccess.Write,FileShare.None,131072,FileOptions.SequentialScan))
                using(var sha=SHA256.Create()){
                    long left=item.Bytes;
                    while(left>0){
                        cancel.ThrowIfCancellationRequested();
                        int n=input.Read(block,0,(int)Math.Min(block.Length,left));
                        if(n<=0)throw new EndOfStreamException(item.Name);
                        sha.TransformBlock(block,0,n,null,0);
                        output.Write(block,0,n);left-=n;current+=n;
                        Show(start+(int)(current*(90-start)/total),"Проверяем и копируем игру","Checking and copying game files",item.Name);
                    }
                    if(!part.Shared&&input.ReadByte()!=-1)throw new InvalidDataException(item.Name);
                    sha.TransformFinalBlock(block,0,0);
                    if(BitConverter.ToString(sha.Hash).Replace("-","")!=item.Hash)
                        throw new InvalidDataException(T("Не совпадает SHA-256. Нужна проверенная версия "+VersionInfo.Edition+". Файл — ","SHA-256 mismatch. Use the "+VersionInfo.Edition+" release. File — ")+item.Name);
                }
            }finally{if(!part.Shared)input.Dispose();}
        }
    }
    static FileStream ReadFile(string path){return new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read,131072,FileOptions.SequentialScan);}
    void Folder(string source){
        var stack=new Queue<Tuple<string,int>>();
        stack.Enqueue(Tuple.Create(source,0));
        var archives=new List<string>();
        while(stack.Count>0){
            cancel.ThrowIfCancellationRequested();
            var dir=stack.Dequeue();
            if(++visited>4096)throw new IOException(T("Выбери папку ближе к файлам игры.","Select a more specific folder."));
            if(File.Exists(Path.Combine(dir.Item1,"default.xex"))&&File.Exists(Path.Combine(dir.Item1,@"data\xenon\index.ind"))){
                foreach(var item in catalog){
                    var file=Canonical(dir.Item1,item.Name);
                    if(!File.Exists(file))continue;
                    for(var q=file;!String.Equals(q,dir.Item1,StringComparison.OrdinalIgnoreCase) && q!=null;q=Path.GetDirectoryName(q))
                        if((File.GetAttributes(q)&FileAttributes.ReparsePoint)!=0)throw new IOException("Reparse point / Ссылка в папке игры");
                    Register(item.Name,new Part{Size=new FileInfo(file).Length,Open=()=>ReadFile(file)});
                }
                ImportFiles(1);return;
            }
            if(dir.Item2>=12)continue;
            try{
                foreach(var path in Directory.EnumerateFileSystemEntries(dir.Item1)){
                    cancel.ThrowIfCancellationRequested();
                    var attrs=File.GetAttributes(path);
                    if((attrs&FileAttributes.ReparsePoint)!=0)continue;
                    if((attrs&FileAttributes.Directory)!=0){
                        if(!path.Equals(stage,StringComparison.OrdinalIgnoreCase))stack.Enqueue(Tuple.Create(path,dir.Item2+1));
                    }else if(IsImage(path)||path.EndsWith(".zip",StringComparison.OrdinalIgnoreCase))archives.Add(path);
                }
            }catch(UnauthorizedAccessException){}
        }
        if(archives.Count==1){ReadSource(archives[0]);return;}
        throw new IOException(archives.Count>1?T("Несколько архивов. Укажи нужный файл.","Several archives found. Choose one file."):T("Игра в этой папке не найдена.","No game was found in the selected folder."));
    }
    static bool IsImage(string file){return file.EndsWith(".iso",StringComparison.OrdinalIgnoreCase)||file.EndsWith(".xiso",StringComparison.OrdinalIgnoreCase);}
    void Zip(string file){
        using(var stream=ReadFile(file))
        using(var zip=new ZipArchive(stream,ZipArchiveMode.Read,false)){
            if(zip.Entries.Count>20000)throw new InvalidDataException(T("Слишком много файлов в ZIP.","Too many ZIP entries."));
            var images=new List<ZipArchiveEntry>();
            foreach(var entry in zip.Entries){
                cancel.ThrowIfCancellationRequested();
                string path=Normalize(entry.FullName);
                if(entry.Name.Length==0)continue;
                if(IsImage(path))images.Add(entry);
                var e=entry;
                Register(path,new Part{Size=e.Length,Open=()=>e.Open()});
            }
            if(parts.Keys.Any(k=>k.Equals("default.xex",StringComparison.OrdinalIgnoreCase)||k.EndsWith("/default.xex",StringComparison.OrdinalIgnoreCase))){
                ImportFiles(1);return;
            }
            if(images.Count!=1)throw new InvalidDataException(T("Нужен ZIP с одной игрой или одним ISO.","Select a ZIP containing one game or a single ISO."));
            var image=images[0];
            if(image.Length<65536||image.Length>MaxImage)throw new InvalidDataException("ISO / size");
            CheckSpace(stage,total+image.Length+268435456);
            string temp=Path.Combine(stage,"disc.tmp");
            parts.Clear();
            using(var src=image.Open())
            using(var dst=new FileStream(temp,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None,131072,FileOptions.DeleteOnClose)){
                long left=image.Length;
                while(left>0){
                    int n=src.Read(block,0,(int)Math.Min(block.Length,left));
                    if(n<=0)throw new EndOfStreamException("ISO");
                    dst.Write(block,0,n);left-=n;
                    Show((int)(35*(image.Length-left)/image.Length),"Достаём образ диска","Unpacking the disc image","ZIP  /  ISO");
                }
                if(src.ReadByte()!=-1)throw new InvalidDataException("ISO / size");
                dst.Flush();Image(dst,35);
            }
        }
    }
    byte[] ReadAt(Stream s,long at,int count){
        if(at<0||at>s.Length-count||count<0||count>8388608)throw new InvalidDataException("XDVDFS / bounds");
        var b=new byte[count];s.Position=at;
        for(int p=0;p<count;){
            int n=s.Read(b,p,count-p);if(n==0)throw new EndOfStreamException("XDVDFS");p+=n;
        }
        return b;
    }
    readonly HashSet<uint> folders=new HashSet<uint>();
    void Walk(Stream disc,long part,uint sector,uint bytes,string root,int depth){
        if(depth>16||folders.Count>=2048||!folders.Add(sector)||bytes>8388608)throw new InvalidDataException("XDVDFS / directories");
        var b=ReadAt(disc,part+sector*2048L,(int)bytes);
        var pending=new Stack<int>();pending.Push(0);
        var seen=new HashSet<int>();
        while(pending.Count>0){
            cancel.ThrowIfCancellationRequested();
            int pos=pending.Pop();
            if(!seen.Add(pos)||pos+14>b.Length||++visited>20000)throw new InvalidDataException("XDVDFS / table");
            int l=BitConverter.ToUInt16(b,pos),r=BitConverter.ToUInt16(b,pos+2);
            if(l==65535)continue;
            if(l!=0)pending.Push(l*4);if(r!=0)pending.Push(r*4);
            uint blockAt=BitConverter.ToUInt32(b,pos+4),size=BitConverter.ToUInt32(b,pos+8);
            int length=b[pos+13];if(length==0||pos+14+length>b.Length)throw new InvalidDataException("XDVDFS / name");
            string label=Encoding.GetEncoding(28591).GetString(b,pos+14,length);
            if(label.Contains("\\")||label.Contains("/"))throw new InvalidDataException("XDVDFS / path");
            string name=Normalize(root+label);
            if((b[pos+12]&16)!=0){
                if(size!=0)Walk(disc,part,blockAt,size,name+"/",depth+1);
            }else{
                long off=part+blockAt*2048L;
                if(off+size>disc.Length)throw new InvalidDataException("XDVDFS / extent");
                Register(name,new Part{Size=size,Offset=off,Shared=true,Open=()=>disc});
            }
        }
    }
    void Image(Stream disc,int start){
        if(disc.Length>MaxImage)throw new InvalidDataException("ISO / size");
        foreach(long offset in new long[]{0,0xFD90000,0x18300000,0x2080000}){
            if(offset+65564>disc.Length)continue;
            var header=ReadAt(disc,offset+65536,28);
            if(Encoding.ASCII.GetString(header,0,20)!="MICROSOFT*XBOX*MEDIA")continue;
            Walk(disc,offset,BitConverter.ToUInt32(header,20),BitConverter.ToUInt32(header,24),"",0);
            ImportFiles(start);return;
        }
        throw new InvalidDataException(T("Файл не похож на диск Xbox 360.","This is not an Xbox 360 disc image."));
    }
    void ReadSource(string source){
        if(Directory.Exists(source)){Folder(source);return;}
        if(!File.Exists(source))throw new FileNotFoundException(T("Выбери ISO, ZIP или папку с игрой.","Choose an ISO, a ZIP or a game folder."));
        if(source.EndsWith(".zip",StringComparison.OrdinalIgnoreCase))Zip(source);
        else if(IsImage(source)){using(var disc=ReadFile(source))Image(disc,1);}
        else if(Path.GetFileName(source).Equals("default.xex",StringComparison.OrdinalIgnoreCase))Folder(Path.GetDirectoryName(source));
        else throw new InvalidDataException(T("Поддерживаются ISO, XISO, ZIP и папка с игрой.","Supported inputs are ISO, XISO, ZIP and extracted game folders."));
    }
    public void Run(string source){
        Show(0,"Ищем файлы Xbox 360","Locating Xbox 360 files",VersionInfo.Edition);
        CheckSpace(stage,total+268435456);
        ReadSource(Path.GetFullPath(source));
        InstallApp(game,false);
    }
    void InstallApp(string dataPath,bool update){
        Show(update?5:91,"Устанавливаем Project Gamma","Installing Project Gamma","DirectX 12");
        using(var content=Resource("Package.zip"))
        using(var zip=new ZipArchive(content,ZipArchiveMode.Read,false)){
            foreach(var entry in zip.Entries){
                cancel.ThrowIfCancellationRequested();
                string output=Canonical(stage,Normalize(entry.FullName));
                Directory.CreateDirectory(Path.GetDirectoryName(output));
                using(var src=entry.Open())
                using(var file=new FileStream(output,FileMode.CreateNew,FileAccess.Write))src.CopyTo(file);
            }
        }
        foreach(string name in new[]{@"Gamma\Saves",@"Gamma\Backups",@"Gamma\QA","logs"})Directory.CreateDirectory(Path.Combine(stage,name));
        Show(96,"Готовим музыку из твоего диска","Preparing music from your disc","WAVEBANK.ARC");
        Music.Build(Path.Combine(dataPath,@"data\xenon\WAVEBANK.ARC"),Path.Combine(stage,@"Gamma\Assets"),cancel);
        if(en&&!update)File.WriteAllText(Path.Combine(stage,@"Gamma\settings.ini"),"[PC]\r\nRussian=0\r\n",Encoding.ASCII);
        Show(99,"Завершаем установку","Finishing setup","Project GAMMA.exe");
    }
    public static bool Installed(string folder){
        return File.Exists(Path.Combine(folder,"Gamma.version"))&&File.Exists(Path.Combine(folder,"Project GAMMA.exe"))&&File.Exists(Path.Combine(folder,DiscFolder,"default.xex"));
    }
    static void CheckFolders(string dest,string path){
        for(var f=path;!String.IsNullOrEmpty(f);f=Path.GetDirectoryName(f)){
            if((File.Exists(f)||Directory.Exists(f))&&(File.GetAttributes(f)&FileAttributes.ReparsePoint)!=0)
                throw new IOException("Reparse point / Ссылка в папке установки");
            if(f.Equals(dest,StringComparison.OrdinalIgnoreCase))return;
        }
        throw new IOException("Invalid destination");
    }
    public static void Update(string output,bool en,CancellationToken token,Action<int,string,string> report){
        string dest=Path.GetFullPath(output).TrimEnd('\\');
        if(!Installed(dest))throw new IOException(en?"Select the folder containing an installed copy of Gamma.":"Выбери папку установленной беты Gamma.");
        var old=File.ReadAllText(Path.Combine(dest,"Gamma.version")).Trim();
        if(new Version(old)>new Version(VersionInfo.Number))throw new IOException(en?"A newer version is installed.":"Уже установлена более новая версия.");
        foreach(var p in System.Diagnostics.Process.GetProcessesByName("incredible_hulk"))using(p){
            string path;try{path=p.MainModule.FileName;}catch{continue;}
            if(path.StartsWith(dest+"\\",StringComparison.OrdinalIgnoreCase))throw new IOException(en?"Close the game first.":"Сначала закрой игру.");
        }
        string parent=Path.GetDirectoryName(dest),id=Guid.NewGuid().ToString("N");
        string tmp=Path.Combine(parent,".Gamma-"+id);
        string backup=Path.Combine(dest,@"Gamma\Backups","Beta-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+"-"+id.Substring(0,6));
        CheckFolders(dest,backup);CheckSpace(dest,400L*1024*1024);
        if(Directory.Exists(tmp))throw new IOException("Temporary folder busy");
        Directory.CreateDirectory(tmp);
        try{
            var d=new Disc(tmp,en,token,report);
            foreach(var item in d.catalog.Where(x=>x.Name=="default.xex"||x.Name=="data/xenon/WAVEBANK.ARC")){
                var src=Canonical(Path.Combine(dest,DiscFolder),item.Name);CheckFolders(dest,src);
                using(var f=ReadFile(src))using(var sha=SHA256.Create()){
                    if(f.Length!=item.Bytes||BitConverter.ToString(sha.ComputeHash(f)).Replace("-","")!=item.Hash)
                        throw new IOException(en?"The disc files have changed.":"Файлы игры изменились.");
                }
            }
            d.InstallApp(Path.Combine(dest,DiscFolder),true);
            string[] files=Directory.GetFiles(tmp,"*",SearchOption.AllDirectories);
            foreach(var src in files){
                string rel=src.Substring(tmp.Length+1);
                var target=Canonical(dest,rel);CheckFolders(dest,target);
                if(!(rel.StartsWith(@"Gamma\Assets\")||rel.StartsWith(@"Gamma\Direct\")||rel=="Project GAMMA.exe"||rel=="README.txt"||rel=="Gamma.version"))throw new IOException("Update scope");
                if(File.Exists(target))using(var check=File.Open(target,FileMode.Open,FileAccess.Read,FileShare.None)){}
            }
            token.ThrowIfCancellationRequested();
            var done=new List<string>();
            try{
                foreach(string src in files.OrderBy(f=>f.EndsWith("Gamma.version")?1:0)){
                    string rel=src.Substring(tmp.Length+1);
                    string target=Canonical(dest,rel),prev=Canonical(backup,rel);
                    Directory.CreateDirectory(Path.GetDirectoryName(target));
                    if(File.Exists(target)){
                        Directory.CreateDirectory(Path.GetDirectoryName(prev));
                        File.Replace(src,target,prev);
                    }else File.Move(src,target);
                    done.Add(rel);
                }
            }catch{
                done.Reverse();
                foreach(string rel in done){
                    string target=Canonical(dest,rel),prev=Canonical(backup,rel);
                    if(File.Exists(prev))File.Replace(prev,target,null);
                    else if(File.Exists(target))File.Move(target,Canonical(tmp,rel));
                }
                throw;
            }
            report(100,en?"Update complete":"Обновление готово","Project GAMMA.exe");
        }finally{
            if(Directory.Exists(tmp)&&Path.GetDirectoryName(Path.GetFullPath(tmp))==parent&&
               Path.GetFileName(tmp)==".Gamma-"+id&&(File.GetAttributes(tmp)&FileAttributes.ReparsePoint)==0)Directory.Delete(tmp,true);
        }
    }
    public static void Install(string source,string output,bool en,CancellationToken token,Action<int,string,string> report){
        if(string.IsNullOrWhiteSpace(source)||string.IsNullOrWhiteSpace(output))throw new IOException(en?"Choose the game and destination.":"Выбери игру и папку установки.");
        string dest=Path.GetFullPath(output).TrimEnd('\\');
        string parent=Path.GetDirectoryName(dest);
        if(String.IsNullOrEmpty(parent)||dest.Length>145||File.Exists(dest))throw new IOException(en?"Choose a shorter, writable path.":"Выбери доступный путь короче 146 символов.");
        if(Directory.Exists(dest)&&((File.GetAttributes(dest)&FileAttributes.ReparsePoint)!=0||Directory.EnumerateFileSystemEntries(dest).Any()))
            throw new IOException(en?"Choose a new or empty folder. Your existing files are safe.":"Выбери новую или пустую папку. Все файлы остались на месте.");
        Directory.CreateDirectory(parent);
        string temporary=Path.Combine(parent,".Gamma-"+Guid.NewGuid().ToString("N"));
        if(Directory.Exists(temporary)||File.Exists(temporary))throw new IOException("Temporary folder busy");
        Directory.CreateDirectory(temporary);
        bool complete=false;
        try{
            new Disc(temporary,en,token,report).Run(source);
            token.ThrowIfCancellationRequested();
            if(Directory.Exists(dest)){
                if((File.GetAttributes(dest)&FileAttributes.ReparsePoint)!=0)throw new IOException("Destination is a link");
                Directory.Delete(dest,false);
            }
            Directory.Move(temporary,dest);complete=true;
            report(100,en?"Ready to play":"Всё готово","Project GAMMA.exe");
        }finally{
            if(!complete&&Directory.Exists(temporary)&&Path.GetDirectoryName(Path.GetFullPath(temporary))==parent&&
               Path.GetFileName(temporary).StartsWith(".Gamma-",StringComparison.Ordinal)&&
               (File.GetAttributes(temporary)&FileAttributes.ReparsePoint)==0)Directory.Delete(temporary,true);
        }
    }
}
