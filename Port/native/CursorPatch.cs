using System;
using System.IO;
using System.IO.Compression;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Windows.Forms;
using System.Reflection;
using System.Text;
static class CursorPatch {
 const string Old="ac2c72436c38686f54533560707d8a208684eceed107b0d35c4ac2600bc1a663";
 const string New="4607abf06adadf25c3817bab418cd3eb0c76916f131fedfcb2939b70c7ce9c54";
 const string Title="Project GAMMA  •  Cursor 0.3.3";
 static string Hash(byte[] b){using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(b)).Replace("-","").ToLowerInvariant();}
 static string Host(string root){return Path.Combine(root,@"Gamma\Direct\GAMMA.exe");}
 static void Apply(string root){
  string exe=Host(root),version=Path.Combine(root,"Gamma.version");
  if(!File.Exists(exe)) throw new Exception("Выбери папку игры с Gamma.version.\nSelect the game folder containing Gamma.version.");
  if(new FileInfo(exe).Length>70000000)throw new Exception("Unsupported build");
  byte[] a=File.ReadAllBytes(exe);
  string baseline=Hash(a);
  if(baseline==New)return;
  if(baseline!=Old || !File.Exists(version) || File.ReadAllText(version).Trim()!="0.3.2-preview")
    throw new Exception("Нужна GAMMA 0.3.2 Preview.\nRequires GAMMA 0.3.2 Preview.");
  foreach(var p in Process.GetProcessesByName("GAMMA")){
    using(p)if(!p.HasExited && string.Equals(p.MainModule.FileName,exe,StringComparison.OrdinalIgnoreCase))
      throw new Exception("Закрой игру и повтори.\nClose the game and retry.");
  }
  byte[] b=new byte[60242432];
  using(var s=Assembly.GetExecutingAssembly().GetManifestResourceStream("cursor.delta"))
  using(var r=new BinaryReader(new DeflateStream(s,CompressionMode.Decompress))){
    if(r.ReadInt32()!=b.Length)throw new InvalidDataException();
    for(int i=0;i<b.Length;i+=4096){
      int j=r.ReadInt32(),n=Math.Min(4096,b.Length-i);
      if(j<0||j>a.Length-n)throw new InvalidDataException();
      byte[] block=r.ReadBytes(n);
      for(int k=0;k<n;k++) b[i+k]=unchecked((byte)(a[j+k]+block[k]));
    }
  }
  if(Hash(b)!=New)throw new InvalidDataException("Patch verification failed");
  string dir=Path.Combine(root,"Gamma","Backups","Cursor-032-"+Guid.NewGuid().ToString("N"));
  Directory.CreateDirectory(dir);
  string tmp=Path.Combine(dir,"new.tmp"),ver=Path.Combine(dir,"version.tmp"),backup=Path.Combine(dir,"GAMMA.exe.bak");
  File.WriteAllBytes(tmp,b); File.WriteAllText(ver,"0.3.3-preview\r\n",Encoding.ASCII);
  if(Hash(File.ReadAllBytes(tmp))!=New||Hash(File.ReadAllBytes(exe))!=Old)throw new IOException("File changed");
  File.Replace(tmp,exe,backup);
  try{File.Replace(ver,version,Path.Combine(dir,"Gamma.version.bak"));}
  catch{File.Replace(backup,exe,null);throw;}
 }
 [STAThread] static int Main(string[] args){
  bool quiet=args.Length==2&&args[0]=="--apply";
  try{
   string home=quiet?Path.GetFullPath(args[1]):AppDomain.CurrentDomain.BaseDirectory;
   if(!quiet&&!File.Exists(Host(home)))using(var dlg=new FolderBrowserDialog()){
     dlg.Description="Выбери папку GAMMA 0.3.2 с Gamma.version  /  Choose the GAMMA 0.3.2 folder";dlg.ShowNewFolderButton=false;
     if(dlg.ShowDialog()!=DialogResult.OK)return 2;
     home=dlg.SelectedPath;
   }
   Apply(home);
   if(!quiet) MessageBox.Show("Патч установлен. Запускай игру обычным ярлыком.\nPatch installed. Use your usual shortcut.",Title);
   return 0;
  }catch(Exception e){if(!quiet)MessageBox.Show(e.Message,Title,MessageBoxButtons.OK,MessageBoxIcon.Error);return 1;}
 }
}