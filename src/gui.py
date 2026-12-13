"""
Interfaz grafica: arrastra PDFs, previsualiza capitulos y genera EPUB/KEPUB.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from src.converter import (
    AnalysisResult,
    ConversionCancelled,
    ConversionOptions,
    ConversionResult,
    analyze_pdf,
    convert_many,
    convert_pdf_to_epub,
    default_output_path,
    parse_manual_chapter_markers,
    read_pdf_metadata,
)

LANGUAGES = [
    ("es", "Español"),
    ("en", "English"),
    ("pt", "Português"),
    ("fr", "Français"),
    ("de", "Deutsch"),
    ("it", "Italiano"),
    ("ca", "Català"),
    ("gl", "Galego"),
]


class Worker(QThread):
    progress = Signal(str, int)
    failed = Signal(str)
    analysis_done = Signal(object)
    convert_done = Signal(object)
    cancelled = Signal()

    def __init__(self):
        super().__init__()
        self._mode = "convert"
        self.pdf_paths: list[Path] = []
        self.output_path: Path | None = None
        self.dest_dir: Path | None = None
        self.options = ConversionOptions()
        self._cancel = False

    def request_cancel(self) -> None:
        self._cancel = True

    def _is_cancelled(self) -> bool:
        return self._cancel

    def configure_analysis(self, pdf: Path, options: ConversionOptions) -> None:
        self._mode = "analyze"
        self._cancel = False
        self.pdf_paths = [pdf]
        self.options = options
        self.options.is_cancelled = self._is_cancelled

    def configure_convert(
        self,
        pdfs: list[Path],
        options: ConversionOptions,
        output_path: Path | None = None,
        dest_dir: Path | None = None,
    ) -> None:
        self._mode = "convert"
        self._cancel = False
        self.pdf_paths = pdfs
        self.options = options
        self.options.is_cancelled = self._is_cancelled
        self.output_path = output_path
        self.dest_dir = dest_dir

    def run(self) -> None:
        try:
            if self._mode == "analyze":
                result = analyze_pdf(
                    self.pdf_paths[0],
                    self.options,
                    progress_cb=self.progress.emit,
                )
                self.analysis_done.emit(result)
                return

            if len(self.pdf_paths) == 1 and self.output_path is not None:
                result = convert_pdf_to_epub(
                    self.pdf_paths[0],
                    self.output_path,
                    self.options,
                    progress_cb=self.progress.emit,
                )
                self.convert_done.emit([result])
            else:
                dest = self.dest_dir or self.pdf_paths[0].parent
                results = convert_many(
                    self.pdf_paths, dest, self.options, progress_cb=self.progress.emit
                )
                self.convert_done.emit(results)
        except ConversionCancelled:
            self.cancelled.emit()
        except Exception:
            self.failed.emit(traceback.format_exc())


class DropZone(QFrame):
    files_dropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setObjectName("dropZone")
        self.setMinimumHeight(150)
        self.setCursor(Qt.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 28, 24, 28)
        layout.setSpacing(6)

        self.icon = QLabel("PDF")
        self.icon.setAlignment(Qt.AlignCenter)
        self.icon.setObjectName("dropIcon")
        layout.addWidget(self.icon)

        self.label = QLabel("Arrastra aquí tu PDF")
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setObjectName("dropTitle")
        layout.addWidget(self.label)

        self.hint = QLabel("o haz clic para buscarlo en tu computadora")
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setObjectName("dropHint")
        layout.addWidget(self.hint)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            paths, _ = QFileDialog.getOpenFileNames(self, "Selecciona PDFs", "", "PDF (*.pdf)")
            if paths:
                self.files_dropped.emit([Path(p) for p in paths])
        super().mousePressEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.setProperty("drag", True)
            self.style().unpolish(self)
            self.style().polish(self)

    def dragLeaveEvent(self, event):
        self.setProperty("drag", False)
        self.style().unpolish(self)
        self.style().polish(self)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self.setProperty("drag", False)
        self.style().unpolish(self)
        self.style().polish(self)
        pdfs = []
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if path.suffix.lower() == ".pdf":
                pdfs.append(path)
        if pdfs:
            self.files_dropped.emit(pdfs)
        else:
            QMessageBox.warning(self, "Archivo no válido", "Suelta uno o más archivos PDF.")


def _section_title(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("sectionTitle")
    return lbl


def _field_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("fieldLabel")
    return lbl


def _help_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("helpText")
    lbl.setWordWrap(True)
    return lbl


def _card() -> QFrame:
    frame = QFrame()
    frame.setObjectName("card")
    return frame


def _draw_app_icon_pixmap(size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    # Tarjeta redondeada de fondo.
    margin = size * 0.035
    card_rect = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
    radius = size * 0.24
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#4cc2ff"))
    painter.drawRoundedRect(card_rect, radius, radius)

    simple = size <= 24

    # Geometría del libro abierto.
    cx = size / 2.0
    book_w = size * (0.66 if simple else 0.60)
    book_h = size * (0.46 if simple else 0.42)
    left = cx - book_w / 2.0
    right = cx + book_w / 2.0
    top = (size - book_h) / 2.0 - size * 0.02
    bottom = top + book_h
    gap = max(1.0, size * (0.02 if simple else 0.032))
    dip = book_h * 0.10

    left_page = QPainterPath()
    left_page.moveTo(cx - gap / 2.0, top + book_h * 0.06)
    left_page.quadTo(
        cx - book_w * 0.24, top - book_h * 0.03, left, top + book_h * 0.11
    )
    left_page.lineTo(left, bottom - book_h * 0.15)
    left_page.quadTo(
        cx - book_w * 0.24, bottom - dip * 0.2, cx - gap / 2.0, bottom - dip
    )
    left_page.closeSubpath()

    right_page = QPainterPath()
    right_page.moveTo(cx + gap / 2.0, top + book_h * 0.06)
    right_page.quadTo(
        cx + book_w * 0.24, top - book_h * 0.03, right, top + book_h * 0.11
    )
    right_page.lineTo(right, bottom - book_h * 0.15)
    right_page.quadTo(
        cx + book_w * 0.24, bottom - dip * 0.2, cx + gap / 2.0, bottom - dip
    )
    right_page.closeSubpath()

    outline = QPen(QColor("#ffffff"), max(1.0, size * (0.085 if simple else 0.018)))
    outline.setCapStyle(Qt.PenCapStyle.RoundCap)
    outline.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(outline)
    painter.setBrush(QColor("#ffffff"))
    painter.drawPath(left_page)

    painter.setBrush(QColor("#ffffff" if simple else "#e3f6ff"))
    painter.drawPath(right_page)

    if not simple:
        lines = QPen(QColor("#4cc2ff"), max(1.0, size * 0.026))
        lines.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(lines)
        inset = book_w * 0.115
        for index in range(3):
            y = top + book_h * (0.34 + index * 0.17)
            painter.drawLine(
                QPointF(left + inset, y),
                QPointF(cx - gap / 2.0 - inset * 0.35, y),
            )
            painter.drawLine(
                QPointF(cx + gap / 2.0 + inset * 0.35, y),
                QPointF(right - inset, y),
            )

    painter.end()
    return pixmap


def _build_app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 256):
        icon.addPixmap(_draw_app_icon_pixmap(size))
    return icon


def _set_windows_app_id() -> None:
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes

        shell32 = ctypes.windll.shell32
        shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [ctypes.c_wchar_p]
        shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
        shell32.SetCurrentProcessExplicitAppUserModelID("pdf2epub-kobo.app")
    except Exception:
        pass


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PDF a EPUB")
        self.setMinimumWidth(720)

        self.pdfs: list[Path] = []
        self.cover_image_path: Path | None = None
        self.analysis: AnalysisResult | None = None
        self.worker = Worker()
        self.worker.progress.connect(self.on_progress)
        self.worker.failed.connect(self.on_failure)
        self.worker.analysis_done.connect(self.on_analysis)
        self.worker.convert_done.connect(self.on_convert_done)
        self.worker.cancelled.connect(self.on_cancelled)

        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setObjectName("scroll")
        outer.addWidget(scroll, 1)

        content = QWidget()
        content.setObjectName("central")
        scroll.setWidget(content)
        root = QVBoxLayout(content)
        root.setSpacing(16)
        root.setContentsMargins(24, 24, 24, 24)

        # Header
        header = QVBoxLayout()
        header.setSpacing(4)
        title = QLabel("PDF a EPUB")
        title.setObjectName("appTitle")
        subtitle = QLabel("Convierte tus PDF en libros listos para leer en tu Kobo.")
        subtitle.setObjectName("appSubtitle")
        subtitle.setWordWrap(True)
        header.addWidget(title)
        header.addWidget(subtitle)
        root.addLayout(header)

        # Paso 1
        source_card = _card()
        source_layout = QVBoxLayout(source_card)
        source_layout.setContentsMargins(20, 18, 20, 18)
        source_layout.setSpacing(10)
        source_layout.addWidget(_section_title("Paso 1. Elige tu PDF"))
        source_layout.addWidget(_help_label("Puedes elegir uno o varios archivos PDF."))

        self.drop_zone = DropZone()
        self.drop_zone.files_dropped.connect(self.handle_files)
        source_layout.addWidget(self.drop_zone)

        self.file_list = QListWidget()
        self.file_list.setObjectName("fileList")
        self.file_list.setMaximumHeight(96)
        self.file_list.setMinimumHeight(0)
        self.file_list.setVisible(False)
        self.file_list.setSpacing(2)
        source_layout.addWidget(self.file_list)
        root.addWidget(source_card)

        # Paso 2
        meta_card = _card()
        meta_layout = QVBoxLayout(meta_card)
        meta_layout.setContentsMargins(20, 18, 20, 18)
        meta_layout.setSpacing(10)
        meta_layout.addWidget(_section_title("Paso 2. Datos del libro"))
        meta_layout.addWidget(_help_label("Esta información se verá en tu lector. Puedes cambiarla si quieres."))

        grid = QVBoxLayout()
        grid.setSpacing(10)

        title_row = QHBoxLayout()
        title_row.setSpacing(12)
        lbl_title = _field_label("Título")
        lbl_title.setFixedWidth(72)
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("Nombre del libro (si lo dejas vacío, se usa el archivo)")
        self.title_input.setToolTip("Nombre que tendrá el libro. Si lo dejas vacío, se usa el nombre del archivo.")
        title_row.addWidget(lbl_title)
        title_row.addWidget(self.title_input, 1)
        grid.addLayout(title_row)
        grid.addWidget(_help_label("Nombre que tendrá el libro. Si lo dejas vacío, se usa el nombre del archivo."))

        author_row = QHBoxLayout()
        author_row.setSpacing(12)
        lbl_author = _field_label("Autor")
        lbl_author.setFixedWidth(72)
        self.author_input = QLineEdit()
        self.author_input.setPlaceholderText("Nombre del autor (opcional)")
        self.author_input.setToolTip("Si no lo sabes, puedes dejarlo en blanco.")
        author_row.addWidget(lbl_author)
        author_row.addWidget(self.author_input, 1)
        grid.addLayout(author_row)
        grid.addWidget(_help_label("Si no lo sabes, puedes dejarlo en blanco."))

        lang_row = QHBoxLayout()
        lang_row.setSpacing(12)
        lbl_lang = _field_label("Idioma")
        lbl_lang.setFixedWidth(72)
        self.language_combo = QComboBox()
        for code, label in LANGUAGES:
            self.language_combo.addItem(f"{label} ({code})", code)
        self.language_combo.setToolTip("Ayuda a que el libro se lea y se busque mejor.")
        lang_row.addWidget(lbl_lang)
        lang_row.addWidget(self.language_combo, 1)
        grid.addLayout(lang_row)
        grid.addWidget(_help_label("Ayuda a que el libro se lea y se busque mejor."))
        meta_layout.addLayout(grid)
        root.addWidget(meta_card)

        # Paso 3
        opts_card = _card()
        opts_layout = QVBoxLayout(opts_card)
        opts_layout.setContentsMargins(20, 18, 20, 18)
        opts_layout.setSpacing(10)
        opts_layout.addWidget(_section_title("Paso 3. Opciones"))
        opts_layout.addWidget(_help_label("Puedes dejar estas opciones como están. Funcionan bien para la mayoría de los libros."))

        cover_row = QHBoxLayout()
        cover_row.setSpacing(10)
        self.cover_button = QPushButton("Elegir imagen de portada")
        self.cover_button.setObjectName("secondaryButton")
        self.cover_button.setToolTip("Elige una imagen para la portada del libro.")
        self.cover_button.clicked.connect(self.choose_cover_image)
        cover_row.addWidget(self.cover_button)
        self.cover_label = QLabel("Si no eliges una, se usará la primera página del PDF.")
        self.cover_label.setObjectName("helpText")
        self.cover_label.setWordWrap(True)
        cover_row.addWidget(self.cover_label, 1)
        self.clear_cover_button = QPushButton("Quitar")
        self.clear_cover_button.setObjectName("ghostButton")
        self.clear_cover_button.setEnabled(False)
        self.clear_cover_button.clicked.connect(self.clear_cover_image)
        cover_row.addWidget(self.clear_cover_button)
        opts_layout.addLayout(cover_row)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setObjectName("divider")
        opts_layout.addWidget(line)

        checks = QVBoxLayout()
        checks.setSpacing(8)

        self.extract_cover_checkbox = QCheckBox("Usar la primera página como portada")
        self.extract_cover_checkbox.setChecked(True)
        self.extract_cover_checkbox.setToolTip("Se usa solo si no eliges una imagen de portada.")
        checks.addWidget(self.extract_cover_checkbox)
        checks.addWidget(_help_label("Se usa solo si no eliges una imagen de portada."))

        self.strip_headers_checkbox = QCheckBox("Quitar números de página y textos repetidos")
        self.strip_headers_checkbox.setChecked(True)
        self.strip_headers_checkbox.setToolTip("Elimina lo que se repite arriba o abajo en cada página, como números o el título.")
        self.strip_headers_checkbox.toggled.connect(self.mark_preview_stale)
        checks.addWidget(self.strip_headers_checkbox)
        checks.addWidget(_help_label("Elimina lo que se repite arriba o abajo en cada página, como números o el título."))

        self.kepub_checkbox = QCheckBox("Formato especial para Kobo (guarda tu progreso de lectura)")
        self.kepub_checkbox.setToolTip("Recomendado si vas a leer en un Kobo. Guarda mejor tu avance de lectura.")
        self.kepub_checkbox.toggled.connect(self.mark_preview_stale)
        checks.addWidget(self.kepub_checkbox)
        checks.addWidget(_help_label("Recomendado si vas a leer en un Kobo."))

        self.ocr_checkbox = QCheckBox("Leer PDFs escaneados (páginas que son fotos)")
        self.ocr_checkbox.setToolTip("Úsalo cuando no puedes seleccionar el texto en el PDF. Tarda un poco más.")
        self.ocr_checkbox.toggled.connect(self.mark_preview_stale)
        checks.addWidget(self.ocr_checkbox)
        checks.addWidget(_help_label("Úsalo cuando no puedes seleccionar el texto en el PDF. Tarda un poco más."))
        opts_layout.addLayout(checks)

        # Advanced (collapsible, closed by default)
        self.advanced_toggle = QPushButton("Opciones avanzadas  ▶")
        self.advanced_toggle.setObjectName("ghostButton")
        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.setChecked(False)
        self.advanced_toggle.setToolTip("Mostrar u ocultar opciones para casos especiales.")
        self.advanced_toggle.toggled.connect(self.toggle_advanced)
        opts_layout.addWidget(self.advanced_toggle, 0, Qt.AlignLeft)

        self.advanced_panel = QFrame()
        self.advanced_panel.setObjectName("advancedPanel")
        self.advanced_panel.setVisible(False)
        adv_layout = QVBoxLayout(self.advanced_panel)
        adv_layout.setContentsMargins(0, 6, 0, 0)
        adv_layout.setSpacing(8)

        self.split_by_page_checkbox = QCheckBox("Hacer un capítulo por cada página")
        self.split_by_page_checkbox.setToolTip("Solo para casos especiales. Normalmente no hace falta.")
        self.split_by_page_checkbox.toggled.connect(self.mark_preview_stale)
        adv_layout.addWidget(self.split_by_page_checkbox)
        adv_layout.addWidget(_help_label("Solo para casos especiales. Normalmente no hace falta."))

        self.manual_chapters_checkbox = QCheckBox("Elegir los capítulos a mano")
        self.manual_chapters_checkbox.setToolTip("Para indicar tú mismo dónde empieza cada capítulo.")
        self.manual_chapters_checkbox.toggled.connect(self.toggle_manual_chapters)
        adv_layout.addWidget(self.manual_chapters_checkbox)
        adv_layout.addWidget(_help_label("Para indicar tú mismo dónde empieza cada capítulo."))

        self.manual_chapters_help = QLabel(
            "Escribe una línea por capítulo así:  Título :: primeras palabras del capítulo"
        )
        self.manual_chapters_help.setObjectName("helpText")
        self.manual_chapters_help.setWordWrap(True)
        self.manual_chapters_help.setVisible(False)
        adv_layout.addWidget(self.manual_chapters_help)

        self.manual_chapters_input = QPlainTextEdit()
        self.manual_chapters_input.setPlaceholderText(
            "Noche primera :: Era una noche maravillosa, una de esas noches\n"
            "Noche segunda :: Bueno, ¿y qué? ¿No ha dormido usted?"
        )
        self.manual_chapters_input.setFixedHeight(96)
        self.manual_chapters_input.setVisible(False)
        self.manual_chapters_input.textChanged.connect(self.mark_preview_stale)
        adv_layout.addWidget(self.manual_chapters_input)
        opts_layout.addWidget(self.advanced_panel)
        root.addWidget(opts_card)


        # Paso 4
        chap_card = _card()
        chap_layout = QVBoxLayout(chap_card)
        chap_layout.setContentsMargins(20, 18, 20, 18)
        chap_layout.setSpacing(10)

        chap_header = QHBoxLayout()
        chap_header.setSpacing(10)
        chap_title_box = QVBoxLayout()
        chap_title_box.setSpacing(2)
        chap_title_box.addWidget(_section_title("Paso 4. Capítulos (vista previa)"))
        self.chapters_hint = _help_label("Aquí puedes ver cómo se separará el libro. Si quieres, haz doble clic en un nombre para cambiarlo.")
        chap_title_box.addWidget(self.chapters_hint)
        chap_header.addLayout(chap_title_box, 1)
        self.redetect_button = QPushButton("Volver a detectar")
        self.redetect_button.setObjectName("secondaryButton")
        self.redetect_button.setToolTip("Vuelve a buscar los capítulos con las opciones actuales.")
        self.redetect_button.clicked.connect(self.start_analysis)
        chap_header.addWidget(self.redetect_button, 0, Qt.AlignTop)
        chap_layout.addLayout(chap_header)

        self.preview_list = QListWidget()
        self.preview_list.setObjectName("previewList")
        self.preview_list.setMinimumHeight(140)
        self.preview_list.setMaximumHeight(240)
        self.preview_list.itemChanged.connect(self.on_chapter_renamed)
        self.preview_list.setSpacing(2)
        chap_layout.addWidget(self.preview_list)
        root.addWidget(chap_card)

        root.addStretch(1)

        # Bottom action bar (always visible)
        action_bar = QFrame()
        action_bar.setObjectName("actionBar")
        action_layout = QVBoxLayout(action_bar)
        action_layout.setContentsMargins(24, 14, 24, 16)
        action_layout.setSpacing(10)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self.status_label = QLabel("Elige un PDF para empezar.")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setWordWrap(True)
        btn_row.addWidget(self.status_label, 1)

        self.cancel_button = QPushButton("Cancelar")
        self.cancel_button.setObjectName("ghostButton")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_work)
        btn_row.addWidget(self.cancel_button)

        self.convert_button = QPushButton("Convertir a EPUB")
        self.convert_button.setObjectName("primaryButton")
        self.convert_button.setEnabled(False)
        self.convert_button.setMinimumWidth(170)
        self.convert_button.setMinimumHeight(42)
        self.convert_button.setToolTip("Crear el libro en formato EPUB.")
        self.convert_button.clicked.connect(self.start_conversion)
        btn_row.addWidget(self.convert_button)
        action_layout.addLayout(btn_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        action_layout.addWidget(self.progress_bar)
        outer.addWidget(action_bar)

        self._apply_style()

    def _apply_style(self) -> None:
        self.setStyleSheet("""
            QMainWindow, QWidget#central {
                background-color: #202020;
            }
            QScrollArea#scroll {
                background-color: #202020;
                border: none;
            }
            QFrame#actionBar {
                background-color: #202020;
                border-top: 1px solid #3a3a3a;
            }
            QLabel {
                color: #e6e6e6;
                font-family: 'Segoe UI', 'Noto Sans', 'Helvetica Neue', Arial, sans-serif;
                font-size: 13px;
            }
            QLabel#appTitle {
                font-size: 28px;
                font-weight: 600;
                color: #e6e6e6;
            }
            QLabel#appSubtitle {
                font-size: 13px;
                color: #9a9a9a;
            }
            QLabel#sectionTitle {
                font-size: 15px;
                font-weight: 600;
                color: #e6e6e6;
            }
            QLabel#fieldLabel {
                font-size: 13px;
                color: #e6e6e6;
            }
            QLabel#helpText, QLabel#statusLabel, QLabel#chaptersHint {
                color: #9a9a9a;
                font-size: 12px;
            }
            QLabel#statusLabel { font-size: 13px; }
            QFrame#card {
                background-color: #2b2b2b;
                border: 1px solid #3a3a3a;
                border-radius: 12px;
            }
            QFrame#divider {
                color: #3a3a3a;
                background-color: #3a3a3a;
                border: none;
                max-height: 1px;
                min-height: 1px;
            }
            QFrame#advancedPanel {
                background-color: transparent;
                border: none;
            }
            QFrame#dropZone {
                background-color: #2b2b2b;
                border: 1.5px dashed #4cc2ff;
                border-radius: 12px;
            }
            QFrame#dropZone:hover {
                background-color: #333333;
                border-color: #7dd3ff;
            }
            QFrame#dropZone[drag="true"] {
                background-color: #2f3a42;
                border-color: #7dd3ff;
            }
            QLabel#dropIcon {
                font-size: 13px;
                font-weight: 700;
                color: #4cc2ff;
                letter-spacing: 2px;
                border: none;
            }
            QLabel#dropTitle {
                font-size: 17px;
                font-weight: 600;
                color: #e6e6e6;
                border: none;
            }
            QLabel#dropHint {
                font-size: 13px;
                color: #9a9a9a;
                border: none;
            }
            QLineEdit, QComboBox, QPlainTextEdit, QListWidget {
                background-color: #2b2b2b;
                border: 1px solid #3a3a3a;
                border-radius: 8px;
                padding: 8px 10px;
                color: #e6e6e6;
                selection-background-color: #355a73;
                font-family: 'Segoe UI', 'Noto Sans', 'Helvetica Neue', Arial, sans-serif;
                font-size: 13px;
            }
            QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QListWidget:focus {
                border: 1px solid #4cc2ff;
                background-color: #303030;
            }
            QLineEdit:disabled, QComboBox:disabled, QPlainTextEdit:disabled {
                color: #777777;
                background-color: #252525;
            }
            QComboBox { padding-right: 28px; }
            QComboBox::drop-down { border: none; width: 24px; }
            QComboBox::down-arrow {
                image: none;
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-top: 5px solid #9a9a9a;
                margin-right: 8px;
            }
            QComboBox QAbstractItemView {
                background-color: #2b2b2b;
                color: #e6e6e6;
                border: 1px solid #3a3a3a;
                selection-background-color: #355a73;
            }
            QPlainTextEdit { padding: 10px; }
            QListWidget#fileList, QListWidget#previewList {
                padding: 6px;
                background-color: #262626;
            }
            QListWidget::item {
                padding: 6px 8px;
                border-radius: 6px;
                color: #e6e6e6;
            }
            QListWidget::item:selected { background-color: #355a73; color: #e6e6e6; }
            QListWidget::item:hover { background-color: #333333; }
            QCheckBox { spacing: 10px; color: #e6e6e6; font-size: 13px; }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border-radius: 4px;
                border: 1px solid #5a5a5a;
                background-color: #2b2b2b;
            }
            QCheckBox::indicator:hover { border-color: #4cc2ff; }
            QCheckBox::indicator:checked {
                background-color: #4cc2ff;
                border-color: #4cc2ff;
            }
            QCheckBox::indicator:disabled {
                background-color: #252525;
                border-color: #3a3a3a;
            }
            QPushButton {
                font-family: 'Segoe UI', 'Noto Sans', 'Helvetica Neue', Arial, sans-serif;
                font-size: 13px;
                padding: 8px 16px;
                border-radius: 8px;
            }
            QPushButton#primaryButton {
                background-color: #4cc2ff;
                color: #1a1a1a;
                border: none;
                padding: 10px 22px;
                font-size: 14px;
                font-weight: 600;
            }
            QPushButton#primaryButton:hover { background-color: #7dd3ff; }
            QPushButton#primaryButton:pressed { background-color: #3aaee0; }
            QPushButton#primaryButton:disabled { background-color: #3a3a3a; color: #7a7a7a; }
            QPushButton#secondaryButton {
                background-color: #333333;
                color: #e6e6e6;
                border: 1px solid #4a4a4a;
            }
            QPushButton#secondaryButton:hover { background-color: #3a3a3a; border-color: #5a5a5a; }
            QPushButton#secondaryButton:pressed { background-color: #2f2f2f; }
            QPushButton#secondaryButton:disabled { color: #7a7a7a; background-color: #2a2a2a; border-color: #3a3a3a; }
            QPushButton#ghostButton {
                background-color: transparent;
                color: #4cc2ff;
                border: none;
                padding: 8px 10px;
            }
            QPushButton#ghostButton:hover { background-color: #2f3a42; border-radius: 8px; }
            QPushButton#ghostButton:disabled { color: #7a7a7a; background-color: transparent; }
            QProgressBar {
                background-color: #3a3a3a;
                border: none;
                border-radius: 3px;
            }
            QProgressBar::chunk { background-color: #4cc2ff; border-radius: 3px; }
            QScrollBar:vertical {
                background: transparent;
                width: 10px;
                margin: 4px 2px 4px 2px;
            }
            QScrollBar::handle:vertical {
                background: #5a5a5a;
                border-radius: 3px;
                min-height: 30px;
            }
            QScrollBar::handle:vertical:hover { background: #7a7a7a; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
            QToolTip {
                color: #e6e6e6;
                background-color: #2b2b2b;
                border: 1px solid #3a3a3a;
                padding: 4px 6px;
            }
            QMessageBox {
                background-color: #202020;
            }
            QMessageBox QLabel {
                color: #e6e6e6;
            }
        """)


    # ---- Logic (unchanged behavior) ----

    def current_language(self) -> str:
        return self.language_combo.currentData() or "es"

    def set_language(self, code: str) -> None:
        code = (code or "es").split("-")[0].lower()
        for i in range(self.language_combo.count()):
            if self.language_combo.itemData(i) == code:
                self.language_combo.setCurrentIndex(i)
                return

    def handle_files(self, paths: list[Path]) -> None:
        self.pdfs = paths
        self.analysis = None
        self.preview_list.clear()
        self.file_list.clear()
        for path in paths:
            self.file_list.addItem(path.name)
        self.file_list.setVisible(bool(paths))
        self.convert_button.setEnabled(True)
        self.status_label.setText("")
        self.progress_bar.setValue(0)

        if len(paths) == 1:
            meta = read_pdf_metadata(paths[0])
            self.title_input.setText(meta.title or paths[0].stem)
            if meta.author:
                self.author_input.setText(meta.author)
            else:
                self.author_input.setText("")
            if meta.language:
                self.set_language(meta.language)
            self.start_analysis()
        else:
            self.title_input.setText("")
            self.title_input.setPlaceholderText("Se usará el nombre de cada PDF")
            self.status_label.setText(f"{len(paths)} PDFs listos para convertir.")

    def toggle_advanced(self, checked: bool) -> None:
        self.advanced_panel.setVisible(checked)
        self.advanced_toggle.setText("Opciones avanzadas  ▼" if checked else "Opciones avanzadas  ▶")

    def toggle_manual_chapters(self, checked: bool) -> None:
        self.manual_chapters_help.setVisible(checked)
        self.manual_chapters_input.setVisible(checked)
        self.split_by_page_checkbox.setEnabled(not checked)
        self.mark_preview_stale()

    def mark_preview_stale(self, *_args) -> None:
        self.analysis = None
        if self.pdfs:
            self.status_label.setText("Cambiaste una opción. Vuelve a detectar los capítulos o convierte de nuevo.")

    def on_chapter_renamed(self, item: QListWidgetItem) -> None:
        if not self.analysis:
            return
        row = self.preview_list.row(item)
        chapters = list(self.analysis.chapters)
        if 0 <= row < len(chapters):
            _, html = chapters[row]
            chapters[row] = (item.text().strip() or f"Capítulo {row + 1}", html)
            self.analysis.chapters = chapters

    def choose_cover_image(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Selecciona una imagen de portada", "", "Imágenes (*.jpg *.jpeg *.png)"
        )
        if path:
            self.cover_image_path = Path(path)
            self.cover_label.setText(f"Imagen elegida: {self.cover_image_path.name}")
            self.clear_cover_button.setEnabled(True)

    def clear_cover_image(self) -> None:
        self.cover_image_path = None
        self.cover_label.setText("Si no eliges una, se usará la primera página del PDF.")
        self.clear_cover_button.setEnabled(False)

    def build_options(self, *, include_preview_chapters: bool) -> ConversionOptions | None:
        manual_chapters = None
        if self.manual_chapters_checkbox.isChecked():
            try:
                manual_chapters = parse_manual_chapter_markers(
                    self.manual_chapters_input.toPlainText()
                )
            except ValueError as exc:
                QMessageBox.warning(self, "No se pudo leer la lista de capítulos", str(exc))
                return None

        chapters = None
        method = ""
        if include_preview_chapters and self.analysis and len(self.pdfs) == 1:
            chapters = list(self.analysis.chapters)
            method = self.analysis.detection_method

        return ConversionOptions(
            title=self.title_input.text().strip(),
            author=self.author_input.text().strip() or "Desconocido",
            language=self.current_language(),
            split_by_page=self.split_by_page_checkbox.isChecked(),
            manual_chapters=manual_chapters,
            cover_image_path=self.cover_image_path,
            extract_cover_from_pdf=self.extract_cover_checkbox.isChecked(),
            use_ocr=self.ocr_checkbox.isChecked(),
            strip_headers_footers=self.strip_headers_checkbox.isChecked(),
            kepub=self.kepub_checkbox.isChecked(),
            chapters=chapters,
            detection_method=method,
        )

    def set_busy(self, busy: bool) -> None:
        self.convert_button.setEnabled(not busy and bool(self.pdfs))
        self.redetect_button.setEnabled(not busy and len(self.pdfs) == 1)
        self.cancel_button.setEnabled(busy)
        self.drop_zone.setEnabled(not busy)

    def start_analysis(self) -> None:
        if len(self.pdfs) != 1:
            return
        options = self.build_options(include_preview_chapters=False)
        if options is None:
            return
        self.set_busy(True)
        self.status_label.setText("Revisando el documento...")
        self.worker.configure_analysis(self.pdfs[0], options)
        self.worker.start()

    def start_conversion(self) -> None:
        if not self.pdfs:
            return
        options = self.build_options(include_preview_chapters=True)
        if options is None:
            return

        kepub = options.kepub
        if len(self.pdfs) == 1:
            default_name = default_output_path(
                self.pdfs[0], None, kepub=kepub
            ).name
            if options.title:
                default_name = options.title + (".kepub.epub" if kepub else ".epub")
            output_path, _ = QFileDialog.getSaveFileName(
                self,
                "Guardar libro como",
                default_name,
                "KEPUB (*.kepub.epub);;EPUB (*.epub)" if kepub else "EPUB (*.epub)",
            )
            if not output_path:
                return
            dest_dir = None
            out = Path(output_path)
        else:
            dest = QFileDialog.getExistingDirectory(self, "Elige una carpeta para guardar los libros")
            if not dest:
                return
            dest_dir = Path(dest)
            out = None

        self.set_busy(True)
        self.status_label.setText("Convirtiendo tu libro...")
        self.progress_bar.setValue(0)
        self.worker.configure_convert(self.pdfs, options, output_path=out, dest_dir=dest_dir)
        self.worker.start()

    def cancel_work(self) -> None:
        self.worker.request_cancel()
        self.status_label.setText("Cancelando...")

    def on_progress(self, msg: str, percent: int) -> None:
        self.status_label.setText(msg)
        self.progress_bar.setValue(percent)

    def on_analysis(self, result: AnalysisResult) -> None:
        self.set_busy(False)
        self.analysis = result
        self.preview_list.blockSignals(True)
        self.preview_list.clear()
        for title, _html in result.chapters:
            item = QListWidgetItem(title)
            item.setFlags(item.flags() | Qt.ItemIsEditable)
            self.preview_list.addItem(item)
        self.preview_list.blockSignals(False)

        if not self.title_input.text().strip() and result.metadata.title:
            self.title_input.setText(result.metadata.title)
        if (not self.author_input.text().strip() or self.author_input.text() == "Desconocido") and result.metadata.author:
            self.author_input.setText(result.metadata.author)

        msg = f"Se encontraron {len(result.chapters)} capítulo(s)."
        if result.warnings:
            msg += "  " + " ".join(result.warnings)
        self.status_label.setText(msg)
        self.progress_bar.setValue(100)

    def on_convert_done(self, results: list[ConversionResult]) -> None:
        self.set_busy(False)
        self.progress_bar.setValue(100)
        if len(results) == 1:
            result = results[0]
            self._last_output_dir = result.output_path.parent
            msg = f"¡Listo! Tu libro está en:\n{result.output_path}"
            self.status_label.setText(f"¡Listo! Tu libro está en: {result.output_path}")
            extra = "\n\nCópialo a tu Kobo con el cable USB."
            if result.warnings:
                extra = "\n\nAvisos:\n- " + "\n- ".join(result.warnings) + extra
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Information)
            box.setWindowTitle("Conversión completada")
            box.setText(msg + extra)
            open_btn = box.addButton("Abrir carpeta", QMessageBox.ActionRole)
            box.addButton("Cerrar", QMessageBox.AcceptRole)
            box.exec()
            if box.clickedButton() == open_btn:
                self._open_folder(result.output_path.parent)
        else:
            lines = [f"{r.output_path.name} ({r.chapter_count} capítulo(s))" for r in results]
            self._last_output_dir = results[0].output_path.parent
            msg = f"¡Listo! Se convirtieron {len(results)} libros:\n" + "\n".join(lines)
            self.status_label.setText(f"¡Listo! Se convirtieron {len(results)} libros.")
            extra = "\n\nCópialo a tu Kobo con el cable USB."
            warnings = [w for r in results for w in r.warnings]
            if warnings:
                msg += "\n\nAvisos:\n- " + "\n- ".join(warnings)
            msg += extra
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Information)
            box.setWindowTitle("Conversión completada")
            box.setText(msg)
            open_btn = box.addButton("Abrir carpeta", QMessageBox.ActionRole)
            box.addButton("Cerrar", QMessageBox.AcceptRole)
            box.exec()
            if box.clickedButton() == open_btn:
                self._open_folder(self._last_output_dir)

    def _open_folder(self, path: Path) -> None:
        import os
        import subprocess
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(path))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception:
            pass

    def on_cancelled(self) -> None:
        self.set_busy(False)
        self.status_label.setText("Conversión cancelada.")
        self.progress_bar.setValue(0)

    def on_failure(self, error_msg: str) -> None:
        self.set_busy(False)
        self.status_label.setText("No se pudo completar la conversión.")
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle("Ocurrió un problema")
        box.setText("No se pudo convertir el archivo.")
        box.setInformativeText("Revisa que el PDF no esté dañado y vuelve a intentarlo.")
        box.setDetailedText(error_msg)
        box.exec()


def main() -> None:
    _set_windows_app_id()
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    icon = _build_app_icon()
    app.setWindowIcon(icon)
    window = MainWindow()
    window.setWindowIcon(icon)
    window.resize(760, 860)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
