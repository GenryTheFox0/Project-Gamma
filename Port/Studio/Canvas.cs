using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Runtime.InteropServices;

// Window and drawing code that Gamma Studio, the launcher and the setup share.
internal static class Canvas {
    [DllImport("user32.dll")]internal static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")]internal static extern bool ReleaseCapture();
    [DllImport("user32.dll")]internal static extern IntPtr SendMessage(IntPtr h,int id,IntPtr wp,IntPtr lp);
    internal static void Box(Graphics g,Color c,int x,int y,int w,int h,int r=0){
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
    internal static void Line(Graphics g,Color c,int x,int y,int x1,int y1,float width=1){
        using(var pen=new Pen(c,width))g.DrawLine(pen,x,y,x1,y1);
    }
    // One line of text, centred vertically and shortened with an ellipsis.
    internal static StringFormat SingleLine(bool center){
        return new StringFormat(StringFormat.GenericTypographic){
            FormatFlags=StringFormatFlags.NoWrap,Trimming=StringTrimming.EllipsisCharacter,
            Alignment=center?StringAlignment.Center:StringAlignment.Near,LineAlignment=StringAlignment.Center};
    }
    // GDI+ reads the font from this memory until the collection is disposed. The caller frees it afterwards.
    internal static IntPtr AddFont(PrivateFontCollection fonts,Stream source){
        using(var reader=new BinaryReader(source)){
            var raw=reader.ReadBytes((int)source.Length);
            var p=Marshal.AllocCoTaskMem(raw.Length);
            Marshal.Copy(raw,0,p,raw.Length);fonts.AddMemoryFont(p,raw.Length);
            return p;
        }
    }
}
