# Mudanças

Todas as mudanças que aparecem para quem usa o app ficam aqui, da mais nova para a mais antiga.
O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/), e as versões seguem o
[Versionamento Semântico](https://semver.org/lang/pt-BR/).

Ao lançar uma versão, atualize também `VERSION` em `chance/__init__.py` e a lista `<releases>` em
`packaging/io.github.goliv04053.Chance.metainfo.xml` (é ela que o GNOME Software mostra).

## [Não lançado]

## [1.2.1] - 2026-12-15

### Corrigido
- Postar com o formulário normal (vichan, lainchan, jschan, LynxChan) falhava antes de enviar, com
  `UnboundLocalError`; os testes não pegavam porque usam respostas gravadas. Agora há um teste com
  um servidor local de verdade.

### Mudou
- Documentação revista: README organizado por assunto, com capturas e perguntas frequentes (como
  o README do Chance original), e novos CONTRIBUTING.md e CHANGELOG.md.
- Metadados do app (metainfo) com cores da marca, links do repositório e o que o app suporta
  (teclado, mouse, toque e telas a partir de 360 px).

## [1.2.0] - 2026-12-15

### Adicionado
- Interface em inglês (textos-base, como no Chance original), português do Brasil e espanhol.
  Segue o idioma do sistema e pode ser trocada em Preferências > Aparência > Idioma.
- `TRANSLATING.md` e `tools/i18n.py` para traduzir para outros idiomas.

### Mudou
- Datas, tempo relativo e o separador decimal dos tamanhos de arquivo seguem o idioma.

## [1.1.0] - 2026-12-15

Melhorias do guia de interface do GNOME (HIG).

### Adicionado
- Menu da aba (Fixar, Duplicar, Recarregar, Fechar), aba que mostra quando carrega ou tem novidade,
  visão geral das abas e os atalhos padrão do GNOME (Ctrl+1 a Ctrl+4 na barra lateral, Alt+1 a
  Alt+9 nas abas, F9, F10, Ctrl+L).
- O app lembra o tamanho da janela; tamanho mínimo de celular (360 × 294).
- Desfazer no lugar de pedir confirmação; faixas de "Sem conexão", de thread arquivada, apagada ou
  vinda de arquivo e de verificação do site; erros em linguagem simples com botão Detalhes.
- "Salvar todas" com barra de progresso e botão de parar.
- Busca dentro da thread (Ctrl+F, Ctrl+G, Shift+Ctrl+G); digitar já busca no catálogo; busca nas
  Preferências.
- Shift+F10 e tecla Menu abrem os menus do post e do card; nomes para o leitor de tela; modo de
  alto contraste; zoom do texto (Ctrl++, Ctrl+−, Ctrl+0).
- Catálogo em lista, além da grade; menu nas linhas de Vigiadas, Salvos e Histórico.
- Ícone em SVG a partir da arte original do Chance, com versão simbólica.

### Mudou
- Tamanhos de arquivo no formato "797,2 KB · 1024×1024"; textos revistos.

## [1.0.0] - 2026-12-15

Primeira versão: o porte completo do Chance para GNOME.

### Adicionado
- Leitura: sites, boards, catálogo, thread e citações.
- Galeria: zoom, vídeos, faixa de miniaturas, salvar em lote, busca reversa.
- Abas, histórico, threads e posts salvos, vigia de threads com notificações e filtros por regex.
- Postar: respostas e threads novas, anexos, rascunhos, captchas (com WebKitGTK) e (Você).
- Os 19 tipos de site do Chance e os arquivos FoolFuuka, Fuuka e Ayase Quart.
- Preferências, temas do Chance, janela de atalhos, janela Sobre e o AppImage.

[Não lançado]: https://github.com/goliv04053/chance-gtk/compare/95eb9d9...main
[1.2.1]: https://github.com/goliv04053/chance-gtk/compare/9e30866...95eb9d9
[1.2.0]: https://github.com/goliv04053/chance-gtk/compare/5327664...9e30866
[1.1.0]: https://github.com/goliv04053/chance-gtk/compare/f3c48c3...5327664
[1.0.0]: https://github.com/goliv04053/chance-gtk/tree/f3c48c3
