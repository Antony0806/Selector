# JPG Selector

Aplicativo desktop para localizar, selecionar e copiar arquivos JPG e JPEG. A interface está em português brasileiro e segue o Fluent Design. O aplicativo funciona offline.

## Usar o executável no Windows

Execute **JPG Selector.exe** no Windows 10 (1809 ou mais recente) ou Windows 11, ambos de 64 bits. O executável inclui Python e as bibliotecas necessárias.

1. Clique em **Escolher pasta** e, se quiser, ative **Incluir subpastas**.
2. Pesquise pelo nome e marque os arquivos desejados. Clique em uma linha para ver sua miniatura ampliada. Use a barra de espaço para marcar ou desmarcar o arquivo em foco.
3. **Selecionar todos** marca os arquivos exibidos pelo filtro. A seleção continua válida ao pesquisar outro nome. **Desmarcar todos** limpa a seleção inteira.
4. Use **Copiar arquivos selecionados** para escolher um destino existente. Use **Criar pasta com selecionados** para copiar para uma nova pasta. O local inicial é a pasta de origem e o nome sugerido segue o formato `JPG_Selecionados_AAAA-MM-DD_HH-MM-SS`. É possível editar ambos.
5. Ao criar uma pasta, use **Abrir pasta criada** para acessá-la no Explorador de Arquivos. O menu **Tema** oferece os modos Sistema, Claro e Escuro.

### Pesquisar vários arquivos de uma vez

Abra **Pesquisar lista**, cole a consulta completa do EPICS e clique em **Pesquisar**.
Você também pode colar a consulta diretamente em **Pesquisar nome**.

```text
"FOTO001." OR "FOTO002."

"FOTO003.JPEG" OR "FOTO004."
```

Os blocos separados por linhas em branco fazem parte da mesma pesquisa. Um identificador
como `FOTO001.` corresponde ao nome exato `FOTO001` com extensão JPG ou JPEG. Um nome completo
como `FOTO003.JPEG` inclui a extensão na comparação. Ambas as formas ignoram a diferença
entre maiúsculas e minúsculas.

Você também pode digitar um nome por linha em **Pesquisar lista**. Para copiar os resultados,
clique em **Selecionar todos** e depois em **Copiar arquivos selecionados**.
O campo **Pesquisar nome** continua aceitando um trecho simples.

### Cópia, conflitos e cancelamento

- A cópia mantém os dados do JPEG intactos, inclusive os metadados incorporados como EXIF. O aplicativo tenta preservar as datas e os atributos de arquivo que o sistema de destino suporta.
- Arquivos de destino existentes são preservados. Escolha entre pular duplicatas ou gerar nomes como `Foto (2).jpg` e `Foto (3).jpg`. Se já existir uma pasta com o nome solicitado, a nova pasta recebe um sufixo numérico.
- O cancelamento preserva as cópias concluídas e descarta o arquivo parcialmente transferido. Uma busca cancelada exibe os arquivos encontrados até aquele ponto.
- As pastas criadas pelo aplicativo contêm um marcador `.jpg-selector-output`. Ele as exclui das buscas em subpastas, inclusive se forem renomeadas. Para pesquisar uma dessas pastas, escolha-a diretamente como origem.
- A busca recursiva ignora links simbólicos e junções. O resumo exibe o resultado da operação. Posicione o cursor sobre ele para ver o caminho ou os detalhes disponíveis.

## Executar a partir do código

Use Python **3.12 de 64 bits**. O primeiro preparo do ambiente baixa as dependências.

```bat
py -3.12-64 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe main.py
```

## Testes

```bat
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

A suíte cobre seleção, pesquisa, miniaturas, cópia, renomeação, nomes com acentos, criação de pasta, cancelamento e falhas de acesso. Os testes de interface usam o backend offscreen do Qt.

## Compilar para Windows

Com o Python 3.12 de 64 bits instalado no Windows, execute `build.bat` a partir da pasta do projeto. O script cria o ambiente virtual, verifica as dependências e gera **`dist\JPG Selector.exe`** com ícone e sem console. Distribua o executável a partir de `dist`.

O projeto fixa PySide6 6.8.3, PySide6-Fluent-Widgets 1.11.3 e PyInstaller 6.20.0. Consulte as licenças das dependências se for redistribuir o aplicativo. [PySide6](https://doc.qt.io/qtforpython-6/licenses.html) · [Fluent Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets) · [PyInstaller](https://pyinstaller.org/en/stable/license.html)

## Estrutura

| Arquivo ou pasta | Responsabilidade |
| --- | --- |
| `main.py` | Inicialização e tradução do Qt |
| `jpg_selector/window.py` e `dialogs.py` | Janela principal e formulários |
| `jpg_selector/table.py` e `visual.py` | Lista, miniaturas e temas |
| `jpg_selector/files.py` | Busca, cópia e criação de pastas |
| `jpg_selector/search.py` | Pesquisa por trecho e interpretação das listas de nomes |
| `jpg_selector/workers.py` | Processamento em segundo plano |
| `jpg_selector/settings.py` | Preferências locais |
| `jpg_selector/resources/` | Ícone do aplicativo |
| `tests/` | Testes de arquivos e da interface |
