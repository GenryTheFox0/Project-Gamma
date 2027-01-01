using System;
using System.IO;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Text;
using System.Drawing.Drawing2D;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Windows.Forms;

[assembly: AssemblyTitle("Project GAMMA")]
[assembly: AssemblyCompany("GenryTheFox")]
[assembly: AssemblyVersion("1.0.2.0")]
partial class Launcher : DrawnWindow {
    const int Start=56;
    // The settings page has three columns. They share the extra width.
    int Third{get{return wide/3;}}
    int End{get{return 538+2*Third;}}
    static Color C(int rgb){return Color.FromArgb(255,rgb>>16,(rgb>>8)&255,rgb&255);}
    static readonly Color Ink=C(0x0d1110),Paper=C(0xf0f4eb),Lime=C(0xc0fa3d),Mid=C(0xa6b1aa),
        Dim=C(0x8a9890),Card=C(0x1d2422),Over=C(0x29332e),Rule=C(0x303935);
    Graphics g;
    Choices s;
    string baseline;
    bool proof,dragging;
    int menu=0,index=0,shift=0;
    IntPtr active;
    Timer timer=new Timer();
    string notice="";
    DateTime deadline;
    PrivateFontCollection fonts=new PrivateFontCollection();
    readonly List<IntPtr> allocated=new List<IntPtr>();
    FontFamily title,body;
    Bitmap hero,mark;
    readonly Dictionary<string,Font> faces=new Dictionary<string,Font>();
    static Stream Asset(string name){return Assembly.GetExecutingAssembly().GetManifestResourceStream(name);}
    void FontAsset(string name){
        allocated.Add(Canvas.AddFont(fonts,Asset(name)));
    }
    internal Launcher(bool testing){
        proof=testing;focus=10;
        Gamma.Displays();s=new Choices(Gamma.Config);baseline=s.Fingerprint();
        Text="Project GAMMA";BackColor=Ink;DoubleBuffered=true;KeyPreview=true;
        FormBorderStyle=FormBorderStyle.None;StartPosition=FormStartPosition.CenterScreen;
        AutoScaleMode=AutoScaleMode.None;ResizeRedraw=true;
        using(var i=Asset("Fist")){
            Icon=new Icon(i);
            i.Position=0;
            using(var src=new BinaryReader(i)){
                src.ReadUInt16();src.ReadUInt16();int n=src.ReadUInt16();
                for(int j=0;j<n;j++){
                    i.Position=6+j*16;
                    int width=src.ReadByte();
                    if(width!=64)continue;
                    i.Position+=7;
                    int length=src.ReadInt32(),off=src.ReadInt32();
                    i.Position=off;
                    using(var encoded=new MemoryStream(src.ReadBytes(length)))
                    using(var logo=Image.FromStream(encoded)){mark=new Bitmap(logo);}
                    break;
                }
            }
        }
        if(mark==null)throw new InvalidDataException("GAMMA icon");
        using(var st=Asset("Hero"))using(var image=Image.FromStream(st))hero=new Bitmap(image);
        FontAsset("Body");FontAsset("Title");
        foreach(var f in fonts.Families){if(f.Name.StartsWith("Oswald"))title=f;else if(f.Name.StartsWith("Roboto"))body=f;}
        if(title==null||body==null)throw new InvalidDataException("GAMMA fonts");
        var area=Screen.PrimaryScreen.WorkingArea;
        using(var ctx=CreateGraphics())dpi=ctx.DpiX/96f;
        float start=Math.Min(1.7f,Math.Min(dpi,Math.Min((area.Width-16f)/BaseW,(area.Height-18f)/BaseH)));
        float least=Math.Min(start,.75f*dpi);
        ClientSize=new Size((int)Math.Round(BaseW*start),(int)Math.Round(BaseH*start));
        if(!proof){
            Arrange(ClientSize);
            MinimumSize=new Size((int)(BaseW*least),(int)(BaseH*least));
            if(s.full)WindowState=FormWindowState.Maximized;
        }
        InitLibrary();
        if(!proof){
            active=Gamma.GameWindow();
            Shown+=(a,b)=>{if(!testing)StartSound(false);};
            timer.Interval=800;timer.Tick+=(a,b)=>{
                IntPtr now=Gamma.GameWindow();
                if(now!=active){
                    if(active!=IntPtr.Zero&&now==IntPtr.Zero){s=new Choices(Gamma.Config);baseline=s.Fingerprint();}
                    active=now;menu=0;RefreshLibrary();if(active==IntPtr.Zero)StartSound(false);else StopSound();Invalidate();
                }
                if(notice!=""&&DateTime.UtcNow>=deadline){notice="";Invalidate();}
            };
            timer.Start();
        }
    }
    string L(string ru,string en,string es,string pt,string fr){
        switch(s.lang){case 1:return ru;case 2:return es;case 3:return pt;case 4:return fr;default:return en;}
    }
    string SyncName(){return L("Вертикальная синхронизация","Vertical sync","Sincronización vertical","Sincronia vertical","Synchronisation verticale");}
    string Support(){return L("Поддержать проект","Support the project","Apoyar el proyecto","Apoiar o projeto","Soutenir le projet");}
    string Freq(){return s.lang==1?" Гц":" Hz";}
    Font Face(int size,bool bold){
        string key=(bold?"h":"b")+size;Font f;
        if(!faces.TryGetValue(key,out f)){
            FontFamily family=bold?title:body;
            f=new Font(family,size,bold&&family.IsStyleAvailable(FontStyle.Bold)?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel);
            faces.Add(key,f);
        }
        return f;
    }
    void Box(Color c,int x,int y,int w,int h,int r=0){
        if(w>0&&h>0)Canvas.Box(g,c,x,y,w,h,r);
    }
    void RuleAt(int x,int y,int x1,int y1,Color c,float width=1){Canvas.Line(g,c,x,y,x1,y1,width);}
    void Dot(Color c,int x,int y,int r){using(var b=new SolidBrush(c))g.FillEllipse(b,x-r,y-r,2*r,2*r);}
    void Label(string str,int x,int y,int w,int h,int size,Color c,bool bold=false,int alignment=0){
        AddText(str,x+left,y+shift,w,h);
        using(var b=new SolidBrush(c))using(var f=(StringFormat)StringFormat.GenericTypographic.Clone()){
            f.Alignment=(StringAlignment)alignment;f.LineAlignment=StringAlignment.Center;
            f.FormatFlags|=StringFormatFlags.NoWrap;f.Trimming=StringTrimming.EllipsisCharacter;
            Font face=Face(size,bold);
            while(size>12&&g.MeasureString(str,face,4096,f).Width>w+1)face=Face(--size,bold);
            g.DrawString(str,face,b,new RectangleF(x,y,w,h),f);
        }
    }
    // Without a name, the text drawn inside the control names it.
    bool Hot(int id,int x,int y,int w,int h,string name=null,bool icon=false){
        var z=AddZone(id,x+left,y+shift,w,h,name);
        z.icon=icon;Describe(z);
        return Lit(id);
    }
    void Describe(Zone z){
        int id=z.id;bool on=false;
        if(menu!=0&&id>=100&&id<150){z.role=AccessibleRole.ListItem;on=menu==3?id-100==s.lang:menu==30?id-101==s.screen:Gamma.Order[id-100]==s.scene;}
        else if(id>=12&&id<=16){z.role=AccessibleRole.PageTab;on=page==id-12;}
        else if(id>=130&&id<135){z.role=AccessibleRole.PageTab;on=awardPage==id-130;}
        else if(id>=20&&id<=22){z.role=AccessibleRole.RadioButton;on=s.renderer==id-20;}
        else if(id>=120&&id<=125){z.role=AccessibleRole.RadioButton;on=s.profile==id-119;}
        else if(id==44){z.role=AccessibleRole.CheckButton;on=s.sync;}
        else if(id==145&&hdPresent){z.role=AccessibleRole.CheckButton;on=hdEnabled;}
        else if(id==3||id==30||id==31){z.role=AccessibleRole.ButtonDropDown;z.state=AccessibleStates.HasPopup;}
        else if(id==41){z.role=AccessibleRole.Slider;z.value=s.fps+" FPS";}
        else if(id==81){z.role=AccessibleRole.Slider;z.value=s.volume+"%";}
        else if(id==83){z.role=AccessibleRole.Slider;z.value=previewTime/60+":"+(previewTime%60).ToString("00");}
        else if(id>=50&&id<=52||id>=70&&id<74)z.role=AccessibleRole.Link;
        if(on)z.state=z.role==AccessibleRole.RadioButton||z.role==AccessibleRole.CheckButton?AccessibleStates.Checked:AccessibleStates.Selected;
    }
    void Glyph(int x,int y,int what,Color c){
        using(var p=new Pen(c,1.8f)){
            p.LineJoin=LineJoin.Round;p.StartCap=p.EndCap=LineCap.Round;
            if(what==1){
                g.DrawLines(p,new[]{new Point(x,y+3),new Point(x+7,y+3),new Point(x+10,y+6),new Point(x+20,y+6),new Point(x+20,y+18),new Point(x,y+18),new Point(x,y+3)});
                g.DrawLine(p,x+2,y+9,x+17,y+9);
            }else if(what==2){
                g.DrawRectangle(p,x,y+2,20,16);g.DrawEllipse(p,x+5,y+5,3,3);
                g.DrawLines(p,new[]{new Point(x+2,y+16),new Point(x+8,y+11),new Point(x+11,y+14),new Point(x+15,y+9),new Point(x+19,y+13)});
            }else if(what==3){
                g.DrawPolygon(p,new[]{new Point(x+10,y),new Point(x+20,y+5),new Point(x+10,y+10),new Point(x,y+5)});
                for(int d=5;d<=10;d+=5)g.DrawLines(p,new[]{new Point(x,y+5+d),new Point(x+10,y+10+d),new Point(x+20,y+5+d)});
            }else if(what==4){
                g.DrawBezier(p,x+10,y+18,x+5,y+14,x-6,y+5,x+4,y+2);
                g.DrawBezier(p,x+4,y+2,x+7,y+1,x+9,y+3,x+10,y+5);
                g.DrawBezier(p,x+10,y+5,x+11,y+3,x+13,y+1,x+16,y+2);
                g.DrawBezier(p,x+16,y+2,x+26,y+5,x+15,y+14,x+10,y+18);
            }else if(what==5){
                g.DrawLine(p,x+4,y+16,x+16,y+4);g.DrawLine(p,x+5,y+4,x+16,y+4);g.DrawLine(p,x+16,y+4,x+16,y+15);
            }else if(what==6||what==7){
                // Four corners that point out (enter full screen) or in (leave it).
                for(int i=0;i<4;i++){
                    int dx=i%2==0?1:-1,dy=i<2?1:-1,cx=x+7-7*dx,cy=y+7-7*dy;
                    if(what==7){cx+=5*dx;cy+=5*dy;dx=-dx;dy=-dy;}
                    g.DrawLines(p,new[]{new Point(cx+5*dx,cy),new Point(cx,cy),new Point(cx,cy+5*dy)});
                }
            }else {
                g.DrawLine(p,x+5,y+8,x+10,y+13);g.DrawLine(p,x+10,y+13,x+15,y+8);
            }
        }
    }
    string Output(int n,bool detail){
        if(n<0)return L("Оконный режим","Windowed","En ventana","Em janela","Fenêtré");
        if(n==0)return L("На весь экран","Borderless","Sin bordes","Sem bordas","Sans bordure");
        return Gamma.Width[n]+" × "+Gamma.Height[n]+(detail?(n==4?"   2K":n==5?"   QHD":n==6?"   4K":n==7?"   8K":""):"");
    }
    void Picker(int id,int x,int w,string caption,string value){
        Label(caption,x,411,w,28,17,Mid);
        bool hot=Hot(id,x,450,w,49,caption+" "+value);
        Box(hot||menu==id?Over:Card,x,450,w,49,6);
        Label(value,x+17,449,w-58,49,20,Paper);
        Glyph(x+w-37,464,0,hot?Lime:Mid);
    }
    int Knob(int fps){return Start+(int)Math.Round((fps-30)*(End-Start)/210.0);}
    void Video(){
        Label(L("Рендер","Renderer","Renderizador","Renderizador","Rendu"),48,411,340,28,17,Mid);
        int step=117+Third/3,two=2*Third;
        Box(Card,48,450,358+Third,49,6);
        for(int i=0;i<3;i++){
            int x=52+step*i;
            bool on=s.renderer==i,over=Hot(20+i,x,453,step-1,43);
            if(on||over)Box(on?C(0x343f2b):Over,x,454,step-1,41,4);
            Label(Gamma.Renderers[i],x,451,step-1,45,18,on?Lime:over?Paper:Mid,false,1);
        }
        Picker(30,430+Third,292+Third,L("Экран","Display mode","Pantalla","Tela","Écran"),Output(s.screen,true));
        Picker(31,747+two,285+wide-two,L("Разрешение 3D","3D resolution","Resolución 3D","Resolução 3D","Résolution 3D"),Gamma.Scene[s.scene]);
        string hz=Gamma.desktopRate+Freq();
        Label(Gamma.desktopX+" × "+Gamma.desktopY+"  ·  "+hz,551+two,412,170,28,14,Dim,false,2);
        string limit=L("Лимит кадров","Frame rate limit","Límite de FPS","Limite de FPS","Limite d’images");
        Label(limit,48,524,190,33,19,Paper);
        bool target=Hot(40,234,524,221,33);
        Label(L("Как у монитора","Match display","Igualar pantalla","Usar monitor","Suivre l’écran")+"  "+hz,234,524,221,33,16,target?Paper:Lime);
        bool h=Hot(41,43,560,511+two,62,limit);
        int px=Knob(s.fps);
        Box(C(0x3c4741),Start,579,End-Start,6,3);Box(Lime,Start,579,Math.Max(6,px-Start),6,3);
        foreach(int point in new[]{30,60,120,165,200,240}){
            int x=Knob(point);
            if(point!=30&&point!=240)RuleAt(x,588,x,593,Dim);
            Label(point.ToString(),x-20,595,40,28,14,point==s.fps?Lime:Mid,false,1);
        }
        Dot(Ink,px,582,12);Dot(h||dragging?Paper:Lime,px,582,9);Dot(Ink,px,582,3);
        Place(two,0,()=>Rate(limit));
    }
    void Rate(string limit){
        Box(Card,566,560,156,46,5);
        for(int i=0;i<2;i++){
            int x=566+i*120;
            var col=Hot(42+i,x,560,36,46,limit+(i==0?" −1":" +1"))?Lime:Mid;
            RuleAt(x+12,583,x+24,583,col,2);if(i==1)RuleAt(x+18,577,x+18,589,col,2);
        }
        Label(s.fps+" FPS",600,558,88,47,20,Paper,true,1);
        Label(SyncName(),747,525,286,31,17,Mid);
        bool sync=Hot(44,747,560,285+wide-2*Third,46,SyncName());
        Box(sync?Over:Card,747,560,285+wide-2*Third,46,5);
        Label(s.sync?L("Включена","On","Activada","Ligada","Activée"):L("Выключена","Off","Desactivada","Desligada","Désactivée"),765,559,165,46,18,Paper);
        int knob=wide-2*Third;
        Box(s.sync?Lime:C(0x516058),967+knob,572,46,22,11);Dot(s.sync?Ink:Paper,(s.sync?1001:979)+knob,583,8);
        if(s.sync&&s.fps>(s.screen>0?Gamma.Hz[s.screen]:Gamma.desktopRate))
            Label(L("V-Sync ограничивает частоту экрана.","V-Sync limits output to the display.","V-Sync limita la salida.","V-Sync limita a saída.","La V-Sync limite le débit."),747,608,286,26,15,C(0xe4c38b));
    }
}

