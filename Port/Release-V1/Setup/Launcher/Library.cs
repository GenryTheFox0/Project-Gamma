using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;
using System.Linq;

partial class Launcher {
    int page,slide,awardPage;
    Bitmap skyline,workshop,fist;
    int rememberedVolume=22;
    bool libraryReady;
    string[] titles=new string[52],titlesRu=new string[52],titlesPt=new string[52];
    int[] scores=new int[52];
    readonly Dictionary<int,DateTime> earned=new Dictionary<int,DateTime>();
    readonly List<string> mods=new List<string>();
    string[] times=new string[7];
    int points;
    string Player(){return L("Игрок","Player","Jugador","Jogador","Joueur");}
    string TabName(int p){
        if(p==0)return L("Главная","Home","Inicio","Início","Accueil");
        if(p==1)return L("Профили","Profiles","Perfiles","Perfis","Profils");
        if(p==2)return L("Моды","Mods","Mods","Mods","Mods");
        if(p==3)return L("Достижения","Achievements","Logros","Conquistas","Succès");
        return L("Настройки","Settings","Ajustes","Configuração","Paramètres");
    }
    static string SavesAt(int n){
        return Gamma.PathOf(n==1?@"Gamma\Saves":@"Gamma\Profiles\Player-"+n);
    }
    static Bitmap ReadArt(string name){using(var st=Asset(name))using(var img=Image.FromStream(st))return new Bitmap(img);}
    void InitLibrary(){
        skyline=ReadArt("Sky");workshop=ReadArt("Brazil");fist=ReadArt("GammaMark");
        using(var st=Asset("Captions"))using(var reader=new StreamReader(st,Encoding.UTF8)){
            string line;
            while((line=reader.ReadLine())!=null){
                var cols=line.Split('\t');
                if(cols.Length!=5)throw new InvalidDataException("Award catalogue");
                int key=Int32.Parse(cols[0]);
                titles[key]=cols[1];titlesRu[key]=cols[2];titlesPt[key]=cols[3];scores[key]=Int32.Parse(cols[4]);
            }
        }
        RefreshLibrary();
    }
    void RefreshLibrary(){
        mods.Clear();earned.Clear();points=0;libraryReady=true;
        try{
            for(int i=1;i<=6;++i){
                string save=Path.Combine(SavesAt(i),@"HULK.SAV\HULK.SAV");
                times[i]=File.Exists(save)?File.GetLastWriteTime(save).ToString("dd.MM.yyyy   HH:mm"):"";
            }
            var list=Gamma.PathOf(@"Mods\enabled.txt");
            if(File.Exists(list)&&new FileInfo(list).Length<=1024*1024)
                foreach(var entry in File.ReadLines(list)){
                    string name=entry.Trim();
                    if(name.Length>0&&!name.StartsWith("#")&&!name.StartsWith(";")&&!mods.Contains(name))mods.Add(name);
                }
            CheckHD();
            var journal=Gamma.PathOf(@"Gamma\Direct\"+(s.profile==1?"hdd":"hdd-profile-"+s.profile)+@"\achievements.bin");
            if(File.Exists(journal)){
                long length=new FileInfo(journal).Length;
                if(length>800||length%16!=0)throw new InvalidDataException();
                using(var data=new BinaryReader(new FileStream(journal,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))){
                    for(int i=0;i<length/16;i++){
                        uint id=data.ReadUInt32(),reserved=data.ReadUInt32();ulong seconds=data.ReadUInt64();
                        if(reserved!=0||id<2||id>51||seconds==0||seconds>253402300799UL||earned.ContainsKey((int)id))throw new InvalidDataException();
                        earned[(int)id]=new DateTime(1970,1,1,0,0,0,DateTimeKind.Utc).AddSeconds(seconds).ToLocalTime();
                        points+=scores[id];
                    }
                }
            }
        }catch(Exception){libraryReady=false;earned.Clear();points=0;}
    }
    string AwardTitle(int n){return s.lang==1?titlesRu[n]:s.lang==3?titlesPt[n]:titles[n];}
    void OpenPage(int n){
        page=n;menu=0;focus=n==0?10:12+n;hover=-1;
        if(page==3)awardPage=0;
        RefreshLibrary();Invalidate();
    }
    void HeaderIV(){
        Box(Ink,0,0,W,68);
        Place(margin,0,HeaderTabs);
        Place(margin+wide,0,HeaderUser);
        Place(W-BaseW,0,HeaderWindow);
    }
    void HeaderTabs(){
        g.DrawImage(mark,new Rectangle(36,15,37,37));
        int[] x={98,205,312,404,551,687};
        for(int i=0;i<5;i++){
            int width=x[i+1]-x[i]-4;
            bool hot=Hot(12+i,x[i],4,width,59);
            Label(TabName(i),x[i],2,width,58,18,page==i?Paper:hot?Lime:Mid,false,1);
            if(page==i)Box(Lime,x[i]+15,61,width-30,3,1);
        }
    }
    void HeaderUser(){
        bool user=Hot(17,705,7,143,50);Dot(C(0x3c5132),731,32,19);
        var pre=g.Save();using(var crop=new GraphicsPath()){crop.AddEllipse(714,15,34,34);g.SetClip(crop);g.DrawImage(fist,new Rectangle(714,15,34,34));}g.Restore(pre);
        Label(Player()+" "+s.profile,759,1,89,61,17,user?Lime:Paper);
        var col=Hot(3,846,8,66,50,L("Язык: русский","Language: English","Idioma: español","Idioma: português","Langue : français"))?Lime:Mid;
        Label(Gamma.Languages[s.lang],850,0,36,64,16,col,true,1);Glyph(886,22,0,col);
        RuleAt(921,21,921,43,Rule);
    }
    void HeaderWindow(){
        var col=Hot(4,930,6,42,52,L("Свернуть","Minimize","Minimizar","Minimizar","Réduire"),true)?Lime:Mid;RuleAt(943,36,959,36,col,2);
        string full=FullScreen?L("Выйти из полноэкранного режима (F11)","Exit full screen (F11)","Salir de pantalla completa (F11)","Sair da tela cheia (F11)","Quitter le plein écran (F11)"):
            L("На весь экран (F11)","Full screen (F11)","Pantalla completa (F11)","Tela cheia (F11)","Plein écran (F11)");
        col=Hot(6,973,6,42,52,full,true)?Lime:Mid;Glyph(987,25,FullScreen?7:6,col);
        col=Hot(5,1016,6,44,52,CloseName(),true)?Lime:Mid;RuleAt(1031,25,1045,39,col,2);RuleAt(1045,25,1031,39,col,2);
    }
    void FillFade(int x,int y,int w,int h,Color a,Color b,float angle){
        var box=new Rectangle(x,y,w,h);
        using(var brush=new LinearGradientBrush(box,a,b,angle))g.FillRectangle(brush,box);
    }
    void Badge(int x,int y,int size,Color color){
        var state=g.Save();g.TranslateTransform(x,y);g.ScaleTransform(size/60f,size/60f);
        using(var p=new Pen(color,3.8f)){
            p.LineJoin=LineJoin.Round;p.StartCap=p.EndCap=LineCap.Round;
            g.DrawBezier(p,14,9,14,53,46,53,46,9);
            g.DrawLine(p,14,9,46,9);
            g.DrawLines(p,new[]{new Point(14,14),new Point(5,14),new Point(7,24),new Point(18,30)});
            g.DrawLines(p,new[]{new Point(46,14),new Point(55,14),new Point(53,24),new Point(42,30)});
            g.DrawLine(p,30,42,30,51);g.DrawLine(p,20,52,40,52);
            g.DrawLine(p,26,22,29,25);g.DrawLine(p,29,25,35,18);
        }
        g.Restore(state);
    }
    void CoverText(){
        var state=g.Save();g.TranslateTransform(82,121);
        using(var skew=new Matrix(1,0,-.11f,1,11,0)){g.MultiplyTransform(skew);}
        left+=82;shift+=121;Label("THE INCREDIBLE",12,0,336,43,27,Paper,true);left-=82;shift-=121;
        using(var path=new GraphicsPath()){
            var style=title.IsStyleAvailable(FontStyle.Bold)?FontStyle.Bold:FontStyle.Regular;
            path.AddString("HULK",title,(int)style,123,new Point(5,13),StringFormat.GenericTypographic);
            using(var shadow=new Pen(Color.FromArgb(230,4,10,7),7)){shadow.LineJoin=LineJoin.Round;g.DrawPath(shadow,path);}
            using(var edge=new Pen(C(0xe4fd94),1.6f))g.DrawPath(edge,path);
            using(var brush=new LinearGradientBrush(new Rectangle(0,39,328,128),C(0xe4ff91),C(0x86c41c),90f))g.FillPath(brush,path);
        }
        g.Restore(state);
        Label("PROJECT GAMMA",86,288,156,25,17,Lime,true);
        RuleAt(229,294,229,307,Color.FromArgb(140,184,199,176));
        Label("V1.0.2",246,288,86,25,16,Paper,true);
    }
    void HeroIV(){
        Scenery("hero"+slide,HeroArt);
        Place(margin,tall/2,Cover);
        Place(margin+wide,tall,Slides);
    }
    void HeroArt(){
        var region=new Rectangle(16,67,W-32,441+tall);
        var state=g.Save();g.SetClip(region);
        Bitmap art=slide==0?hero:slide==1?skyline:workshop;
        if(slide==0)Cover(art,new Rectangle(354,5,1566,659),region,1048,441,.55f);
        else{
            int h=Math.Min(art.Height,art.Width*441/1048);
            Cover(art,new Rectangle(0,Math.Max(0,(art.Height-h)/2),art.Width,h),region,1048,441,.6f);
        }
        FillFade(16,66,695+margin,448+tall,Color.FromArgb(244,5,12,10),Color.FromArgb(0,5,12,10),0f);
        FillFade(16,67,W-30,76,Color.FromArgb(99,8,14,12),Color.Transparent,90f);
        FillFade(16,311+tall,W-30,198,Color.Transparent,Ink,90f);
        FillFade(16,403+tall,W-30,105,Color.Transparent,Ink,90f);
        g.Restore(state);
    }
    void Cover(){
        CoverText();
        bool play=Hot(10,84,334,241,59);
        Box(play?C(0xd8ff7c):Lime,84,334,241,59,7);
        using(var b=new SolidBrush(Ink))g.FillPolygon(b,new[]{new Point(135,354),new Point(135,374),new Point(149,364)});
        string launch=active!=IntPtr.Zero?L("ВЕРНУТЬСЯ","RESUME","VOLVER","VOLTAR","REPRENDRE"):L("ИГРАТЬ","PLAY","JUGAR","JOGAR","JOUER");
        Label(launch,162,332,135,60,24,Ink,true,1);
        bool mu=Hot(84,338,334,59,59,MusicName(),true);
        Box(mu?Over:Color.FromArgb(200,24,31,29),338,334,59,59,7);
        for(int i=0;i<5;i++){
            int h=s.music&&s.volume>0?new[]{8,20,28,16,10}[i]:3;
            Box(mu?Lime:Paper,354+i*6,364-h/2,3,h,1);
        }
        var c=Hot(1,83,400,310,38)?Lime:Mid;Glyph(87,410,1,c);
        var caption=String.IsNullOrEmpty(times[s.profile])?L("Новое прохождение","New game","Nueva partida","Novo jogo","Nouvelle partie"):L("Сохранение","Saved","Guardado","Progresso","Sauvegarde")+"  "+times[s.profile];
        Label(caption,118,401,290,37,16,c);
    }
    void Slides(){
        Label(slide==0?L("Переулок","The alley","El callejón","O beco","La ruelle"):slide==1?L("Манхэттен","Manhattan","Manhattan","Manhattan","Manhattan"):L("Бразилия","Brazil","Brasil","Brasil","Brésil"),634,392,220,45,17,Paper,false,2);
        for(int i=0;i<2;i++){
            int x=888+i*122;
            bool hot=Hot(85+i,x-20,394,40,41,i==0?L("Предыдущая картинка","Previous picture","Imagen anterior","Imagem anterior","Image précédente"):L("Следующая картинка","Next picture","Imagen siguiente","Próxima imagem","Image suivante"),true);Dot(hot?Lime:C(0x213028),x,415,17);
            int k=i==0?-1:1;
            RuleAt(x-3*k,409,x+3*k,415,hot?Ink:Paper,2);RuleAt(x-3*k,421,x+3*k,415,hot?Ink:Paper,2);
        }
        int x0=922;
        for(int i=0;i<3;i++){int w=slide==i?22:9;Box(slide==i?Lime:Dim,x0,413,w,5,2);x0+=w+6;}
    }
    void Cards(){
        var gold=C(0xf0c071);
        int extra=wide/3;
        for(int i=0;i<3;i++){
            int x=47+(334+extra)*i,y=466,w=318+extra;
            bool hot=Hot(90+i,x,y,w,154);
            Box(hot?Lime:Rule,x,y,w,154,10);Box(hot?C(0x222e27):C(0x19201e),x+1,y+1,w-2,152,9);
            Place(extra,0,()=>CardArt(i,x,y,gold));
            CardText(i,x,y,extra,hot,gold);
        }
    }
    void CardArt(int i,int x,int y,Color gold){
            g.SetClip(new Rectangle(x+147,y+5,166,144),CombineMode.Intersect);
            if(i==0){
                g.DrawImage(skyline,new Rectangle(x+115,y+4,203,150),715,35,1068,940,GraphicsUnit.Pixel);
                FillFade(x+141,y,184,156,C(0x19201e),Color.FromArgb(100,14,26,24),0f);
                FillFade(x+141,y,179,156,Color.Transparent,Color.FromArgb(115,13,16,15),90f);
            } else if(i==1){
                Dot(C(0x393228),x+246,y+91,48);Dot(C(0x2d2b22),x+246,y+91,41);Badge(x+214,y+60,64,gold);
            }else{
                var old=g.Save();g.TranslateTransform(x+240,y+91);g.RotateTransform(-11);
                for(int j=2;j>=0;j--){Box(j==2?C(0x82be4b):j==1?C(0x398d74):C(0x28625c),-39+j*11,-25-j*11,66,67,10);}
                Glyph(-16,-4,3,Paper);g.Restore(old);
            }
    }
    void CardText(int i,int x,int y,int extra,bool hot,Color gold){
            if(i==1)Badge(x+17,y+15,24,gold);else Glyph(x+19,y+18,i==0?1:3,Lime);
            Label(i==0?L("Мой профиль","My profile","Mi perfil","Meu perfil","Mon profil"):TabName(i==1?3:2),x+49,y+10,214,36,18,Paper);
            Glyph(x+277+extra,y+17,5,hot?Lime:Mid);
            string val=i==0?Player()+" "+s.profile:i==1?(libraryReady?earned.Count+" / 50":"—"):mods.Count.ToString();
            Label(val,x+19,y+61,173+extra,51,32,Paper,true);
            string info=i==0?Gamma.Renderers[s.renderer]+"  ·  "+s.fps+" FPS":i==1?points+" / 1000 G":L("Включено","Enabled","Activos","Ativos","Activés");
            Label(info,x+21,y+112,186,25,16,i==1?gold:Mid);
    }
}