using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Windows.Forms;

// Window size, full screen and the adaptive layout of the launcher.
// The pages are written for 1080 x 746 units. Arrange turns the real window into at least that many units,
// and the pages use the surplus: `wide` and `tall` for the content, `margin` beside it on very wide screens.
partial class Launcher {
    const int BaseW=1080,BaseH=746,ContentW=1600;
    int W=BaseW,H=BaseH,margin,wide,tall,left;
    float dpi=1;
    bool FullScreen{get{return WindowState==FormWindowState.Maximized;}}

    void Arrange(Size client){
        float fit=Math.Min(client.Width/(float)BaseW,client.Height/(float)BaseH);
        // A large window makes the controls larger, but it also gives the content more room.
        scale=Math.Min(fit,Math.Max(1.25f*dpi,.85f*fit));
        W=Math.Max(BaseW,(int)Math.Round(client.Width/scale));
        H=Math.Max(BaseH,(int)Math.Round(client.Height/scale));
        margin=Math.Max(0,(W-ContentW)/2);
        wide=Math.Min(W,ContentW)-BaseW;tall=H-BaseH;
        awardPage=Math.Min(awardPage,AwardPages-1);
    }
    // Draw a group of controls somewhere else. Its own coordinates stay the same.
    void Place(int dx,int dy,Action draw){
        var state=g.Save();g.TranslateTransform(dx,dy);
        left+=dx;shift+=dy;
        draw();
        left-=dx;shift-=dy;
        g.Restore(state);
    }
    // Fill `box` with the picture part that suits a box of w x h. Another shape crops it and never stretches it.
    void Cover(Bitmap art,Rectangle part,Rectangle box,int w,int h,float focusX){
        float ratio=(box.Width*h)/(float)(box.Height*w);
        RectangleF source=part;
        if(ratio>1){source.Height/=ratio;source.Y+=(part.Height-source.Height)*.35f;}
        else{source.Width*=ratio;source.X+=(part.Width-source.Width)*focusX;}
        g.DrawImage(art,box,source.X,source.Y,source.Width,source.Height,GraphicsUnit.Pixel);
    }
    Bitmap scene;
    string sceneKey="";
    // Scaling and fading a picture takes most of the paint time, so the finished background is kept until it changes.
    void Scenery(string name,Action draw){
        var size=new Size((int)Math.Ceiling(W*scale),(int)Math.Ceiling(H*scale));
        string key=name+size+scale;
        if(key!=sceneKey){
            if(scene!=null)scene.Dispose();
            scene=new Bitmap(size.Width,size.Height,PixelFormat.Format32bppPArgb);sceneKey=key;
            var window=g;
            using(g=Graphics.FromImage(scene)){Quality();g.ScaleTransform(scale,scale);g.Clear(Ink);draw();}
            g=window;
        }
        var state=g.Save();
        g.SetClip(new Rectangle(0,66,W,H-66));g.ResetTransform();
        g.InterpolationMode=InterpolationMode.NearestNeighbor;g.CompositingMode=CompositingMode.SourceCopy;
        g.DrawImage(scene,new Rectangle(Point.Empty,size),0,0,size.Width,size.Height,GraphicsUnit.Pixel);
        g.Restore(state);
    }
    void Quality(){
        g.SmoothingMode=SmoothingMode.AntiAlias;g.PixelOffsetMode=PixelOffsetMode.HighQuality;
        g.InterpolationMode=InterpolationMode.HighQualityBicubic;g.TextRenderingHint=System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
    }
    // Mouse position inside a control, in the coordinates that its page uses.
    int Within(int id,int x,int start){
        var z=ZoneOf(id);
        return (int)(x/scale)-(z==null?0:z.box.X-start);
    }
    void ToggleFull(){
        WindowState=FullScreen?FormWindowState.Normal:FormWindowState.Maximized;
        PersistLauncher();Invalidate();
    }
    protected override void OnResize(EventArgs e){
        base.OnResize(e);
        if(proof||ClientSize.Width<1||ClientSize.Height<1||WindowState==FormWindowState.Minimized)return;
        Arrange(ClientSize);Invalidate();
    }
    // The window has no frame, so its edges and corners act as one.
    protected override void WndProc(ref Message m){
        base.WndProc(ref m);
        if(m.Msg!=0x84||m.Result!=new IntPtr(1)||FullScreen)return;
        long packed=m.LParam.ToInt64();
        var p=PointToClient(new Point((short)packed,(short)(packed>>16)));
        int edge=(int)(6*dpi),corner=(int)(14*dpi),w=ClientSize.Width,h=ClientSize.Height;
        if(p.X>=edge&&p.Y>=edge&&p.X<w-edge&&p.Y<h-edge)return;
        int x=p.X<corner?0:p.X>=w-corner?2:1,y=p.Y<corner?0:p.Y>=h-corner?2:1;
        m.Result=new IntPtr(new[]{13,12,14, 10,1,11, 16,15,17}[y*3+x]);
    }
}
