"""Interface principal do JPG Selector."""

from functools import partial
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QMainWindow,
    QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)
from qfluentwidgets import (
    Action, FluentIcon as FI, IndeterminateProgressBar, InfoBar, InfoBarPosition,
    LineEdit, PrimaryPushButton, ProgressBar, PushButton, RoundMenu, SearchLineEdit,
    SwitchButton, TransparentPushButton,
)

from .dialogs import DestinationDialog, SearchListDialog, choose_directory
from .files import Issues, copy_images, scan_images
from .settings import RESOURCE_DIR, THEMES, Settings
from .table import Column, FileDelegate, ImageFilter, ImageModel, ImageTable, THUMBNAIL_EDGE, file_size
from .visual import DARK, LIGHT, PreviewCanvas, window_style
from .workers import FileTask, ImageLoader


PREVIEW_EDGE = 720


def label(text: str, role: str, *, wrap: bool = False):
    widget = QLabel(text)
    widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    return widget


def panel():
    widget = QFrame()
    widget.setProperty("panel", True)
    return widget


def divider():
    line = QFrame()
    line.setProperty("divider", True)
    line.setFixedHeight(1)
    return line


def number(value: int) -> str:
    return f"{value:,}".replace(",", ".")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = Settings()
        self.settings.apply_theme()
        self.source: Path | None = None
        self.last_folder: Path | None = None
        self.task: FileTask | None = None
        self.task_kind = ""
        self.scan_state = ""
        self.notice = None
        self.close_after_task = False
        self.setWindowTitle("JPG Selector")
        self.setWindowIcon(QIcon(str(RESOURCE_DIR / "app.ico")))
        self.resize(1152, 760)
        self.setMinimumSize(820, 600)

        self.loader = ImageLoader(self)
        self.model = ImageModel(self)
        self.filter = ImageFilter(self.model, self)
        self.search_timer = QTimer(self, interval=130, singleShot=True)
        self.search_timer.timeout.connect(self.apply_search)
        self.image_timer = QTimer(self, interval=30, singleShot=True)
        self.image_timer.timeout.connect(self.request_images)

        self.body = QWidget()
        self.body.setObjectName("workspace")
        self.setCentralWidget(self.body)
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(26, 20, 26, 20)
        layout.setSpacing(14)
        layout.addLayout(self.build_header())
        layout.addWidget(self.build_source())

        content = QHBoxLayout()
        content.setSpacing(14)
        content.addWidget(self.build_gallery(), 3)
        content.addWidget(self.build_preview(), 1)
        layout.addLayout(content, 1)

        layout.addWidget(self.build_activity())
        layout.addWidget(self.build_footer())
        self.model.checked_count.connect(self.refresh_controls)
        self.filter.modelReset.connect(self.refresh_gallery)
        self.filter.rowsInserted.connect(self.refresh_gallery)
        self.filter.rowsRemoved.connect(self.refresh_gallery)
        self.loader.updated.connect(self.update_images)
        self.apply_theme()
        QGuiApplication.styleHints().colorSchemeChanged.connect(self.system_theme_changed)
        self.refresh_gallery()

    def build_header(self):
        row = QHBoxLayout()
        row.setSpacing(13)
        icon = QLabel()
        icon.setPixmap(QPixmap(str(RESOURCE_DIR / "app.png")).scaled(
            48, 48, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        ))
        row.addWidget(icon, 0, Qt.AlignmentFlag.AlignVCenter)
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(label("JPG Selector", "title"))
        text.addWidget(label("Encontre, selecione e organize suas imagens JPG e JPEG.", "body"))
        row.addLayout(text)
        row.addStretch()
        self.theme_button = PushButton(FI.CONSTRACT, "Tema")
        self.theme_button.setMinimumHeight(34)
        self.theme_button.clicked.connect(self.theme_menu)
        row.addWidget(self.theme_button, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    def build_source(self):
        card = panel()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 13, 16, 14)
        layout.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(label("Pasta de origem", "heading"))
        top.addStretch()
        self.recursive = SwitchButton()
        self.recursive.setOnText("Incluir subpastas")
        self.recursive.setOffText("Incluir subpastas")
        self.recursive.setAccessibleName("Incluir subpastas")
        self.recursive.setChecked(self.settings.recursive)
        self.recursive.checkedChanged.connect(self.recursive_changed)
        top.addWidget(self.recursive)
        layout.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(9)
        self.source_path = LineEdit()
        self.source_path.setReadOnly(True)
        self.source_path.setPlaceholderText("Nenhuma pasta selecionada")
        self.source_path.setAccessibleName("Caminho da pasta de origem")
        self.source_path.setMinimumHeight(35)
        row.addWidget(self.source_path, 1)
        self.browse = PrimaryPushButton(FI.FOLDER, "Escolher pasta")
        self.browse.setMinimumHeight(35)
        self.browse.clicked.connect(self.select_source)
        row.addWidget(self.browse)
        layout.addLayout(row)
        return card

    def build_gallery(self):
        card = panel()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(0, 0, 0, 6)
        layout.setSpacing(0)
        toolbar = QVBoxLayout()
        toolbar.setContentsMargins(15, 13, 15, 12)
        toolbar.setSpacing(9)

        title_line = QHBoxLayout()
        title_line.addWidget(label("Imagens", "heading"))
        title_line.addStretch()
        self.filtered_count = label("", "small")
        title_line.addWidget(self.filtered_count)
        self.search_list = TransparentPushButton("Pesquisar lista")
        self.search_list.setToolTip("Pesquisar vários arquivos de uma vez")
        self.search_list.clicked.connect(self.edit_search_list)
        title_line.addWidget(self.search_list)
        toolbar.addLayout(title_line)

        tools = QHBoxLayout()
        tools.setSpacing(6)
        self.search = SearchLineEdit()
        self.search.setPlaceholderText("Pesquisar nome")
        self.search.setAccessibleName("Pesquisar por nome de arquivo")
        self.search.setToolTip('Pesquise por trecho ou cole uma lista como "FOTO001." OR "FOTO002."')
        self.search.setMaxLength(2**31 - 1)
        self.search.setMinimumWidth(135)
        self.search.textChanged.connect(lambda: self.search_timer.start())
        self.search.searchSignal.connect(self.apply_search)
        tools.addWidget(self.search, 1)
        self.select_all = TransparentPushButton(FI.CHECKBOX, "Selecionar todos")
        self.select_all.setToolTip("Marcar todos os arquivos exibidos pela pesquisa")
        self.select_all.clicked.connect(lambda: self.bulk_selection(True))
        self.clear_selection = TransparentPushButton("Desmarcar todos")
        self.clear_selection.setToolTip("Limpar a seleção, inclusive fora da pesquisa")
        self.clear_selection.clicked.connect(lambda: self.bulk_selection(False))
        tools.addWidget(self.select_all)
        tools.addWidget(self.clear_selection)
        toolbar.addLayout(tools)
        layout.addLayout(toolbar)

        self.gallery_stack = QStackedWidget()
        self.table = ImageTable()
        self.table.setObjectName("filesTable")
        self.table.setAccessibleName("Lista de imagens")
        self.table.setModel(self.filter)
        self.delegate = FileDelegate(self.loader, self.table)
        self.table.setItemDelegate(self.delegate)
        self.table.setShowGrid(False)
        self.table.setMouseTracking(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(57)
        header = self.table.horizontalHeader()
        header.setFixedHeight(34)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(Column.NAME, QHeaderView.ResizeMode.Stretch)
        for column, width in (
            (Column.CHECK, 43), (Column.THUMBNAIL, 78), (Column.EXTENSION, 77), (Column.SIZE, 83)
        ):
            self.table.setColumnWidth(column, width)

        empty = QWidget()
        empty_layout = QVBoxLayout(empty)
        empty_layout.setContentsMargins(22, 15, 22, 19)
        empty_layout.setSpacing(8)
        empty_layout.addStretch(2)
        self.empty_icon = QLabel()
        self.empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_title = label("", "heading", wrap=True)
        self.empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_text = label("", "body", wrap=True)
        self.empty_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for widget in (self.empty_icon, self.empty_title, self.empty_text):
            empty_layout.addWidget(widget)
        empty_layout.addStretch(3)
        self.gallery_stack.addWidget(self.table)
        self.gallery_stack.addWidget(empty)
        self.table.selectionModel().currentRowChanged.connect(self.current_changed)
        self.table.verticalScrollBar().valueChanged.connect(self.queue_images)
        self.table.viewport_changed.connect(self.queue_images)
        layout.addWidget(self.gallery_stack, 1)
        return card

    def build_preview(self):
        card = panel()
        card.setMinimumWidth(211)
        card.setMaximumWidth(298)
        card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(15, 13, 15, 14)
        layout.setSpacing(10)
        layout.addWidget(label("Visualização", "heading"))
        self.preview = PreviewCanvas()
        layout.addWidget(self.preview, 1)
        self.preview_title = label("Nenhuma imagem em foco", "strong", wrap=True)
        self.preview_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.preview_title)
        self.preview_details = label("Clique em uma linha para ver a miniatura.", "small", wrap=True)
        self.preview_details.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.preview_details)
        return card

    def build_activity(self):
        self.activity = panel()
        layout = QHBoxLayout(self.activity)
        layout.setContentsMargins(12, 6, 10, 6)
        layout.setSpacing(10)
        self.activity_text = label("", "body", wrap=True)
        layout.addWidget(self.activity_text, 2)
        self.progress = ProgressBar()
        self.progress.setTextVisible(False)
        self.indeterminate = IndeterminateProgressBar()
        layout.addWidget(self.progress, 1)
        layout.addWidget(self.indeterminate, 1)
        self.cancel_button = PushButton("Cancelar")
        self.cancel_button.clicked.connect(self.cancel_task)
        layout.addWidget(self.cancel_button)
        self.open_button = PushButton(FI.FOLDER, "Abrir pasta criada")
        self.open_button.clicked.connect(self.open_folder)
        layout.addWidget(self.open_button)
        self.activity.hide()
        return self.activity

    def build_footer(self):
        card = panel()
        layout = QHBoxLayout(card)
        layout.setContentsMargins(16, 10, 13, 10)
        layout.setSpacing(15)
        self.found = label("0", "number")
        self.selected = label("0", "selectedNumber")
        for count, title in (
            (self.found, "encontrados"), (self.selected, "selecionados")
        ):
            stat = QHBoxLayout()
            stat.setSpacing(6)
            stat.setAlignment(Qt.AlignmentFlag.AlignVCenter)
            stat.addWidget(count)
            stat.addWidget(label(title, "small"))
            layout.addLayout(stat)
        layout.addStretch()
        self.new_folder_button = PushButton(FI.ADD, "Criar pasta com selecionados")
        self.new_folder_button.clicked.connect(lambda: self.choose_destination(True))
        self.copy_button = PrimaryPushButton(FI.COPY, "Copiar arquivos selecionados")
        self.copy_button.clicked.connect(lambda: self.choose_destination(False))
        for button in (self.new_folder_button, self.copy_button):
            button.setMinimumHeight(36)
            layout.addWidget(button)
        return card

    def theme_menu(self):
        menu = RoundMenu(parent=self)
        for key, title in THEMES.items():
            action = Action(title, self)
            action.setCheckable(True)
            action.setChecked(self.settings.theme == key)
            action.triggered.connect(partial(self.choose_theme, key))
            menu.addAction(action)
        menu.exec(self.theme_button.mapToGlobal(QPoint(0, self.theme_button.height() + 4)))
        menu.deleteLater()

    def choose_theme(self, theme, checked=False):
        self.settings.theme = theme
        self.apply_theme()

    def system_theme_changed(self):
        if self.settings.theme == "system":
            self.apply_theme()

    def apply_theme(self):
        colors = DARK if self.settings.apply_theme() else LIGHT
        self.body.setStyleSheet(window_style(colors))
        self.theme_button.setText(f"Tema · {THEMES[self.settings.theme]}")
        self.preview.colors = colors
        self.preview.update()
        self.delegate.colors = colors
        self.table.viewport().update()
        self.empty_icon.setPixmap(FI.PHOTO.icon(color=colors.accent).pixmap(32, 32))

    def select_source(self):
        path = choose_directory(self, "Escolher pasta de origem", self.source)
        if path is None:
            return
        changed = path != self.source
        self.source = path
        self.source_path.setText(str(path))
        self.source_path.setToolTip(str(path))
        if changed:
            self.search.clear()
            self.apply_search()
            self.model.replace([])
        self.start_scan()

    def recursive_changed(self, enabled):
        self.settings.recursive = enabled
        if self.source:
            self.start_scan()

    def start_scan(self):
        if self.task is not None or self.source is None:
            return
        self.scan_state = "running"
        self.start_task(partial(scan_images, self.source, self.recursive.isChecked()), "scan")
        self.refresh_gallery()

    def edit_search_list(self):
        dialog = SearchListDialog(self.search.text(), self.body)
        if dialog.exec():
            self.search.setText(dialog.editor.toPlainText())
            self.search.setCursorPosition(0)
            self.apply_search()
        dialog.deleteLater()

    def apply_search(self):
        self.search_timer.stop()
        self.filter.set_query(self.search.text())
        self.refresh_gallery()

    def refresh_gallery(self):
        count = self.filter.rowCount()
        self.gallery_stack.setCurrentIndex(0 if count else 1)
        self.filtered_count.setText(f"{number(count)} na pesquisa" if self.search.text().strip() else "")
        self.found.setText(number(self.model.rowCount()))
        if not count:
            if self.scan_state == "running":
                title, text = "Buscando imagens…", "Aguarde a leitura da pasta de origem."
            elif not self.source:
                title, text = "Escolha uma pasta de origem", "Seus arquivos JPG e JPEG aparecerão aqui."
            elif self.scan_state == "error":
                title, text = "Não foi possível ler a pasta", "Escolha outra pasta ou verifique as permissões."
            elif self.scan_state == "cancelled":
                title, text = "Busca cancelada", "Escolha a pasta de origem para buscar novamente."
            elif self.filter.query.invalid:
                title, text = "Confira a lista de nomes", 'Use um formato como "FOTO001." OR "FOTO002.".'
            elif self.search.text().strip():
                title, text = "Nenhum resultado", "Tente pesquisar outro nome de arquivo."
            else:
                title, text = "Nenhuma imagem encontrada", "Escolha outra pasta ou inclua as subpastas."
            self.empty_title.setText(title)
            self.empty_text.setText(text)
        elif not self.table.currentIndex().isValid():
            self.table.setCurrentIndex(self.filter.index(0, Column.NAME))
        self.refresh_controls()
        self.current_changed()

    def refresh_controls(self, *args):
        busy = self.task is not None
        self.browse.setEnabled(not busy)
        self.recursive.setEnabled(not busy)
        self.search.setEnabled(bool(self.model.rowCount()))
        self.search_list.setEnabled(not busy and bool(self.model.rowCount()))
        self.table.setEnabled(not busy)
        checked = len(self.model.checked)
        self.selected.setText(number(checked))
        self.select_all.setEnabled(not busy and self.filter.rowCount() > 0)
        self.clear_selection.setEnabled(not busy and checked > 0)
        self.copy_button.setEnabled(not busy and checked > 0)
        self.new_folder_button.setEnabled(not busy and checked > 0)

    def bulk_selection(self, checked):
        if checked:
            if self.search_timer.isActive():
                self.apply_search()
            rows = (
                self.filter.mapToSource(self.filter.index(row, Column.CHECK)).row()
                for row in range(self.filter.rowCount())
            )
        else:
            rows = range(self.model.rowCount())
        self.model.set_checked(rows, checked)

    def active_image(self):
        current = self.table.currentIndex()
        return current.data(Qt.ItemDataRole.UserRole) if self.filter.rowCount() and current.isValid() else None

    def current_changed(self, *args):
        image = self.active_image()
        if image is None:
            self.preview_title.setText("Nenhuma imagem em foco")
            self.preview_title.setToolTip("")
        else:
            metrics = self.preview_title.fontMetrics()
            # Um nome longo não deve aumentar a largura do painel lateral.
            lines = max(140, self.preview.width()) * 2 - 20
            self.preview_title.setText(metrics.elidedText(image.name, Qt.TextElideMode.ElideMiddle, lines))
            self.preview_title.setToolTip(str(image.path))
        self.update_images()
        self.queue_images()

    def queue_images(self, *args):
        self.image_timer.start()

    def request_images(self):
        keys = []
        image = self.active_image()
        if image is not None:
            keys.append((image.path, PREVIEW_EDGE))
        if self.table.isVisible():
            first = self.table.rowAt(0)
            if first >= 0:
                last = self.table.rowAt(self.table.viewport().height() - 1)
                if last < 0:
                    last = self.filter.rowCount() - 1
                for row in range(first, last + 1):
                    entry = self.filter.index(row, Column.NAME).data(Qt.ItemDataRole.UserRole)
                    if entry is not None:
                        keys.append((entry.path, THUMBNAIL_EDGE))
        self.loader.request(keys)

    def update_images(self):
        image = self.active_image()
        self.preview.image = self.loader.get((image.path, PREVIEW_EDGE)) if image else None
        if not image:
            details = "Clique em uma linha para ver a miniatura."
        elif self.preview.image is None:
            details = "Carregando miniatura…"
        elif self.preview.image.isNull():
            details = "Não foi possível abrir esta imagem."
        else:
            details = f"{image.extension.upper()}  ·  {file_size(image.size)}"
        self.preview_details.setText(details)
        self.preview.update()
        self.table.viewport().update()

    def choose_destination(self, create):
        selected = self.model.selected_images()
        if not self.source or not selected or self.task is not None:
            return
        dialog = DestinationDialog(self.source, create, self.body)
        if dialog.exec():
            operation = partial(
                copy_images, selected, dialog.parent_folder, dialog.rename.isChecked(),
                new_folder_name=dialog.folder_name,
            )
            self.start_task(operation, "create" if create else "copy", len(selected))
        dialog.deleteLater()

    def start_task(self, operation, kind, total=0):
        if self.notice is not None:
            self.notice.close()
            self.notice = None
        self.task_kind = kind
        self.task = FileTask(operation, self)
        self.task.progressed.connect(self.update_progress)
        self.task.finished.connect(self.finish_task)
        self.cancel_button.setEnabled(True)
        self.cancel_button.show()
        self.open_button.hide()
        self.progress.setVisible(kind != "scan")
        self.indeterminate.setVisible(kind == "scan")
        self.progress.setRange(0, max(total, 1))
        self.progress.setValue(0)
        self.activity_text.setText(
            "Buscando imagens…" if kind == "scan" else f"Preparando a cópia de {number(total)} arquivo(s)…"
        )
        self.activity.show()
        if kind == "scan":
            self.indeterminate.start()
        self.refresh_controls()
        self.task.start()

    def update_progress(self, value):
        if self.task is None or self.task.cancel.is_set():
            return
        if self.task_kind == "scan":
            self.activity_text.setText(f"Buscando imagens · {number(value)} encontrados")
        else:
            completed, total = value
            self.progress.setValue(completed)
            self.activity_text.setText(f"Processando arquivo {number(completed)} de {number(total)}")

    def cancel_task(self):
        if self.task is not None:
            self.task.cancel.set()
            self.cancel_button.setEnabled(False)
            self.activity_text.setText("Cancelando…")

    def finish_task(self):
        task, self.task = self.task, None
        self.indeterminate.stop()
        self.indeterminate.hide()
        self.progress.hide()
        self.cancel_button.hide()
        if self.close_after_task:
            task.deleteLater()
            self.close()
            return

        if task.error is not None:
            if self.task_kind == "scan":
                self.scan_state = "error"
            issues = Issues()
            issues.add(self.source or Path("."), task.error)
            message = issues.examples[0].partition(" — ")[2]
            self.show_summary("error", "Não foi possível concluir a operação", message)
        elif self.task_kind == "scan":
            self.finish_scan(task.result)
        else:
            self.finish_copy(task.result)
        task.deleteLater()
        self.open_button.setVisible(self.last_folder is not None)
        self.refresh_gallery()

    def finish_scan(self, result):
        self.scan_state = "error" if result.root_unavailable else "cancelled" if result.cancelled else "done"
        self.model.replace(result.images, keep_checks=True)
        found = number(len(result.images))
        if result.root_unavailable:
            self.show_summary("error", "Não foi possível ler a pasta", self.issue_summary(result.issues))
        elif result.cancelled or result.issues.count:
            title = "Busca cancelada" if result.cancelled else "Busca concluída com avisos"
            self.show_summary("warning", title, f"{found} arquivo(s) encontrado(s). {self.issue_summary(result.issues)}")
        else:
            self.show_summary("success", "Busca concluída", f"{found} arquivo(s) encontrado(s).")

    def finish_copy(self, result):
        if self.task_kind == "create" and result.created:
            self.last_folder = result.destination
        parts = [f"{number(result.copied)} de {number(result.total)} copiado(s)"]
        if result.renamed:
            parts.append(f"{number(result.renamed)} renomeado(s)")
        if result.skipped:
            parts.append(f"{number(result.skipped)} duplicado(s) ignorado(s)")
        for issues, title in ((result.issues, "falha(s)"), (result.metadata_issues, "aviso(s) de metadados")):
            if issues.count:
                parts.append(f"{number(issues.count)} {title}")
        summary = " · ".join(parts)
        details = "\n".join(filter(None, (
            str(result.destination), self.issue_summary(result.issues),
            self.issue_summary(result.metadata_issues),
        )))
        if result.cancelled:
            level, title = "warning", "Cópia cancelada"
        elif result.issues.count and not result.copied:
            level, title = "error", "Não foi possível copiar os arquivos"
        elif result.issues.count or result.metadata_issues.count or result.skipped:
            level, title = "warning", "Cópia concluída com avisos"
        else:
            level, title = "success", "Cópia concluída"
        self.show_summary(level, title, summary, details)

    @staticmethod
    def issue_summary(issues):
        if not issues.count:
            return ""
        suffix = f" · mais {issues.count - len(issues.examples)}" if issues.count > len(issues.examples) else ""
        return " · ".join(issues.examples) + suffix

    def show_summary(self, level, title, message, details=""):
        self.activity_text.setText(f"{title} · {message}" if message else title)
        self.activity_text.setToolTip(details or message)
        if self.notice is not None:
            self.notice.close()
        notification = getattr(InfoBar, level)
        content = self.activity_text.fontMetrics().elidedText(
            message, Qt.TextElideMode.ElideRight, min(510, self.width() - 245)
        )
        if level != "success" or self.task_kind != "scan":
            self.notice = notification(
                title, content, duration=4300 if level == "success" else 6500,
                position=InfoBarPosition.TOP_RIGHT, parent=self.body,
            )
            self.notice.setToolTip(details or message)
            self.notice.closedSignal.connect(self.forget_notice)

    def forget_notice(self):
        if self.sender() is self.notice:
            self.notice = None

    def open_folder(self):
        if self.last_folder and (
            not self.last_folder.is_dir()
            or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last_folder)))
        ):
            self.show_summary("error", "Não foi possível abrir a pasta", str(self.last_folder))

    def closeEvent(self, event):
        if self.task is not None:
            event.ignore()
            self.close_after_task = True
            self.cancel_task()
            return
        self.loader.request(())
        super().closeEvent(event)
