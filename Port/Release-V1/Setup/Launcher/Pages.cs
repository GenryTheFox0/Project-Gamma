using System;
using System.IO;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Linq;
using System.Windows.Forms;
partial class Launcher {
    void FooterIV(){
        RuleAt(44,635,W-44,635,Rule);
        MusicBar();
        RuleAt(459,663,459,699,Rule);
        if(notice!=""){
            AddAlert(notice,471,655,548,50);
            Label(notice,471,655,548,50,18,Lime,false,1);return;
        }
        int[] starts={478,589,718};
        for(int i=0;i<3;i++){
            int x=starts[i];
            var col=Hot(50+i,x,658,108,46)?Lime:Mid;
            Label(Gamma.Sites[i],x,658,86,46,17,col);
            Glyph(x+(i==1?70:60),671,5,col);
        }
        var c=Hot(53,819,657,225,47)?Paper:Lime;
        Glyph(825,670,4,c);Label(Support(),857,657,182,47,17,c);
        if(page==0){
            Dot(Lime,51,724,3);
            Label("PROJECT GAMMA   /   "+Gamma.Version,63,712,230,25,13,Dim);
            Label(L("Снимки","Photos","Fotos","Fotos","Photos"),884,709,135,28,14,Hot(2,882,706,151,35)?Lime:Dim,false,2);
            Glyph(1020,713,5,Dim);
        }
    }
    void Backdrop(){
        var old=g.Save();g.SetClip(new Rectangle(16,66,1048,565));
        g.DrawImage(skyline,new Rectangle(16,66,1048,565));
        Box(Color.FromArgb(224,10,16,14),16,66,1048,565);
        FillFade(16,310,1048,327,Color.Transparent,Ink,90);
        g.Restore(old);
        Label(TabName(page),48,83,652,62,34,Paper,true);
        if(page==1||page==4){
            bool hot=Hot(60,836,91,197,47);
            Box(hot?Paper:Lime,836,91,197,47,5);
            Label(L("Применить","Apply","Aplicar","Aplicar","Appliquer"),836,90,197,46,18,Ink,true,1);
        }
    }
    void Profiles(){
        Label(L("Выбранный профиль откроется при запуске игры.","The game opens with the selected profile.","El juego abre el perfil elegido.","O jogo abre o perfil escolhido.","Le jeu ouvre le profil sélectionné."),49,141,808,29,18,Mid);
        for(int i=0;i<6;i++){
            int x=48+(i%3)*335,y=191+(i/3)*169;
            bool sel=s.profile==i+1,hot=Hot(120+i,x,y,314,150);
            Box(sel?Lime:hot?Mid:Rule,x,y,314,150,9);Box(sel?C(0x243021):hot?Over:Card,x+2,y+2,310,146,8);
            Label(Player()+" "+(i+1),x+21,y+12,235,46,26,sel?Lime:Paper,true);
            Dot(sel?Lime:Dim,x+283,y+35,7);Dot(sel?Lime:Card,x+283,y+35,5);
            bool empty=String.IsNullOrEmpty(times[i+1]);
            Label(empty?L("Новая игра","New game","Nueva partida","Novo jogo","Nouvelle partie"):L("Сохранение","Save","Partida","Progresso","Sauvegarde"),x+22,y+72,278,28,18,Mid);
            Label(empty?"—":times[i+1],x+22,y+101,278,30,19,Paper);
        }
        var c=Hot(1,48,543,317,54)?Lime:Paper;
        Glyph(49,559,1,c);
        Label(L("Папка сохранений","Open saves","Partidas guardadas","Pasta de progresso","Dossier des sauvegardes"),80,543,287,54,18,c);
        Label(L("Снимки","Photos","Fotos","Fotos","Photos"),390,543,221,54,18,Hot(2,384,543,174,54)?Lime:Paper);
    }
    void Mods(){
        PaintHD();
        bool studio=File.Exists(Gamma.PathOf("Gamma Studio.exe"));
        bool editor=File.Exists(Gamma.PathOf("Gamma World.exe"));
        string label=studio?"Gamma Studio":L("Папка модов","Mods folder","Carpeta de mods","Pasta de mods","Dossier des mods");
        Label(L("Порядок загрузки","Load order","Orden de carga","Ordem de carregamento","Ordre de chargement"),48,157,550,36,19,Mid);
        if(mods.Count==0){
            Box(Card,48,209,603,165,10);
            Glyph(78,242,3,Lime);
            Label(L("Моды выключены","No active mods","Sin mods activos","Nenhum mod ativo","Aucun mod actif"),78,275,535,45,27,Paper,true);
            Label(studio?L("Включи моды в Gamma Studio и обнови список.","Enable mods in Gamma Studio, then select Refresh.","Activa mods en Gamma Studio y pulsa Actualizar.","Ative mods no Gamma Studio e selecione Atualizar.","Activez des mods dans Gamma Studio, puis Actualiser."):
                L(@"Впиши папки модов в Mods\enabled.txt и обнови список.",@"List mod folders in Mods\enabled.txt, then select Refresh.",@"Añade las carpetas a Mods\enabled.txt y pulsa Actualizar.",@"Liste as pastas em Mods\enabled.txt e selecione Atualizar.",@"Ajoutez les dossiers à Mods\enabled.txt, puis Actualiser."),
                78,320,543,28,17,Mid);
        }
        for(int i=0;i<mods.Count&&i<7;i++){
            int y=205+i*55;
            Box(Card,48,y,603,46,5);
            Label((i+1).ToString("00"),67,y,48,46,17,Lime);
            Label(mods[i],121,y,490,46,18,Paper);
        }
        if(mods.Count>7)Label("+ "+(mods.Count-7),48,582,320,36,16,Mid);
        for(int i=0;i<2;++i){
            if(i==1&&!editor)continue;
            int y=207+i*77;bool hot=Hot(i==0?11:142,685,y,346,61);
            Box(hot?Paper:i==0?Lime:Card,685,y,346,61,6);
            Label(i==0?label:"Gamma World",706,y-2,278,61,22,hot||i==0?Ink:Paper,true);
            Glyph(986,y+21,5,hot||i==0?Ink:Paper);
        }
        if(File.Exists(Gamma.PathOf(@"SDK\Gamma SDK.exe"))){
            var hot=Hot(143,685,361,346,61);Box(hot?Paper:Lime,685,361,346,61,6);
            Label(L("Создать мод","Create a mod","Crear mod","Criar mod","Créer un mod")+"    /    SDK",706,360,286,61,20,Ink,true);
            Glyph(986,382,5,Ink);
        }
        Label(L("Обновить список","Refresh","Actualizar","Atualizar","Actualiser"),688,445,321,42,18,Hot(144,685,442,270,49)?Lime:Paper);
    }
    void Awards(){
        var gold=C(0xf0c071);
        Label(Player()+" "+s.profile+"    /    "+earned.Count+" / 50    ·    "+points+" / 1000 G",48,146,620,36,19,gold);
        var order=Enumerable.Range(2,50).OrderByDescending(k=>earned.ContainsKey(k)?earned[k]:DateTime.MinValue).ThenBy(k=>k).ToArray();
        for(int i=0;i<10;++i){
            int k=order[awardPage*10+i],x=48+i%2*503,y=201+(i/2)*74;
            bool got=earned.ContainsKey(k);
            Box(got?C(0x303021):Card,x,y,481,63,6);
            Badge(x+12,y+13,36,got?gold:Dim);
            Label(AwardTitle(k),x+64,y+5,320,29,19,got?Paper:Mid);
            Label(got?earned[k].ToString("dd.MM.yyyy"):L("Не открыто","Locked","Bloqueado","Bloqueada","Verrouillé"),x+64,y+32,322,24,15,Dim);
            Label(scores[k]+" G",x+397,y,62,60,17,got?gold:Mid,false,2);
        }
        for(int i=0;i<5;i++){
            int x=407+i*54;bool h=Hot(130+i,x,577,45,39);
            Box(i==awardPage?Lime:h?Over:Card,x,577,45,39,5);
            Label((i+1).ToString(),x,576,45,39,19,i==awardPage?Ink:Paper,false,1);
        }
    }
    void Options(){
        Label(L("Выбери рендер, экран и частоту кадров для игры.","Choose a renderer, display mode and frame rate.","Elige el motor gráfico, la pantalla y los FPS.","Escolha o renderizador, a tela e os FPS.","Choisissez le rendu, l’écran et les images par seconde."),48,145,966,38,19,Mid);
        shift=-201;
        var saved=g.Save();g.TranslateTransform(0,shift);Video();g.Restore(saved);
        shift=0;
        RuleAt(48,452,1032,452,Rule);
        string[] names={
            L("Текстуры • детализация","Texture detail","Detalle de texturas","Detalhe das texturas","Détail des textures"),
            L("Свечение","Bloom","Resplandor","Brilho","Bloom"),
            L("Резкость","Sharpening","Nitidez","Nitidez","Netteté"),
            L("Сглаживание краёв","Edge smoothing","Suavizado","Suavização","Lissage des contours"),
            L("Ввод мыши без задержки","Direct mouse input","Entrada de ratón","Entrada do mouse","Entrée souris directe"),
            L("Удержание курсора","Keep cursor in game","Bloquear cursor","Prender cursor","Bloquer le curseur"),
            L("Масштабирование","Upscaling","Escalado","Ampliação","Mise à l’échelle"),
            L("Сразу к титульному экрану","Skip to title screen","Ir al menú principal","Ir para a tela inicial","Aller à l’écran titre")};
        var levels=new[]{L("Выкл.","Off","No","Não","Non"),L("Низк.","Low","Bajo","Baixo","Bas"),
            L("Средн.","Medium","Medio","Médio","Moyen"),L("Выс.","High","Alto","Alto","Haut")};
        for(int i=0;i<names.Length;i++){
            int x=48+(i%3)*332,y=461+(i/3)*46,v=s.fine[i];
            bool hot=Hot(150+i,x,y,320,44);
            Box(hot?Over:Card,x,y,320,44,6);
            Label(names[i],x+13,y,215,44,16,Paper);
            string value=i==6?(v==1?"FSR 1":L("Обычное","Standard","Normal","Normal","Standard")):i>=4?(v==1?L("Вкл.","On","Sí","Sim","Oui"):levels[0]):
                i==0?levels[v+1]:i==3&&v==2?levels[3]:levels[v];
            Label(value,x+222,y,83,44,16,v>0||i==0?Lime:Mid,true,2);
        }
        Label(L("F4  Фоторежим    ·    F5  Снимок    ·    F6  Достижения    ·    F10  Выход",
            "F4  Photo Mode    ·    F5  Screenshot    ·    F6  Achievements    ·    F10  Exit",
            "F4  Foto    ·    F5  Captura    ·    F6  Logros    ·    F10  Salir",
            "F4  Foto    ·    F5  Captura    ·    F6  Conquistas    ·    F10  Sair",
            "F4  Photo    ·    F5  Capture    ·    F6  Succès    ·    F10  Quitter"),48,604,969,28,16,Mid);
    }
}