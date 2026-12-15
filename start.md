# How to Start GT Question Generator 2.0

## Prerequisites
- **Python 3.13+**
- **.NET 6/7/8** (if running the .NET backend service locally)
- **Graphviz** system binary (`dot`) on your `PATH` (for Graphviz diagram generation)
- Valid **OpenAI API key**

---

## 1. First-Time Setup (Virtual Environment & Dependencies)

From the project root (`GT_Question_Gen_2.0`), run in PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Alternatively, you can run the automated Windows setup script:

```powershell
.\setup_windows.bat
```

This creates the virtual environment, installs dependencies, creates `logs` and `app\static\images`, and runs network setup.

---

## 2. Verify Configuration

- **`.env`**: Ensure `.env` exists in the project root (copy from `env.template` or run `python setup_env.py` if missing) and verify:
  - `OPENAI_API_KEY` — your OpenAI API key
  - `NET_BACKEND_URL` — your .NET backend URL (default port `5125`)
  - `FLASK_HOST` (default `0.0.0.0`) and `FLASK_PORT` (default `5000`)
- **`config.js`**: Ensure the frontend endpoints match your machine/network IP (ports `5000` for Python Flask and `5125` for the .NET backend). You can auto-update `config.js` with your local IP by running:
  ```powershell
  python setup_network.py
  ```

---

## 3. Start the Backend Services

This project uses a **hybrid architecture** (Python Flask + .NET Backend):

1. **.NET Backend (port `5125`)** — Start the .NET backend service for database storage and retrieval (courses, streams, subjects, topics, and saved questions).
2. **Python Flask App (port `5000`)** — From the project root with the virtual environment activated:

   **Standard run:**
   ```powershell
   .\venv\Scripts\Activate.ps1
   python app\main.py
   ```

   **Debug mode (PowerShell):**
   ```powershell
   $env:FLASK_DEBUG="1"
   python app\main.py
   ```

   **Production-style serving (Waitress):**
   ```powershell
   cd app
   waitress-serve --host=0.0.0.0 --port=5000 main:app
   ```

---

## 4. Open the Application

Once the server is running, open your browser to:

- **Main App (`index.html`)**: `http://localhost:5000`
- **Admin UI**: `http://localhost:5000/admin.html`
- **Review UI**: `http://localhost:5000/review.html`
- **Swagger API Docs**: `http://localhost:5000/api-docs`
- **Health Check**: `http://localhost:5000/api/health`

*(From another device on the same network, replace `localhost` with your computer's local IP address and make sure ports `5000` and `5125` are allowed through the firewall.)*

---

## Optional: Start with Docker

To run the containerized stack (SQL Server + Flask app + Nginx):

```powershell
docker-compose up --build
```
