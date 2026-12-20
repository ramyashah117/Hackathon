# VeriGuard AI — Team Git & GitHub Guide (Beginner Friendly!)

Welcome to the **VeriGuard AI** hackathon repo!  
You do **not** need to be a Git expert to contribute. Just follow this short guide (and if you use an AI coding assistant like Antigravity, Cursor, or Copilot, it will also read `AGENTS.md` and follow these rules automatically).

---

## 1. Quick Concepts (Plain English)

- **`main` branch:** The official, working version of our project. **Nobody edits `main` directly**—only the Integration Lead merges tested code into `main`.
- **Your Branch (e.g. `rahul/ocr-fix`):** Your own safe workspace copy of the code. You can edit, test, and break things here without affecting anyone else!
- **Commit:** Saving a snapshot of your changes with a short message (like clicking Save with a label).
- **Push:** Uploading your saved branch from your laptop to GitHub.
- **Pull (`git pull`):** Downloading the latest updates from GitHub to your laptop.
- **Pull Request (PR):** Asking the Integration Lead to review your branch and merge it into `main`.

---

## 2. First-Time Setup on Your Laptop

Run these commands once in your terminal:

```bash
# 1. Download the project from GitHub
git clone https://github.com/ramyashah117/AI-Identity-Document-Screening.git
cd AI-Identity-Document-Screening

# 2. Create a virtual environment and install Python packages
python3 -m venv .venv
source .venv/bin/activate        # On Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 3. (Linux/Ubuntu) Install Tesseract OCR for Module 1
sudo apt update && sudo apt install -y tesseract-ocr
```

To run the app locally:
```bash
streamlit run app.py
```

---

## 3. Every Time You Start Working (3 Commands)

Before writing any code, **always** get the latest `main` and create a new branch for your task:

```bash
git checkout main
git pull origin main
git checkout -b yourname/what-you-are-building
```

*Example:* `git checkout -b priya/improve-stamp-check`

---

## 4. Saving & Sending Your Work (4 Commands)

When your code works and you're ready to share it:

```bash
# 1. Run quick checks
python3 test_validation.py

# 2. Stage and commit your changes
git add .
git commit -m "Describe what you changed"

# 3. Upload your branch to GitHub
git push -u origin yourname/what-you-are-building
```

4. **Open a Pull Request:**  
   Go to the repository on GitHub in your browser. You will see a green **"Compare & pull request"** button at the top—click it, write a 1-line summary, and click **"Create pull request"**.  
   **Stop there!** Let the Integration Lead review and merge it into `main`.

---

## 5. If You Use an AI Coding Assistant

Because `AGENTS.md` is in this folder, your AI assistant already knows our rules. Just tell it:
> *"Read `AGENTS.md` first, create a new branch for my task, make the changes, test them, and push a Pull Request."*

---

## 6. Stuck or Seeing a "Merge Conflict"?

Don't panic and **don't force-push**! Just message the Integration Lead with your branch name and they will help merge it cleanly.
