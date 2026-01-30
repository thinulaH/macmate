from setuptools import setup

APP = ['mac_screenshot.py']
DATA_FILES = []
OPTIONS = {
    'argv_emulation': True,
    'plist': {
        'LSUIElement': True, # This hides the app from the Dock, keeping it in Menu Bar only
        'CFBundleName': 'MacMate',
        'CFBundleDisplayName': 'MacMate',
        'CFBundleIdentifier': 'com.yourname.macmate',
        'CFBundleVersion': '0.1.0',
        'CFBundleShortVersionString': '0.1.0',
    },
    'packages': ['rumps', 'PIL', 'ollama'],
}

setup(
    name="MacMate",
    app=APP,
    data_files=DATA_FILES,
    options={'py2app': OPTIONS},
    setup_requires=['py2app'],
)