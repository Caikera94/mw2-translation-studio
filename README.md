# MW2 Translation Studio

Ferramenta para traduzir para o português do Brasil a campanha e as Special Ops do
**Call of Duty: Modern Warfare 2 (2009)**. Ela extrai os textos dos arquivos `.ff` do jogo,
ajuda a traduzir, recompila os `.ff` com o OpenAssetTools (OAT) e gera um instalador
`.exe` da tradução.

Feito por Caikera.

## Download

**Só quer jogar em português?** Baixe a tradução pronta na
[Release da tradução](../../releases/tag/traducao-ptbr-v2.0): um instalador só, que serve para o
MW2 de 32 bits e para o de 64 bits (atualização da Steam / Microsoft Store).

**Quer traduzir ou mexer na tradução?** Baixe o `MW2 Translation Studio.exe` pronto na
[Release do Studio](../../releases/tag/v11.1). Ele não precisa de Python instalado.

Coloque o `.exe` numa pasta só dele. O Studio guarda ao lado do `.exe` o projeto de tradução
(`translation\`), a configuração e a pasta `OAT`.

## O que precisa

- Windows.
- Uma cópia do MW2 (2009), de 32 ou de 64 bits.
- O OpenAssetTools (OAT) na versão
  [OAT IW5X64 v1.1](https://github.com/Caikera94/oat-iw5x64/releases/tag/v1.1-iw5x64), que abre
  os `.ff` do MW2 de 32 e de 64 bits: na primeira vez que abrir, o Studio cria a pasta `OAT`
  ao lado do `.exe`. Copie para lá o `Linker.exe`, o `Unlinker.exe` e o resto do OAT. É um
  fork do [OpenAssetTools](https://github.com/Laupetin/OpenAssetTools).
- Opcional: uma chave da API do DeepL, para tradução automática pelo DeepL. Sem ela, o
  Studio usa o Google Tradutor.

Nenhum arquivo do jogo vem neste repositório: os textos são extraídos da sua própria cópia.

## O que o Studio faz

- **Aba 1: Arquivos .FF e textos (.str).** Extrai os textos dos `.ff` da campanha e das
  Special Ops, mostra cada linha com o original em inglês, traduz em lote (DeepL ou Google)
  e recompila os `.ff` traduzidos.
- **Aba 2: Legendas dos vídeos** (`video/subtitles.csv`).
- **Aba 3: Construtor do instalador.** Gera um `.exe` que instala a tradução no jogo do
  jogador, com backup opcional dos arquivos originais.
  Com a pasta das duas versões do jogo preenchida, sai um instalador único para 32 e 64
  bits, que reconhece sozinho a versão do jogador.
- **Aba 4: Organizador do .json**, dividido por missão na ordem do jogo.
- **Aba 5: Revisão externa:** exporta e importa um `.json` para um revisor.
- **Ferramentas:** porte da tradução oficial do MW2 Campaign Remastered, verificação de
  erros (Sanity), localizar e substituir, glossário e relatório de progresso.

## Rodar pelo código-fonte

Precisa do Python 3 com Tkinter. Os pacotes extras são opcionais:

```
pip install deep-translator pillow
python "MW2 TRANSLATION STUDIO.py"
```

- `deep-translator`: motor do Google Tradutor (sem ele, o Studio usa só os servidores reserva).
- `pillow`: imagem lateral e ícone do instalador gerado.

## Gerar o .exe

Dê dois cliques em `Compilar Studio EXE.bat`. Ele confere o Python, instala o PyInstaller se
faltar e gera o `MW2 Translation Studio.exe` na própria pasta.

## Arquivos

| Arquivo | Função |
| --- | --- |
| `MW2 TRANSLATION STUDIO.py` | Ponto de entrada: monta a janela a partir dos módulos |
| `studio_*.py` | Os módulos do Studio (interface, extração, tradução, compilação, ferramentas) |
| `mw2_dicionario.py` | Glossário, frases prontas e correções do motor de tradução |
| `installer_template.py` | Modelo do instalador `.exe` gerado pela aba 3 |
| `Compilar Studio EXE.bat` | Gera o `.exe` do Studio com o PyInstaller |
| `mw2.ico` | Ícone |

## Aviso

Projeto de fãs, sem ligação com a Activision ou a Infinity Ward. Call of Duty e Modern
Warfare são marcas da Activision. A configuração com a sua chave do DeepL
(`mw2_studio_v11_config.json`) fica só no seu computador e não vai para o git.
