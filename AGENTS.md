# AGENTS.md — AI Coding Rules for VeriGuard AI

Read this entire file before making ANY edits, running git commands, or creating files.

This repository is a hackathon team project (**VeriGuard AI**). Most contributors are on **Windows** and are new to Git and GitHub, and **one Integration Lead (`ramyashah117`) maintains `main`**. Your job as an AI coding assistant is to keep `main` 100% safe and make collaboration effortless.

---

## 1. Golden Git Rules (Mandatory)

1. **NEVER commit or push directly to `main`.**
   - Always check the current branch first: `git branch --show-current`.
   - If you are on `main`, **immediately** create and switch to a feature branch before editing any code.
2. **Always sync from `main` before starting new work:**
   ```powershell
   git fetch origin
   git checkout main
   git pull origin main
   git checkout -b <teammate-name>/<short-task-name>
   ```
   Example branch names:
   - `rahul/improve-visa-ocr`
   - `priya/stamp-detection`
   - `ananya/ui-polish`
3. **Never force-push (`git push --force`)** and never rewrite history on shared branches.
4. **Never merge your own Pull Request into `main`.**
   - Push your branch and open a Pull Request (PR) targeting `main`.
   - The Integration Lead reviews and merges all PRs.

---

## 2. Project Structure & Ownership

Keep edits scoped to the module you were asked to work on:

- `app.py` — Streamlit frontend, SQLite history/watchlist, unified risk scoring (**Integration Lead owns this**; avoid editing unless specifically asked).
- `modules/ocr_extraction.py` — Module 1: OCR & MRZ extraction (already configured for `C:\Program Files\Tesseract-OCR\tesseract.exe` on Windows).
- `modules/validation.py` — Module 2: Field, date, format, and blacklist validation.
- `modules/tampering.py` — Module 3: ELA, photo noise, metadata, stamp, and text consistency checks.
- `modules/face_verification.py` & `person3/` — Module 4: YuNet face detection & SFace verification.
- `test_validation.py` — Validation unit tests.
- `samples/` — Test document images.

**Interface Rule:** Do not rename or break the return dictionary keys of `extract_document()`, `validate_document()`, `analyze_tampering()`, or `verify_face()`, because `app.py` depends on them.

---

## 3. Pre-Commit Verification Checklist

Before committing and pushing your branch, ALWAYS run (use `python` on Windows, `python3` on Linux/macOS):

```powershell
python test_validation.py
python -m py_compile app.py modules/ocr_extraction.py modules/validation.py modules/tampering.py modules/face_verification.py
```

If you add a new Python package, add it to `requirements.txt`.
Never commit `.venv/`, `__pycache__/`, or `veriguard_history.db` (already in `.gitignore`).

---

## 4. Commit, Push & Open a Pull Request

When your changes are tested and ready:

```powershell
git status
git add <changed-files>
git commit -m "<short clear description of what you changed>"
git push -u origin <your-branch-name>
```

Then open a Pull Request into `main`:
- If `gh` CLI is available:
  ```powershell
  gh pr create --base main --title "<short title>" --body "Summary of changes and tests run."
  ```
- Otherwise, print the GitHub PR creation link that `git push` outputs so the user can click **Create Pull Request** in their browser.
