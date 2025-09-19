# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['app_gradio_serial.py'],
    pathex=[],
    binaries=[],
    datas=[
        # 你的日志目录
        ('serial_logs/*', 'serial_logs'),

        # Gradio 依赖
        ('D:/miniconda3/envs/torch/Lib/site-packages/gradio_client/types.json', 'gradio_client'),
        
        # safehttpx 依赖
        ('D:/miniconda3/envs/torch/Lib/site-packages/safehttpx/version.txt', 'safehttpx'),

        ('D:/miniconda3/envs/torch/Lib/site-packages/groovy/version.txt', 'groovy'),

        # 如果以后还缺别的 .json/.txt，就继续加
        # 示例：
        # ('D:/miniconda3/envs/torch/Lib/site-packages/somepackage/config.json', 'somepackage'),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='app_gradio_serial',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
