![Bright](docs/banner.png)

# Bright

[English](README.md) · **Português (Brasil)**

Navegue em imageboards, fóruns, Reddit e Hacker News com um app nativo do GNOME.

![Catálogo do board de papercraft e origami do 4chan, em grade](docs/screenshots/pt_BR/catalog.png)

O Bright é um app em GTK 4 + Libadwaita escrito em Python. Ele é baseado no
[Chance](https://github.com/moffatman/chan), o navegador de imageboards feito em Flutter por
Callum Moffat: a lógica dos sites segue a do Chance, e a lista de sites conhecidos também. O
Bright é um projeto à parte, com nome próprio, e não uma versão oficial do Chance. Licença
GPL-3.0, a mesma do Chance.

Versão atual: **2.1.0**. Este README já descreve a próxima versão: o que mudou em cada versão, e o
que há de novo desde a 2.1.0, está no [CHANGELOG.md](CHANGELOG.md), em inglês.

## Instalar (AppImage)

1. Pegue o `Bright-x86_64.AppImage`.
2. Instale as dependências (o GNOME já traz quase tudo). O Bright precisa do Python 3.10 ou mais
   novo, do GTK 4 e da Libadwaita 1.5 ou mais nova, então roda no Fedora 40, no Ubuntu 24.04 LTS,
   no Debian 13 e mais novos, e nas distros baseadas neles (Linux Mint 22, Pop!_OS 24.04,
   Zorin OS 18, elementary OS 8 e outras).

   Fedora:

   ```sh
   sudo dnf install python3-gobject gtk4 libadwaita gstreamer1-plugins-good webkitgtk6.0
   ```

   Debian, Ubuntu e distros baseadas neles:

   ```sh
   sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gstreamer1.0-plugins-good \
       libgtk-4-media-gstreamer gir1.2-webkit-6.0
   ```

   Em outras distros, instale pelo gerenciador de pacotes o PyGObject, o GTK 4, a Libadwaita, os
   plugins "good" do GStreamer e o WebKitGTK 6.0.

3. Torne o arquivo executável e abra:

   ```sh
   chmod +x Bright-x86_64.AppImage
   ./Bright-x86_64.AppImage
   ```

Com o [Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) você coloca o AppImage no menu
de apps com um clique. O AppImage diz ao Gear Lever onde saem as versões novas (as releases do
repositório no GitHub), e assim o Gear Lever acha e instala as atualizações.

A partir da versão depois da 2.1.0, o AppImage é gerado no próprio GitHub a partir do código da versão, com um
registro assinado de onde ele veio. Para conferir um arquivo baixado:
`gh attestation verify Bright-x86_64.AppImage --repo goliv04053/bright`.

O AppImage usa o Python, o GTK 4 e a Libadwaita (1.5 ou mais nova) do próprio sistema. O
WebKitGTK 6.0 (`webkitgtk6.0` no Fedora, `gir1.2-webkit-6.0` no Debian e no Ubuntu) é opcional,
mas a maioria dos sites com verificação de navegador (Cloudflare,
POWBlock do 8chan) só abre com ele. Sem ele, o app abre essas verificações, e as páginas que
exigem captcha de navegador, no seu navegador, e copia a sua resposta para você colar lá.

## Rodar do código

Instale as dependências do passo 2 acima e depois:

```sh
git clone https://github.com/goliv04053/bright
cd bright
./bright-dev
```

Para gerar o AppImage, para rodar os testes e para mexer no código, veja
[CONTRIBUTING.md](CONTRIBUTING.md) (em inglês).

## O que o app faz

### Sites

- O **4chan** já vem pronto. Em Preferências > Sites dá para adicionar qualquer site da lista
  que vem com o app (os mesmos sites que o Chance conhece), ou um site à mão.
- Funcionam os 19 tipos de site do Chance:
  - imageboards vichan e variantes (lainchan, lainchan.org, wizchan, frenschan, erischan, soyjak,
    8kun), 4chan, jschan, LynxChan, 8chan, 2ch, Futaba (2chan.net) e Karachan;
  - **Reddit** e **Hacker News**, com comentários em árvore e pontos;
  - fóruns **XenForo** e **JForum** (abre a primeira e a última página; as do meio têm link
    para o site).
- **Arquivos**: quando uma thread some do site, o app busca a cópia num arquivo (FoolFuuka, Fuuka
  ou Ayase Quart; o 4chan já vem com desuarchive, archived.moe, 4plebs, b4k e palanq). Uma faixa
  no topo avisa de onde veio a cópia. A busca do catálogo tem **Buscar nos arquivos**, com
  filtros de board, só threads, mídia e ordem.
- **Verificações de navegador** (Cloudflare, DDoS-Guard etc.) passam sozinhas, como no Chance: a
  verificação roda num navegador escondido e a página carrega quando ela termina. Cada site
  aprende quanto tempo a verificação dele leva. Ela só aparece quando pede um clique: numa janela,
  para algo que você acabou de abrir, ou numa faixa com **Verificar**, para uma página que se
  atualiza sozinha. Sites que só aceitam o navegador que passou na verificação recebem os pedidos
  por ele. Verificações de prova de trabalho, como o POWBlock do 8chan, terminam escondidas;
  depois dela, a página de aviso do 8chan ("I agree") abre numa janela, e concordar é com você. Se
  um site bloqueia a conexão de vez, o app avisa. Precisa do WebKitGTK 6.0.

### Ler

![Thread de papercraft perguntando qual cola usar, com imagens e respostas](docs/screenshots/pt_BR/thread.png)

- Barra lateral com os boards do site, filtro e favoritos.
- **Ir para board** (Ctrl+K, o menu principal ou um clique no nome do board no topo do catálogo)
  busca os boards de todos os seus sites de uma vez, como a troca de board do Chance. Os resultados
  aparecem enquanto você digita e perdoam uma letra errada ou faltando; favoritos e os boards que
  você mais usa vêm primeiro. No Reddit também busca subreddits, e dá para abrir qualquer
  subreddit pelo nome. Enter abre o board; Ctrl+Enter abre numa aba nova.
- **Catálogo** em grade ou em lista (menu do catálogo > Mostrar como), com miniatura, assunto,
  trecho, respostas, imagens e página. Busca com Ctrl+F (ou só começar a digitar) e ordenação
  por bump, respostas, imagens, mais novas e mais antigas.
- **Thread** com nomes, IDs coloridos, bandeiras, horário relativo, imagens ao lado do texto,
  greentext, spoilers, código, links, citações com (OP) e lista de respostas. Clicar numa citação
  mostra o post citado num balão; uma citação para outra thread abre essa thread.
- **Modo árvore** (menu da thread > Mostrar como árvore), como no Chance: cada resposta fica
  embaixo do post que ela responde, com uma linha para cada nível. A seta ao lado do post esconde
  ou mostra as respostas dele, e um galho escondido diz quantas respostas tem. O app lembra a
  escolha e os galhos escondidos de cada thread. Ir para um post escondido abre o galho dele.
  Reddit e Hacker News sempre aparecem em árvore.
- **Busca dentro da thread**: Ctrl+F, Ctrl+G vai ao próximo resultado e Shift+Ctrl+G ao anterior.
- Atualização automática da thread aberta (a cada 60 s, por padrão). Ao voltar numa thread, ela
  abre no primeiro post novo, marcado com "● novos".
- Links sem imagem (Reddit, HN) aparecem como cartão com o domínio e abrem no navegador.

### Galeria e mídia

- Zoom (Ctrl+roda, pinça, + e −, 1 = tamanho real, 0 = ajustar, clique duplo), arrastar para
  mover, girar (R), faixa de miniaturas (T) e grade com toda a mídia (G na galeria, Shift+Ctrl+M
  na thread).
- Vídeos WEBM e MP4 e áudio pelo GStreamer, com o som lembrado (M); tela cheia (F).
- Salvar (Ctrl+S), salvar todas numa pasta com barra de progresso e botão de parar, copiar a
  imagem (Ctrl+C), copiar o link, busca reversa (Google Lens, Yandex, SauceNAO, IQDB, TinEye) e
  "Ir para o post".

### Abas, listas e filtros

- **Abas**: Ctrl+T, Ctrl+W, Ctrl+PgUp e Ctrl+PgDn, Alt+1 a Alt+9; clique do meio abre em nova
  aba. Menu da aba com Fixar, Duplicar, Recarregar e Fechar; em janela estreita, um botão mostra
  a visão geral das abas.
  As abas voltam como estavam ao abrir o app.
- Barra lateral com **Boards**, **Vigiadas**, **Salvos** e **Histórico** (Ctrl+1 a Ctrl+4), com
  busca e menu em cada linha.
- **Vigiar threads** (botão do despertador): o app confere a cada N minutos, mostra quantos posts
  novos há e manda uma notificação do GNOME. Clicar na notificação abre a thread.
- **Salvar threads** (estrela, Ctrl+D) com cópia local que continua legível depois que a thread
  some do site; **salvar posts** pelo menu do post.
- Menu do post (botão direito, toque longo, Shift+F10 ou tecla Menu): copiar texto ou link,
  salvar, esconder, filtrar ou destacar o ID, a trip ou a imagem (md5).
- Menu do card no catálogo: nova aba, vigiar, salvar, esconder thread, abrir no navegador.
- **Filtros por regex** no formato do Chance e do 4chan X, em Preferências > Filtros, para
  esconder, destacar ou pôr no topo.
- Esconder, tirar dos salvos ou limpar o histórico mostram **Desfazer** em vez de pedir
  confirmação.

### Postar

- **Caixa de resposta** embaixo da thread (Responder ou Ctrl+E) e **nova thread** no catálogo
  (Ctrl+N). Ctrl+Enter envia e Esc fecha.
- Clicar no "Nº" de um post cita ele (>>123); com um trecho selecionado, cita o trecho também.
- Nome, opções (sage…) e assunto; **anexos** pelo botão ou arrastando arquivos, com spoiler e
  aviso de tamanho máximo. **Rascunhos** guardados por thread.
- Sites vichan e lainchan postam direto pelo app, com a pergunta anti-spam numa janelinha. jschan e
  LynxChan postam direto com o captcha de grade ou de imagem dentro do app.
- **O 4chan também posta direto**, com o captcha do próprio 4chan numa janela, como no Chance: o
  captcha de deslizar já abre alinhado para o texto ficar fácil de ler (dá para mexer mesmo
  assim), o campo da resposta troca letras parecidas (O vira 0, B vira 8) e o captcha de escolher a
  figura mostra as opções como botões. A janela mostra quando o captcha expira e quando o 4chan
  deixa pedir outro. As mensagens do próprio 4chan (uma espera, um pedido para verificar o e-mail)
  aparecem com links que funcionam, e a janela lembra a espera do 4chan em vez de pedir de novo,
  porque cada pedido novo recomeça a espera. Quem resolve o captcha é você: o Bright não usa o
  resolvedor na nuvem do Chance, que é fechado.
- Quando o site pede captcha de navegador (hCaptcha, reCAPTCHA, Turnstile, ou o 4chan pedindo mais
  que o captcha dele), abre a **página do próprio site dentro do app** (WebKitGTK) já com a resposta preenchida. Você resolve o
  captcha, envia, e o app reconhece o post e fecha a janela. 2ch e Karachan postam pela página do
  site. Reddit, Hacker News, fóruns e Futaba são só leitura, como no Chance.
- Seus posts ficam marcados **(Você)**, e as citações a eles também. A thread em que você posta
  passa a ser vigiada, e a notificação avisa quando alguém **responde você**.
- Apagar o próprio post (ou só o arquivo) pelo menu do post, nos sites vichan e lainchan.

### Preferências

- **Aparência**: idioma; temas do Chance (Chance claro e escuro, Yotsuba, Yotsuba B, Tomorrow,
  Photon), Adwaita seguindo o sistema (ou forçado claro ou escuro) ou um **tema próprio**; tamanho
  do texto; tamanho das miniaturas e dos cards; data absoluta ou relativa; mostrar ou esconder
  IDs, bandeiras e nomes padrão ("Anonymous"); o layout das threads novas (linear ou árvore) e as
  opções da árvore: esconder respostas aninhadas no início, mostrar o texto dos posts recolhidos,
  respostas ao OP no primeiro nível e respostas novas no fim até você atualizar.
- **Comportamento**: sites +18, atualização da thread, vigia, vídeos em loop, som, pasta fixa para
  salvar, nome padrão ao postar, vigiar ao postar.
- **Dados**: espaço do cache e botão de limpar, por quanto tempo guardar o histórico, apagar o
  histórico, **backup** das configurações (sites, favoritos, filtros) em JSON e atalhos para as
  pastas do app.

### Jeito GNOME

O app segue o guia de interface do GNOME (HIG):

- **Idiomas**: inglês (os textos-base, como no Chance original), português do Brasil e espanhol.
  Segue o idioma do sistema; em Preferências > Aparência > Idioma dá para escolher outro (vale ao
  abrir o app de novo). Datas e tamanhos de arquivo seguem o idioma ("797,2 KB" em português e
  espanhol, "797.2 KB" em inglês). Para traduzir para outro idioma: [TRANSLATING.md](TRANSLATING.md) (em inglês).
- Erros em linguagem simples, com o texto técnico no botão **Detalhes**; faixa de "Sem conexão"
  quando a rede cai; faixas para thread arquivada, apagada ou vinda de arquivo.
- Janela de **atalhos de teclado** (Ctrl+?), F9 mostra ou esconde a barra lateral, F10 abre o
  menu principal, Ctrl+K vai para um board, Ctrl+L abre um endereço colado e Ctrl+, abre as
  Preferências.
- **Zoom do texto** com Ctrl++, Ctrl+− e Ctrl+0 (ou Ctrl+roda).
- Nomes para o leitor de tela nos cards, nas miniaturas e nos selos; cores fixas e sem tema
  colorido no modo de alto contraste.
- O app lembra o tamanho da janela e se ela estava maximizada. Em janela estreita, vira uma tela
  por vez, como no celular.

## Perguntas frequentes

### O Bright roda na minha distro?

Se a sua distro tem a Libadwaita 1.5 ou mais nova, roda. O Ubuntu 22.04 e o Debian 12 trazem
versões mais antigas (1.1 e 1.2), então o app não abre neles, e o AppImage avisa o que falta. O
Ubuntu 24.04, o Debian 13, o Fedora 40 e os mais novos funcionam. O AppImage é para PCs de
64 bits (x86_64).

### Como adiciono mais sites?

O app começa no **4chan**. Em Preferências > Sites dá para adicionar os sites da lista que vem
com o app, ou um site à mão, e trocar de site pelo seletor no topo da barra lateral.
Para adicionar um site que não está na lista, só para você ou para todo mundo, veja
[Como adicionar o seu próprio site](docs/adding-a-site.pt-BR.md).

### Por que alguns sites abrem a página deles para eu postar?

Alguns sites (sites com hCaptcha, reCAPTCHA ou Cloudflare Turnstile) só aceitam o captcha resolvido
num navegador. O captcha do próprio 4chan funciona dentro do app, mas quando o 4chan pede hCaptcha
ou verificação de e-mail, a página dele abre também. Com o WebKitGTK 6.0 instalado, a página do site abre dentro do
app já com a sua resposta preenchida. Sem ele, abre no navegador e o app copia a resposta para
você colar.

### Por que o 4chan manda esperar ou verificar o e-mail?

Essa mensagem vem do 4chan, não do Bright. O 4chan decide, pela sua conexão, se entrega um
captcha: ele pode mandar esperar alguns minutos (cada pedido novo de captcha recomeça a espera) ou
pedir que você verifique um e-mail em sys.4chan.org. Ele é mais rígido com thread nova do que com
resposta. O Bright mostra a espera e não pede de novo antes de ela acabar.

### Um site diz que recusou o acesso ou bloqueou a conexão. E agora?

Alguns sites bloqueiam apps do lado deles (o Reddit, por exemplo, recusa muitas conexões que não
vêm de um navegador comum), e passar uma verificação não muda isso. Tente de novo mais tarde, ou
abra o site no navegador pelo menu da thread. Se o site funciona no navegador mas não no Bright,
avise (veja abaixo).

### Uma thread sumiu do site. Perdi?

Se você salvou a thread (estrela ou Ctrl+D), a cópia local continua legível. Se não salvou, o
app procura a thread nos arquivos do site e mostra a cópia com uma faixa dizendo de onde ela veio.

### Como vou rápido para o fim da thread?

Pelo menu da thread (⋮) > Ir para o fim. Ao voltar numa thread, ela já abre no primeiro post novo.

### Onde ficam os meus dados?

- Configurações: `~/.config/bright/settings.json` (Preferências > Dados exporta um backup).
- Histórico, salvos, vigiadas e rascunhos: `~/.local/share/bright`.
- Cache de imagens e vídeos: `~/.cache/bright` (Preferências > Dados > Limpar).

### Achei um erro. Onde aviso?

Avise nas [issues deste repositório](https://github.com/goliv04053/bright/issues), não no
Chance: o Bright é um projeto à parte. Diga a versão (janela Sobre), o site e o que aconteceu; o botão **Detalhes** das
mensagens de erro mostra o texto técnico, que ajuda a achar a causa.

## Créditos

O Bright é baseado no Chance, de Callum Moffat (https://github.com/moffatman/chan). O Bright
foi escrito em Python pelo Claude (Anthropic) em 2026, a pedido do Gabriel. A lista de sites
conhecidos (`bright/data/sites.json`) foi copiada da lista de sites do Chance, com a permissão do
autor.

O design do ícone e da faixa do README é do Gabriel e do Luis Felipe. Eles foram
desenhados em SVG só com formas básicas (`tools/icon.py` e `tools/banner.py`), sem nenhuma arte
tirada de outro lugar. Eles são livres: GPL-3.0 ou posterior, como o código, ou CC BY-SA 4.0, à
escolha de quem usar. O nome na faixa usa a fonte Inter (SIL Open Font License).
