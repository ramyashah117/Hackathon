# VeriGuard AI — Team Git & GitHub Guide (Windows & Beginner Friendly!)

Welcome to the **VeriGuard AI** hackathon repo!  
You do **not** need to be a Git expert to contribute. Just follow this short guide in **Windows PowerShell** (or **Command Prompt / VS Code Terminal**). If you use an AI coding assistant (Antigravity, Cursor, Copilot, etc.), it will also read `AGENTS.md` and follow these rules automatically.

---

## 1. Quick Concepts (Plain English)

- **`main` branch:** The official, working version of our project. **Nobody edits `main` directly**—only the Integration Lead merges tested code into `main`.
- **Your Branch (e.g. `rahul/ocr-fix`):** Your own safe workspace copy of the code. You can edit, test, and break things here without affecting anyone else!
- **Commit:** Saving a snapshot of your changes with a short message (like clicking Save with a label).
- **Push:** Uploading your saved branch from your laptop to GitHub.
- **Pull (`git pull`):** Downloading the latest updates from GitHub to your laptop.
- **Pull Request (PR):** Asking the Integration Lead to review your branch and merge it into `main`.

---

## 2. First-Time Setup on Windows

### Option A: Let Your AI Assistant Do the Setup for You (Easiest!)
If you haven't cloned the repo yet, open an empty folder (like your Desktop) in your AI coding assistant and paste this prompt:

> *"Clone `https://github.com/ramyashah117/Hackathon.git`, open the `Hackathon` folder, create a Python `.venv`, install `requirements.txt`, and read `AGENTS.md` before doing anything else."*

### Option B: Manual Setup in PowerShell
Make sure you have **Git for Windows** (`git-scm.com`) and **Python** (`python.org`) installed.  
Then open **PowerShell** (or VS Code Terminal) and run these commands once:

```powershell
# 1. Download the project from GitHub
git clone https://github.com/ramyashah117/Hackathon.git
cd Hackathon

# 2. Create a virtual environment and install Python packages
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> **If PowerShell says "running scripts is disabled":** run this once and then re-run `.\.venv\Scripts\Activate.ps1`:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
> ```
> *(Or use Command Prompt `cmd` and run `.venv\Scripts\activate.bat` instead.)*

### Installing Tesseract OCR (for Module 1 Auto-OCR on Windows)
1. Install Tesseract using winget in PowerShell:
   ```powershell
   winget install UB-Mannheim.TesseractOCR
   ```
   *(Or download the installer from `github.com/UB-Mannheim/tesseract/wiki` and install it to the default path `C:\Program Files\Tesseract-OCR\tesseract.exe` — our code already checks that exact path on Windows!)*

### Running the App Locally on Windows
```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app.py
```

---

## 3. Every Time You Start Working (3 Commands)

Before writing any code, **always** get the latest `main` and create a new branch for your task:

```powershell
git checkout main
git pull origin main
git checkout -b yourname/what-you-are-building
```

*Example:*
```powershell
git checkout -b priya/improve-stamp-check
```

---

## 4. Saving & Sending Your Work (4 Steps)

When your code works and you're ready to share it:

```powershell
# 1. Run quick checks
python test_validation.py

# 2. Stage and commit your changes
git add .
git commit -m "Describe what you changed"

# 3. Upload your branch to GitHub
git push -u origin yourname/what-you-are-building
```

4. **Open a Pull Request:**  
   Go to https://github.com/ramyashah117/Hackathon in your browser. You will see a green **"Compare & pull request"** button at the top—click it, write a 1-line summary, and click **"Create pull request"**.  
   **Stop there!** Let the Integration Lead review and merge it into `main`.

---

## 5. If You Use an AI Coding Assistant

Because `AGENTS.md` is in this folder, your AI assistant already knows our rules. Just tell it:
> *"Read `AGENTS.md` first, create a new branch for my task, make the changes, test them, and push a Pull Request."*

---

## 6. Stuck or Seeing a "Merge Conflict"?

Don't panic and **don't force-push**! Just message the Integration Lead with your branch name and they will help merge it cleanly.
