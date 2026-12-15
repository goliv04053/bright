# Chance para GNOME

Versão nativa para GNOME (GTK 4 + Libadwaita, em Python) do
[Chance](https://github.com/moffatman/chan), o navegador de imageboards feito em
Flutter por Callum Moffat. Licença GPL-3.0, a mesma do original.

## Instalar (AppImage)

1. Baixe o `Chance-x86_64.AppImage`.
2. No Fedora, garanta as dependências (o GNOME já traz quase tudo):
   `sudo dnf install python3-gobject gtk4 libadwaita gstreamer1-plugins-good webkitgtk6.0`
3. Torne executável e abra: `chmod +x Chance-x86_64.AppImage && ./Chance-x86_64.AppImage`

O AppImage usa o Python, o GTK 4 e a Libadwaita (1.5 ou mais nova) do sistema. Para gerar o seu:
baixe o `runtime-x86_64` de https://github.com/AppImage/type2-runtime/releases e rode
`./build-appimage.sh runtime-x86_64` (precisa do `squashfs-tools`).

## Rodar do código

No Fedora:

```sh
sudo dnf install python3-gobject gtk4 libadwaita gstreamer1-plugins-good webkitgtk6.0
git clone https://github.com/goliv04053/chance-gtk
cd chance-gtk
./chance-dev
```

O `webkitgtk6.0` é opcional:
sem ele, quando um site exige o captcha dele o app abre a página no navegador e copia a resposta.

## O que já funciona

- Sites: **testchan** (servidor de teste do Chance, tipo vichan/lainchan) e **4chan** já vêm prontos;
  em Preferências dá para adicionar qualquer site da lista oficial do Chance, ou um site à mão.
  Todos os 19 tipos de site do Chance funcionam (fase 5):
  - imageboards vichan e variantes (lainchan, lainchan.org, wizchan, frenschan, erischan, soyjak,
    8kun), 4chan, jschan, LynxChan, 8chan, 2ch (dvach), Futaba (2chan.net) e Karachan;
  - **Reddit** e **Hacker News**, com comentários em árvore (recuo por nível) e pontos;
  - fóruns **XenForo** e **JForum** (abre a primeira e a última página; as do meio têm link
    para o site).
  - Links sem imagem (Reddit, HN) aparecem como cartão com o domínio e abrem no navegador.
- Arquivos (fase 5): quando uma thread some do site, o app busca a cópia num arquivo
  (FoolFuuka, Fuuka ou Ayase Quart; o 4chan já vem com desuarchive, archived.moe, 4plebs, b4k e
  palanq). A lupa do catálogo tem **Buscar nos arquivos**, com filtros de board, só threads, mídia e
  ordem.
- Se um site pede verificação de navegador (Cloudflare, DDoS-Guard etc.), o app abre a página
  numa janelinha, você passa por ela, e os cookies voltam para o app.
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
  - jschan e LynxChan postam direto, com o captcha de grade ou de imagem dentro do app; 2ch e
    Karachan postam pela página do site. Reddit, Hacker News, fóruns e Futaba são só leitura,
    como no Chance.
- Configurações e temas (fase 6):
  - **Aparência**: temas do Chance (Chance claro e escuro, Yotsuba, Yotsuba B, Tomorrow, Photon),
    seguir o sistema (forçar claro ou escuro) ou um **tema próprio** com cores escolhidas por você;
    tamanho do texto; tamanho das miniaturas e dos cards do catálogo; data absoluta ou relativa;
    mostrar ou esconder IDs, bandeiras e nomes padrão ("Anonymous").
  - **Comportamento**: vídeos em loop, som, pasta fixa para salvar imagens (sem perguntar),
    nome padrão ao postar, vigiar ao postar, além das opções que já existiam.
  - **Dados**: espaço do cache de imagens e botão de limpar, por quanto tempo guardar o histórico,
    apagar o histórico, **backup** das configurações (sites, favoritos, filtros) em JSON para
    exportar e importar, e atalhos para abrir as pastas do app.
  - Janela de **atalhos de teclado** (Ctrl+?) e janela **Sobre** com os créditos.
- Layout adaptável: em janela estreita vira uma tela por vez, como no celular.
- **Idiomas**: a interface está em inglês (os textos-base, como no Chance original), português
  do Brasil e espanhol. Segue o idioma do sistema; em Preferências > Aparência > Idioma dá para
  escolher outro (vale ao abrir o app de novo). Datas e tamanhos de arquivo seguem o idioma
  ("797,2 KB" em português e espanhol, "797.2 KB" em inglês). Para testar um idioma sem mudar
  nada: `CHANCE_LANG=es ./chance-dev`. Como traduzir para outro idioma: [TRANSLATING.md](TRANSLATING.md).

## Fases

1. Leitura: sites, boards, catálogo, thread, citações ✔
2. Mídia: galeria completa, vídeos, salvar em lote ✔
3. Local: abas, histórico, coleção salva, vigia de threads com notificações, filtros por regex ✔
4. Postar: responder e criar threads, upload, captchas (WebKitGTK), cookies e Cloudflare ✔
5. Demais tipos de site (todos os 19 do Chance) e arquivos ✔
6. Configurações, temas, atalhos e AppImage ✔
7. Melhorias do guia de interface do GNOME (HIG) e idiomas (inglês, português e espanhol) ✔

## Testes

```sh
python3 -m unittest discover -s tests          # motores de site e formatação
python3 tests/make_fixtures.py /tmp/fx          # dados de exemplo offline
python3 tests/make_more_fixtures.py /tmp/fx     # dados dos sites da fase 5
CHANCE_FIXTURES=/tmp/fx ./chance-dev            # abre o app com esses dados
python3 tools/i18n.py update                    # depois de mudar textos: atualiza os .po
```

## Créditos

O Chance é de Callum Moffat (https://github.com/moffatman/chan). Este porte não oficial para
GNOME foi feito pelo Claude (Anthropic) em 2026, a pedido do Gabriel, reescrito em Python; a
lógica dos sites segue a do original.

O ícone é a arte original do Chance (`assets/appicon.png` e `assets/appicon_monochrome.png`
do repositório do Callum Moffat), convertida para SVG e posta num quadrado arredondado no
estilo dos ícones do GNOME; a versão simbólica é o contorno do naipe de paus do ícone monocromático.
