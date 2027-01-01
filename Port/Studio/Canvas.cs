using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;

// Window and drawing code that Gamma Studio, the launcher and the setup share.
internal static class Canvas {
    [DllImport("user32.dll")]internal static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")]internal static extern bool ReleaseCapture();
    [DllImport("user32.dll")]internal static extern IntPtr SendMessage(IntPtr h,int id,IntPtr wp,IntPtr lp);
    [DllImport("user32.dll",EntryPoint="SystemParametersInfoW")]static extern bool SystemParameter(int action,int size,out int value,int flags);
    // False when Windows is set to show no animations.
    internal static bool Animated(){
        int on;return !SystemParameter(0x1042,0,out on,0)||on!=0;
    }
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

// A drawn control, or a drawn text that only screen readers need.
internal sealed class Zone {
    internal int id;
    internal Rectangle box;
    internal string name,value="";
    internal AccessibleRole role=AccessibleRole.PushButton;
    internal AccessibleStates state;
    internal bool icon;      // Has no visible label, so its name is also its tooltip.
    internal bool backdrop=false;  // Takes clicks and dropped files. Its buttons do the same for the keyboard.
    internal Control field=null;  // The real text box that lies over this zone.
    internal bool Stop{get{return !backdrop&&role!=AccessibleRole.StaticText&&role!=AccessibleRole.Alert&&role!=AccessibleRole.ProgressBar&&(state&AccessibleStates.Unavailable)==0;}}
}

// A window that draws its own controls. It gives them keyboard focus, tooltips and screen reader support.
// Render draws the window and adds the visible controls to `zones` in Tab order.
internal abstract class DrawnWindow:Form {
    protected readonly List<Zone> zones=new List<Zone>();
    protected int hover=-1,focus=-1;
    protected bool keyboard;
    protected float scale=1;
    readonly ToolTip tip=new ToolTip{InitialDelay=450,AutoPopDelay=30000};
    bool tipOpen;
    int stop,spokenId=-1;
    string spoken="",alert="";
    Point pointer=Cursor.Position;

    protected DrawnWindow(){tip.Popup+=(s,e)=>tipOpen=true;}
    protected abstract void Render(Graphics g);
    protected abstract void Press(int id);
    // Arrow keys, Home, End and the Page keys, unless a text box has the focus. True when the window used the key.
    protected virtual bool Navigate(Keys key){return false;}
    protected virtual void FocusMoved(int id){}

    protected Zone AddZone(int id,int x,int y,int w,int h,string name=null){
        var z=new Zone{id=id,box=new Rectangle(x,y,w,h),name=name};
        zones.Add(z);return z;
    }
    protected void AddText(string text,int x,int y,int w,int h){
        if(!String.IsNullOrWhiteSpace(text))zones.Add(new Zone{id=-1,box=new Rectangle(x,y,w,h),name=text,role=AccessibleRole.StaticText});
    }
    protected void AddAlert(string text,int x,int y,int w,int h){AddZone(-1,x,y,w,h,text).role=AccessibleRole.Alert;}
    protected bool Lit(int id){return hover==id||keyboard&&focus==id;}
    protected Zone ZoneOf(int id){return id<0?null:zones.FindLast(z=>z.id==id);}
    protected int At(Point p){
        int x=(int)(p.X/scale),y=(int)(p.Y/scale);
        var z=zones.FindLast(v=>v.id>=0&&v.box.Contains(x,y));
        return z==null?-1:z.id;
    }
    // Text inside a control names it, unless the control has a name already. Then the focus ring goes on top.
    void FinishZones(Graphics g){
        foreach(var z in zones.Where(v=>!v.backdrop&&v.role!=AccessibleRole.StaticText).ToList()){
            var inside=zones.Where(v=>v.role==AccessibleRole.StaticText&&
                z.box.Contains(v.box.X+v.box.Width/2,v.box.Y+v.box.Height/2)).ToList();
            if(z.name==null)z.name=String.Join(" ",inside.Select(v=>v.name.Trim()));
            zones.RemoveAll(inside.Contains);
        }
        var target=keyboard?ZoneOf(focus):null;
        if(target==null||target.field!=null)return;
        var ring=Rectangle.Inflate(target.box,3,3);
        ring.Intersect(new Rectangle(2,2,(int)(ClientSize.Width/scale)-5,(int)(ClientSize.Height/scale)-5));
        using(var gap=new Pen(Color.Black,5))g.DrawRectangle(gap,ring);
        using(var edge=new Pen(Color.White,2))g.DrawRectangle(edge,ring);
    }
    void Compose(Graphics g){zones.Clear();Render(g);FinishZones(g);}
    // Draw a preview image and check that every control has a name.
    protected void Preview(Graphics g){
        Compose(g);
        foreach(var z in zones)if(z.Stop&&String.IsNullOrWhiteSpace(z.name))throw new InvalidOperationException("Unnamed control "+z.id);
    }

