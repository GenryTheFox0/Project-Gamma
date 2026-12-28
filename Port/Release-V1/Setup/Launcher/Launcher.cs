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
[assembly: AssemblyVersion("1.0.1.0")]
partial class Launcher : Form {
    const int W=1080,H=746;
    const int Start=56,End=538;
    static Color C(int rgb){return Color.FromArgb(255,rgb>>16,(rgb>>8)&255,rgb&255);}
    static readonly Color Ink=C(0x0d1110),Paper=C(0xf0f4eb),Lime=C(0xc0fa3d),Mid=C(0xa6b1aa),
        Dim=C(0x738079),Card=C(0x1d2422),Over=C(0x29332e),Rule=C(0x303935);
    Graphics g;
    Choices s;
    string baseline;
    bool proof,dragging,keyboard;
    int hover=-1,focus=10,menu=0,index=0;
    float scale=1;
    IntPtr active;
    Timer timer=new Timer();
    string notice="";
    DateTime deadline;
    sealed class HitBox {
        public int id;
        public Rectangle box;
        public HitBox(int i,Rectangle r){id=i;box=r;}
    }
    readonly List<HitBox> hits=new List<HitBox>();
    PrivateFontCollection fonts=new PrivateFontCollection();
    readonly List<IntPtr> allocated=new List<IntPtr>();
    FontFamily title,body;
    Bitmap hero,mark;
    readonly Dictionary<string,Font> faces=new Dictionary<string,Font>();
    static Stream Asset(string name){return Assembly.GetExecutingAssembly().GetManifestResourceStream(name);}
    void FontAsset(string name){
        using(var st=Asset(name))using(var b=new BinaryReader(st)){
            var raw=b.ReadBytes((int)st.Length);
            var p=Marshal.AllocCoTaskMem(raw.Length);allocated.Add(p);
            Marshal.Copy(raw,0,p,raw.Length);
            fonts.AddMemoryFont(p,raw.Length);
        }
    }
    internal Launcher(bool testing){
        proof=testing;
        Gamma.Displays();s=new Choices(Gamma.Config);baseline=s.Fingerprint();
        Text="Project GAMMA";BackColor=Ink;DoubleBuffered=true;KeyPreview=true;
        FormBorderStyle=FormBorderStyle.None;StartPosition=FormStartPosition.CenterScreen;
        AutoScaleMode=AutoScaleMode.None;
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
        using(var ctx=CreateGraphics())scale=Math.Min(1.7f,Math.Min(ctx.DpiX/96f,Math.Min((area.Width-16f)/W,(area.Height-18f)/H)));
        ClientSize=new Size((int)Math.Round(W*scale),(int)Math.Round(H*scale));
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
        if(w<=0||h<=0)return;
        using(var b=new SolidBrush(c)){
            if(r==0){g.FillRectangle(b,x,y,w,h);return;}
            using(var path=new GraphicsPath()){
                int d=r*2;
                path.AddArc(x,y,d,d,180,90);path.AddArc(x+w-d,y,d,d,270,90);
                path.AddArc(x+w-d,y+h-d,d,d,0,90);path.AddArc(x,y+h-d,d,d,90,90);
                path.CloseFigure();g.FillPath(b,path);
            }
        }
    }
    void RuleAt(int x,int y,int x1,int y1,Color c,float width=1){
        using(var pen=new Pen(c,width)){g.DrawLine(pen,x,y,x1,y1);}
    }
    void Dot(Color c,int x,int y,int r){using(var b=new SolidBrush(c))g.FillEllipse(b,x-r,y-r,2*r,2*r);}
    void Label(string str,int x,int y,int w,int h,int size,Color c,bool bold=false,int alignment=0){
        using(var b=new SolidBrush(c))using(var f=(StringFormat)StringFormat.GenericTypographic.Clone()){
            f.Alignment=(StringAlignment)alignment;f.LineAlignment=StringAlignment.Center;
            f.FormatFlags|=StringFormatFlags.NoWrap;f.Trimming=StringTrimming.EllipsisCharacter;
            Font face=Face(size,bold);
            while(size>12&&g.MeasureString(str,face,4096,f).Width>w+1)face=Face(--size,bold);
            g.DrawString(str,face,b,new RectangleF(x,y,w,h),f);
        }
    }
    bool Hot(int id,int x,int y,int w,int h){
        hits.Add(new HitBox(id,new Rectangle(x,y,w,h)));
        if(keyboard&&focus==id)RuleAt(x+6,y+h-2,x+w-6,y+h-2,Lime,2);
        return hover==id||(keyboard&&focus==id);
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
        bool hot=Hot(id,x,450,w,49);
        Box(hot||menu==id?Over:Card,x,450,w,49,6);
        Label(value,x+17,449,w-58,49,20,Paper);
        Glyph(x+w-37,464,0,hot?Lime:Mid);
    }
    int Knob(int fps){return Start+(int)Math.Round((fps-30)*(End-Start)/210.0);}
    void Video(){
        Label(L("Рендер","Renderer","Renderizador","Renderizador","Rendu"),48,411,340,28,17,Mid);
        Box(Card,48,450,358,49,6);
        for(int i=0;i<3;i++){
            int x=52+117*i;
            bool on=s.renderer==i,over=Hot(20+i,x,453,116,43);
            if(on||over)Box(on?C(0x343f2b):Over,x,454,116,41,4);
            Label(Gamma.Renderers[i],x,451,116,45,18,on?Lime:over?Paper:Mid,false,1);
        }
        Picker(30,430,292,L("Экран","Display mode","Pantalla","Tela","Écran"),Output(s.screen,true));
        Picker(31,747,285,L("Разрешение 3D","3D resolution","Resolución 3D","Resolução 3D","Résolution 3D"),Gamma.Scene[s.scene]);
        string hz=Gamma.desktopRate+Freq();
        Label(Gamma.desktopX+" × "+Gamma.desktopY+"  ·  "+hz,551,412,170,28,14,Dim,false,2);
        Label(L("Лимит кадров","Frame rate limit","Límite de FPS","Limite de FPS","Limite d’images"),48,524,190,33,19,Paper);
        bool target=Hot(40,234,524,221,33);
        Label(L("Как у монитора","Match display","Igualar pantalla","Usar monitor","Suivre l’écran")+"  "+hz,234,524,221,33,16,target?Paper:Lime);
        bool h=Hot(41,43,560,511,46);
        int px=Knob(s.fps);
        Box(C(0x3c4741),Start,579,End-Start,6,3);Box(Lime,Start,579,Math.Max(6,px-Start),6,3);
        foreach(int point in new[]{30,60,120,165,200,240}){
            int x=Knob(point);
            if(point!=30&&point!=240)RuleAt(x,588,x,593,Dim);
            Label(point.ToString(),x-20,595,40,28,14,point==s.fps?Lime:Mid,false,1);
        }
        Dot(Ink,px,582,12);Dot(h||dragging?Paper:Lime,px,582,9);Dot(Ink,px,582,3);
        Box(Card,566,560,156,46,5);
        for(int i=0;i<2;i++){
            int x=566+i*120;
            var col=Hot(42+i,x,560,36,46)?Lime:Mid;
            RuleAt(x+12,583,x+24,583,col,2);if(i==1)RuleAt(x+18,577,x+18,589,col,2);
        }
        Label(s.fps+" FPS",600,558,88,47,20,Paper,true,1);
        Label(SyncName(),747,525,286,31,17,Mid);
        bool sync=Hot(44,747,560,285,46);
        Box(sync?Over:Card,747,560,285,46,5);
        Label(s.sync?L("Включена","On","Activada","Ligada","Activée"):L("Выключена","Off","Desactivada","Desligada","Désactivée"),765,559,165,46,18,Paper);
        Box(s.sync?Lime:C(0x516058),967,572,46,22,11);Dot(s.sync?Ink:Paper,s.sync?1001:979,583,8);
        if(s.sync&&s.fps>(s.screen>0?Gamma.Hz[s.screen]:Gamma.desktopRate))
            Label(L("V-Sync ограничивает частоту экрана","V-Sync limits output to the display","V-Sync limita la salida","V-Sync limita a saída","La V-Sync limite le débit"),747,608,286,26,15,C(0xe4c38b));
    }
}

