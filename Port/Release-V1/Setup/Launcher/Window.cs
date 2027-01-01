using System;
using System.IO;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Text;
using System.Drawing.Drawing2D;
using System.Windows.Forms;
using System.Text;
using System.Collections.Generic;

partial class Launcher {
    void Dropdown(int id){
        zones.Clear();int n=id==30?Gamma.Width.Length+1:id==31?8:5;
        int x=margin+(id==30?430+Third:id==31?747+2*Third:816+wide);
        int w=id==30?292+Third:id==31?285+wide-2*Third:193;
        int step=id==30?Math.Min(35,(H-44)/n):35;int h=step*n+12;int top=id==3?61:Math.Min(305,H-h-22);
        Box(Color.FromArgb(85,0,0,0),x-5,top-5,w+10,h+10,9);
        Box(Rule,x-1,top-1,w+2,h+2,7);Box(C(0x171d1b),x,top,w,h,7);
        string[] langs={"English","Русский","Español","Português","Français"};
        for(int i=0;i<n;++i){
            bool valid=id!=30||i<2||Gamma.Hz[i-1]!=0;
            int y=top+6+i*step;
            bool sel=id==3?i==s.lang:id==30?i-1==s.screen:Gamma.Order[i]==s.scene;
            bool hot=valid&&Hot(100+i,x+5,y,w-10,step);
            if(hot||sel||(keyboard&&i==index))Box(sel?C(0x2d3b27):Over,x+6,y,w-12,step-1,4);
            var col=!valid?Dim:sel?Lime:Paper;
            var text=id==30?Output(i-1,true):id==31?Gamma.Scene[Gamma.Order[i]]:langs[i];
            Label(text,x+18,y,w-92,step-1,17,col);
            if(!valid)Label(L("Нет","N/A","N/D","N/D","N/D"),x+w-76,y,55,step-1,15,Dim,false,2);
            else if(id==30&&i>=2)Label(Gamma.Hz[i-1]+Freq(),x+w-87,y,69,step-1,15,sel?Lime:Mid,false,2);
            else if(sel){RuleAt(x+w-30,y+step/2,x+w-26,y+step/2+4,Lime,2);RuleAt(x+w-26,y+step/2+4,x+w-18,y+step/2-5,Lime,2);}
        }
    }
    string CloseName(){return L("Закрыть","Close","Cerrar","Fechar","Fermer");}
    void SupportPanel(){
        zones.Clear();
        Box(Color.FromArgb(182,2,6,5),0,0,W,H);
        const int w=438,h=448;
        int x=(W-w)/2,y=(H-h+2)/2;
        Box(Rule,x-1,y-1,w+2,h+2,12);Box(C(0x131a17),x,y,w,h,12);
        Glyph(x+31,y+33,4,Lime);
        Label(Support(),x+65,y+14,w-134,52,25,Paper,true);
        bool hot=Hot(9,x+w-63,y+15,46,46,CloseName(),true);
        Color c=hot?Paper:Mid;RuleAt(x+w-47,y+32,x+w-33,y+46,c,2);RuleAt(x+w-33,y+32,x+w-47,y+46,c,2);
        Label(L("Проект бесплатный. Поддержка по желанию.","The project is free. Support is optional.","El proyecto es gratuito. El apoyo es opcional.","O projeto é grátis. Apoie se quiser.","Le projet est gratuit. Le soutien est facultatif."),x+31,y+68,w-62,26,17,Mid);
        for(int i=0;i<4;i++){
            int py=y+116+68*i;
            hot=Hot(70+i,x+30,py,w-60,57);
            Box(hot?Over:Card,x+30,py,w-60,57,6);
            Label(Gamma.Sites[i+3],x+49,py,w-126,56,20,hot?Lime:Paper);
            Glyph(x+w-71,py+18,5,hot?Lime:Mid);
        }
        Label(L("Ссылка откроется в браузере.","Links open in your browser.","Los enlaces se abren en el navegador.","Os links abrem no navegador.","Les liens s’ouvrent dans le navigateur."),x+27,y+h-57,w-54,39,16,Dim,false,1);
    }
    protected override void Render(Graphics ctx){
        g=ctx;
        Quality();
        g.Clear(Ink);HeaderIV();
        if(page==0){HeroIV();Place(margin,tall,Cards);}
        else{Backdrop();Place(margin,0,page==1?Profiles:page==2?Mods:page==3?Awards:(Action)Options);}
        FooterIV();
        if(menu==53)SupportPanel();else if(menu!=0)Dropdown(menu);
        if(!FullScreen)using(var p=new Pen(C(0x303b36)))g.DrawRectangle(p,0,0,W-1,H-1);
    }
    void Toast(string t){notice=t;deadline=DateTime.UtcNow.AddSeconds(6);Invalidate();}
    void SetCap(int x){s.fps=Gamma.Clip(30+(int)Math.Round((x-Start)*210.0/(End-Start)),30,240);}
    void Change(int delta){s.fps=Gamma.Clip(s.fps+delta,30,240);Invalidate();}
    protected override void OnMouseMove(MouseEventArgs e){
        base.OnMouseMove(e);
        if(musicDrag)MusicVolume(Within(81,e.X,343));
        else if(dragging){SetCap(Within(41,e.X,43));Invalidate();}
        else PointerMoved(e.Location);
    }
    protected override void OnMouseDown(MouseEventArgs e){
        base.OnMouseDown(e);
        int y=(int)(e.Y/scale),hit=At(e.Location);
        if(e.Button!=MouseButtons.Left){menu=0;Invalidate();return;}
        if(ending)return;
        if(hit==81){musicDrag=true;Capture=true;MusicVolume(Within(81,e.X,343));return;}
        if(hit==83){Seek(Within(83,e.X,198));return;}
        if(hit==41&&active==IntPtr.Zero){
            dragging=true;focus=hit;Capture=true;SetCap(Within(41,e.X,43));Invalidate();return;
        }
        if(hit<0&&menu==0&&y<62){
            if(e.Clicks==2){ToggleFull();return;}
            if(FullScreen)return;
            Canvas.ReleaseCapture();Canvas.SendMessage(Handle,0xA1,new IntPtr(2),IntPtr.Zero);return;
        }
        if(hit>=0)focus=hit;
        InvokeItem(hit);
    }
    protected override void OnMouseUp(MouseEventArgs e){
        if(musicDrag){MusicVolume(Within(81,e.X,343));musicDrag=false;Capture=false;PersistLauncher();}
        if(dragging){SetCap(Within(41,e.X,43));dragging=false;Capture=false;Invalidate();}
        base.OnMouseUp(e);
    }
    protected override void OnMouseCaptureChanged(EventArgs e){if(!Capture){dragging=false;musicDrag=false;}base.OnMouseCaptureChanged(e);}
    protected override void OnMouseWheel(MouseEventArgs e){
        base.OnMouseWheel(e);
        if(menu==0&&active==IntPtr.Zero&&At(e.Location)==41)
            Change(e.Delta/120);
    }
    bool Save(){
        if(active!=IntPtr.Zero||Gamma.GameWindow()!=IntPtr.Zero){
            Toast(L("Закрой игру и попробуй ещё раз.","Close the game and try again.","Cierra el juego e inténtalo de nuevo.","Feche o jogo e tente de novo.","Fermez le jeu, puis réessayez."));return false;
        }
        if(!File.Exists(Gamma.Config)){Toast(L("Нет файла настроек. Запусти установщик ещё раз.","The settings file is missing. Run Setup again.","Falta el archivo de ajustes. Ejecuta el instalador de nuevo.","Falta o arquivo de configuração. Execute o instalador de novo.","Le fichier des paramètres manque. Relancez l’installation."));return false;}
        if(s.Fingerprint()==baseline)return true;
        s.Save(Gamma.Config);
        baseline=s.Fingerprint();
        return true;
    }
    void Play(){
        active=Gamma.GameWindow();
        if(active!=IntPtr.Zero){
            if(active!=new IntPtr(-1)){Gamma.ShowWindow(active,9);Gamma.SetForegroundWindow(active);}
            return;
        }
        if(!File.Exists(Gamma.Game)||!File.Exists(Gamma.PathOf(@"Gamma\Assets\Gamma-PC.gdat"))){
            Toast(L("Нет файлов игры. Запусти установщик ещё раз.","Game files are missing. Run Setup again.","Faltan archivos del juego. Ejecuta el instalador de nuevo.","Faltam arquivos do jogo. Execute o instalador de novo.","Des fichiers du jeu manquent. Relancez l’installation."));return;
        }
        if(!Save())return;
        BeginPlay();
    }
    void LaunchProcess(){
        if(Gamma.GameWindow()!=IntPtr.Zero){Invalidate();return;}
        var start=new ProcessStartInfo(Gamma.Game){WorkingDirectory=Path.GetDirectoryName(Gamma.Game),UseShellExecute=false};
        if(Process.Start(start)!=null)Close();
    }
    void OpenPath(int id){
        string path;
        if(id==1)path=Gamma.PathOf(s.profile==1?@"Gamma\Saves":@"Gamma\Profiles\Player-"+s.profile);
        else if(id==2)path=Gamma.PathOf("Photos");
        else {
            var studio=Gamma.PathOf("Gamma Studio.exe");
            if(File.Exists(studio)){Process.Start(new ProcessStartInfo(studio){WorkingDirectory=Gamma.Root,UseShellExecute=false});return;}
            path=Gamma.PathOf("Mods");
        }
        if(!Directory.Exists(path)){
            if(id!=1&&File.Exists(Gamma.Config))Directory.CreateDirectory(path);
            else{Toast(L("Папки пока нет. Сначала запусти игру.","This folder does not exist yet. Start the game first.","La carpeta aún no existe. Inicia el juego primero.","A pasta ainda não existe. Inicie o jogo primeiro.","Ce dossier n’existe pas encore. Lancez d’abord le jeu."));return;}
        }
        Process.Start(new ProcessStartInfo(path){UseShellExecute=true});
    }
    void InvokeItem(int id){
        try{
            if(menu!=0){
                int group=menu;menu=0;hover=-1;focus=group;
                if(id>=100){
                    int j=id-100;
                    if(group==3&&j<5)s.lang=j;
                    if(group==30&&j<=Gamma.Width.Length&&(j<=1||Gamma.Hz[j-1]>0))s.screen=j-1;
                    if(group==31&&j<8)s.scene=Gamma.Order[j];
                }else if(group==53&&id>=70&&id<74){
                    menu=53;focus=id;
                    if(!proof)Gamma.OpenSite(id-67);
                }
                return;
            }
            if(ending)return;
            if(id==4){WindowState=FormWindowState.Minimized;return;}
            if(id==5){Close();return;}
            if(id==6){ToggleFull();return;}
            if(id==80||id==84){UpdateMusic(!s.music);return;}
            if(id==82){if(s.volume>0){rememberedVolume=s.volume;s.volume=0;}else{s.volume=rememberedVolume;UpdateMusic(true);}
                PersistLauncher();return;}
            if(id==85||id==86){slide=(slide+(id==85?2:1))%3;return;}
            if(id>=12&&id<=16){OpenPage(id-12);return;}
            if(id==17||id==90){OpenPage(1);return;}
            if(id==91){OpenPage(3);return;}
            if(id==92){OpenPage(2);return;}
            if(id>=120&&id<=125&&active==IntPtr.Zero){s.profile=id-119;RefreshLibrary();return;}
            if(id>=130&&id<135){awardPage=id-130;return;}
            if(id==142||id==143){
                if(!proof)Process.Start(new ProcessStartInfo(Gamma.PathOf(id==142?"Gamma World.exe":@"SDK\Gamma SDK.exe")){
                    WorkingDirectory=Gamma.Root,UseShellExecute=false,Arguments=id==143?(s.lang==1?"--ru":"--en"):""});
                return;
            }
            if(id==144){RefreshLibrary();return;}
            if(id==145){ChangeHD();return;}
            if(hdWork&&(id==10||id==11||id==142||id==143)){Toast(HDTitle()+"  "+hdPercent+"%");return;}
            if(id==53){menu=53;focus=70;return;}
            if(id>=50&&id<=52){if(!proof)Gamma.OpenSite(id-50);return;}
            if(id==10){if(!proof)Play();return;}
            if(id==1||id==2||id==11){if(!proof)OpenPath(id);return;}
            if(active!=IntPtr.Zero)return;
            if(id==3||id==30||id==31){menu=id;index=id==3?s.lang:id==30?s.screen+1:Array.IndexOf(Gamma.Order,s.scene);focus=100+index;return;}
            if(id>=20&&id<=22)s.renderer=id-20;
            if(id==40)s.fps=Gamma.Clip(s.screen>0?Gamma.Hz[s.screen]:Gamma.desktopRate,30,240);
            if(id==42)Change(-1);
            if(id==43)Change(1);
            if(id>=150&&id<150+Choices.options.Length){
                int j=id-150;s.fine[j]=(s.fine[j]+1)%(Choices.high[j]+1);
                Invalidate();return;
            }
            if(id==44)s.sync=!s.sync;
            if(id==60&&!proof&&Save())Toast(L("Настройки сохранены.","Settings saved.","Ajustes guardados.","Configurações salvas.","Paramètres enregistrés."));
        }catch(Exception e){
            var t=L("Не удалось выполнить действие","Could not complete the action","No se pudo completar","Não foi possível concluir","Action impossible");
            if(proof)throw;
            MessageBox.Show(this,e.Message,t,MessageBoxButtons.OK,MessageBoxIcon.Warning);
        }finally{Invalidate();}
    }
    protected override void Press(int id){InvokeItem(id);}
    protected override void FocusMoved(int id){if(menu!=0&&menu!=53&&id>=100)index=id-100;}
    // Arrow keys, Home and End for the focused slider, tab row or group of choices.
    bool Adjust(Keys k,bool fast){
        int step=k==Keys.Left||k==Keys.Down?-1:k==Keys.Right||k==Keys.Up?1:0;
        bool first=k==Keys.Home,last=k==Keys.End;
        if(step==0&&!first&&!last)return false;
        if(focus==41&&active==IntPtr.Zero)Change(first?-240:last?240:step*(fast?10:1));
        else if(focus==81){SetVolume(first?0:last?100:s.volume+step*5);PersistLauncher();}
        else if(focus==83)SeekTo(first?0:last?1:previewTime/179.96+step*5/179.96);
        else{
          foreach(var group in new[]{new[]{12,16,0},new[]{20,22,0},new[]{120,125,3},new[]{130,129+AwardPages,0}}){
            if(focus<group[0]||focus>group[1])continue;
            int move=k==Keys.Up||k==Keys.Down?-step*group[2]:step;
            int next=first?group[0]:last?group[1]:focus+move;
            if(next!=focus&&next>=group[0]&&next<=group[1]){InvokeItem(next);FocusZone(next);}
            return true;
          }
          return false;
        }
        return true;
    }
    protected override bool ProcessCmdKey(ref Message m,Keys keys){
        if(base.ProcessCmdKey(ref m,keys))return true;
        Keys k=keys&Keys.KeyCode;
        if(k==Keys.Escape){if(menu!=0){focus=menu;menu=0;Invalidate();}else if(page!=0)OpenPage(0);else if(FullScreen)ToggleFull();else Close();return true;}
        if(keys==Keys.F11||keys==(Keys.Alt|Keys.Enter)){ToggleFull();return true;}
        if(menu!=0&&menu!=53&&(k==Keys.Up||k==Keys.Down||k==Keys.Home||k==Keys.End)){
            int n=menu==3?5:menu==30?Gamma.Width.Length+1:8;
            bool back=k==Keys.Up||k==Keys.End;
            if(k==Keys.Home)index=n-1;else if(k==Keys.End)index=0;
            do{index=(index+n+(back?-1:1))%n;}while(menu==30&&index>=2&&Gamma.Hz[index-1]==0);
            FocusZone(100+index);return true;
        }
        if(menu==0&&keyboard&&Adjust(k,keys.HasFlag(Keys.Shift)))return true;
        if(menu==0&&page==0&&(k==Keys.Left||k==Keys.Right)){
            InvokeItem(k==Keys.Left?85:86);return true;
        }
        if(menu==0&&page==4&&!keyboard&&active==IntPtr.Zero&&(k==Keys.Left||k==Keys.Right||k==Keys.Add||k==Keys.Subtract)){
            FocusZone(41);Change((k==Keys.Left||k==Keys.Subtract?-1:1)*(keys.HasFlag(Keys.Shift)?10:1));return true;
        }
        if(k==Keys.Enter||k==Keys.Space){
            InvokeItem(menu!=0&&menu!=53?100+index:focus);
            return true;
        }
        return false;
    }
    bool resourcesReleased;
    protected override void Dispose(bool disposing){
        // Closing a modeless WinForms window disposes it. The owning using
        // statement can call Dispose a second time after the message loop.
        if(disposing&&!resourcesReleased){
            resourcesReleased=true;
            StopSound();musicClock.Dispose();timer.Dispose();
            if(scene!=null)scene.Dispose();
            hero.Dispose();mark.Dispose();skyline.Dispose();workshop.Dispose();fist.Dispose();
            foreach(var f in faces.Values)f.Dispose();
            fonts.Dispose();
            foreach(var ptr in allocated)System.Runtime.InteropServices.Marshal.FreeCoTaskMem(ptr);
            allocated.Clear();
        }
        base.Dispose(disposing);
    }
}
