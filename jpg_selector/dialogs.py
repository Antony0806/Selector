"""Diálogos de pesquisa e destino."""

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QHBoxLayout
from qfluentwidgets import (
    BodyLabel, FluentIcon, LineEdit, MessageBoxBase, PlainTextEdit, PushButton, RadioButton,
    SubtitleLabel,
)

from .files import default_folder_name, validate_folder_name
from .search import NameQuery


def choose_directory(parent, title: str, initial: Path | None):
    selected = QFileDialog.getExistingDirectory(parent, title, str(initial) if initial else "")
    return Path(selected) if selected else None


class SearchListDialog(MessageBoxBase):
    def __init__(self, query: str, parent):
        super().__init__(parent)
        self.widget.setFixedWidth(540)
        self.setWindowTitle("Pesquisar lista")
        self.viewLayout.addWidget(SubtitleLabel("Pesquisar lista"))
        instructions = BodyLabel("Cole a consulta do EPICS ou escreva um nome de arquivo por linha.")
        instructions.setWordWrap(True)
        self.viewLayout.addWidget(instructions)
        self.editor = PlainTextEdit()
        self.editor.setAccessibleName("Lista de nomes de arquivos")
        self.editor.setPlaceholderText('"FOTO001." OR "FOTO002."\n\n"FOTO003.JPEG" OR "FOTO004.JPG"')
        self.editor.setPlainText(query)
        self.editor.setFixedHeight(175)
        self.viewLayout.addWidget(self.editor)
        self.error = BodyLabel("Coloque os nomes entre aspas e separe-os com OR ou por linha.")
        self.error.setWordWrap(True)
        self.error.hide()
        self.viewLayout.addWidget(self.error)
        self.yesButton.setText("Pesquisar")
        self.cancelButton.setText("Cancelar")
        self.editor.setFocus()

    def validate(self):
        valid = not NameQuery.parse(self.editor.toPlainText()).invalid
        self.error.setVisible(not valid)
        if not valid:
            self.editor.setFocus()
        return valid


class DestinationDialog(MessageBoxBase):
    def __init__(self, source: Path, create: bool, parent):
        super().__init__(parent)
        self.parent_folder = source
        self.create = create
        self.folder_name = None
        self.widget.setMinimumWidth(470)
        self.setWindowTitle("Criar pasta" if create else "Copiar arquivos")
        self.viewLayout.addWidget(
            SubtitleLabel("Criar pasta com selecionados" if create else "Copiar arquivos selecionados")
        )
        self.yesButton.setText("Criar e copiar" if create else "Copiar")
        self.cancelButton.setText("Cancelar")

        if create:
            name_label = BodyLabel("Nome da nova pasta")
            self.name = LineEdit()
            self.name.setText(default_folder_name())
            self.name.setAccessibleName(name_label.text())
            self.viewLayout.addWidget(name_label)
            self.viewLayout.addWidget(self.name)

        destination_label = BodyLabel("Local da nova pasta" if create else "Pasta de destino")
        self.viewLayout.addWidget(destination_label)
        folder_row = QHBoxLayout()
        self.path = LineEdit()
        self.path.setReadOnly(True)
        self.path.setAccessibleName(destination_label.text())
        self.path.setText(str(source))
        browse = PushButton(FluentIcon.FOLDER, "Procurar")
        browse.clicked.connect(self.browse)
        folder_row.addWidget(self.path, 1)
        folder_row.addWidget(browse)
        self.viewLayout.addLayout(folder_row)

        self.viewLayout.addWidget(BodyLabel("Quando houver nomes duplicados"))
        self.rename = RadioButton("Renomear automaticamente")
        self.skip = RadioButton("Ignorar arquivos com nome duplicado")
        self.rename.setChecked(True)
        self.viewLayout.addWidget(self.rename)
        self.viewLayout.addWidget(self.skip)

        self.error = BodyLabel("")
        self.error.setWordWrap(True)
        self.error.hide()
        self.viewLayout.addWidget(self.error)

    def browse(self):
        path = choose_directory(self, "Escolher pasta de destino", self.parent_folder)
        if path:
            self.parent_folder = path
            self.path.setText(str(path))

    def validate(self):
        if self.create:
            try:
                self.folder_name = validate_folder_name(self.name.text())
            except ValueError as error:
                self.error.setText(str(error))
                self.error.show()
                self.name.setFocus()
                return False
        return True
