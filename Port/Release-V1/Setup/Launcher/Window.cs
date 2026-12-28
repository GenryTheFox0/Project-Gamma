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
        hits.Clear();int n=id==30?Gamma.Width.Length+1:id==31?8:5;
        int x=id==30?430:id==31?747:816;
        int w=id==30?292:id==31?285:193;
        int h=35*n+12;int top=id==3?61:Math.Min(305,H-h-22);
        Box(Color.FromArgb(85,0,0,0),x-5,top-5,w+10,h+10,9);
        Box(Rule,x-1,top-1,w+2,h+2,7);Box(C(0x171d1b),x,top,w,h,7);
        string[] langs={"English","Русский","Español","Português","Français"};
        for(int i=0;i<n;++i){
            bool valid=id!=30||i<2||Gamma.Hz[i-1]!=0;
            int y=top+6+i*35;
            bool sel=id==3?i==s.lang:id==30?i-1==s.screen:Gamma.Order[i]==s.scene;
            bool hot=valid&&Hot(100+i,x+5,y,w-10,35);
            if(hot||sel||(keyboard&&i==index))Box(sel?C(0x2d3b27):Over,x+6,y,w-12,34,4);
            var col=!valid?Dim:sel?Lime:Paper;
            var text=id==30?Output(i-1,true):id==31?Gamma.Scene[Gamma.Order[i]]:langs[i];
            Label(text,x+18,y,w-92,34,17,col);
            if(!valid)Label(L("Нет","N/A","N/D","N/D","N/D"),x+w-76,y,55,34,15,Dim,false,2);
            else if(id==30&&i>=2)Label(Gamma.Hz[i-1]+Freq(),x+w-87,y,69,34,15,sel?Lime:Mid,false,2);
            else if(sel){RuleAt(x+w-30,y+17,x+w-26,y+21,Lime,2);RuleAt(x+w-26,y+21,x+w-18,y+12,Lime,2);}
        }
    }
    void SupportPanel(){
        hits.Clear();
        Box(Color.FromArgb(182,2,6,5),0,0,W,H);
        const int x=321,y=150,w=438,h=448;
        Box(Rule,x-1,y-1,w+2,h+2,12);Box(C(0x131a17),x,y,w,h,12);
        Glyph(x+31,y+33,4,Lime);
        Label(Support(),x+65,y+14,w-134,52,25,Paper,true);
        bool hot=Hot(9,x+w-63,y+15,46,46);
        Color c=hot?Paper:Mid;RuleAt(x+w-47,y+32,x+w-33,y+46,c,2);RuleAt(x+w-33,y+32,x+w-47,y+46,c,2);
        Label(L("Проект бесплатный. Поддержка по желанию.","The project is free. Support is optional.","El proyecto es gratuito. El apoyo es opcional.","O projeto é grátis. Apoie se quiser.","Le projet est gratuit. Le soutien est facultatif."),x+31,y+68,w-62,26,17,Mid);
        for(int i=0;i<4;i++){
            int py=y+116+68*i;
            hot=Hot(70+i,x+30,py,w-60,57);
            Box(hot?Over:Card,x+30,py,w-60,57,6);
            Label(Gamma.Sites[i+3],x+49,py,w-126,56,20,hot?Lime:Paper);
            Glyph(x+w-71,py+18,5,hot?Lime:Mid);
        }
        Label(L("Ссылка откроется в браузере","Links open in your browser","Los enlaces se abren en el navegador","Abre no navegador","Liens ouverts dans le navigateur"),x+27,y+h-57,w-54,39,16,Dim,false,1);
    }
    void Render(Graphics ctx){
        g=ctx;hits.Clear();
        g.SmoothingMode=SmoothingMode.AntiAlias;g.PixelOffsetMode=PixelOffsetMode.HighQuality;
        g.InterpolationMode=InterpolationMode.HighQualityBicubic;g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;
        g.Clear(Ink);HeaderIV();
        if(page==0){HeroIV();Cards();}
        else{Backdrop();if(page==1)Profiles();else if(page==2)Mods();else if(page==3)Awards();else Options();}
        FooterIV();
        if(menu==53)SupportPanel();else if(menu!=0)Dropdown(menu);
        using(var p=new Pen(C(0x303b36)))g.DrawRectangle(p,0,0,W-1,H-1);
    }
    protected override void OnPaint(PaintEventArgs e){e.Graphics.ScaleTransform(scale,scale);Render(e.Graphics);}
    int Hit(int x,int y){
        for(int i=hits.Count-1;i>=0;i--)if(hits[i].box.Contains(x,y))return hits[i].id;
        return -1;
    }
    void Toast(string t){notice=t;deadline=DateTime.UtcNow.AddSeconds(3);Invalidate();}
    void SetCap(int x){s.fps=Gamma.Clip(30+(int)Math.Round((x-Start)*210.0/(End-Start)),30,240);}
    void Change(int delta){s.fps=Gamma.Clip(s.fps+delta,30,240);Invalidate();}
    protected override void OnMouseMove(MouseEventArgs e){
        base.OnMouseMove(e);keyboard=false;
        int x=(int)(e.X/scale),y=(int)(e.Y/scale);
        if(musicDrag){MusicVolume(x);return;}
        if(dragging){SetCap(x);Invalidate();return;}
        int hit=Hit(x,y);
        if(hover!=hit){hover=hit;Cursor=hover<0?Cursors.Default:Cursors.Hand;Invalidate();}
    }
    protected override void OnMouseLeave(EventArgs e){base.OnMouseLeave(e);hover=-1;Invalidate();}
    protected override void OnMouseDown(MouseEventArgs e){
        base.OnMouseDown(e);
        int x=(int)(e.X/scale),y=(int)(e.Y/scale),hit=Hit(x,y);
        if(e.Button!=MouseButtons.Left){menu=0;Invalidate();return;}
        keyboard=false;
        if(ending)return;
        if(hit==81){musicDrag=true;Capture=true;MusicVolume(x);return;}
        if(hit==83){Seek(x);return;}
        if(hit==41&&active==IntPtr.Zero){
            dragging=true;focus=hit;Capture=true;SetCap(x);Invalidate();return;
        }
        if(hit<0&&menu==0&&y<62){
            Gamma.ReleaseCapture();Gamma.SendMessage(Handle,0xA1,new IntPtr(2),IntPtr.Zero);return;
        }
        if(hit>=0)focus=hit;
        InvokeItem(hit);
    }
    protected override void OnMouseUp(MouseEventArgs e){
        if(musicDrag){MusicVolume((int)(e.X/scale));musicDrag=false;Capture=false;PersistAudio();}
        if(dragging){SetCap((int)(e.X/scale));dragging=false;Capture=false;Invalidate();}
        base.OnMouseUp(e);
    }
    protected override void OnMouseCaptureChanged(EventArgs e){if(!Capture){dragging=false;musicDrag=false;}base.OnMouseCaptureChanged(e);}
    protected override void OnMouseWheel(MouseEventArgs e){
        base.OnMouseWheel(e);
        if(menu==0&&active==IntPtr.Zero&&Hit((int)(e.X/scale),(int)(e.Y/scale))==41)
            Change(e.Delta/120);
    }
    bool Save(){
        if(active!=IntPtr.Zero||Gamma.GameWindow()!=IntPtr.Zero){
            Toast(L("Игра запущена","Game running","En curso","Em execução","Jeu en cours"));return false;
        }
        if(!File.Exists(Gamma.Config)){Toast(L("Нужна установка","Install first","Instala primero","Instale primeiro","Installer d’abord"));return false;}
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
            Toast(L("Нет данных игры","Game data missing","Faltan datos","Faltam dados","Données absentes"));return;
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
            else{Toast(L("Пока пусто","Empty","Vacío","Vazio","Vide"));return;}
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
            if(id==80||id==84){UpdateMusic(!s.music);return;}
            if(id==82){if(s.volume>0){rememberedVolume=s.volume;s.volume=0;}else{s.volume=rememberedVolume;UpdateMusic(true);}
                PersistAudio();return;}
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
            if(id==3||id==30||id==31){menu=id;index=id==3?s.lang:id==30?s.screen+1:Array.IndexOf(Gamma.Order,s.scene);return;}
            if(id>=20&&id<=22)s.renderer=id-20;
            if(id==40)s.fps=Gamma.Clip(s.screen>0?Gamma.Hz[s.screen]:Gamma.desktopRate,30,240);
            if(id==42)Change(-1);
            if(id==43)Change(1);
            if(id>=150&&id<=155){
                int j=id-150;s.fine[j]=(s.fine[j]+1)%(Choices.high[j]+1);
                Invalidate();return;
            }
            if(id==44)s.sync=!s.sync;
            if(id==60&&!proof&&Save())Toast(L("Сохранено","Saved","Guardado","Salvo","Enregistré"));
        }catch(Exception e){
            var t=L("Не удалось выполнить действие","Could not complete the action","No se pudo completar","Não foi possível concluir","Action impossible");
            if(proof)throw;
            MessageBox.Show(this,e.Message,t,MessageBoxButtons.OK,MessageBoxIcon.Warning);
        }finally{Invalidate();}
    }
    protected override bool ProcessCmdKey(ref Message m,Keys keys){
        Keys k=keys&Keys.KeyCode;
        if(k==Keys.Escape){if(menu!=0){focus=menu;menu=0;Invalidate();}else if(page!=0)OpenPage(0);else Close();return true;}
        if(k==Keys.Tab){
            keyboard=true;
            var all=hits.ConvertAll<int>(v=>v.id);
            if(all.Count>0){
                int ix=all.IndexOf(focus);
                focus=all[(ix+(keys.HasFlag(Keys.Shift)?all.Count-1:1))%all.Count];
                if(focus>=100)index=focus-100;Invalidate();
            }
            return true;
        }
        if(menu!=0&&menu!=53&&(k==Keys.Up||k==Keys.Down)){
            keyboard=true;
            int n=menu==3?5:menu==30?Gamma.Width.Length+1:8;
            do{index=(index+n+(k==Keys.Up?-1:1))%n;}while(menu==30&&index>=2&&Gamma.Hz[index-1]==0);
            focus=100+index;Invalidate();return true;
        }
        if(menu==0&&page==0&&(k==Keys.Left||k==Keys.Right)){
            InvokeItem(k==Keys.Left?85:86);return true;
        }
        if(menu==0&&page==4&&active==IntPtr.Zero&&(k==Keys.Left||k==Keys.Right||k==Keys.Add||k==Keys.Subtract)){
            keyboard=true;focus=41;Change((k==Keys.Left||k==Keys.Subtract?-1:1)*(keys.HasFlag(Keys.Shift)?10:1));return true;
        }
        if(k==Keys.Enter||k==Keys.Space){
            InvokeItem(menu!=0&&menu!=53?100+index:focus);
            return true;
        }
        return base.ProcessCmdKey(ref m,keys);
    }
    bool resourcesReleased;
    protected override void Dispose(bool disposing){
        // Closing a modeless WinForms window disposes it. The owning using
        // statement can call Dispose a second time after the message loop.
        if(disposing&&!resourcesReleased){
            resourcesReleased=true;
            StopSound();musicClock.Dispose();timer.Dispose();
            hero.Dispose();mark.Dispose();skyline.Dispose();workshop.Dispose();fist.Dispose();
            foreach(var f in faces.Values)f.Dispose();
            fonts.Dispose();
            foreach(var ptr in allocated)System.Runtime.InteropServices.Marshal.FreeCoTaskMem(ptr);
            allocated.Clear();
        }
        base.Dispose(disposing);
    }
}
