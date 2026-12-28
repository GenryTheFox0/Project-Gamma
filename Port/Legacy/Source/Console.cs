using System;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Text;
using System.Text.RegularExpressions;
using System.Collections.Generic;
using System.Globalization;
using System.Windows.Forms;
using System.Drawing;
using System.Drawing.Drawing2D;

internal sealed class SessionLog : IDisposable {
    readonly string folder,crash,latest;
    string raw="";
    Process child;
    readonly object gate=new object();
    readonly Queue<string> messages=new Queue<string>();
    long offset;
    DateTime before;
    string pending="";
    public readonly List<string> Lines=new List<string>();
    public string Exit="",Started="",Mode="",Fault="";
    public string GpuName {get;private set;}
    public string GpuMode {get;private set;}
    public bool Fallback {get;private set;}
    string adapterLine="",policyLine="";
    static readonly Regex Adapter=new Regex(@"\[gpu\]\s+(?:\[t\d+\]\s+)?DXGI adapter: ([\p{L}0-9 .()+,_\-®™]{1,128}) \(vendor 0x([0-9a-f]{4}), device 0x([0-9a-f]{4})\)\s*$",RegexOptions.IgnoreCase);
    static readonly Regex Policy=new Regex(@"\[gpu\]\s+(?:\[t\d+\]\s+)?GAMMA GPU requested=(discrete|integrated) active=(discrete|integrated|unknown) fallback=([01])\s*$");
    public bool Active {get{return child!=null;}}
    public bool Failed {get{return (Exit!=""&&Exit!="0x00000000")||Fault!="";}}
    public SessionLog(string dir,string host){
        folder=dir;crash=Path.Combine(host,"crash-report.txt");
        latest=Path.Combine(folder,"last-session.txt");
        Directory.CreateDirectory(dir);
        if(File.Exists(latest))try{
            var last=File.ReadAllLines(latest,Encoding.UTF8);
            if(last.Length>=4){
                Started=last[0];Mode=last[1];Exit=last[2];Fault=last[3];
                foreach(var line in last.Skip(4).Take(1000)){
                    if(line.StartsWith("#adapter ")||line.StartsWith("#policy "))ReadGpu(SafeLine(line));
                    else Append(line);
                }
            }
        }catch(IOException){}
    }
    public static string SafeLine(string text){
        if(string.IsNullOrWhiteSpace(text))return "";
        text=text.Substring(0,Math.Min(text.Length,2048)).Replace('\r',' ').Replace('\n',' ').Replace('\t',' ');
        if(Regex.IsMatch(text,@"(?i)authorization|secret|bearer\s|cookie|api[ _-]?key|token\s*[:=]|password|private.key|github_pat_|gh[pousr]_|sk-[a-zA-Z0-9_-]{9,}|https?://|[\w.+-]+@[\w.-]+|[a-z]:[\\/]|\\\\[^\\]|/users/|/home/"))
            return "[private]  …";
        return Regex.Replace(text,@"[a-zA-Z0-9_\-+/=]{36,}","[redacted]");
    }
    void ReadGpu(string line){
        if(line.Contains("DXGI adapter: ")){
            var match=Adapter.Match(line);
            if(match.Success){
                GpuName=match.Groups[1].Value.Trim();
                adapterLine=match.Value.Trim();
            }
        }else if(line.Contains("GAMMA GPU requested=")){
            var m=Policy.Match(line);
            if(m.Success){
                GpuMode=m.Groups[2].Value;
                Fallback=m.Groups[3].Value=="1";
                policyLine=m.Value.Trim();
            }
        }
    }
    void Append(string line){
        string safe=SafeLine(line);
        ReadGpu(safe);
        if(safe==""||(safe=="[private]  …"&&Lines.LastOrDefault()==safe))return;
        if(Lines.Count>=1200)Lines.RemoveRange(0,200);
        Lines.Add(safe);
    }
    void Message(object sender,DataReceivedEventArgs e){
        if(e.Data!=null)lock(gate){if(messages.Count<500)messages.Enqueue(e.Data);}
    }
    void Tail(bool closing){
        if(File.Exists(raw))try{
            using(var f=new FileStream(raw,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete)){
                if(f.Length<offset){offset=0;pending="";}
                if(f.Length-offset>512*1024){offset=f.Length-512*1024;pending="";}
                f.Position=offset;
                using(var reader=new StreamReader(f,Encoding.UTF8,true,8192,true)){
                    var s=pending+reader.ReadToEnd();
                    offset=f.Position;
                    var rows=s.Split('\n');
                    for(int i=0;i<rows.Length-1;i++)Append(rows[i]);
                    pending=rows.Last();
                    if(pending.Length>4096)pending="[truncated]";
                }
            }
        }catch(IOException){}
        if(closing&&pending.Length>0){Append(pending);pending="";}
        lock(gate){while(messages.Count>0)Append(messages.Dequeue());}
    }
    void Save(){
        try{
            var content=new[]{Started,Mode,Exit,Fault,"#adapter "+adapterLine,"#policy "+policyLine}.Concat(Lines.Skip(Math.Max(0,Lines.Count-600)));
            File.WriteAllLines(latest,content,Encoding.UTF8);
        }catch(IOException){}
    }
    public void Start(ProcessStartInfo info,string mode){
        if(Active)throw new InvalidOperationException("Game is already running");
        Started=DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss",CultureInfo.InvariantCulture);
        Mode=mode;Exit="";Fault="";Lines.Clear();offset=0;pending="";
        GpuName=GpuMode=adapterLine=policyLine="";Fallback=false;
        before=File.GetLastWriteTimeUtc(crash);
        raw=Path.Combine(folder,"game-"+DateTime.Now.ToString("yyyyMMdd-HHmmss-fff")+".log");
        // Rotate only session logs that this launcher owns. No user files or saves.
        foreach(var f in new DirectoryInfo(folder).GetFiles("game-*.log")
          .Where(v=>Regex.IsMatch(v.Name,@"^game-\d{8}-\d{6}-\d{3}\.log$")).OrderByDescending(v=>v.Name).Skip(7)){
            try{if((f.Attributes&FileAttributes.ReparsePoint)==0)f.Delete();}catch(IOException){}catch(UnauthorizedAccessException){}
        }
        info.Arguments=info.Arguments.Replace(Path.Combine(folder,"gamma.log"),raw);
        info.UseShellExecute=false;info.RedirectStandardError=true;info.RedirectStandardOutput=true;
        var p=new Process{StartInfo=info};
        p.OutputDataReceived+=Message;p.ErrorDataReceived+=Message;
        Append("[Gamma]  "+Started+"    "+Mode);
        try{
            if(!p.Start())throw new IOException("Unable to start host.");
        }catch(Exception e){
            Fault="Launch failed "+Hex(e.HResult);Append("[error]  "+Fault);Save();p.Dispose();throw;
        }
        child=p;
        p.BeginOutputReadLine();p.BeginErrorReadLine();
        Append("[Gamma]  Process started");Save();
    }
    static string Hex(int n){return "0x"+unchecked((uint)n).ToString("X8");}
    public bool Poll(){
        if(!Active)return false;
        bool end=child.HasExited;
        Tail(end);
        if(!end)return false;
        child.WaitForExit();Tail(true);
        Exit=Hex(child.ExitCode);child.Dispose();child=null;
        if(File.Exists(crash)&&File.GetLastWriteTimeUtc(crash)!=before)try{
            using(var f=new StreamReader(crash)){
                string first=f.ReadLine()??"";
                var m=Regex.Match(first,@"(?i)\bexception (0x[\dA-F]{8})");
                Fault=m.Success?"Exception "+m.Groups[1].Value:"Crash report";
                Append("[error]  "+first);
                for(int i=0;i<14&&!f.EndOfStream;i++)Append(f.ReadLine());
            }
        }catch(IOException){}
        Append("[Gamma]  Process exited    "+Exit);
        Save();return true;
    }
    // A report is an allowlist of generated fields. Do not copy verbatim console output.
    public string Report(){
        var s=new StringBuilder("Project Gamma  /  "+VersionInfo.Number+"  /  Windows x64\r\n");
        if(Regex.IsMatch(Started,@"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$"))s.AppendLine(Started);
        if(Regex.IsMatch(Mode,@"^D3D12  \d{3,4}p -> \d{3,4}p  FX \d{4}p  Direct (on|off)$"))s.AppendLine(Mode);
        var gpu=Adapter.Match(adapterLine);
        if(gpu.Success){
            string title=gpu.Groups[1].Value.Trim();
            if(!Regex.IsMatch(title,@"(?i)^(NVIDIA|AMD|Intel|Radeon|GeForce|Qualcomm|Microsoft|Arm|Adreno)\b")||
               Regex.IsMatch(title,@"(?i)private|secret|auth|token|key|password|credential|[a-z0-9]{24}"))title="DXGI";
            s.AppendLine("GPU  "+title+"  "+gpu.Groups[2].Value+":"+gpu.Groups[3].Value);
        }
        var policy=Policy.Match(policyLine);
        if(policy.Success)s.AppendLine("Requested  "+policy.Groups[1].Value+"  Active  "+policy.Groups[2].Value+"  Fallback  "+policy.Groups[3].Value);
        s.AppendLine(Active?"State  running":Regex.IsMatch(Exit,@"^0x[0-9A-F]{8}$")?"Exit  "+Exit:"Exit  unavailable");
        if(Regex.IsMatch(Fault,@"^(?:Exception|Launch failed) 0x[0-9A-Fa-f]{8}$"))s.AppendLine(Fault);
        var results=new List<string>();
        foreach(var line in Lines){
            var level=Regex.Match(line,@"(?i)\[(critical|fatal|error|warning)\]");
            var code=Regex.Match(line,@"(?i)\b0x[0-9a-f]{8}\b");
            var fn=Regex.Match(line,@"(?i)\b(?:rexgpu-xenos\.dll|rexruntime\.dll|incredible_hulk\.exe|d3d12\.dll|dxgi\.dll|ntdll\.dll)(?:!sub_[0-9a-f]{8})?(?:\+0x[0-9a-f]{1,14})?");
            var tag=Regex.Match(line,@"(?i)\[(gpu|apu|krnl|core|sys|hid|cpu|xam|vfs|memory|kernel)\]");
            if(level.Success||fn.Success){
                var id=Regex.Match(line,@"(?i)\b(DXGI_ERROR_DEVICE_REMOVED|DXGI_ERROR_DEVICE_HUNG|device lost|out of memory|access violation|unhandled exception|missing function|pipeline creation failed|invalid callback)\b");
                results.Add(String.Join(" ",new[]{level.Value,tag.Value,code.Value,id.Value,fn.Value}.Where(x=>x!="")));
            }
        }
        if(results.Count>0)s.AppendLine(String.Join("\r\n",results.Skip(Math.Max(0,results.Count-20)).Distinct()));
        return s.ToString();
    }
    public void Dispose(){if(child!=null){Tail(false);Save();child.Dispose();child=null;}}
}
sealed partial class Gamma {
    readonly SessionLog console=new SessionLog(P("logs"),Path.GetDirectoryName(titleExe));
    readonly Font fixedFace=new Font("Consolas",15,FontStyle.Regular,GraphicsUnit.Pixel);
    int scroll;
    bool errorsOnly;
    long nextRead;
    void ConsoleTick(long now){
        if(now<nextRead)return;
        nextRead=now+400;
        if(console.Active){
            if(console.Poll()){
                game=IntPtr.Zero;returnWhenClosed=false;muted=false;Mix();
                WindowState=FormWindowState.Normal;
                if(console.Failed){tab=5;notice="";scroll=0;errorsOnly=false;}
            }
            if(tab==5||game==IntPtr.Zero)Invalidate();
        }
    }
    void LogPage(){
        string gpu=String.IsNullOrEmpty(console.GpuName)?T("Видеокарта появится здесь после запуска игры.","The active GPU will appear here after launch."):
            (console.Active?T("Видеокарта  ","GPU  "):T("Последний запуск  ","Last session  "))+console.GpuName;
        if(console.GpuMode=="integrated")gpu+=T("  /  Встроенная","  /  Integrated");
        if(console.GpuMode=="discrete")gpu+=T("  /  Дискретная","  /  Dedicated");
        if(console.Fallback)gpu+=T("  ·  Выбранная карта недоступна","  ·  Requested GPU unavailable");
        Head(T("Консоль","Console"),gpu);
        string state=console.Active?T("Игра запущена","Running"):console.Failed?T("Сбой","Failed"):console.Exit!=""?T("Завершено","Exited"):console.Started!=""?T("Сеанс прерван","Session interrupted"):T("Ожидание запуска","Ready");
        Color accent=console.Failed?C(0xff906e):green;
        Panel(48,184,1182,399);
        using(var b=new SolidBrush(accent))g.FillEllipse(b,73,210,10,10);
        Label(state,95,201,18,accent,2);
        Label(console.Started,302,203,15,mutedC);
        Label(console.Fault!=""?console.Fault:console.Exit==""?"":T("Код выхода  ","Exit code  ")+console.Exit,552,203,16,light);
        Badge(76,913,194,88,T("Все","All"),!errorsOnly);
        Badge(77,1012,194,191,T("Ошибки","Errors"),errorsOnly);
        Line(C(0x3c5050),73,246,1205,246);
        var rows=console.Lines.Where(l=>!errorsOnly||l.IndexOf("error",StringComparison.OrdinalIgnoreCase)>=0||l.IndexOf("critical",StringComparison.OrdinalIgnoreCase)>=0||l.IndexOf("fatal",StringComparison.OrdinalIgnoreCase)>=0).ToArray();
        const int lines=13;
        scroll=Math.Max(0,Math.Min(scroll,rows.Length-lines));
        int end=rows.Length-scroll,begin=Math.Max(0,end-lines);
        if(rows.Length==0){
            Label(errorsOnly?T("Ошибок в журнале нет","No errors recorded"):T("Пока нет сообщений","No messages yet"),86,325,25,light,2);
            Label(errorsOnly?T("Нажми «Все», чтобы увидеть события игры.","Select All to see other events."):T("Нажми «Играть». Сообщения появятся здесь автоматически.","Press Play to start the live console."),87,376,17,mutedC);
        }
        for(int i=begin;i<end;i++){
            string l=System.Text.RegularExpressions.Regex.Replace(rows[i],@"^\[\d{4}-\d\d-\d\d (\d\d:\d\d:\d\d)\.\d+\] ","$1  ");
            var color=l.Contains("[error]")||l.Contains("[critical]")?C(0xff906e):l.Contains("GAMMA ")?mutedC:l.Contains("[warning]")?gold:l.Contains("[Gamma]")?green:light;
            using(var br=new SolidBrush(color))using(var sf=(StringFormat)StringFormat.GenericTypographic.Clone()){
                sf.FormatFlags=StringFormatFlags.NoWrap;sf.Trimming=StringTrimming.EllipsisCharacter;
                g.DrawString(l,fixedFace,br,new RectangleF(77,259+(i-begin)*24,1108,22),sf);
            }
        }
        if(rows.Length>lines){Fill(C(0x304241),1200,259,3,308);int h=Math.Max(15,308*lines/rows.Length);Fill(green,1200,259+(308-h)*(rows.Length-lines-scroll)/(rows.Length-lines),3,h);}
        Badge(78,48,601,259,T("Копировать отчёт","Copy report"),true);
        Badge(79,324,601,230,T("Папка журналов","Log folder"));
        Badge(83,571,601,190,T("К последним","Jump to latest"));
        Label(T("Отчёт не содержит путей и сырых логов.","Reports exclude raw logs and file paths."),805,610,15,mutedC);
    }
}
