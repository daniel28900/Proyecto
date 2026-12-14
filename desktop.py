import webview
from app import app

if __name__ == '__main__':
    webview.create_window('Deportivo Tepalcates', app, width=1200, height=800)
    webview.start()
