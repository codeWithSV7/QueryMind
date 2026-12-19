import os, threading, webbrowser, sys
import uvicorn

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    if "--no-browser" not in sys.argv:
        threading.Timer(2.4, webbrowser.open, args=(f"http://127.0.0.1:{port}",)).start()
    uvicorn.run("app.main:app", host="127.0.0.1", port=port)
