# Chance para GNOME

Versão nativa para GNOME (GTK 4 + Libadwaita, em Python) do
[Chance](https://github.com/moffatman/chan), o navegador de imageboards feito em
Flutter por Callum Moffat. Licença GPL-3.0, a mesma do original.

## Rodar do código

No Fedora:

```sh
sudo dnf install python3-gobject gtk4 libadwaita gstreamer1-plugins-good webkitgtk6.0
git clone https://github.com/goliv04053/chance-gtk
cd chance-gtk
./chance-dev
```

O AppImage vem no final do porte, depois de todas as fases. O `webkitgtk6.0` é opcional:
sem ele, quando um site exige o captcha dele o app abre a página no navegador e copia a resposta.

## O que já funciona

- Sites: **testchan** (servidor de teste do Chance, tipo vichan/lainchan) e **4chan**;
  dá para adicionar outros sites vichan/lainchan em Preferências, manualmente ou pela
  lista oficial do Chance.
- Barra lateral com os boards do site, filtro e favoritos.
- Catálogo em grade com miniatura, assunto, trecho, respostas/imagens e página;
  busca (Ctrl+F) e ordenação (bump, respostas, imagens, novas, antigas).
- Thread com nomes, IDs coloridos, bandeiras, horário relativo, imagens ao lado do
  texto, greentext, spoilers, código, links, citações com (OP), lista de respostas.
- Clicar numa citação mostra o post citado num balão; citação para outra thread abre a thread.
- Galeria (fase 2): imagens com zoom (Ctrl+roda, pinça, +/−, 1 = tamanho real, 0 = ajustar,
  duplo clique), arrastar para mover, girar (R), faixa de miniaturas (T), grade com toda a
  mídia da thread (G ou Ctrl+G na thread), vídeos WEBM/MP4 e áudio pelo GStreamer com som
  lembrado (M), barra de progresso do download, tela cheia (F), salvar (Ctrl+S), salvar
  todas numa pasta, copiar imagem (Ctrl+C), copiar link, busca reversa (Google Lens, Yandex,
  SauceNAO, IQDB, TinEye) e "Ir para o post".
- Coisas locais (fase 3):
  - **Abas** (Ctrl+T, Ctrl+W, Ctrl+PgUp/PgDn, clique do meio num card abre em nova aba),
    reabertas como estavam ao abrir o app.
  - Barra lateral com **Boards**, **Vigiadas**, **Salvos** e **Histórico** (Alt+1 a Alt+4), com busca.
  - **Vigia de threads**: o botão do despertador numa thread vigia; o app confere a cada N minutos,
    mostra o número de posts novos e manda notificação do GNOME (clicar abre a thread).
  - **Salvar threads** (estrela, Ctrl+D) com cópia local que continua legível mesmo depois que a
    thread some do site; **salvar posts** pelo menu do post.
  - Ao voltar numa thread, ela abre no primeiro post novo, marcado com "● novos".
  - Atualização automática da thread aberta (60 s por padrão).
  - Menu do post (botão direito ou toque longo): copiar texto/link, salvar, esconder, filtrar ou
    destacar o ID, a trip ou a imagem (md5).
  - Menu do card no catálogo: nova aba, vigiar, salvar, esconder thread, abrir no navegador.
  - **Filtros por regex** no formato do Chance/4chan X, editáveis em Preferências > Filtros, para
    esconder, destacar ou pôr no topo.
- Postar (fase 4):
  - **Caixa de resposta** embaixo da thread (botão Responder ou Ctrl+E) e **nova thread** no
    catálogo (botão no cabeçalho ou Ctrl+N); Ctrl+Enter envia, Esc fecha.
  - Clicar no "Nº" de um post cita ele (>>123); com um trecho selecionado, cita o trecho também.
  - Nome, opções (sage…) e assunto; **anexos** pelo botão, arrastando arquivos ou vários de uma vez
    quando o board aceita, com marcação de spoiler e aviso de tamanho máximo.
  - **Rascunhos** guardados enquanto você digita, por thread, e recuperados ao voltar.
  - Sites vichan/lainchan postam direto pelo app (lendo o formulário real do site, com os campos
    ocultos); a pergunta anti-spam simples aparece numa janelinha.
  - Quando o site pede captcha de navegador (4chan, hCaptcha, reCAPTCHA, Turnstile, Cloudflare),
    abre a **página do próprio site dentro do app** (WebKitGTK) já com a resposta preenchida;
    você resolve o captcha, envia, e o app reconhece o post e fecha a janela. Cookies e logins
    dessa página ficam guardados.
  - Seus posts ficam marcados **(Você)**, e citações a eles também; a thread em que você posta passa a
    ser vigiada, e a notificação avisa quando alguém **responde você**.
  - Apagar o próprio post (ou só o arquivo) pelo menu do post, nos sites vichan/lainchan.
- Layout adaptável: em janela estreita vira uma tela por vez, como no celular.
- Tema claro e escuro do sistema.

## Fases

1. Leitura: sites, boards, catálogo, thread, citações ✔
2. Mídia: galeria completa, vídeos, salvar em lote ✔
3. Local: abas, histórico, coleção salva, vigia de threads com notificações, filtros por regex ✔
4. Postar: responder e criar threads, upload, captchas (WebKitGTK), cookies e Cloudflare ✔
5. Demais tipos de site (lynxchan, jschan, foolfuuka, Reddit, Hacker News, 2ch, futaba…) e arquivos
6. Configurações, temas e tradução; AppImage

## Testes

```sh
python3 -m unittest discover -s tests          # motores de site e formatação
python3 tests/make_fixtures.py /tmp/fx          # dados de exemplo offline
CHANCE_FIXTURES=/tmp/fx ./chance-dev            # abre o app com esses dados
```
