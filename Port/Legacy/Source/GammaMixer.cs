using System;
using System.IO;
using System.Threading;
using System.Runtime.InteropServices;
using System.Diagnostics;

internal sealed class GammaMixer: IDisposable {
 [StructLayout(LayoutKind.Sequential, Pack=2)] struct WaveFormat {
  public ushort tag,channels; public int rate,bytes;public ushort align,bits,extra;
 }
 [StructLayout(LayoutKind.Sequential)] struct WaveHeader {
   public IntPtr data; public uint length,recorded; public UIntPtr user;
   public uint flags,loops; public IntPtr next; public UIntPtr reserved;
 }
 [DllImport("winmm.dll")] static extern int waveOutOpen(out IntPtr h,uint id,ref WaveFormat fmt,IntPtr cb,IntPtr instance,uint flags);
 [DllImport("winmm.dll")] static extern int waveOutPrepareHeader(IntPtr h,IntPtr header,int bytes);
 [DllImport("winmm.dll")] static extern int waveOutUnprepareHeader(IntPtr h,IntPtr header,int bytes);
 [DllImport("winmm.dll")] static extern int waveOutWrite(IntPtr h,IntPtr header,int bytes);
 [DllImport("winmm.dll")] static extern int waveOutReset(IntPtr h);
 [DllImport("winmm.dll")] static extern int waveOutClose(IntPtr h);
 const int Count=4, Samples=1280;
 IntPtr h;
 IntPtr[] header=new IntPtr[Count], data=new IntPtr[Count];
 int sz=Marshal.SizeOf(typeof(WaveHeader)),fo=Marshal.OffsetOf(typeof(WaveHeader),"flags").ToInt32();
 readonly short[][] tracks=new short[3][],sounds=new short[3][];
 short[] block=new short[Samples];
 readonly string log;
 volatile bool close;
 Thread worker;
 int action=-1,queued=-1,idx,pos,soundPos,fx=-1;
 public volatile int musicLevel,soundLevel;
 public volatile string Problem="";
 public int Track {get{return Volatile.Read(ref idx);}}
 public int Seconds {get{return Volatile.Read(ref pos)/64000;}}
 public static string[] titles={"Iron Hulk","Anger Management","Iron Hulk  /  Combat"};
 short[] Read(string d,string name){
    using(var stream=new BinaryReader(File.OpenRead(Path.Combine(d,name+".wav")))){
      if(stream.ReadUInt32()!=0x46464952)throw new IOException(name);
      stream.ReadInt32();if(stream.ReadUInt32()!=0x45564157)throw new IOException(name);
      while(stream.BaseStream.Position<stream.BaseStream.Length-7){
        int id=stream.ReadInt32(),n=stream.ReadInt32();long end=stream.BaseStream.Position+n+(n%2);
        if(id==0x20746d66&&(stream.ReadUInt16()!=1||stream.ReadUInt16()!=2||stream.ReadInt32()!=32000))throw new IOException("Format: "+name);
        if(id==0x61746164){
          var bytes=stream.ReadBytes(n);var pcm=new short[n/2];Buffer.BlockCopy(bytes,0,pcm,0,n);return pcm;
        }
        stream.BaseStream.Position=end;
      }
    }throw new IOException(name);
 }
 void Record(string line){try{File.AppendAllText(log,DateTime.Now.ToString("HH:mm:ss")+" "+line+Environment.NewLine);}catch{}}
 public GammaMixer(string d,string report,int first){
   log=report;idx=Math.Max(0,Math.Min(2,first));
   worker=new Thread(delegate(){Run(d);}){IsBackground=true,Name="Gamma Audio"};worker.Start();
 }
 void Require(int value){if(value!=0)throw new IOException("waveOut "+value);}
 public void Select(int choice){Interlocked.Exchange(ref queued,(choice+tracks.Length)%tracks.Length);}
 public void Click(int id){Interlocked.Exchange(ref action,id);}
 void Run(string d){
  int done=0,prepared=0,peak=0;double amplitude=0;
  try{
   string[] titles={"gamma","anger","iron"}, effects={"tick","switch","start"};
   for(int i=0;i<3;i++){tracks[i]=Read(d,titles[i]);sounds[i]=Read(d,effects[i]);}
   var fmt=new WaveFormat{tag=1,channels=2,rate=32000,bytes=128000,align=4,bits=16};
   Require(waveOutOpen(out h,0xffffffff,ref fmt,IntPtr.Zero,IntPtr.Zero,0));
   for(int i=0;i<Count;i++){
     data[i]=Marshal.AllocHGlobal(Samples*2);header[i]=Marshal.AllocHGlobal(sz);
     Marshal.StructureToPtr(new WaveHeader{data=data[i],length=Samples*2},header[i],false);
     Require(waveOutPrepareHeader(h,header[i],sz));prepared++;
   }
   Record("Opened Windows audio, stereo 32000 Hz. Track "+titles[idx]);
   int next=0;
   while(!close){
    int i=next;
    if(done>=Count&&(Marshal.ReadInt32(header[i],fo)&1)==0){Thread.Sleep(3);continue;}
    int track=Interlocked.Exchange(ref queued,-1);
    if(track>=0){idx=track;pos=0;amplitude=0;Record("Now playing "+titles[idx]);}
    int sound=Interlocked.Exchange(ref action,-1);
    if(sound>=0){fx=sound;soundPos=0;}
    double target=musicLevel*.01,effect=soundLevel*.01;
    for(int k=0;k<Samples;k++){
      amplitude+=(target-amplitude)*.002;
      int v=0;
      if(amplitude>.0001){
        if(pos>=tracks[idx].Length){pos=0;idx=(idx+1)%3;Record("Loop "+titles[idx]);}
        v=(int)(tracks[idx][pos++]*amplitude);
      }
      if(fx>=0){
        if(soundPos<sounds[fx].Length)v+=(int)(sounds[fx][soundPos++]*effect);else fx=-1;
      }
      peak=Math.Max(peak,Math.Abs(v));block[k]=(short)Math.Max(-32768,Math.Min(32767,v));
    }
    Marshal.Copy(block,0,data[i],Samples);
    Require(waveOutWrite(h,header[i],sz));done++;next=(i+1)%Count;
    if(done==85||done%1500==0){Record("Returned buffers "+(done-Count)+", peak "+peak+", source "+titles[idx]+", volume "+musicLevel);peak=0;}
   }
  }catch(Exception e){Problem=e.Message;Record("Error "+Problem);}
  finally{
    if(h!=IntPtr.Zero){
      waveOutReset(h);for(int i=0;i<prepared;i++)waveOutUnprepareHeader(h,header[i],sz);
      waveOutClose(h);
    }
    for(int i=0;i<Count;i++){if(header[i]!=IntPtr.Zero)Marshal.FreeHGlobal(header[i]);if(data[i]!=IntPtr.Zero)Marshal.FreeHGlobal(data[i]);}
  }
 }
 public void Dispose(){close=true;if(worker!=null)worker.Join(1200);}
}
