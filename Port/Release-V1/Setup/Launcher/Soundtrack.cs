using System;
using System.Drawing;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
using MusicPlayer=System.Windows.Media.MediaPlayer;

partial class Launcher {
    MusicPlayer track;
    Timer musicClock=new Timer();
    Stopwatch fade=new Stopwatch();
    const string song=@"Gamma\Assets\Music\Fox-Drive-Vault-03.mp3";
    const int volumeX=350,volumeW=83;
    bool playerReady,mediaError,ending,musicDrag;
    double seekPercent=0,fadeBase;
    int previewTime=0;
    void StartSound(bool silent){
        if(track!=null||(!silent&&proof)||active!=IntPtr.Zero)return;
        try{
            string path=Gamma.PathOf(song);
            if(!File.Exists(path)){mediaError=true;return;}
            mediaError=false;
            track=new MusicPlayer();
            track.Volume=0;track.IsMuted=silent;
            track.MediaOpened+=(a,b)=>{
                if(!ReferenceEquals(a,track)||track==null||ending)return;
                playerReady=track.NaturalDuration.HasTimeSpan;
                if(!playerReady){mediaError=true;return;}
                if(seekPercent>0)track.Position=TimeSpan.FromSeconds(seekPercent*track.NaturalDuration.TimeSpan.TotalSeconds);
                if(s.music){fade.Restart();track.Play();}
            };
            track.MediaEnded+=(a,b)=>{
                if(!ReferenceEquals(a,track)||track==null||ending||!s.music)return;
                track.Position=TimeSpan.Zero;track.Play();fade.Restart();
            };
            track.MediaFailed+=(a,b)=>{if(!ReferenceEquals(a,track)||track==null)return;mediaError=true;playerReady=false;Invalidate();};
            track.Open(new Uri(path,UriKind.Absolute));
            musicClock.Interval=45;musicClock.Tick-=MusicTick;
            musicClock.Tick+=MusicTick;musicClock.Start();
        }catch(Exception){mediaError=true;}
    }
    void MusicTick(object sender,EventArgs args){
        if(ending){
            double t=Math.Min(1,fade.Elapsed.TotalMilliseconds/310);
            if(track!=null)track.Volume=fadeBase*(1-t)*(1-t);
            if(t>=1){
                ending=false;StopSound();
                try{LaunchProcess();}catch(Exception e){MessageBox.Show(this,e.Message,Text);StartSound(false);}
            }
            return;
        }
        if(track!=null&&playerReady){
            if(active!=IntPtr.Zero){StopSound();Invalidate();return;}
            double t=Math.Min(1,fade.Elapsed.TotalMilliseconds/1050);
            track.Volume=s.music?s.volume*.01*t:0;
            int seconds=(int)track.Position.TotalSeconds;
            if(seconds!=previewTime){
                previewTime=seconds;
                Invalidate(new Rectangle(0,(int)((630+tall)*scale),(int)((460+margin)*scale),(int)(104*scale)));
            }
        }
    }
    void StopSound(){
        musicClock.Stop();
        if(track!=null){var old=track;track=null;old.Volume=0;old.Close();}
        playerReady=false;
    }
    void BeginPlay(){
        if(ending)return;
        if(track==null||!playerReady||!s.music){StopSound();LaunchProcess();return;}
        fadeBase=track.Volume;ending=true;fade.Restart();musicClock.Start();
    }
    void UpdateMusic(bool running){
        s.music=running;
        if(track==null&&!proof)StartSound(false);
        if(track!=null&&playerReady){
            if(running){fade.Restart();track.Play();}
            else{track.Pause();track.Volume=0;}
        }
        PersistLauncher();Invalidate();
    }
    void PersistLauncher(){
        if(proof||active!=IntPtr.Zero||!File.Exists(Gamma.Config))return;
        try{
            using(var lease=new FileStream(Gamma.PathOf(@"Gamma\.GammaPC-session.lock"),FileMode.CreateNew,
                                                FileAccess.ReadWrite,FileShare.None,4096,FileOptions.DeleteOnClose)){
                Gamma.Write(Gamma.Config,"LauncherVolume",s.volume);
                Gamma.Write(Gamma.Config,"LauncherMusic",s.music?1:0);
                Gamma.Write(Gamma.Config,"LauncherFullScreen",FullScreen?1:0);
            }
        }catch(IOException){}catch(UnauthorizedAccessException){}
    }
    void MusicVolume(int x){
        SetVolume((int)Math.Round((x-volumeX)*100.0/volumeW));
    }
    void SetVolume(int value){
        s.volume=Gamma.Clip(value,0,100);
        if(s.volume>0&&!s.music)UpdateMusic(true);
        Invalidate();
    }
    string MusicName(){
        return s.music?L("Выключить музыку","Pause music","Pausar la música","Pausar a música","Mettre la musique en pause"):
            L("Включить музыку","Play music","Reproducir música","Tocar música","Lire la musique");
    }
    void MusicBar(){
        bool activeTrack=s.music&&!mediaError&&active==IntPtr.Zero;
        string sound=MusicName(),level=L("Громкость","Volume","Volumen","Volume","Volume");
        bool hot=Hot(80,34,654,48,53,sound,true);
        Dot(hot?Paper:activeTrack?Lime:Card,57,681,19);
        var c=hot||activeTrack?Ink:Paper;
        if(activeTrack){
            Box(c,52,674,4,14,1);Box(c,59,674,4,14,1);
        }else using(var b=new SolidBrush(c))g.FillPolygon(b,new[]{new Point(53,674),new Point(53,688),new Point(64,681)});
        Label("FOX DRIVE",89,655,116,24,16,Paper,true);
        Label(L("Сейф","Vault","La caja fuerte","O cofre","Le coffre"),190,657,85,23,16,Mid);
        int sec=Gamma.Clip(previewTime,0,180);
        string elapsed=String.Format("{0}:{1:00}",sec/60,sec%60);
        Label(mediaError?L("Аудио недоступно","Audio unavailable","Sin audio","Sem áudio","Audio indisponible"):elapsed+" / 3:00",89,683,134,19,14,Mid);
        if(!mediaError){
            Hot(83,198,680,101,25,L("Позиция трека","Track position","Posición de la pista","Posição da faixa","Position du morceau"));
            Box(Rule,202,691,88,3,1);Box(Lime,202,691,sec*88/180,3,1);
        }
        bool mute=Hot(82,307,661,34,39,s.volume>0?L("Выключить звук","Mute","Silenciar","Silenciar","Couper le son"):L("Включить звук","Unmute","Activar sonido","Ativar som","Rétablir le son"),true);
        Color speaker=mute?Lime:s.volume>0?Paper:Dim;
        using(var b=new SolidBrush(speaker))g.FillPolygon(b,new[]{new Point(311,678),new Point(316,678),new Point(322,673),new Point(322,689),new Point(316,684),new Point(311,684)});
        if(s.volume>0){
            using(var p=new Pen(speaker,1.8f)){g.DrawArc(p,317,675,12,12,-52,104);g.DrawArc(p,314,670,21,22,-47,94);}
        }else{RuleAt(326,678,332,684,speaker,1.6f);RuleAt(326,684,332,678,speaker,1.6f);}
        Hot(81,343,663,99,36,level);int at=volumeX+s.volume*volumeW/100;
        Box(Rule,volumeX,679,volumeW,4,2);Box(Lime,volumeX,679,at-volumeX,4,2);Dot(Paper,at,681,5);
        if(musicDrag||Lit(81))Label(s.volume+"%",352,695,78,19,13,Mid,false,1);
    }
    void Seek(int x){SeekTo((x-202)/88.0);}
    void SeekTo(double part){
        seekPercent=Math.Max(0,Math.Min(1.0,part));
        if(track!=null&&playerReady)track.Position=TimeSpan.FromSeconds(seekPercent*179.96);
        previewTime=(int)(seekPercent*179.96);
        Invalidate();
    }
}