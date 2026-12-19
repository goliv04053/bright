# Como adicionar o seu próprio site

O Bright abre imageboards que usam um software que ele conhece. Há dois jeitos de adicionar um:

1. **Só para você:** adicione no próprio app, em Preferências > Sites. Não precisa editar nem
   enviar nada.
2. **Para todo mundo:** coloque o site na lista que vem com o app (`bright/data/sites.json`), para
   que qualquer pessoa que usa o Bright possa adicioná-lo com um clique.

Antes dos dois, descubra qual software o site usa (próxima seção). O Bright não abre um site cujo
software ele não conhece, não importa o que você digite.

[Read in English](adding-a-site.md)

## 1. Qual software o site usa?

| Software | Pistas | Tipo no Bright |
|---|---|---|
| vichan, Tinyboard ou lainchan | As páginas terminam em `/res/123.html`; `https://SITE/boards.json` abre uma lista de boards | `lainchan` |
| vichan sem `boards.json` | Como acima, mas o `boards.json` dá erro | `lainchan_org` (lê a lista de boards da página inicial) ou `lainchan2` (lista de boards escrita na entrada, veja abaixo) |
| jschan | As páginas terminam em `/thread/123.html`; o rodapé diz jschan | `jschan` |
| LynxChan | `https://SITE/boards.js` abre uma tabela de boards; o rodapé diz LynxChan | `lynxchan` |

Os outros tipos (`4chan`, `8chan`, `8kun`, `dvach`, `futaba`, `karachan`, `soyjak`, `wizchan`,
`frenschan`, `erischan`, `reddit`, `hackernews`, `xenforo`, `jforum`) foram feitos para um site
cada. Use-os só para esse site ou para uma cópia exata dele.

Se o site é seu, você já sabe o software. Se você só usa o site, o rodapé da página ou o código
dela (Ctrl+U no navegador) costuma dizer.

## 2. Adicionar só para você (no app)

1. Abra as **Preferências** (Ctrl+,) e vá em **Sites**.
2. Em **Adicionar site**, abra **Adicionar manualmente**.
3. Em **Tipo**, escolha o tipo da tabela acima.
4. Em **Nome**, escreva como o site deve aparecer no app (por exemplo `Meu Chan`).
5. Em **Endereço**, escreva o endereço do site sem `https://`, por exemplo `meuchan.org`.
   Se os boards ficam numa pasta, inclua a pasta: `meuchan.org/forum`.
6. Aperte **Adicionar**, no fim do endereço. Uma mensagem avisa que o site foi adicionado.
7. Escolha o site no seletor no alto da barra lateral. Os boards dele devem aparecer.

