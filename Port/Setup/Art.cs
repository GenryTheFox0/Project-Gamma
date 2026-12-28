using System;
using System.IO;
using System.Drawing;
using System.Drawing.Text;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Collections.Generic;
internal static class Art {
    internal static readonly Color Lime=Color.FromArgb(196,250,51), Paper=Color.FromArgb(243,246,236),Faint=Color.FromArgb(152,176,168),Ink=Color.FromArgb(9,15,17);
    static readonly PrivateFontCollection fonts=new PrivateFontCollection();
    static readonly Dictionary<string,Font> text=new Dictionary<string,Font>();
    static FontFamily display,body;
    public static Image mark;
    static readonly List<IntPtr> allocated=new List<IntPtr>();
    public static void Load(){
        foreach(string name in new[]{"Black","SemiBold"}){
            using(Stream s=Assembly.GetExecutingAssembly().GetManifestResourceStream(name)){
                byte[] b=new BinaryReader(s).ReadBytes((int)s.Length);
                var p=Marshal.AllocCoTaskMem(b.Length);allocated.Add(p);Marshal.Copy(b,0,p,b.Length);fonts.AddMemoryFont(p,b.Length);
            }
        }
        foreach(var f in fonts.Families){if(f.Name.Contains("Black"))display=f;else if(f.Name.Contains("SemiBold"))body=f;}
        using(var s=Assembly.GetExecutingAssembly().GetManifestResourceStream("Mark"))
        using(var image=Image.FromStream(s)){mark=new Bitmap(image);}
    }
    public static Font Font(int n,bool black){
        string key=n+"_"+black;
        if(!text.ContainsKey(key)){
            var family=black?display:body;var style=black?FontStyle.Italic:FontStyle.Regular;
            if(!family.IsStyleAvailable(style))style=FontStyle.Regular;
            text.Add(key,new Font(family,n,style,GraphicsUnit.Pixel));
        }
        return text[key];
    }
    public static void Draw(Graphics g,string t,float x,float y,int size,Color col,bool black=false){
        using(var brush=new SolidBrush(col))g.DrawString(t,Font(size,black),brush,x,y,StringFormat.GenericTypographic);
    }
    public static void Quality(Graphics g){
        g.SmoothingMode=SmoothingMode.AntiAlias;g.PixelOffsetMode=PixelOffsetMode.HighQuality;
        g.InterpolationMode=InterpolationMode.HighQualityBicubic;g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;
    }
    public static void Field(Graphics g,int w,int h,int cx,int cy,int radius){
        using(var grad=new LinearGradientBrush(new Rectangle(0,0,w,h),Color.FromArgb(20,36,35),Color.FromArgb(6,11,14),45))g.FillRectangle(grad,0,0,w,h);
        var r=new Random(529);
        using(var path=new GraphicsPath()){
            path.AddEllipse(cx-radius,cy-radius,2*radius,2*radius);
            using(var glow=new PathGradientBrush(path)){glow.CenterColor=Color.FromArgb(137,160,193,21);glow.SurroundColors=new[]{Color.Transparent};g.FillPath(glow,path);}
        }
        for(int i=0;i<145;i++){
            double a=6.283*i/145;int d=radius+r.Next(110,680);
            double aa=a+r.Next(1,14)*.001;
            using(var b=new SolidBrush(Color.FromArgb(r.Next(4,27),130,176,60)))g.FillPolygon(b,new[]{new Point(cx,cy),new Point(cx+(int)(d*Math.Cos(a)),cy+(int)(d*Math.Sin(a))),new Point(cx+(int)(d*Math.Cos(aa)),cy+(int)(d*Math.Sin(aa)))});
        }
        using(var br=new SolidBrush(Color.FromArgb(55,0,0,0)))
          for(int y=0;y<h;y+=6)for(int x=(y%12==0?0:3);x<w;x+=6)g.FillEllipse(br,x,y,2,2);
        for(int i=0;i<330;i++){
            int x=r.Next(w),y=r.Next(h),sz=r.Next(1,10);
            using(var pen=new Pen(Color.FromArgb(r.Next(12,120),Lime),r.Next(1,3)))g.DrawLine(pen,x,y,x+sz,y-sz/2);
        }
    }
    public static void Banner(string path){
        using(var b=new Bitmap(1280,640,PixelFormat.Format32bppArgb))
        using(var g=Graphics.FromImage(b)){
            Quality(g);Field(g,1280,640,946,320,530);
            using(var grad=new LinearGradientBrush(new Rectangle(0,0,880,640),Color.FromArgb(236,8,15,18),Color.FromArgb(0,8,15,18),0f))g.FillRectangle(grad,0,0,880,640);
            using(var brush=new SolidBrush(Lime)){
                g.FillPolygon(brush,new[]{new Point(0,0),new Point(21,0),new Point(0,170)});
                g.FillPolygon(brush,new[]{new Point(1280,640),new Point(1259,640),new Point(1280,470)});
                g.FillRectangle(brush,74,110,84,6);g.FillRectangle(brush,74,444,133,44);
            }
            Draw(g,"THE INCREDIBLE HULK   /   PC",182,97,23,Paper);
            Draw(g,"PROJECT",72,166,63,Paper,true);
            Draw(g,"GAMMA",65,214,145,Lime,true);
            Draw(g,"BETA  4",96,449,25,Ink,true);
            Draw(g,"WINDOWS x64   /   DX12   /   DX11   /   VULKAN",229,453,18,Paper);
            Draw(g,"GENRYTHEFOX",74,552,17,Faint,true);
            g.DrawImage(mark,629,-2,649,649);
            b.Save(path,ImageFormat.Png);
        }
    }
    public static void Icon(string file){
        int[] sizes={16,24,32,48,64,128,256};
        using(var f=new BinaryWriter(File.Create(file))){
            f.Write((short)0);f.Write((short)1);f.Write((short)sizes.Length);
            int next=6+16*sizes.Length;
            var bytes=new List<byte[]>();
            foreach(int n in sizes){
                using(var b=new Bitmap(n,n,PixelFormat.Format32bppArgb))
                using(var g=Graphics.FromImage(b))
                using(var s=new MemoryStream()){
                    Quality(g);g.DrawImage(mark,0,0,n,n);b.Save(s,ImageFormat.Png);
                    var data=s.ToArray();bytes.Add(data);
                    f.Write((byte)n);f.Write((byte)n);f.Write((short)0);f.Write((short)1);f.Write((short)32);f.Write(data.Length);f.Write(next);next+=data.Length;
                }
            }
            foreach(var v in bytes)f.Write(v);
        }
    }
#if ART_BUILD
    public static void Main(string[] args){Load();Banner(args[0]);Icon(args[1]);}
#endif
}
