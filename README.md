# Chance para GNOME

Versão nativa para GNOME (GTK 4 + Libadwaita, em Python) do
[Chance](https://github.com/moffatman/chan), o navegador de imageboards feito em
Flutter por Callum Moffat. Licença GPL-3.0, a mesma do original.

## Rodar do código

No Fedora:

```sh
sudo dnf install python3-gobject gtk4 libadwaita gstreamer1-plugins-good
git clone https://github.com/goliv04053/chance-gtk
cd chance-gtk
./chance-dev
```

O AppImage vem no final do porte, depois de todas as fases.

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
- Layout adaptável: em janela estreita vira uma tela por vez, como no celular.
- Tema claro e escuro do sistema.

## Fases

1. Leitura: sites, boards, catálogo, thread, citações ✔
2. Mídia: galeria completa, vídeos, salvar em lote ✔
3. Local: abas, histórico, coleção salva, vigia de threads com notificações, filtros por regex
4. Postar: responder e criar threads, upload, captchas (WebKitGTK), cookies e Cloudflare
5. Demais tipos de site (lynxchan, jschan, foolfuuka, Reddit, Hacker News, 2ch, futaba…) e arquivos
6. Configurações, temas e tradução; AppImage

## Testes

```sh
python3 -m unittest discover -s tests          # motores de site e formatação
python3 tests/make_fixtures.py /tmp/fx          # dados de exemplo offline
CHANCE_FIXTURES=/tmp/fx ./chance-dev            # abre o app com esses dados
```