    protected void FocusZone(int id){
        keyboard=true;focus=id;
        var z=ZoneOf(id);
        stop=Math.Max(0,zones.Where(v=>v.Stop).ToList().FindIndex(v=>v.id==id));
        if(z!=null&&z.field!=null)z.field.Focus();else ActiveControl=null;
        FocusMoved(id);HideTip();
        if(z!=null&&z.icon)tip.Show(z.name,this,(int)(z.box.X*scale),(int)((z.box.Bottom+8)*scale));
        Invalidate();
    }
    void MoveFocus(bool back){
        var stops=zones.Where(z=>z.Stop).ToList();
        if(stops.Count==0)return;
        int i=stops.FindIndex(z=>z.field!=null&&z.field.Focused);
        if(i<0)i=stops.FindIndex(z=>z.id==focus);
        // The focused control is gone. Go on from the place where it was.
        if(i<0)i=back?Math.Min(stop,stops.Count):Math.Min(stop,stops.Count)-1;
        FocusZone(stops[(i+(back?-1:1)+stops.Count)%stops.Count].id);
    }
    bool HideTip(){
        bool open=tipOpen;tipOpen=false;tip.Hide(this);tip.SetToolTip(this,null);return open;
    }
    protected override bool ProcessCmdKey(ref Message m,Keys keys){
        if(keys==Keys.Tab||keys==(Keys.Shift|Keys.Tab)){MoveFocus(keys!=Keys.Tab);return true;}
        if(keys==Keys.Escape&&HideTip())return true;
        if(keyboard&&(keys==Keys.Enter||keys==Keys.Space)){
            var z=ZoneOf(focus);
            if(z!=null&&z.field==null){HideTip();Press(focus);Invalidate();return true;}
        }
        if(keys>=Keys.PageUp&&keys<=Keys.Down&&!zones.Any(z=>z.field!=null&&z.field.Focused)&&Navigate(keys))return true;
        return base.ProcessCmdKey(ref m,keys);
    }
    // Returns false when Windows only repeats the last position, so that it does not end keyboard use.
    protected bool PointerMoved(Point p){
        if(Cursor.Position==pointer)return false;
        pointer=Cursor.Position;
        int id=At(p);
        if(keyboard){keyboard=false;HideTip();Invalidate();}
        if(id!=hover){
            hover=id;Cursor=id<0?Cursors.Default:Cursors.Hand;
            var z=ZoneOf(id);HideTip();
            if(z!=null&&z.icon)tip.SetToolTip(this,z.name);
            Invalidate();
        }
        return true;
    }
    protected override void OnMouseDown(MouseEventArgs e){keyboard=false;HideTip();base.OnMouseDown(e);}
    protected override void OnMouseLeave(EventArgs e){hover=-1;HideTip();Invalidate();base.OnMouseLeave(e);}
    protected override void OnDeactivate(EventArgs e){HideTip();base.OnDeactivate(e);}
    protected override void Dispose(bool disposing){if(disposing)tip.Dispose();base.Dispose(disposing);}

