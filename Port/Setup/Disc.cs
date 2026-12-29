// Project Gamma Beta 4 Preview, offline importer. Only files on the signed-off disc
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
    // The native player and the PC data are compiled from one default.xex, so each disc edition has its own set.
    sealed class Edition {
        public string Label,Manifest,Player,Importer,Pack;
        public uint SaveTag;
        public bool Russian;
        public long Total;
        public readonly List<Item> Files=new List<Item>();
        public string Xex{get{return Files[0].Hash;}}
    }
    static readonly Edition[] known={
        new Edition{Label="USA GameStop",Manifest="Disc.manifest",Importer="PrepareAssets.exe",Russian=true,SaveTag=0x3e911208,
            Pack="3257A751666202A38D3A0DDB98E6A2CC0E7C8478357E0463D33168E029DF65D8"},
        new Edition{Label="Europe",Manifest="Disc-Europe.manifest",Player="Player-Europe.zip",Importer="PrepareAssets-Europe.exe",SaveTag=0x2b32879f,
            Pack="069D9B3BB950A221B5D67EF39AA44377B7FD753B6C95371A8DA0154E83ED1548"}
    };
    const string EuropeXex="EDE8B62B5D4D0357ACE2E08CAF06A6BD702783D1A9B036BBF405124BD84F3351";
    readonly List<Edition> editions=new List<Edition>();
    Edition edition;
    bool shareAssets;
    [System.Runtime.InteropServices.DllImport("kernel32.dll",CharSet=System.Runtime.InteropServices.CharSet.Unicode,SetLastError=true)]
    static extern bool CreateHardLink(string link,string source,IntPtr security);
    sealed class Part {
        public string Original;
        public long Size,Offset;
        public Func<Stream> Open;
        public bool Shared;
    }
    readonly Dictionary<string,Part> parts=new Dictionary<string,Part>(StringComparer.OrdinalIgnoreCase);
    readonly CancellationToken cancel;
    readonly Action<int,string,string> callback;
    readonly bool en;
    readonly Options options;
    readonly byte[] block=new byte[1024*1024];
    readonly string stage,game;
    long current;
    int visited;
    const long MaxImage=10L*1024*1024*1024;
    const string DiscFolder=@"TRG\Base\IncredibleHulk\games\incredible_hulk\game";
    public static Stream Resource(string name){
        var s=Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
        if(s==null)throw new IOException("Missing package resource "+name);
        return s;
    }
    public Disc(string staging,Options settings,CancellationToken cancelToken,Action<int,string,string> progress){
        stage=staging;game=Path.Combine(stage,DiscFolder);
        options=settings;en=options.UiEnglish;cancel=cancelToken;callback=progress;
        var included=Assembly.GetExecutingAssembly().GetManifestResourceNames();
        foreach(var info in known){
            // A setup without the Europe player still installs the USA edition.
            if(info.Player!=null&&!new[]{info.Manifest,info.Player,info.Importer}.All(included.Contains))continue;
            var next=new Edition{Label=info.Label,Manifest=info.Manifest,Player=info.Player,Importer=info.Importer,Pack=info.Pack,Russian=info.Russian};
            using(var reader=new StreamReader(Resource(next.Manifest))){
                string line;
                while((line=reader.ReadLine())!=null){
                    var fields=line.Split(new[]{' '},3);
                    var item=new Item{Hash=fields[0],Bytes=long.Parse(fields[1]),Name=fields[2]};
                    Normalize(item.Name);next.Files.Add(item);next.Total+=item.Bytes;
                }
            }
            if(next.Files.Count!=(next.Russian?115:281)||next.Files[0].Name!="default.xex")throw new InvalidDataException(next.Manifest);
            editions.Add(next);
        }
    }
    // Each build of the game only reads its own saves. The PC data shows which edition is installed.
    public static bool AcceptsSave(string folder,uint tag,out string label){
        string pack=Path.Combine(folder,@"Gamma\Assets\Gamma-PC.gdat"),hash="";
        if(File.Exists(pack))using(var sha=SHA256.Create())hash=BitConverter.ToString(sha.ComputeHash(File.ReadAllBytes(pack))).Replace("-","");
        var installed=known.FirstOrDefault(e=>e.Pack==hash)??known[0];
        label=installed.Label;
        return installed.SaveTag==tag;
    }
    public static string Supported{get{
        var included=Assembly.GetExecutingAssembly().GetManifestResourceNames();
        return string.Join(" / ",known.Where(e=>e.Player==null||included.Contains(e.Player)).Select(e=>e.Label));
    }}
    string Labels(string separator){return string.Join(separator,editions.Select(e=>e.Label));}
    // The executable decides which edition this is. Its hash also explains a disc that this setup cannot use.
    void Identify(Part xex){
        string hash;
        var input=xex.Open();
        try{
            if(xex.Shared)input.Position=xex.Offset;
            using(var sha=SHA256.Create()){
                long left=xex.Size;
                while(left>0){
                    cancel.ThrowIfCancellationRequested();
                    int n=input.Read(block,0,(int)Math.Min(block.Length,left));
                    if(n<=0)throw new EndOfStreamException("default.xex");
                    sha.TransformBlock(block,0,n,null,0);left-=n;
                }
                sha.TransformFinalBlock(block,0,0);
                hash=BitConverter.ToString(sha.Hash).Replace("-","");
            }
        }finally{if(!xex.Shared)input.Dispose();}
        edition=editions.FirstOrDefault(e=>e.Xex==hash);
        if(edition!=null)return;
        if(hash==EuropeXex)throw new InvalidDataException(T("Это европейский диск. В этом установщике есть только версия для USA GameStop.",
            "This is the Europe disc. This setup only contains the player for the USA GameStop disc."));
        throw new InvalidDataException(T("Этот default.xex не поддерживается. Нужен неизменённый диск: ","This default.xex is not supported. Use an unmodified disc: ")+Labels(" / ")+".");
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
        Identify(parts[prefix+"default.xex"]);
        var catalog=edition.Files;long total=edition.Total;
        Show(start,"Ищем файлы Xbox 360","Locating Xbox 360 files",edition.Label);
        foreach(var item in catalog){
            Part part;
            if(!parts.TryGetValue(prefix+item.Name,out part)||part.Size!=item.Bytes)
                throw new InvalidDataException(T("Отсутствует или отличается файл "+edition.Label+" — ","Missing or different "+edition.Label+" file — ")+item.Name);
        }
        CheckSpace(stage,(shareAssets?0L:total)+1879048192L);
        // Verify the exact XEX before importing assets. Stream everything in disc order.
        foreach(var item in catalog.OrderBy(i=>i.Name=="default.xex"?-1L:parts[prefix+i.Name].Offset)){
            var part=parts[prefix+item.Name];
            string dest=Canonical(game,item.Name);
            Directory.CreateDirectory(Path.GetDirectoryName(dest));
            var input=part.Open();
            try{
                if(part.Shared)input.Position=part.Offset;
                bool share=shareAssets && part.Original!=null && item.Name.StartsWith("data/",StringComparison.OrdinalIgnoreCase)
                    && !item.Name.EndsWith("OBJECTS.ARC",StringComparison.OrdinalIgnoreCase)
                    && CreateHardLink(dest,part.Original,IntPtr.Zero);
                using(Stream output=share?Stream.Null:(Stream)new FileStream(dest,FileMode.CreateNew,FileAccess.Write,FileShare.None,131072,FileOptions.SequentialScan))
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
                        throw new InvalidDataException(T("Не совпадает SHA-256. Нужен неизменённый диск "+edition.Label+". Файл — ","SHA-256 mismatch. Use an unmodified "+edition.Label+" disc. File — ")+item.Name);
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
                foreach(var name in editions.SelectMany(e=>e.Files).Select(i=>i.Name).Distinct(StringComparer.OrdinalIgnoreCase)){
                    var file=Canonical(dir.Item1,name);
                    if(!File.Exists(file))continue;
                    for(var q=file;!String.Equals(q,dir.Item1,StringComparison.OrdinalIgnoreCase) && q!=null;q=Path.GetDirectoryName(q))
                        if((File.GetAttributes(q)&FileAttributes.ReparsePoint)!=0)throw new IOException("Reparse point / Ссылка в папке игры");
                    Register(name,new Part{Original=file,Size=new FileInfo(file).Length,Open=()=>ReadFile(file)});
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
            CheckSpace(stage,editions.Min(e=>e.Total)+image.Length+1342177280L);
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
        Show(0,"Ищем файлы Xbox 360","Locating Xbox 360 files",Labels("  /  "));
        string prior=Path.GetFullPath(source);
        if(Directory.Exists(prior) && File.Exists(Path.Combine(prior,"Gamma.version")) &&
            Directory.Exists(Path.Combine(prior,DiscFolder)) && File.Exists(Path.Combine(prior,DiscFolder,"default.xex"))){
            var v=File.ReadAllText(Path.Combine(prior,"Gamma.version")).Trim();
            if(v.StartsWith("0.3.") || v.StartsWith("0.2.")){
                source=Path.Combine(prior,DiscFolder);
                shareAssets=String.Equals(Path.GetPathRoot(source),Path.GetPathRoot(stage),StringComparison.OrdinalIgnoreCase);
            }
        }
        ReadSource(Path.GetFullPath(source));
        InstallApp(game);
    }
    void InstallApp(string dataPath){
        Show(91,"Устанавливаем Project Gamma","Installing Project Gamma","DirectX 12");
        // The Russian text patch only fits the USA archives.
        if(!edition.Russian)options.English=true;
        var player=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        if(edition.Player!=null)Unpack(edition.Player,player,false);
        Unpack("Package.zip",player,true);
        foreach(string name in new[]{@"Gamma\Saves",@"Gamma\Backups",@"Gamma\Direct\logs"})Directory.CreateDirectory(Path.Combine(stage,name));
        options.Check(stage);
        if(edition.Russian){
            Show(96,"Готовим языковые файлы","Preparing both languages","Русский / English");
            PatchRU.Build(stage,dataPath,cancel);
        }
        PrepareData();
    }
    // The edition's own files go first. The shared package then skips their paths.
    void Unpack(string resource,HashSet<string> done,bool shared){
        using(var content=Resource(resource))
        using(var zip=new ZipArchive(content,ZipArchiveMode.Read,false)){
            foreach(var entry in zip.Entries){
                cancel.ThrowIfCancellationRequested();
                string path=Normalize(entry.FullName);
                if(shared&&(done.Contains(path)||(!edition.Russian&&path.StartsWith("Gamma/Delta/",StringComparison.OrdinalIgnoreCase))))continue;
                if(!shared)done.Add(path);
                if(!options.Include(path))continue;
                string output=Canonical(stage,path);
                if(entry.Name==""){Directory.CreateDirectory(output);continue;}
                Directory.CreateDirectory(Path.GetDirectoryName(output));
                options.ProcessFile(entry,path,output);
            }
        }
    }
    void PrepareData(){
        cancel.ThrowIfCancellationRequested();
        Show(98,"Готовим данные для ПК","Preparing PC data","Project GAMMA");
        var dir=Path.Combine(stage,@"Gamma\Direct");
        string helper=Path.Combine(dir,"PrepareAssets.exe");
        string pack=Path.Combine(stage,@"Gamma\Assets\Gamma-PC.gdat");
        string original=Path.Combine(stage,DiscFolder,"default.xex");
        using(var data=Resource(edition.Importer))
        using(var target=new FileStream(helper,FileMode.CreateNew,FileAccess.Write,FileShare.None))
            data.CopyTo(target);
        try{
            var si=new System.Diagnostics.ProcessStartInfo(helper,"\""+original+"\" \""+pack+"\"");
            si.UseShellExecute=false;
            si.CreateNoWindow=true;
            si.WindowStyle=System.Diagnostics.ProcessWindowStyle.Hidden;
            si.WorkingDirectory=dir;
            using(var importer=System.Diagnostics.Process.Start(si)){
                if(!importer.WaitForExit(60000)){importer.Kill();importer.WaitForExit();throw new IOException("PC data timeout");}
                if(importer.ExitCode!=0)throw new IOException("PC data import failed ("+importer.ExitCode+")");
            }
        }finally{File.Delete(helper);}
        using(var h=SHA256.Create())
            if(!File.Exists(pack) || BitConverter.ToString(h.ComputeHash(File.ReadAllBytes(pack))).Replace("-","")!=edition.Pack)
                throw new IOException("PC data checksum");
        // Both temporary XEX copies are internal to this fresh staging directory.
        // Leave the selected source and all original saves alone.
        foreach(string sub in new[]{DiscFolder,"RU_Game"}){
            string tempXex=Canonical(stage,sub+@"\default.xex");
            if(File.Exists(tempXex)&&(File.GetAttributes(tempXex)&FileAttributes.ReparsePoint)==0)
                File.Delete(tempXex);
        }
        Show(99,"Завершаем установку","Finishing setup",@"Gamma\Direct\GAMMA.exe");
    }
    // Antivirus and indexing can hold a new file open for a moment, which blocks renaming its folder.
    static void MoveWhenFree(string from,string to,CancellationToken token){
        for(int attempt=0;;attempt++){
            try{Directory.Move(from,to);return;}
            catch(Exception ex){
                if(attempt==60||Directory.Exists(to)||!(ex is IOException||ex is UnauthorizedAccessException))throw;
            }
            token.ThrowIfCancellationRequested();
            Thread.Sleep(500);
        }
    }
    public static void Install(string source,string output,Options settings,CancellationToken token,Action<int,string,string> report){
        bool en=settings.UiEnglish;
        if(string.IsNullOrWhiteSpace(source)||string.IsNullOrWhiteSpace(output))throw new IOException(en?"Choose the game and destination.":"Выбери игру и папку установки.");
        string dest=Path.GetFullPath(output).TrimEnd('\\');
        string parent=Path.GetDirectoryName(dest);
        if(String.IsNullOrEmpty(parent)||dest.Length>145||File.Exists(dest))throw new IOException(en?"Choose a shorter, writable path.":"Выбери доступный путь короче 146 символов.");
        if(Directory.Exists(dest)&&((File.GetAttributes(dest)&FileAttributes.ReparsePoint)!=0||Directory.EnumerateFileSystemEntries(dest).Any()))
            throw new IOException(en?"Choose a new or empty folder. Your existing files are safe.":"Выбери новую или пустую папку. Все файлы остались на месте.");
        for(var dir=new DirectoryInfo(parent);dir!=null;dir=dir.Parent)
            if(dir.Exists&&(dir.Attributes&FileAttributes.ReparsePoint)!=0)
                throw new IOException(en?"Choose a direct destination path.":"Выбери путь установки без ссылок.");
        Directory.CreateDirectory(parent);
        string temporary=Path.Combine(parent,".Gamma-"+Guid.NewGuid().ToString("N"));
        if(Directory.Exists(temporary)||File.Exists(temporary))throw new IOException("Temporary folder busy");
        Directory.CreateDirectory(temporary);
        bool complete=false;
        try{
            new Disc(temporary,settings,token,report).Run(source);
            token.ThrowIfCancellationRequested();
            if(Directory.Exists(dest)){
                if((File.GetAttributes(dest)&FileAttributes.ReparsePoint)!=0)throw new IOException("Destination is a link");
                Directory.Delete(dest,false);
            }
            MoveWhenFree(temporary,dest,token);complete=true;
            report(100,en?"Ready to play":"Всё готово",@"Gamma\Direct\GAMMA.exe");
        }finally{
            if(!complete&&Directory.Exists(temporary)&&Path.GetDirectoryName(Path.GetFullPath(temporary))==parent&&
               Path.GetFileName(temporary).StartsWith(".Gamma-",StringComparison.Ordinal)&&
               (File.GetAttributes(temporary)&FileAttributes.ReparsePoint)==0)Directory.Delete(temporary,true);
        }
    }
}
