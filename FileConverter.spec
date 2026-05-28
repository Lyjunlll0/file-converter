# -*- mode: python ; coding: utf-8 -*-
"""
FileConverter PyInstaller spec -- onedir mode.

修复记录：
- magika 模型数据文件收集
- onnxruntime 数据文件收集
- 项目自身模块 hiddenimports
- tkinter runtime hook 移除
- docling lazy runtime hook
- 增大线程栈（修复 torch 推理时 C 栈溢出）
"""

import sys
import threading
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

block_cipher = None

hidden_imports = [
    # === 项目自身模块（动态 import，PyInstaller 无法静态检测） ===
    'converter', 'converter.__init__',
    'converter.docling_processor',
    'converter.marker_processor',
    'converter.markitdown_processor',
    'converter.processor_factory',
    'converter.dispatcher',
    'config', 'archiver', 'watcher',
    'web_server', 'web_gui', 'logger_setup',
    # === 第三方依赖 ===
    'watchdog', 'watchdog.observers', 'watchdog.observers.read_directory_changes',
    'watchdog.events', 'watchdog.utils',
    'yaml', 'flask', 'flask.json', 'flask.logging',
    'jinja2', 'werkzeug', 'werkzeug.serving',
    'webview', 'webview.platforms', 'webview.platforms.winforms',
    'markitdown',
    'docling', 'docling.document_converter',
    'docling.models', 'docling.models.plugins', 'docling.models.plugins.defaults',
    'docling.models.factories', 'docling.models.factories.base_factory',
    'docling.pipeline', 'docling.pipeline.standard_pdf_pipeline',
    'docling.backend', 'docling.backend.docling_parse_backend',
    'docling_parse', 'pluggy',
    'marker', 'marker.converters', 'marker.converters.pdf',
    'marker.models', 'marker.renderers', 'marker.renderers.markdown',
    'PIL', 'PIL.Image',
    'surya', 'surya.models', 'surya.recognition', 'surya.recognition.languages',
    'transformers', 'tokenizers',
    'magika', 'magika.magika',
    'charset_normalizer', 'html.parser', 'xml.etree.ElementTree',
    'multiprocessing', 'concurrent.futures', 'logging.handlers',
    'json', 'csv', 'tempfile', 'fileinput',
    'pkg_resources',
    'jaraco', 'jaraco.classes', 'jaraco.context', 'jaraco.functools',
    'more_itertools',
    'packaging', 'packaging.specifiers', 'packaging.requirements',
    'importlib_metadata', 'importlib_resources',
]

# 自动收集子模块
for pkg in ['docling', 'docling.models', 'docling.pipeline', 'docling.backend',
            'marker', 'marker.converters', 'marker.models',
            'surya', 'surya.models', 'webview', 'webview.platforms',
            'jaraco', 'more_itertools', 'magika']:
    try:
        hidden_imports.extend(collect_submodules(pkg))
    except Exception:
        pass

# 收集数据文件（模型配置、ONNX 模型等）
datas = [
    ('templates', 'templates'),
    ('config.yaml', '.'),
]

# 关键：magika 的 model.onnx 和 onnxruntime 的 DLL 必须收集
for pkg in ['docling', 'docling_parse', 'surya', 'marker', 'magika', 'markitdown',
            'onnxruntime', 'tokenizers']:
    try:
        datas.extend(collect_data_files(pkg, include_py_files=False))
    except Exception:
        pass

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=['hooks'],
    hooksconfig={},
    runtime_hooks=['hooks/rthook_docling.py'],
    excludes=[
        'tkinter', '_tkinter', 'Tkinter',
        '_tkinter.tcl86t', '_tkinter.tk86t',
        'tkinter._fix', 'tkinter.constants',
        'unittest', 'test', 'tests',
        'pip', 'wheel',
        'IPython', 'notebook', 'jupyterlab',
        'matplotlib', 'numpy.f2py',
        'torch.backends.cudnn', 'torch.backends.cuda',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# Remove tkinter runtime hook from scripts to prevent crash
a.scripts = [s for s in a.scripts if '_tkinter' not in str(s)]

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name='FileConverter',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    strip=False, upx=False, upx_exclude=[],
    name='FileConverter',
)