    protected override void OnPaint(PaintEventArgs e){
        base.OnPaint(e);
        e.Graphics.ScaleTransform(scale,scale);Compose(e.Graphics);
        var children=Children();
        int at=keyboard?children.FindIndex(z=>z.id==focus&&z.id>=0):-1;
        if(at<0)spokenId=-1;
        else{
            var z=children[at];string now=z.name+"\n"+z.value+"\n"+z.state;
            if(z.id!=spokenId)Tell(AccessibleEvents.Focus,at);
            else if(now!=spoken){Tell(AccessibleEvents.NameChange,at);Tell(AccessibleEvents.ValueChange,at);Tell(AccessibleEvents.StateChange,at);}
            spokenId=z.id;spoken=now;
        }
        at=children.FindIndex(z=>z.role==AccessibleRole.Alert);
        string text=at<0?"":children[at].name;
        if(text!=alert&&text!="")Tell(AccessibleEvents.SystemAlert,at);
        alert=text;
    }
    void Tell(AccessibleEvents what,int child){BeginInvoke(new Action(()=>AccessibilityNotifyClients(what,child)));}
    // Text boxes are windows of their own, so screen readers find them without this list.
    List<Zone> Children(){return zones.Where(z=>!z.backdrop&&z.field==null).ToList();}
    protected override AccessibleObject CreateAccessibilityInstance(){return new Reader(this);}

    sealed class Reader:ControlAccessibleObject {
        readonly DrawnWindow window;
        internal Reader(DrawnWindow w):base(w){window=w;}
        public override int GetChildCount(){return window.Children().Count;}
        public override AccessibleObject GetChild(int index){
            var all=window.Children();
            return index<0||index>=all.Count?null:new Item(window,all[index],index);
        }
        AccessibleObject Find(int id){return id<0?null:GetChild(window.Children().FindLastIndex(z=>z.id==id));}
        public override AccessibleObject HitTest(int x,int y){
            var p=window.PointToClient(new Point(x,y));
            return window.ClientRectangle.Contains(p)?Find(window.At(p))??this:base.HitTest(x,y);
        }
        public override AccessibleObject GetFocused(){return window.keyboard?Find(window.focus)??this:this;}
    }
    sealed class Item:AccessibleObject {
        readonly DrawnWindow window;readonly Zone first;readonly int index;
        internal Item(DrawnWindow w,Zone z,int i){window=w;first=z;index=i;}
        // Every paint makes new zones, and screen readers keep this object for longer.
        Zone Now{get{return window.ZoneOf(first.id)??first;}}
        public override string Name{get{return Now.name;}set{}}
        public override string Value{get{return Now.value;}set{}}
        public override AccessibleRole Role{get{return Now.role;}}
        public override AccessibleObject Parent{get{return window.AccessibilityObject;}}
        public override AccessibleStates State{get{
            var z=Now;
            if(!z.Stop)return z.state|AccessibleStates.ReadOnly;
            return z.state|AccessibleStates.Focusable|(window.keyboard&&window.focus==z.id?AccessibleStates.Focused:0);
        }}
        public override Rectangle Bounds{get{
            var b=Now.box;float k=window.scale;
            return window.RectangleToScreen(new Rectangle((int)(b.X*k),(int)(b.Y*k),(int)(b.Width*k),(int)(b.Height*k)));
        }}
        public override string DefaultAction{get{return Now.Stop?"Press":null;}}
        public override void DoDefaultAction(){
            int id=first.id;
            if(first.Stop)window.BeginInvoke(new Action(()=>{if(window.ZoneOf(id)!=null){window.Press(id);window.Invalidate();}}));
        }
        public override void Select(AccessibleSelection flags){
            if(first.Stop&&(flags&AccessibleSelection.TakeFocus)!=0)window.FocusZone(first.id);
        }
        public override AccessibleObject Navigate(AccessibleNavigation way){
            if(way==AccessibleNavigation.Next)return Parent.GetChild(index+1);
            if(way==AccessibleNavigation.Previous)return Parent.GetChild(index-1);
            return null;
        }
    }
}
