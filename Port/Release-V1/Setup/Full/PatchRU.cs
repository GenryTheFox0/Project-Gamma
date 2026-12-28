// GAMMA Beta 2. Source files are the importer's verified copies inside its new staging directory.
using System;
using System.IO;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
internal static class PatchRU {
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern bool CreateHardLink(string link,string source,IntPtr security);
    static void Patch(string origin,string dest,string file,CancellationToken cancel){
        File.Copy(origin,dest,false);
        using(var reader=new BinaryReader(File.OpenRead(file)))
        using(var stream=new FileStream(dest,FileMode.Open,FileAccess.ReadWrite,FileShare.None)){
            long length=reader.ReadInt64();byte[] target=reader.ReadBytes(32);
            if(length<1||length>1073741824||target.Length!=32)throw new InvalidDataException("Translation size");
            stream.SetLength(length);
            long previous=0;
            while(reader.BaseStream.Position<reader.BaseStream.Length){
                cancel.ThrowIfCancellationRequested();
                long offset=reader.ReadUInt32();int size=reader.ReadInt32();
                if(offset<previous||size<1||size>4096||offset+size>length)throw new InvalidDataException("Translation offset");
                byte[] diff=reader.ReadBytes(size);byte[] block=new byte[size];
                stream.Position=offset;
                if(diff.Length!=size||stream.Read(block,0,size)!=size)throw new EndOfStreamException();
                for(int i=0;i<size;++i)block[i]^=diff[i];
                stream.Position=offset;stream.Write(block,0,size);
                previous=offset+size;
            }
            stream.Flush();stream.Position=0;
            using(var sha=SHA256.Create()){
                if(!sha.ComputeHash(stream).SequenceEqual(target))throw new InvalidDataException("RU SHA-256 "+Path.GetFileName(dest));
            }
        }
    }
    public static void Build(string stage,string game,CancellationToken cancel){
        string home=Path.GetFullPath(stage).TrimEnd('\\')+"\\";
        string input=Path.GetFullPath(game).TrimEnd('\\')+"\\";
        if(!input.StartsWith(home,StringComparison.OrdinalIgnoreCase))throw new IOException("Game import path");
        string output=Path.Combine(stage,"RU_Game");
        if(Directory.Exists(output))throw new IOException("RU_Game already exists");
        var expected=new HashSet<string>(StringComparer.OrdinalIgnoreCase){
            @"data\xenon\index.ind",@"data\xenon\QUICKDAT.ARC",@"data\xenon\DATASETS.ARC",@"data\xenon\TEXTURES.ARC"};
        foreach(string file in Directory.EnumerateFiles(input,"*",SearchOption.AllDirectories)){
            cancel.ThrowIfCancellationRequested();
            string rel=file.Substring(input.Length);
            string dest=Path.Combine(output,rel);
            Directory.CreateDirectory(Path.GetDirectoryName(dest));
            if(expected.Remove(rel)){
                Patch(file,dest,Path.Combine(stage,"Gamma","Delta",Path.GetFileName(file)+".xord"),cancel);
            }else if(String.Equals(rel,@"data\xenon\OBJECTS.ARC",StringComparison.OrdinalIgnoreCase)
                     ||!CreateHardLink(dest,file,IntPtr.Zero))File.Copy(file,dest,false);
        }
        if(expected.Count!=0)throw new IOException("Incomplete game import");
    }
}
