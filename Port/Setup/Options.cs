using System;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Linq;
using System.Collections.Generic;

internal sealed class Options {
    public bool UiEnglish, English, Eggman; public bool Fps60=true;
    public bool Studio=true, Sdk=true;
    public string T(string ru,string en){return UiEnglish?en:ru;}
    public bool Parse(string[] args,int start){
        for(int i=start;i<args.Length;i++){
            switch(args[i]){
                case "--english":English=true;break;
                case "--ui-english":UiEnglish=true;break;
                case "--eggman":Eggman=true;break;
                case "--fps60":Fps60=true;break;
                case "--fps30":Fps60=false;break;
                case "--no-studio":Studio=false;break;
                case "--no-sdk":Sdk=false;break;
                default:return false;
            }
        }
        return true;
    }
    static bool Is(string a,string b){return string.Equals(a,b,StringComparison.OrdinalIgnoreCase);}
    static bool Under(string path,string dir){return Is(path,dir)||path.StartsWith(dir+"/",StringComparison.OrdinalIgnoreCase);}
    public bool Include(string path){
        if(Is(path,"Gamma Studio.exe"))return Studio;
        if(Is(path,"Gamma World.exe")||Under(path,"SDK"))return Sdk;
        if(Under(path,"Mods/Eggman"))return Eggman;
        return true;
    }
    public void ProcessFile(ZipArchiveEntry entry,string relative,string output){
        bool settings=Is(relative,"Gamma/settings.ini");
        bool enabled=Is(relative,"Mods/enabled.txt");
        using(var src=entry.Open())
        using(var dst=new FileStream(output,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
            if(!settings&&!enabled){src.CopyTo(dst);return;}
            if(entry.Length>65536)throw new InvalidDataException(relative);
            var utf=new UTF8Encoding(false,true);
            var found=false;
            bool pc=false;
            using(var r=new StreamReader(src,utf))
            using(var w=new StreamWriter(dst,utf)){
                string line;
                while((line=r.ReadLine())!=null){
                    var s=line.Trim();
                    if(settings){
                        if(s.StartsWith("[")&&s.EndsWith("]")){
                            pc=Is(s,"[PC]");
                            w.WriteLine(line);
                            if(pc&&!found){
                                w.WriteLine("Russian="+(English?"0":"1"));
                                w.WriteLine("TargetFPS="+(Fps60?"60":"30"));
                                w.WriteLine("VideoMode="+(Fps60?"1":"2"));
                                w.WriteLine("FilterMode=2");
                                found=true;
                            }
                            continue;
                        }
                        if(pc){
                            string key=s.Split('=')[0].Trim();
                            if(Is(key,"Russian")||Is(key,"TargetFPS")||Is(key,"VideoMode")||Is(key,"HighEffects")||Is(key,"FilterMode"))continue;
                        }
                    }else{
                        // Package starts with an empty list. A component's selection
                        // is the only supported source of an active mod in this build.
                        if(Is(s.Split('#')[0].Trim(),"Eggman"))continue;
                        if(s.Length!=0&&!s.StartsWith("#"))throw new InvalidDataException(relative);
                    }
                    w.WriteLine(line);
                }
                if(settings&&!found)throw new InvalidDataException("Gamma/settings.ini [PC]");
                if(enabled&&Eggman)w.WriteLine("Eggman");
            }
        }
    }
    public void Check(string root){
        var required=new List<string>{@"Gamma\Direct\GAMMA.exe",@"Gamma\settings.ini",@"Mods\enabled.txt"};
        if(Studio)required.Add("Gamma Studio.exe");
        if(Sdk){required.Add("Gamma World.exe");required.Add(@"SDK\gamma_mod.py");}
        if(Eggman){
            required.Add(@"Mods\Eggman\mod.json");
            required.Add(@"Mods\Eggman\preview.png");
            string dds=Path.Combine(root,@"Mods\Eggman\game\GammaDDS");
            if(!Directory.Exists(dds)||!Directory.EnumerateFiles(dds,"*.dds",SearchOption.AllDirectories).Any())
                throw new InvalidDataException("Eggman / GammaDDS");
        }
        foreach(var file in required)
            if(!File.Exists(Path.Combine(root,file)))throw new InvalidDataException(T("В пакете нет файла ","Missing package file ")+file);
    }
}