Se os boards não aparecerem, veja [Quando não funciona](#quando-não-funciona).

Os sites adicionados assim ficam guardados em `~/.config/bright/settings.json` (na parte `sites`).
Se o site precisa de algum dos ajustes extras abaixo (lista de boards, outro servidor de imagens
etc.), feche o Bright, acrescente os ajustes na entrada do site nesse arquivo e abra o Bright de
novo.

## 3. Adicionar para todo mundo (a lista que vem com o app)

A lista é o arquivo `bright/data/sites.json`. Cada site é uma entrada dentro de `"sites"`, com um
apelido curto em minúsculas:

```json
"meuchan": {
  "type": "lainchan",
  "name": "Meu Chan",
  "baseUrl": "meuchan.org"
}
```

1. Coloque a entrada em ordem alfabética do apelido.
2. Confira se abre: rode o Bright a partir do código (veja o [CONTRIBUTING](../CONTRIBUTING.md)),
   adicione o site em **Preferências > Sites > Sites conhecidos**, abra um board e uma thread.
3. Rode os testes: `python3 -m unittest discover -s tests`.
4. Abra um pull request no repositório do Bright com a mudança. Diga do que o site trata e se os
   boards são seguros para o trabalho. Sites feitos principalmente para conteúdo ilegal, assédio
   ou spam não entram.

A lista começou como cópia da lista de sites do [Chance](https://github.com/moffatman/chan), com
a permissão do autor. Um site que também está na lista do Chance mantém o mesmo apelido e os mesmos
ajustes, para as duas listas continuarem fáceis de comparar.

## Ajustes que uma entrada pode ter

Só `type`, `name` e `baseUrl` são obrigatórios. O resto serve para sites que fogem do padrão.

| Ajuste | Tipos | O que faz | Exemplo |
|---|---|---|---|
| `type` | todos | O software (veja a tabela acima) | `"jschan"` |
| `name` | todos | Nome mostrado no app | `"Meu Chan"` |
| `baseUrl` | todos | Endereço sem `https://` | `"meuchan.org"` |
| `basePath` | tipos lainchan | Pasta onde ficam os boards | `"/forum"` |
| `imageUrl` | tipos lainchan, jschan | Outro servidor para as imagens | `"media.meuchan.org"` |
| `defaultUsername` | tipos lainchan, jschan, lynxchan | Nome mostrado quando o post não tem nome | `"Anônimo"` |
| `faviconPath` | tipos lainchan, jschan | Onde fica o ícone do site | `"/static/favicon.png"` |
| `filesPerPost` | tipos lainchan, lynxchan | Quantos arquivos um post aceita | `3` |
| `maxUploadSizeBytes` | tipos lainchan, lynxchan | Tamanho máximo de arquivo, em bytes | `8000000` |
| `boardsPath` | `lainchan_org`, `lainchan2` | Página que lista os boards | `"/"` |
| `boards` | `lainchan2`, `lynxchan` | A própria lista de boards, quando o site não tem uma para ler | veja abaixo |
| `imageThumbnailExtension` | `lainchan2` | Extensão das miniaturas, quando é diferente da imagem | `".webp"` |
| `res` | `lainchan2` | Pasta das páginas das threads, quando não é `res` | `"thread"` |
| `postingCaptcha` | jschan | Captcha para postar: `none`, `grid` ou `text` | `"grid"` |
| `gridCaptchaQuestion` | jschan | Pergunta mostrada sobre o captcha de grade | `"Where are the animals?"` |

Uma lista de boards para `lainchan2` ou `lynxchan`:

```json
"boards": [
  {"name": "b", "title": "Aleatório", "isWorksafe": false},
  {"name": "tech", "title": "Tecnologia", "isWorksafe": true}
]
```

As entradas de `bright/data/sites.json` são os melhores exemplos: procure um site com o mesmo
software que o seu e comece pela entrada dele.

## Quando não funciona

- **"Tipo de site ainda não suportado":** o tipo está errado ou não é um que o Bright
  conhece. Confira a tabela da seção 1.
- **Nenhum board aparece:** abra `https://SITE/boards.json` (vichan, jschan) ou
  `https://SITE/boards.js` (LynxChan) no navegador. Se der erro, tente `lainchan_org`, ou escreva
  a lista de boards na entrada com `lainchan2`.
- **O site pede uma verificação do navegador (Cloudflare, DDoS-Guard, POWBlock e outros):** o
  Bright passa sozinho ou abre uma janelinha para você clicar na caixa ou concordar com os termos
  do site. Verificações de prova de trabalho podem levar um minuto. Isso precisa do WebKitGTK
  6.0 (`webkitgtk6.0` no Fedora, `gir1.2-webkit-6.0` no Debian e no Ubuntu).
- **"O site recusou o acesso" ou "bloqueou esta conexão":** o site recusa apps do lado dele (o
  Reddit faz isso com muitas conexões). Se o endereço abre no navegador, abra uma issue com o que
  você está vendo.
- **As imagens não carregam:** o site guarda as imagens em outro servidor. Preencha `imageUrl`.
- **Postar falha:** alguns sites só aceitam captchas resolvidos num navegador. O Bright então abre
  a página do próprio site com a sua resposta já preenchida.

Se nada disso ajudar, abra uma issue no repositório do Bright com o endereço do site e o que você
está vendo.
