#pragma once
#include <atomic>
#include <cstring>
namespace photo {
inline std::atomic<int> locale_id{0}; // 0 English, 1 Russian, 2 Spanish, 3 Brazilian Portuguese, 4 French
struct Label {const char* en;const char* es;const char* br;const char* fr;};
inline constexpr Label labels[]={
{"Original","Original","Original","Original"},
{"Ice City","Ciudad helada","Cidade gelada","Ville glacée"},
{"Warm film","Película cálida","Filme quente","Film chaud"},
{"Noir","Blanco y negro","Preto e branco","Noir et blanc"},
{"Steel","Acero","Aço","Acier"},
{"Sepia","Sepia","Sépia","Sépia"},
{"Gamma","Gamma","Gama","Gamma"},
{"Photo Mode","Modo foto","Modo foto","Mode photo"},
{"Reset","Restaurar","Redefinir","Réinitialiser"},
{"FILTER","FILTRO","FILTRO","FILTRE"},
{"Zoom","Zoom","Zoom","Zoom"},
{"Exposure","Exposición","Exposição","Exposition"},
{"Contrast","Contraste","Contraste","Contraste"},
{"Saturation","Saturación","Saturação","Saturation"},
{"Temperature","Temperatura","Temperatura","Température"},
{"Vignette","Viñeta","Vinheta","Vignette"},
{"Grid","Rejilla","Grade","Grille"},
{"Save photo","Guardar foto","Salvar foto","Enregistrer"},
{"Hide panel","Ocultar","Ocultar","Masquer"},
{"Resume game","Volver al juego","Voltar ao jogo","Reprendre"},
{"Saved to Photos","Foto en Photos","Foto em Photos","Photo dans Photos"},
{"PNG save failed","Error al guardar","Erro ao salvar","Échec de l’enregistrement"},
{"PC settings","Ajustes de PC","Opções de PC","Réglages PC"},
{"Interface","Interfaz","Interface","Interface"},
{"Game language","Idioma del juego","Idioma do jogo","Langue du jeu"},
{"Display","Pantalla","Tela","Affichage"},
{"Resolution","Resolución","Resolução","Résolution"},
{"Frame rate","Fotogramas por segundo","Taxa de quadros","Fréquence d’images"},
{"Vertical sync","Sincronización vertical","Sincronia vertical","Synchronisation verticale"},
{"Texture filtering","Filtrado de texturas","Filtro de texturas","Filtrage des textures"},
{"Mouse sensitivity","Sensibilidad del ratón","Sensibilidade do mouse","Sensibilité de la souris"},
{"Game volume","Volumen del juego","Volume do jogo","Volume du jeu"},
{"Speakers","Altavoces","Alto-falantes","Haut-parleurs"},
{"Fullscreen","Pantalla completa","Tela cheia","Plein écran"},
{"Windowed","En ventana","Em janela","Fenêtré"},
{"On","Sí","Sim","Oui"},
{"Off","No","Não","Non"},
{"Auto","Auto","Auto","Auto"},
{"Stereo","Estéreo","Estéreo","Stéréo"},
{"Mono","Mono","Mono","Mono"},
{"Back","Volver","Voltar","Retour"},
{"Save","Guardar","Salvar","Enregistrer"},
{"Cancel","Cancelar","Cancelar","Annuler"},
{"Restart to apply","Reinicia para aplicar","Reinicie para aplicar","Redémarrage requis"},
{"Game","Juego","Jogo","Jeu"},
{"Picture","Imagen","Imagem","Image"},
{"Sound & input","Sonido y control","Som e controle","Son et commandes"},
{"Photo","Foto","Foto","Photo"},
{"Changes saved","Cambios guardados","Alterações salvas","Modifications enregistrées"},
{"Could not save","Error al guardar","Erro ao salvar","Échec de l’enregistrement"},
{"Audio, mouse and UI apply immediately.","El sonido, el ratón y la interfaz cambian al instante.","Som, mouse e interface mudam na hora.","Son, souris et interface changent immédiatement."},
{"Select an option, then use the arrows.","Elige una opción y usa las flechas.","Selecione uma opção e use as setas.","Sélectionnez une option et utilisez les flèches."},
{"Your progress is stored in this profile.","Tu progreso se guarda en este perfil.","Seu progresso fica neste perfil.","Cette partie est enregistrée dans ce profil."},
{"Profile","Perfil","Perfil","Profil"},
{"Default","Principal","Principal","Principal"},
{"PC controls","Controles de PC","Controles do PC","Commandes PC"},
{"Achievements","Logros","Conquistas","Succès"},
{"Exit game","Salir del juego","Sair do jogo","Quitter le jeu"},
{"Frame saved","Foto guardada","Foto salva","Photo enregistrée"}
};
inline const char* loc(const char* ru,const char* en){
    int id=locale_id.load(std::memory_order_relaxed);
    if(id==1)return ru;
    if(id>=2)for(const auto& l:labels)if(!std::strcmp(en,l.en))
        return id==2?l.es:id==3?l.br:l.fr;
    return en;
}
}
