import threading
import time
import requests
import re
import sys
import json
from pathlib import Path
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from PyQt6 import QtWidgets, QtCore

# -----------------------
# ПУТИ ДЛЯ STATIC / TEMPLATES (РАБОТАЮТ И В EXE)
# -----------------------

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))

STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

# -----------------------
# FASTAPI BACKEND
# -----------------------

app = FastAPI()

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_KEY = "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"
MODEL_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL_NAME = "llama-3.1-8b-instant"

# -----------------------
# ПАМЯТЬ (фиксированная папка в AppData)
# -----------------------

APPDATA_DIR = os.path.join(os.getenv("APPDATA"), "SmartAssistant")
os.makedirs(APPDATA_DIR, exist_ok=True)

MEMORY_FILE = os.path.join(APPDATA_DIR, "memory.json")
MAX_SHORT_MEMORY = 10  # краткосрочная память для модели

dialog_history = [
    {
        "role": "system",
        "content": (
            "You are a smart, friendly assistant. "
            "Always respond in the same language the user writes in. "
            "Be clear, helpful, and concise."
        ),
    }
]

def load_memory():
    global dialog_history
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f)
            dialog_history.extend(saved)
    except:
        pass

def save_memory():
    try:
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(dialog_history[1:], f, ensure_ascii=False, indent=2)
    except:
        pass

# -----------------------
# БАЗА ЗНАНИЙ
# -----------------------

knowledge_base = [
    {
        "title": "Smart Assistant",
        "content": "Smart Assistant — локальный ассистент на FastAPI."
    },
    {
        "title": "FastAPI",
        "content": "FastAPI — быстрый Python-фреймворк для API."
    },
    {
        "title": "RAG",
        "content": "RAG — поиск + генерация ответа."
    }
]


def retrieve_relevant_chunks(query: str, top_k: int = 3):
    query_words = set(query.lower().split())
    scored = []

    for doc in knowledge_base:
        text = (doc["title"] + " " + doc["content"]).lower()
        score = sum(1 for w in query_words if w in text)
        if score > 0:
            scored.append((score, doc))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [doc for _, doc in scored[:top_k]]


def web_search_snippet(query: str) -> str:
    try:
        resp = requests.get(
            "https://duckduckgo.com/html/",
            params={"q": query},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=5,
        )
        text = resp.text
        text = re.sub(r"<.*?>", " ", text)
        text = re.sub(r"\s+", " ", text)
        return text[:800]
    except Exception:
        return ""


def build_context(query: str) -> str:
    parts = []

    docs = retrieve_relevant_chunks(query)
    if docs:
        kb_text = "\n".join(f"- {d['title']}: {d['content']}" for d in docs)
        parts.append("Факты из базы знаний:\n" + kb_text)

    web_text = web_search_snippet(query)
    if web_text:
        parts.append("Интернет-поиск:\n" + web_text)

    return "\n\n".join(parts)


def ask_ai(prompt: str):
    context = build_context(prompt)

    dialog_history.append({"role": "user", "content": prompt})

    # ограничиваем краткосрочную память
    if len(dialog_history) > MAX_SHORT_MEMORY:
        dialog_history.pop(1)

    system_prompt = (
        "You are a helpful AI assistant. "
        "Always respond in the same language the user writes in. "
        "Use the context below only if it is helpful.\n\n"
    )
    if context:
        system_prompt += "CONTEXT:\n" + context

    messages = [{"role": "system", "content": system_prompt}] + dialog_history[1:]

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }

    data = {"model": MODEL_NAME, "messages": messages}

    response = requests.post(MODEL_URL, json=data, headers=headers)
    result = response.json()

    if "error" in result:
        return f"Ошибка API: {result['error']['message']}"

    answer = result["choices"][0]["message"]["content"]
    dialog_history.append({"role": "assistant", "content": answer})

    # ограничиваем краткосрочную память
    if len(dialog_history) > MAX_SHORT_MEMORY:
        dialog_history.pop(1)

    # сохраняем долгосрочную память
    save_memory()

    return answer


@app.post("/ask")
def ask(request: dict):
    user_message = request.get("message", "")
    if not user_message:
        return {"answer": "Пустой запрос."}

    answer = ask_ai(user_message)
    return {"answer": answer}


# -----------------------
# PYQT6 GUI — TELEGRAM STYLE
# -----------------------

class Bubble(QtWidgets.QFrame):
    def __init__(self, text, is_user):
        super().__init__()

        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)

        label = QtWidgets.QLabel(text)
        label.setWordWrap(True)
        label.setStyleSheet("font-size: 15px;")

        layout.addWidget(label)

        if is_user:
            self.setStyleSheet("""
                background-color: #DCF8C6;
                border-radius: 12px;
            """)
        else:
            self.setStyleSheet("""
                background-color: #FFFFFF;
                border-radius: 12px;
            """)


class ChatWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Smart Assistant — Telegram Style")
        self.resize(600, 700)

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)

        main_layout = QtWidgets.QVBoxLayout(central)
        main_layout.setContentsMargins(10, 10, 10, 10)

        self.scroll = QtWidgets.QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("background-color: #E5DDD5;")

        self.chat_container = QtWidgets.QWidget()
        self.chat_layout = QtWidgets.QVBoxLayout(self.chat_container)
        self.chat_layout.addStretch()

        self.scroll.setWidget(self.chat_container)
        main_layout.addWidget(self.scroll)

        bottom = QtWidgets.QHBoxLayout()
        self.input = QtWidgets.QLineEdit()
        self.input.setPlaceholderText("Напишите сообщение…")
        self.input.returnPressed.connect(self.send_message)
        bottom.addWidget(self.input)

        send_btn = QtWidgets.QPushButton("Отправить")
        send_btn.clicked.connect(self.send_message)
        bottom.addWidget(send_btn)

        main_layout.addLayout(bottom)

    def add_message(self, text, is_user):
        bubble = Bubble(text, is_user)

        wrapper = QtWidgets.QHBoxLayout()
        if is_user:
            wrapper.addStretch()
            wrapper.addWidget(bubble)
        else:
            wrapper.addWidget(bubble)
            wrapper.addStretch()

        self.chat_layout.insertLayout(self.chat_layout.count() - 1, wrapper)

        QtCore.QTimer.singleShot(
            50,
            lambda: self.scroll.verticalScrollBar().setValue(
                self.scroll.verticalScrollBar().maximum()
            )
        )

    def send_message(self):
        text = self.input.text().strip()
        if not text:
            return

        self.add_message(text, True)
        self.input.clear()

        try:
            resp = requests.post(
                "http://127.0.0.1:8080/ask",
                json={"message": text},
                timeout=30,
            )
            answer = resp.json().get("answer", "(нет ответа)")
        except Exception as e:
            answer = f"Ошибка подключения: {e}"

        self.add_message(answer, False)


# -----------------------
# ЗАПУСК СЕРВЕРА + GUI
# -----------------------

def run_api():
    print(">>> Запуск сервера...")
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8080, log_level="info")


if __name__ == "__main__":
    print(">>> Стартуем поток сервера...")

    load_memory()  # ← загружаем память при запуске

    api_thread = threading.Thread(target=run_api, daemon=True)
    api_thread.start()

    time.sleep(1)

    app_qt = QtWidgets.QApplication([])
    window = ChatWindow()
    window.show()
    app_qt.exec()
