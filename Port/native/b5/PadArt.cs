// Render GAMMA's controller glyph set at UI resolution. No game images are copied.
// csc /r:System.Drawing.dll /out:QA\PadPS\PadArt.exe native\b5\PadArt.cs
using System;
using System.IO;
using System.Linq;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Collections.Generic;
class PadArt {
 static readonly Dictionary<uint,string> glyphs=new Dictionary<uint,string>{
  {0x16feb6a7,"Cross"},{0x044b1949,"Circle"},{0x3befaeb2,"Square"},{0x8353c9d7,"Triangle"},
  {0x1f3a12c6,"Cross"},{0x36f2a634,"Circle"},{0x24662286,"Square"},{0x8a0eb317,"Triangle"},
  {0x063884f1,"R2"},{0xd9e8ad12,"L2"},{0xac9aa551,"L1"},{0x734a8cb2,"R1"},
  {0xb3951152,"Options"},{0xec6b934c,"Share"},{0x8ed48b65,"R"},{0xee255cf0,"L"},
  {0xc76c7ab4,"Up"},{0x9e32dfe1,"Down"},{0x6e62bb29,"Left"},{0xebddbbc2,"Right"},{0x6592347e,"Pad"}
 };
 static Color C(string value){return ColorTranslator.FromHtml("#"+value);}
 static GraphicsPath Box(int x,int y,int w,int h,int r) {
  GraphicsPath p=new GraphicsPath();
  p.AddArc(x,y,2*r,2*r,180,90);p.AddArc(x+w-2*r,y,2*r,2*r,270,90);
  p.AddArc(x+w-2*r,y+h-2*r,2*r,2*r,0,90);p.AddArc(x,y+h-2*r,2*r,2*r,90,90);p.CloseFigure();return p;
 }
 static void Paint(Graphics g,string k,int tick) {
  g.SmoothingMode=SmoothingMode.AntiAlias;g.PixelOffsetMode=PixelOffsetMode.HighQuality;
  Color white=C("F3F8FF"),dark=C("0B1019"),ink=C("171F2E");
  bool shoulder=k.Length==2&&char.IsDigit(k[1]);
  bool menu=k=="Share"||k=="Options";
  var rim=Box(shoulder?5:menu?22:7,shoulder?22:7,shoulder?118:menu?84:114,shoulder?84:114,shoulder?22:menu?36:57);
  using(var fill=new LinearGradientBrush(new Point(0,8),new Point(0,113),C("394253"),dark))
  using(var shadow=new Pen(Color.FromArgb(230,4,8,13),10))
  using(var edge=new Pen(white,5)){
    g.DrawPath(shadow,rim);g.FillPath(fill,rim);g.DrawPath(edge,rim);
  }
  rim.Dispose();
  if(tick>=0){
    using(var p=new Pen(C("FFE078"),7))g.DrawArc(p,6,6,116,116,-95+90*tick,101);
    if(tick==1||tick==3){g.TranslateTransform(64,64);g.ScaleTransform(.82f,.82f);g.TranslateTransform(-64,-64);}
  }
  using(var pen=new Pen(white,11)){
   pen.StartCap=pen.EndCap=LineCap.Round;pen.LineJoin=LineJoin.Round;
   if(k=="Cross"){
    pen.Color=C("83C5FF");pen.Width=14;
    g.DrawLine(pen,40,40,88,88);g.DrawLine(pen,40,88,88,40);
   }else if(k=="Square"){
    pen.Color=C("FFA6D8");g.DrawRectangle(pen,36,36,56,56);
   }else if(k=="Circle"){
    pen.Color=C("FF786D");pen.Width=12;g.DrawEllipse(pen,33,33,62,62);
   }else if(k=="Triangle"){
    pen.Color=C("59ECCD");g.DrawPolygon(pen,new[]{new Point(64,29),new Point(29,88),new Point(99,88)});
   }else if(k=="Options"){
    pen.Width=8;for(int i=-1;i<=1;i++)g.DrawLine(pen,43,64+i*19,85,64+i*19);
   }else if(k=="Share"){
    pen.Width=8;g.DrawLine(pen,64,28,64,47);g.DrawLine(pen,40,37,48,50);g.DrawLine(pen,88,37,80,50);
    using(var b=Box(43,65,42,27,6))g.DrawPath(pen,b);
   }else if(k.Length==1||shoulder){
    using(var font=new Font("Arial",shoulder?56:69,FontStyle.Bold,GraphicsUnit.Pixel))
    using(var fmt=new StringFormat(StringFormat.GenericTypographic)){
     fmt.Alignment=StringAlignment.Center;fmt.LineAlignment=StringAlignment.Center;
     g.TextRenderingHint=System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
     g.DrawString(k,font,Brushes.White,new PointF(64,65),fmt);
    }
   }else{
    for(int i=0;i<4;i++){
     var state=g.Save();
     g.TranslateTransform(64,64);g.RotateTransform(i*90);
     bool hot=k=="Pad" || k==new[]{"Up","Right","Down","Left"}[i];
     using(var b=new SolidBrush(hot?white:C("6D7B8D")))g.FillPolygon(b,new[]{new Point(-12,-44),new Point(12,-44),new Point(12,-18),new Point(0,-7),new Point(-12,-18)});
     g.Restore(state);
    }
   }
  }
 }
 static Bitmap Render(string name,int frames){
  var bmp=new Bitmap(128*frames,128,PixelFormat.Format32bppArgb);
  using(Graphics g=Graphics.FromImage(bmp))for(int j=0;j<frames;j++){
    var s=g.Save();g.TranslateTransform(j*128,0);Paint(g,name,frames==1?-1:j);g.Restore(s);
  }
  return bmp;
 }
 static void Main(){
  var src=File.ReadAllBytes("native/assets/pc-prompts.bin");
  int count=BitConverter.ToInt32(src,4),offset=8;
  if(count!=glyphs.Count)throw new InvalidDataException();
  var used=new HashSet<uint>();
  for(int j=0;j<count;j++){
    uint id=BitConverter.ToUInt32(src,offset);int n=BitConverter.ToInt32(src,offset+24);offset+=28;
    if(!used.Add(id))throw new InvalidDataException();
    using(var bmp=Render(glyphs[id],n/65536)){
      var bits=bmp.LockBits(new Rectangle(0,0,bmp.Width,128),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);
      if(bits.Stride*128!=n)throw new InvalidDataException();
      Marshal.Copy(bits.Scan0,src,offset,n);
      bmp.UnlockBits(bits);
    }
    offset+=n;
  }
  if(offset!=src.Length)throw new InvalidDataException();
  File.WriteAllBytes("native/assets/ps-prompts.bin",src);
  using(var sheet=new Bitmap(940,380)){
   using(Graphics g=Graphics.FromImage(sheet)){
    g.Clear(C("121923"));
    g.InterpolationMode=InterpolationMode.HighQualityBicubic;
    string[] cells={"Cross","Circle","Square","Triangle","L1","R1","L2","R2","Up","Right","Down","Left","L","R","Share","Options"};
    for(int i=0;i<cells.Length;i++)using(var icon=Render(cells[i],1))g.DrawImage(icon,22+(i%8)*113,18+(i/8)*112,100,100);
    using(var icon=Render("Pad",1))g.DrawImage(icon,22,244,100,100);
    using(var icon=Render("Cross",4))g.DrawImage(icon,146,244,400,100);
    using(var font=new Font("Arial",20,FontStyle.Bold,GraphicsUnit.Pixel))g.DrawString("GAMMA    /    PLAYSTATION",font,Brushes.White,618,283);
   }
   sheet.Save("QA/PadPS/Buttons.png",ImageFormat.Png);
  }
  Console.WriteLine("PlayStation prompts: "+count+" entries, "+src.Length+" bytes");
 }
}
